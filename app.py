import copy, math, secrets, threading, time
from flask import abort, Flask, render_template, jsonify, request, session, redirect, url_for, flash
from flask_session import Session
import os, random
from datetime import datetime
from functools import wraps
from broker import BrokerClient, BASE_PRICES
import database as db

app = Flask(__name__)
def load_secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    if not os.path.exists(".secret_key"):
        with open(".secret_key", "w") as f:
            f.write(secrets.token_hex(32))
    with open(".secret_key") as f:
        return f.read().strip()


app.secret_key = load_secret_key()
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

broker = BrokerClient()

FAILED_LOGINS = {}          # ip -> times of wrong passwords
MAX_TRIES, BLOCK_SECONDS = 5, 300


@app.before_request
def csrf_protect():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST":
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        if not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
            abort(400, "Page expired. Refresh and try again.")


def to_number(value):
    """Return a finite number, or 0 for anything invalid."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return 0.0
    return n if math.isfinite(n) else 0.0


def build_holdings(orders):
    held = {}
    for o in orders:
        if o["status"] == "CANCELLED":
            continue
        h = held.setdefault(o["symbol"], {"symbol": o["symbol"], "qty": 0,
                                          "avg_price": 0.0, "product": o["product"]})
        if o["order_type"] == "BUY":
            total = h["qty"] * h["avg_price"] + o["quantity"] * o["price"]
            h["qty"] += o["quantity"]
            h["avg_price"] = total / h["qty"]
        else:
            h["qty"] = max(h["qty"] - o["quantity"], 0)
    return [h for h in held.values() if h["qty"] > 0]


def user_broker():
    """Broker copy that holds only the logged-in user's data."""
    uid = session["user_id"]
    b = copy.copy(broker)
    b._cash = db.get_wallet(uid)["virtual_cash"]
    b._paper_orders = db.load_orders(uid)
    b._holdings = build_holdings(b._paper_orders)
    return b


def held_qty(b, symbol):
    return sum(h["qty"] for h in b._holdings if h["symbol"] == symbol)

# ── Auth decorator ───────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def current_user():
    return {"id": session.get("user_id"), "username": session.get("username"),
            "full_name": session.get("full_name", session.get("username", ""))}

# ════════════════════════════════════════════════════════════════
#  AUTH ROUTES
# ════════════════════════════════════════════════════════════════
@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        val  = request.form.get("username", "").strip()
        pwd  = request.form.get("password", "")
        ip = request.remote_addr or ""
        tries = [t for t in FAILED_LOGINS.get(ip, []) if time.time() - t < BLOCK_SECONDS]
        if len(tries) >= MAX_TRIES:
            return render_template("login.html",
                                   error="Too many attempts. Try again in 5 minutes."), 429
        result = db.authenticate_user(val, pwd)
        FAILED_LOGINS[ip] = [] if result["success"] else tries + [time.time()]
        if result["success"]:
            u = result["user"]
            session["user_id"]   = u["id"]
            session["username"]  = u["username"]
            session["full_name"] = u.get("full_name") or u["username"]
            db.log_activity(u["id"], "LOGIN", "Successful login",
                            request.remote_addr or "")
            return redirect(url_for("home"))
        error = result["error"]
    return render_template("login.html", error=error)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if session.get("user_id"):
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        username  = request.form.get("username", "").strip()
        email     = request.form.get("email", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password  = request.form.get("password", "")
        confirm   = request.form.get("confirm_password", "")

        if not username or not email or not password:
            error = "All fields are required."
        elif len(username) < 3:
            error = "Username must be at least 3 characters."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords do not match."
        else:
            result = db.create_user(username, email, password, full_name)
            if result["success"]:
                # Auto login after signup
                uid = result["user_id"]
                session["user_id"]   = uid
                session["username"]  = username.lower()
                session["full_name"] = full_name or username
                db.log_activity(uid, "SIGNUP", "New account created",
                                request.remote_addr or "")
                return redirect(url_for("home"))
            error = result["error"]
    return render_template("signup.html", error=error)


@app.route("/logout")
def logout():
    uid = session.get("user_id")
    if uid:
        db.log_activity(uid, "LOGOUT", "User logged out")
    session.clear()
    return redirect(url_for("login"))


# ════════════════════════════════════════════════════════════════
#  PAGE ROUTES
# ════════════════════════════════════════════════════════════════
@app.route("/home")
@login_required
def home():
    return render_template("home.html", user=current_user())

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=current_user())

