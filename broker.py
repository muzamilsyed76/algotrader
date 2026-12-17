"""
broker.py  —  AlgoTrader unified market client
================================================
Priority order for price data:
  1. Zerodha KiteConnect WebSocket  (real-time, requires account)
  2. Upstox WebSocket               (real-time, requires account)
  3. yfinance  FREE public API      (15-min delayed, no account needed)
  4. Built-in price simulator       (always available as last fallback)

Install:
    pip install kiteconnect            # Zerodha
    pip install upstox-python-sdk      # Upstox
    pip install yfinance               # FREE — no account needed!
"""

import random, uuid, math, threading, time
from datetime import datetime, timedelta

# ── 20 NSE instruments ───────────────────────────────────────────
BASE_PRICES = {
    "NIFTY50":    22345.60, "BANKNIFTY":  47832.00, "SENSEX":     73580.00,
    "RELIANCE":    2867.40, "TCS":         3521.15, "INFY":        1432.80,
    "HDFCBANK":    1678.30, "ICICIBANK":   1124.70, "SBIN":         783.55,
    "WIPRO":        478.20, "BAJFINANCE":  6842.00, "TATAMOTORS":   945.30,
    "ADANIENT":    2413.50, "HINDUNILVR":  2312.80, "KOTAKBANK":   1789.40,
    "AXISBANK":    1043.60, "LT":          3467.20, "MARUTI":     12340.00,
    "SUNPHARMA":   1567.90, "ONGC":         264.80,
}

# Yahoo Finance ticker mapping (.NS = NSE)
YAHOO_TICKERS = {
    "NIFTY50":"^NSEI","BANKNIFTY":"^NSEBANK","SENSEX":"^BSESN",
    "RELIANCE":"RELIANCE.NS","TCS":"TCS.NS","INFY":"INFY.NS",
    "HDFCBANK":"HDFCBANK.NS","ICICIBANK":"ICICIBANK.NS","SBIN":"SBIN.NS",
    "WIPRO":"WIPRO.NS","BAJFINANCE":"BAJFINANCE.NS","TATAMOTORS":"TATAMOTORS.NS",
    "ADANIENT":"ADANIENT.NS","HINDUNILVR":"HINDUNILVR.NS","KOTAKBANK":"KOTAKBANK.NS",
    "AXISBANK":"AXISBANK.NS","LT":"LT.NS","MARUTI":"MARUTI.NS",
    "SUNPHARMA":"SUNPHARMA.NS","ONGC":"ONGC.NS",
}

# Zerodha instrument tokens
KITE_TOKENS = {
    "NIFTY50":256265,"BANKNIFTY":260105,"SENSEX":265,
    "RELIANCE":738561,"TCS":2953217,"INFY":408065,
    "HDFCBANK":341249,"ICICIBANK":1270529,"SBIN":779521,
    "WIPRO":969473,"BAJFINANCE":4268801,"TATAMOTORS":884737,
    "ADANIENT":25,"HINDUNILVR":356865,"KOTAKBANK":492033,
    "AXISBANK":1510401,"LT":2939649,"MARUTI":2815745,
    "SUNPHARMA":857857,"ONGC":633601,
}

PAPER_CAPITAL = 100_000.0

_CACHE, _BUSY = {}, {}
_LOCK = threading.Lock()

def _refresh(key, fetch):
    try:
        value = fetch()
        if value is not None and getattr(value, "empty", False):
            value = None
    except Exception as e:
        print("[yfinance]", e)
        value = None
    with _LOCK:
        if value is None and key in _CACHE:
            value = _CACHE[key][1]
        _CACHE[key] = (time.time(), value)
        _BUSY.pop(key, None)

def cached(key, seconds, fetch, wait=0):
    """Never make a page wait for Yahoo: download in the background."""
    with _LOCK:
        hit = _CACHE.get(key)
        worker = _BUSY.get(key)
        if worker is None and (not hit or time.time() - hit[0] >= seconds):
            worker = _BUSY[key] = threading.Thread(target=_refresh, args=(key, fetch), daemon=True)
            worker.start()
    if wait and worker and (not hit or hit[1] is None):
        worker.join(wait)
        hit = _CACHE.get(key)
    return hit[1] if hit else None