@app.route("/portfolio")
@login_required
def portfolio():
    return render_template("portfolio.html", user=current_user())

@app.route("/wallet")
@login_required
def wallet():
    w = db.get_wallet(session["user_id"])
    txns = db.get_transactions(session["user_id"], 30)
    return render_template("wallet.html", user=current_user(),
                           wallet=w, transactions=txns)

@app.route("/paper-trading")
@login_required
def paper_trading():
    return render_template("paper_trading.html", user=current_user())

@app.route("/market")
@login_required
def market():
    return render_template("market.html", user=current_user())

@app.route("/journal")
@login_required
def journal():
    return render_template("journal.html", user=current_user())

@app.route("/api/journal")
@login_required
def api_journal():
    uid = session["user_id"]
    notes = db.get_notes(uid)
    return jsonify({"trades": [{**o, "note": notes.get(o["order_id"], "")}
                               for o in reversed(db.load_orders(uid))]})

@app.route("/api/journal/note", methods=["POST"])
@login_required
def api_journal_note():
    d = request.get_json()
    db.save_note(session["user_id"], str(d.get("order_id", "")), str(d.get("note", ""))[:300])
    return jsonify({"success": True})

@app.route("/backtest")
@login_required
def backtest():
    return render_template("backtest.html", user=current_user())

@app.route("/broker-connect")
@login_required
def broker_connect():
    return render_template("broker_connect.html", user=current_user(),
                           broker_name=broker.name,
                           is_connected=broker.is_connected())

@app.route("/help")
@login_required
def help_page():
    return render_template("help.html", user=current_user())

@app.route("/settings")
@login_required
def settings():
    u = db.get_user_by_id(session["user_id"])
    activity = db.get_activity_log(session["user_id"], 10)
    return render_template("settings.html", user=current_user(),
                           profile=u, activity=activity)


# ════════════════════════════════════════════════════════════════
#  WALLET API
# ════════════════════════════════════════════════════════════════
@app.route("/api/wallet/summary")
@login_required
def api_wallet_summary():
    w = db.get_wallet(session["user_id"])
    txns = db.get_transactions(session["user_id"], 10)
    return jsonify({"wallet": w, "recent_transactions": txns})

@app.route("/api/wallet/deposit", methods=["POST"])
@login_required
def api_wallet_deposit():
    data   = request.get_json()
    amount = to_number(data.get("amount"))
    uid    = session["user_id"]
    if amount <= 0:
        return jsonify({"success": False, "error": "Enter a valid amount."})
    if amount > 500000:
        return jsonify({"success": False, "error": "Max deposit is ₹5,00,000 per transaction."})
    w = db.get_wallet(uid)
    new_bal = w["virtual_cash"] + amount
    db.update_wallet(uid, new_bal)
    db.add_transaction(uid, "DEPOSIT", amount,
                       f"Virtual funds deposit", new_bal)
    db.log_activity(uid, "DEPOSIT", f"₹{amount:,.2f} deposited")
    return jsonify({"success": True, "new_balance": new_bal,
                    "message": f"₹{amount:,.2f} added to your wallet."})

@app.route("/api/wallet/withdraw", methods=["POST"])
@login_required
def api_wallet_withdraw():
    data   = request.get_json()
    amount = to_number(data.get("amount"))
    uid    = session["user_id"]
    w      = db.get_wallet(uid)
    if amount <= 0:
        return jsonify({"success": False, "error": "Enter a valid amount."})
    if amount > w["virtual_cash"]:
        return jsonify({"success": False, "error": "Insufficient balance."})
    new_bal = w["virtual_cash"] - amount
    db.update_wallet(uid, new_bal)
    db.add_transaction(uid, "WITHDRAW", amount, "Virtual funds withdrawal", new_bal)
    db.log_activity(uid, "WITHDRAW", f"₹{amount:,.2f} withdrawn")
    return jsonify({"success": True, "new_balance": new_bal,
                    "message": f"₹{amount:,.2f} withdrawn."})