class BrokerClient:
    def __init__(self):
        self.name         = "Simulator"
        self._connected   = False
        self.mode         = "paper"
        self._api_key     = None
        self._api_secret  = None
        self._kite        = None
        self._upstox_api  = None
        self._yf_enabled  = self._check_yfinance()
        self._prices      = dict(BASE_PRICES)
        self._ws_prices   = {}
        self._ws_running  = False
        self._ws_thread   = None
        self._paper_orders: list = []
        self._holdings: list     = self._seed_holdings()
        self._cash = PAPER_CAPITAL

    # ── SDK checks ───────────────────────────────────────────────
    def _check_yfinance(self) -> bool:
        try:
            import yfinance  # noqa
            return True
        except ImportError:
            return False

    # ════════════════════════════════════════════════════════════
    #  CONNECTION
    # ════════════════════════════════════════════════════════════
    def connect(self, api_key: str, api_secret: str, broker_name: str = "zerodha") -> dict:
        self._api_key    = api_key.strip()
        self._api_secret = api_secret.strip()
        self.name        = broker_name.title()

        if broker_name == "simulator":
            self._connected = True
            self.mode = "paper"
            yf = " yfinance active — getting real delayed prices." if self._yf_enabled \
                 else " Tip: pip install yfinance for free real prices."
            return {"success": True, "message": "Simulator mode." + yf,
                    "mode": "paper", "yfinance": self._yf_enabled}

        if broker_name == "zerodha":
            return self._connect_zerodha()
        if broker_name == "upstox":
            return self._connect_upstox()
        return {"success": False, "error": "Unknown broker."}

    # ── Zerodha ──────────────────────────────────────────────────
    def _connect_zerodha(self) -> dict:
        try:
            from kiteconnect import KiteConnect, KiteTicker
            self._kite = KiteConnect(api_key=self._api_key)
            self._connected = True
            login_url = self._kite.login_url()

            # If secret is a request_token (length ~32+), complete session
            if len(self._api_secret) >= 30:
                try:
                    session = self._kite.generate_session(
                        self._api_secret, api_secret=self._api_key
                    )
                    self._kite.set_access_token(session["access_token"])
                    self.mode = "live"
                    self._start_kite_ws(KiteTicker)
                    return {"success": True,
                            "message": "Zerodha LIVE — WebSocket feed started for all 20 instruments.",
                            "mode": "live", "login_url": None}
                except Exception as e:
                    pass

            self.mode = "paper"
            return {"success": True,
                    "message": "Zerodha initialised. Visit the login URL, log in and paste your request_token as the secret to go LIVE.",
                    "login_url": login_url, "mode": "paper"}

        except ImportError:
            self._connected = True
            self.mode = "paper"
            yf = " yfinance active for free delayed prices." if self._yf_enabled \
                 else " Run: pip install kiteconnect  OR  pip install yfinance"
            return {"success": True,
                    "message": "kiteconnect SDK not installed — paper mode." + yf,
                    "mode": "paper", "login_url": None}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ── Upstox ───────────────────────────────────────────────────
    def _connect_upstox(self) -> dict:
        try:
            import upstox_client
            config = upstox_client.Configuration()
            config.access_token = self._api_secret
            self._upstox_api = upstox_client.MarketQuoteApi(
                upstox_client.ApiClient(config))
            self._connected = True
            self.mode = "live"
            self._start_upstox_ws()
            return {"success": True,
                    "message": "Upstox LIVE — WebSocket feed started.",
                    "mode": "live"}
        except ImportError:
            self._connected = True
            self.mode = "paper"
            yf = " yfinance active." if self._yf_enabled \
                 else " Run: pip install upstox-python-sdk  OR  pip install yfinance"
            return {"success": True,
                    "message": "upstox-python-sdk not installed — paper mode." + yf,
                    "mode": "paper"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def disconnect(self):
        self._ws_running = False
        self._connected  = False
        self._kite = self._upstox_api = None
        self._api_key = self._api_secret = None
        self.name = "Simulator"
        self.mode = "paper"
        self._ws_prices = {}

    def is_connected(self) -> bool:
        return self._connected

    # ════════════════════════════════════════════════════════════
    #  WEBSOCKET THREADS
    # ════════════════════════════════════════════════════════════
    def _start_kite_ws(self, KiteTicker):
        tokens = list(KITE_TOKENS.values())

        def on_ticks(ws, ticks):
            for t in ticks:
                token = t.get("instrument_token")
                ltp   = t.get("last_price")
                if token and ltp:
                    sym = next((k for k, v in KITE_TOKENS.items() if v == token), None)
                    if sym:
                        self._ws_prices[sym] = {
                            "price":  ltp,
                            "high":   t.get("ohlc", {}).get("high", ltp),
                            "low":    t.get("ohlc", {}).get("low",  ltp),
                            "open":   t.get("ohlc", {}).get("open", ltp),
                            "volume": t.get("volume", 0),
                            "change": t.get("net_change", 0),
                            "pct":    t.get("change", 0),
                        }
                        self._prices[sym] = ltp

        def on_connect(ws, _):
            ws.subscribe(tokens)
            ws.set_mode(ws.MODE_FULL, tokens)

        def on_error(ws, code, reason):
            print(f"[KiteTicker] {code}: {reason}")

        def run():
            self._ws_running = True
            ticker = KiteTicker(self._api_key, self._kite.access_token)
            ticker.on_ticks   = on_ticks
            ticker.on_connect = on_connect
            ticker.on_error   = on_error
            ticker.on_close   = lambda ws, c, r: setattr(self, '_ws_running', False)
            ticker.connect(threaded=False)

        self._ws_thread = threading.Thread(target=run, daemon=True)
        self._ws_thread.start()

    def _start_upstox_ws(self):
        def run():
            try:
                import upstox_client
                self._ws_running = True
                config = upstox_client.Configuration()
                config.access_token = self._api_secret
                streamer = upstox_client.MarketDataStreamer(
                    upstox_client.ApiClient(config), "full")
                syms = [f"NSE_EQ|{s}" for s in BASE_PRICES
                        if s not in ("NIFTY50","BANKNIFTY","SENSEX")]
                syms += ["NSE_INDEX|Nifty 50","NSE_INDEX|Nifty Bank"]

                def on_msg(msg):
                    for key, feed in msg.get("feeds", {}).items():
                        sym = key.split("|")[-1].replace(" ","").upper()
                        ltp = (feed.get("ff",{}).get("marketFF",{})
                                   .get("ltpc",{}).get("ltp"))
                        if ltp and sym in self._prices:
                            self._ws_prices[sym] = {"price": ltp, "pct": 0, "change": 0}
                            self._prices[sym] = ltp

                streamer.on_message = on_msg
                streamer.subscribe(syms, "full")
                streamer.connect()
            except Exception as e:
                print(f"[UpstoxWS] {e}")
                self._ws_running = False

        self._ws_thread = threading.Thread(target=run, daemon=True)
        self._ws_thread.start()

    # ════════════════════════════════════════════════════════════
    #  MARKET DATA
    # ════════════════════════════════════════════════════════════
    def get_quotes(self, symbols: list, wait: float = 0) -> dict:
        # 1. WebSocket live feed (Zerodha / Upstox)
        if self._ws_running and self._ws_prices:
            q = {s: self._ws_prices[s] for s in symbols if s in self._ws_prices}
            if q:
                return {"quotes": q, "source": "websocket_live"}

        # 2. Zerodha REST LTP
        if self.mode == "live" and self._kite:
            try:
                raw = self._kite.ltp([f"NSE:{s}" for s in symbols])
                q = {}
                for s in symbols:
                    d = raw.get(f"NSE:{s}", {})
                    p = d.get("last_price", 0)
                    q[s] = {"price": p, "change": d.get("net_change", 0),
                            "pct": d.get("change", 0),
                            "high": p, "low": p, "volume": 0}
                return {"quotes": q, "source": "zerodha_rest"}
            except Exception:
                pass

        # 3. Upstox REST LTP
        if self.mode == "live" and self._upstox_api:
            try:
                keys = [f"NSE_EQ|{s}" for s in symbols]
                resp = self._upstox_api.get_market_quote_ltp(
                    ",".join(keys), "v2")
                q = {}
                for s in symbols:
                    d = resp.data.get(f"NSE_EQ:{s}", {})
                    q[s] = {"price": d.get("last_price", 0),
                            "pct": 0, "change": 0}
                return {"quotes": q, "source": "upstox_rest"}
            except Exception:
                pass

        # 4. yfinance — FREE, 15-min delayed
        if self._yf_enabled:
            try:
                import yfinance as yf
                tks = list(YAHOO_TICKERS.values())   # one download serves every page
                data = cached("quotes", 60, lambda: yf.download(
                    tks, period="5d", interval="1d",
                    progress=False, auto_adjust=True, timeout=10), wait=wait)
                if data is not None and not data.empty:
                    close = data["Close"] if "Close" in data else data
                    q = {}
                    for s in symbols:
                        ytk = YAHOO_TICKERS.get(s, s + ".NS")
                        col = ytk if ytk in close.columns else \
                              (close.columns[0] if len(close.columns) == 1 else None)
                        if col is not None:
                            prices = close[col].dropna()
                            if len(prices) >= 2:
                                curr = float(prices.iloc[-1])
                                prev = float(prices.iloc[-2])
                                chg  = curr - prev
                                pct  = (chg / prev) * 100 if prev else 0
                                self._prices[s] = round(curr, 2)
                                self._real = True
                                q[s] = {
                                    "price":  round(curr, 2),
                                    "change": round(chg, 2),
                                    "pct":    round(pct, 2),
                                    "high":   round(float(data["High"][col].iloc[-1]), 2)
                                              if "High" in data.columns.get_level_values(0) else round(curr*1.005,2),
                                    "low":    round(float(data["Low"][col].iloc[-1]),  2)
                                              if "Low"  in data.columns.get_level_values(0) else round(curr*0.995,2),
                                    "volume": int(data["Volume"][col].iloc[-1])
                                              if "Volume" in data.columns.get_level_values(0) else 0,
                                }
                    if q:
                        return {"quotes": q, "source": "yfinance_delayed"}
            except Exception:
                pass

        # 5. Simulator fallback
        self._real = False
        self._tick_prices()
        q = {}
        for s in symbols:
            if s in self._prices:
                p    = self._prices[s]
                base = BASE_PRICES.get(s, p)
                chg  = round(p - base, 2)
                pct  = round((chg / base) * 100, 2) if base else 0
                q[s] = {"price": round(p,2), "change": chg, "pct": pct,
                         "high": round(p*1.005,2), "low": round(p*0.994,2),
                         "volume": random.randint(50_000, 3_000_000),
                         "open": round(p*0.998,2)}
        return {"quotes": q, "source": "simulator"}

    def get_historical(self, symbol: str, interval: str = "day", days: int = 365, wait: float = 0) -> dict:
        # 1. Zerodha historical
        if self.mode == "live" and self._kite:
            try:
                data = self._kite.historical_data(
                    instrument_token=KITE_TOKENS.get(symbol, 256265),
                    from_date=(datetime.now()-timedelta(days=days)).strftime("%Y-%m-%d"),
                    to_date=datetime.now().strftime("%Y-%m-%d"),
                    interval=interval)
                return {"candles": data, "symbol": symbol, "source": "zerodha_historical"}
            except Exception:
                pass

        # 2. yfinance historical
        if self._yf_enabled:
            try:
                import yfinance as yf
                tk  = yf.Ticker(YAHOO_TICKERS.get(symbol, symbol + ".NS"))
                df  = cached(f"h:{symbol}:{days}", 600, lambda: tk.history(
                    period=f"{days}d", interval="1d", auto_adjust=True, timeout=10), wait=wait)
                if df is not None and not df.empty:
                    candles = [{"date": str(dt)[:10],
                                "open":   round(float(row["Open"]),   2),
                                "high":   round(float(row["High"]),   2),
                                "low":    round(float(row["Low"]),    2),
                                "close":  round(float(row["Close"]),  2),
                                "volume": int(row["Volume"])}
                               for dt, row in df.iterrows()]
                    return {"candles": candles, "symbol": symbol,
                            "source": "yfinance_historical"}
            except Exception:
                pass

        # 3. Simulator
        base = BASE_PRICES.get(symbol, 1000)
        p    = base * 0.84
        candles = []
        start = datetime.now() - timedelta(days=days)
        for i in range(days):
            dt = (start + timedelta(days=i)).strftime("%Y-%m-%d")
            o  = round(p, 2)
            c  = round(p * (1 + random.gauss(0.0003, 0.013)), 2)
            h  = round(max(o, c) * (1 + random.uniform(0, 0.009)), 2)
            lo = round(min(o, c) * (1 - random.uniform(0, 0.009)), 2)
            candles.append({"date": dt, "open": o, "high": h, "low": lo,
                            "close": c, "volume": random.randint(100_000, 6_000_000)})
            p = c
        return {"candles": candles, "symbol": symbol, "source": "simulator"}

    # ════════════════════════════════════════════════════════════
    #  PORTFOLIO
    # ════════════════════════════════════════════════════════════
    def _seed_holdings(self) -> list:
        return [
            {"symbol":"RELIANCE",  "qty":5,  "avg_price":2750.00,"product":"CNC"},
            {"symbol":"TCS",       "qty":3,  "avg_price":3480.00,"product":"CNC"},
            {"symbol":"INFY",      "qty":7,  "avg_price":1460.00,"product":"CNC"},
            {"symbol":"HDFCBANK",  "qty":4,  "avg_price":1620.00,"product":"CNC"},
            {"symbol":"BAJFINANCE","qty":2,  "avg_price":6700.00,"product":"CNC"},
            {"symbol":"TATAMOTORS","qty":10, "avg_price": 910.00,"product":"CNC"},
            {"symbol":"ICICIBANK", "qty":6,  "avg_price":1080.00,"product":"CNC"},
            {"symbol":"SBIN",      "qty":15, "avg_price": 760.00,"product":"CNC"},
        ]

    def get_holdings(self) -> dict:
        if self.mode == "live" and self._kite:
            try:
                return {"holdings": self._kite.holdings(),
                        "total_invested": 0, "total_current": 0,
                        "total_pnl": 0, "source": "zerodha_live"}
            except Exception:
                pass
        self._tick_prices()
        enriched = []
        ti = tc = 0
        for h in self._holdings:
            ltp = self._prices.get(h["symbol"], h["avg_price"])
            inv = h["avg_price"] * h["qty"]
            cur = ltp * h["qty"]
            pnl = cur - inv
            ti += inv; tc += cur
            enriched.append({**h, "ltp": round(ltp,2), "invested": round(inv,2),
                              "current": round(cur,2), "pnl": round(pnl,2),
                              "pnl_pct": round((pnl/inv)*100,2) if inv else 0})
        return {"holdings": enriched, "total_invested": round(ti,2),
                "total_current": round(tc,2), "total_pnl": round(tc-ti,2),
                "source": "simulator"}

    def get_positions(self) -> dict:
        if self.mode == "live" and self._kite:
            try:
                return {"positions": self._kite.positions(), "source": "live"}
            except Exception:
                pass
        return {"positions": [o for o in self._paper_orders if o["status"]=="OPEN"],
                "source": "paper"}

    def get_portfolio_summary(self) -> dict:
        h = self.get_holdings()
        orders = self.get_paper_orders()
        total_pnl = sum(o.get("pnl",0) for o in orders["orders"]
                        if o["status"] in ("FILLED","OPEN"))
        return {
            "portfolio_value": round(h["total_current"] + self._cash, 2),
            "invested":        round(h["total_invested"], 2),
            "cash":            round(self._cash, 2),
            "unrealised_pnl":  round(h["total_pnl"], 2),
            "realised_pnl":    round(total_pnl, 2),
            "day_pnl":         round(random.uniform(-800, 2500), 2),
            "holdings_count":  len(self._holdings),
            "open_orders":     len([o for o in self._paper_orders if o["status"]=="OPEN"]),
            "source":          self.mode,
        }

    # ════════════════════════════════════════════════════════════
    #  PAPER ORDERS
    # ════════════════════════════════════════════════════════════
    def place_paper_order(self, symbol, order_type, quantity, price, product="MIS") -> dict:
        if symbol not in self._prices and symbol not in BASE_PRICES:
            return {"success": False, "error": f"Symbol '{symbol}' not found."}
        ltp        = self._prices.get(symbol, price)
        exec_price = price if price > 0 else ltp
        cost       = exec_price * quantity
        if order_type == "BUY" and cost > self._cash:
            return {"success": False,
                    "error": f"Insufficient funds. Need ₹{cost:,.2f}, have ₹{self._cash:,.2f}"}
        oid = str(uuid.uuid4())[:8].upper()
        order = {"order_id": oid, "symbol": symbol, "order_type": order_type,
                 "quantity": quantity, "price": round(exec_price,2), "ltp": round(ltp,2),
                 "product": product, "status": "FILLED", "mode": "paper", "pnl": 0.0,
                 "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if order_type == "BUY":
            self._cash -= cost
        else:
            held = next((h for h in self._holdings if h["symbol"]==symbol), None)
            if held:
                order["pnl"] = round((exec_price-held["avg_price"])*min(quantity,held["qty"]),2)
            self._cash += exec_price * quantity
        self._paper_orders.append(order)
        return {"success": True, "order": order,
                "message": f"Paper {order_type} {quantity} {symbol} @ ₹{exec_price:,.2f} ({oid})"}

    def cancel_paper_order(self, order_id: str) -> dict:
        for o in self._paper_orders:
            if o["order_id"] == order_id and o["status"] == "OPEN":
                o["status"] = "CANCELLED"
                if o["order_type"] == "BUY":
                    self._cash += o["price"] * o["quantity"]
                return {"success": True, "message": f"Order {order_id} cancelled."}
        return {"success": False, "error": "Order not found or already closed."}

    def get_paper_orders(self) -> dict:
        self._tick_prices()
        enriched = []
        for o in reversed(self._paper_orders[-60:]):
            ltp = self._prices.get(o["symbol"], o["price"])
            if o["status"] == "OPEN" and o["order_type"] == "BUY":
                o["pnl"] = round((ltp - o["price"]) * o["quantity"], 2)
                o["ltp"] = round(ltp, 2)
            enriched.append(o)
        return {"orders": enriched, "source": "paper",
                "virtual_cash": round(self._cash, 2)}

    # ════════════════════════════════════════════════════════════
    #  SIGNALS
    # ════════════════════════════════════════════════════════════
    def get_signals(self) -> dict:
        signals = []
        for sym in list(BASE_PRICES.keys())[:6]:
            price = self._prices.get(sym, BASE_PRICES[sym])
            rsi   = round(random.uniform(25, 75), 1)
            ema20 = round(price * random.uniform(0.97, 1.03), 2)
            macd  = round(random.uniform(-15, 15), 2)
            sig   = "BUY"  if rsi < 35 and price > ema20 else \
                    "SELL" if rsi > 65 and price < ema20 else "HOLD"
            signals.append({"symbol": sym, "price": round(price,2), "rsi": rsi,
                             "ema20": ema20, "macd": macd, "signal": sig,
                             "strength": "Strong" if abs(rsi-50)>20 else "Weak",
                             "timestamp": datetime.now().strftime("%H:%M:%S")})
        return {"signals": signals}

    # ════════════════════════════════════════════════════════════
    #  BACKTESTING ENGINE
    # ════════════════════════════════════════════════════════════
    def run_backtest(self, symbol, strategy, ema_fast, ema_slow, rsi_period,
                     rsi_buy, rsi_sell, initial_capital, days,
                     stop_loss_pct, take_profit_pct, brokerage_pct) -> dict:
        hist    = self.get_historical(symbol, "day", days, wait=12)
        candles = hist["candles"]
        if len(candles) < max(ema_slow+5, rsi_period+5):
            return {"error": "Not enough data. Reduce EMA slow period or increase days."}

        closes = [c["close"] for c in candles]
        dates  = [c["date"]  for c in candles]
        ema_f  = self._ema(closes, ema_fast)
        ema_s  = self._ema(closes, ema_slow)
        rsi    = self._rsi(closes, rsi_period)
        ml, sl = self._macd(closes)

        capital = initial_capital
        pos = 0; entry_px = 0.0
        trades = []; equity = []

        for i in range(ema_slow, len(closes)):
            p  = closes[i]
            r  = rsi[i]
            buy = sell = False
            if strategy == "ema_crossover":
                buy  = ema_f[i]>ema_s[i] and ema_f[i-1]<=ema_s[i-1]
                sell = ema_f[i]<ema_s[i] and ema_f[i-1]>=ema_s[i-1]
            elif strategy == "rsi":
                buy  = r < rsi_buy  and pos == 0
                sell = r > rsi_sell and pos > 0
            elif strategy == "macd":
                buy  = ml[i]>sl[i] and ml[i-1]<=sl[i-1]
                sell = ml[i]<sl[i] and ml[i-1]>=sl[i-1]
            elif strategy == "combined":
                buy  = ema_f[i]>ema_s[i] and r<rsi_buy  and ml[i]>sl[i]
                sell = ema_f[i]<ema_s[i] and r>rsi_sell and ml[i]<sl[i]
            if pos > 0:
                chg = ((p - entry_px) / entry_px) * 100
                if chg <= -stop_loss_pct or chg >= take_profit_pct:
                    sell = True
            if buy and pos == 0 and capital > p:
                qty  = int(capital // p)
                cost = qty * p * (1 + brokerage_pct/100)
                if cost <= capital:
                    capital -= cost; pos = qty; entry_px = p
                    trades.append({"date":dates[i],"type":"BUY",
                                   "price":round(p,2),"qty":qty,"pnl":None})
            elif sell and pos > 0:
                proc = pos * p * (1 - brokerage_pct/100)
                pnl  = proc - pos * entry_px
                capital += proc
                trades.append({"date":dates[i],"type":"SELL",
                               "price":round(p,2),"qty":pos,"pnl":round(pnl,2)})
                pos = 0; entry_px = 0.0
            equity.append({"date":dates[i],"value":round(capital+pos*p,2)})

        if pos > 0:
            lp = closes[-1]; proc = pos*lp*(1-brokerage_pct/100)
            pnl = proc - pos*entry_px; capital += proc
            trades.append({"date":dates[-1],"type":"SELL","price":round(lp,2),
                           "qty":pos,"pnl":round(pnl,2),"note":"End of period"})

        sells  = [t for t in trades if t["type"]=="SELL"]
        wins   = [t for t in sells if (t["pnl"]or 0)>0]
        losses = [t for t in sells if (t["pnl"]or 0)<=0]
        tpnl   = sum(t["pnl"]or 0 for t in sells)
        gp     = sum(t["pnl"] for t in wins)   if wins   else 0
        gl     = abs(sum(t["pnl"] for t in losses)) if losses else 0
        pf     = round(gp/gl,2) if gl else 999.0
        wr     = round(len(wins)/len(sells)*100,1) if sells else 0
        yrs    = days/365; fv = initial_capital+tpnl
        cagr   = round(((fv/initial_capital)**(1/yrs)-1)*100,2) if yrs>0 and fv>0 else 0
        peak=initial_capital; mdd=0.0; run=initial_capital
        for t in sells:
            run+=(t["pnl"]or 0)
            if run>peak: peak=run
            dd=(peak-run)/peak*100
            if dd>mdd: mdd=dd
        sharpe=0.0
        if len(sells)>1:
            pnls=[t["pnl"]or 0 for t in sells]
            avg=sum(pnls)/len(pnls)
            std=math.sqrt(sum((x-avg)**2 for x in pnls)/len(pnls))
            sharpe=round((avg/std)*math.sqrt(252/(days/len(pnls))),2) if std else 0

        return {"symbol":symbol,"strategy":strategy,
                "data_source": hist.get("source","simulator"),
                "initial_capital":initial_capital,"final_capital":round(capital,2),
                "total_pnl":round(tpnl,2),"total_trades":len(sells),
                "win_trades":len(wins),"loss_trades":len(losses),
                "win_rate":wr,"profit_factor":pf,"cagr":cagr,
                "max_drawdown":round(mdd,2),"sharpe_ratio":sharpe,
                "gross_profit":round(gp,2),"gross_loss":round(gl,2),
                "trades":trades[-60:],"equity":equity,"days":days}

    # ════════════════════════════════════════════════════════════
    #  INDICATOR HELPERS
    # ════════════════════════════════════════════════════════════
    def _ema(self, data, period):
        k=2/(period+1); e=[data[0]]
        for i in range(1,len(data)): e.append(data[i]*k+e[-1]*(1-k))
        return e

    def _rsi(self, data, period):
        r=[50.0]; g=[]; l=[]
        for i in range(1,len(data)):
            d=data[i]-data[i-1]; g.append(max(d,0)); l.append(max(-d,0))
            if i>=period:
                ag=sum(g[-period:])/period; al=sum(l[-period:])/period
                rs=ag/al if al else 100
                r.append(round(100-(100/(1+rs)),2))
            else: r.append(50)
        return r

    def _macd(self, data, fast=12, slow=26, signal=9):
        ef=self._ema(data,fast); es=self._ema(data,slow)
        m=[f-s for f,s in zip(ef,es)]
        return m, self._ema(m,signal)

    def _tick_prices(self):
        if getattr(self, "_real", False):
            return
        for s in self._prices:
            self._prices[s]=round(self._prices[s]*(1+random.gauss(0,0.0008)),2)