@app.route("/api/wallet/transactions")
@login_required
def api_transactions():
    txns = db.get_transactions(session["user_id"], 50)
    return jsonify({"transactions": txns})


# ════════════════════════════════════════════════════════════════
#  SETTINGS API
# ════════════════════════════════════════════════════════════════
@app.route("/api/settings/update", methods=["POST"])
@login_required
def api_update_settings():
    data = request.get_json()
    uid  = session["user_id"]
    import database as dbc
    conn = dbc._connect()
    try:
        if data.get("full_name"):
            conn.execute("UPDATE users SET full_name=? WHERE id=?",
                         (data["full_name"].strip(), uid))
            session["full_name"] = data["full_name"].strip()
        if data.get("new_password"):
            if len(data["new_password"]) < 6:
                return jsonify({"success": False, "error": "Password too short."})
            ph = dbc._hash_password(data["new_password"])
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (ph, uid))
        conn.commit()
    finally:
        conn.close()
    db.log_activity(uid, "SETTINGS", "Profile updated")
    return jsonify({"success": True, "message": "Settings saved."})


# ════════════════════════════════════════════════════════════════
#  BROKER API
# ════════════════════════════════════════════════════════════════
@app.route("/api/broker/connect", methods=["POST"])
@login_required
def api_broker_connect():
    data = request.get_json()
    result = broker.connect(api_key=data.get("api_key",""),
                            api_secret=data.get("api_secret",""),
                            broker_name=data.get("broker","zerodha"))
    db.log_activity(session["user_id"], "BROKER_CONNECT",
                    data.get("broker","zerodha"))
    return jsonify(result)

@app.route("/api/broker/status")
@login_required
def api_broker_status():
    return jsonify({"connected": broker.is_connected(),
                    "broker": broker.name, "mode": broker.mode})

@app.route("/api/broker/disconnect", methods=["POST"])
@login_required
def api_broker_disconnect():
    broker.disconnect()
    return jsonify({"success": True})


# ════════════════════════════════════════════════════════════════
#  MARKET DATA API
# ════════════════════════════════════════════════════════════════
@app.route("/api/market/quote")
@login_required
def api_quote():
    symbols = request.args.get("symbols","NIFTY50,RELIANCE,TCS,INFY,HDFCBANK")
    return jsonify(broker.get_quotes(symbols.split(",")))

@app.route("/api/market/history")
@login_required
def api_history():
    return jsonify(broker.get_historical(
        request.args.get("symbol","NIFTY50"),
        request.args.get("interval","day"),
        int(request.args.get("days",30))
    ))


# ════════════════════════════════════════════════════════════════
#  PORTFOLIO API
# ════════════════════════════════════════════════════════════════
@app.route("/api/portfolio/holdings")
@login_required
def api_holdings():
    return jsonify(user_broker().get_holdings())

@app.route("/api/portfolio/positions")
@login_required
def api_positions():
    return jsonify(user_broker().get_positions())

@app.route("/api/portfolio/summary")
@login_required
def api_summary():
    b = user_broker()
    s = b.get_portfolio_summary()
    s["wallet_cash"] = b._cash
    quotes = broker.get_quotes([h["symbol"] for h in b._holdings])["quotes"] if b._holdings else {}
    s["day_pnl"] = round(sum(h["qty"] * quotes.get(h["symbol"], {}).get("change", 0)
                             for h in b._holdings), 2)
    return jsonify(s)


# ════════════════════════════════════════════════════════════════
#  ORDERS API
# ════════════════════════════════════════════════════════════════
@app.route("/api/orders/place", methods=["POST"])
@login_required
def api_place_order():
    data   = request.get_json()
    uid    = session["user_id"]
    b      = user_broker()
    symbol = data.get("symbol")
    side   = data.get("order_type", "BUY")
    qty    = int(to_number(data.get("quantity")))
    quote  = broker.get_quotes([symbol], wait=8)["quotes"].get(symbol) if symbol in BASE_PRICES else None
    price  = to_number(quote["price"]) if quote else 0   # server decides the price
    if side not in ("BUY", "SELL") or qty <= 0 or price <= 0:
        return jsonify({"success": False, "error": "Invalid order."})
    if side == "SELL" and qty > held_qty(b, symbol):
        return jsonify({"success": False,
                        "error": f"You hold only {held_qty(b, symbol)} {symbol}."})
    result = b.place_paper_order(symbol, side, qty, price, data.get("product", "MIS"))
    if result["success"]:
        order = result["order"]
        db.update_wallet(uid, b._cash)
        db.save_paper_order(uid, order)
        note = f"{side} {qty} {symbol}"
        db.add_transaction(uid, f"TRADE_{side}", order["price"] * qty, note, b._cash)
        db.log_activity(uid, "ORDER_PLACED", note)
    return jsonify(result)

@app.route("/api/orders/history")
@login_required
def api_order_history():
    return jsonify(user_broker().get_paper_orders())

@app.route("/api/orders/cancel/<order_id>", methods=["POST"])
@login_required
def api_cancel_order(order_id):
    b = user_broker()
    o = next((x for x in b._paper_orders if x["order_id"] == order_id), None)
    if o and o["order_type"] == "BUY" and o["quantity"] > held_qty(b, o["symbol"]):
        return jsonify({"success": False, "error": "These shares are already sold."})
    result = b.cancel_paper_order(order_id)
    if result["success"]:
        db.update_wallet(session["user_id"], b._cash)
        db.update_order_status(order_id, "CANCELLED")
    return jsonify(result)


# ════════════════════════════════════════════════════════════════
#  SIGNALS & BACKTEST API
# ════════════════════════════════════════════════════════════════
@app.route("/api/signals/latest")
@login_required
def api_signals():
    signals = []
    for sym in list(BASE_PRICES)[:6]:
        hist = broker.get_historical(sym, "day", 120)
        closes = [c["close"] for c in hist["candles"]]
        price, rsi = closes[-1], broker._rsi(closes, 14)[-1]
        ema20 = broker._ema(closes, 20)[-1]
        macd, line = broker._macd(closes)
        side = ("BUY" if price > ema20 and macd[-1] > line[-1] and rsi < 70 else
                "SELL" if price < ema20 and macd[-1] < line[-1] and rsi > 30 else "HOLD")
        signals.append({"symbol": sym, "price": price, "rsi": round(rsi, 1),
                        "ema20": round(ema20, 2), "macd": round(macd[-1], 2), "signal": side,
                        "strength": "Strong" if abs(rsi - 50) > 20 else "Weak",
                        "source": hist["source"],
                        "timestamp": datetime.now().strftime("%H:%M:%S")})
    return jsonify({"signals": signals})

@app.route("/api/backtest/run", methods=["POST"])
@login_required
def api_run_backtest():
    d = request.get_json()
    result = broker.run_backtest(
        symbol=d.get("symbol","NIFTY50"), strategy=d.get("strategy","ema_crossover"),
        ema_fast=int(d.get("ema_fast",20)), ema_slow=int(d.get("ema_slow",50)),
        rsi_period=int(d.get("rsi_period",14)), rsi_buy=float(d.get("rsi_buy",30)),
        rsi_sell=float(d.get("rsi_sell",70)), initial_capital=float(d.get("initial_capital",100000)),
        days=int(d.get("days",365)), stop_loss_pct=float(d.get("stop_loss_pct",2.0)),
        take_profit_pct=float(d.get("take_profit_pct",4.0)),
        brokerage_pct=float(d.get("brokerage_pct",0.03))
    )
    db.log_activity(session["user_id"], "BACKTEST",
                    f"{d.get('symbol')} / {d.get('strategy')}")
    return jsonify(result)

@app.route("/api/strategies/save", methods=["POST"])
@login_required
def api_save_strategy():
    result = db.save_strategy(session["user_id"], request.get_json())
    return jsonify(result)

@app.route("/api/strategies/list")
@login_required
def api_list_strategies():
    return jsonify({"strategies": db.get_strategies(session["user_id"])})


def warm_up():
    """Download prices once at startup so the first page does not wait."""
    broker.get_quotes(list(BASE_PRICES))
    for sym in list(BASE_PRICES)[:6]:
        broker.get_historical(sym, "day", 120)
    broker.get_historical("NIFTY50", "day", 30)


threading.Thread(target=warm_up, daemon=True).start()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5000)