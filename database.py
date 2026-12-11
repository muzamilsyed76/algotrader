"""
database.py — SQLite database layer for AlgoTrader
====================================================
Tables:
  users           — registered accounts (bcrypt hashed passwords)
  wallet          — virtual funds per user
  transactions    — deposit / withdraw / trade log
  paper_orders    — persisted paper trade history
  activity_log    — login / action audit trail
  strategy_config — saved strategy settings per user

Uses SQLite by default (file: algotrader.db)
Switch to PostgreSQL by setting env var:
  DATABASE_URL=postgresql://user:pass@host/dbname
"""

import sqlite3, os, hashlib, secrets
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", "algotrader.db")


def _connect():
    """Return a SQLite connection with row_factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = _connect()
    c = conn.cursor()

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT    NOT NULL UNIQUE,
        email         TEXT    NOT NULL UNIQUE,
        password_hash TEXT    NOT NULL,
        full_name     TEXT    DEFAULT '',
        created_at    TEXT    DEFAULT (datetime('now')),
        last_login    TEXT,
        is_active     INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS wallet (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id       INTEGER NOT NULL UNIQUE REFERENCES users(id),
        virtual_cash  REAL    DEFAULT 100000.0,
        total_deposited REAL  DEFAULT 100000.0,
        updated_at    TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS transactions (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id       INTEGER NOT NULL REFERENCES users(id),
        tx_type       TEXT    NOT NULL,
        amount        REAL    NOT NULL,
        description   TEXT    DEFAULT '',
        balance_after REAL    DEFAULT 0,
        created_at    TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS paper_orders (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id       INTEGER NOT NULL REFERENCES users(id),
        order_id      TEXT    NOT NULL,
        symbol        TEXT    NOT NULL,
        order_type    TEXT    NOT NULL,
        quantity      INTEGER NOT NULL,
        price         REAL    NOT NULL,
        ltp           REAL    DEFAULT 0,
        product       TEXT    DEFAULT 'MIS',
        status        TEXT    DEFAULT 'OPEN',
        pnl           REAL    DEFAULT 0,
        created_at    TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS activity_log (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id       INTEGER REFERENCES users(id),
        action        TEXT    NOT NULL,
        detail        TEXT    DEFAULT '',
        ip_address    TEXT    DEFAULT '',
        created_at    TEXT    DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS strategy_config (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id       INTEGER NOT NULL REFERENCES users(id),
        name          TEXT    NOT NULL,
        symbol        TEXT    DEFAULT 'NIFTY50',
        strategy_type TEXT    DEFAULT 'ema_crossover',
        ema_fast      INTEGER DEFAULT 20,
        ema_slow      INTEGER DEFAULT 50,
        rsi_period    INTEGER DEFAULT 14,
        rsi_buy       REAL    DEFAULT 30,
        rsi_sell      REAL    DEFAULT 70,
        stop_loss     REAL    DEFAULT 2.0,
        take_profit   REAL    DEFAULT 4.0,
        capital       REAL    DEFAULT 100000,
        created_at    TEXT    DEFAULT (datetime('now'))
    );
    """)

    conn.commit()
    conn.close()


# ── Password hashing (no bcrypt needed — uses PBKDF2) ───────────
def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h    = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
    return f"{salt}${h.hex()}"

def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$", 1)
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000)
        return check.hex() == h
    except Exception:
        return False


# ── User operations ──────────────────────────────────────────────
def create_user(username: str, email: str, password: str, full_name: str = "") -> dict:
    conn = _connect()
    try:
        ph = _hash_password(password)
        conn.execute(
            "INSERT INTO users (username, email, password_hash, full_name) VALUES (?,?,?,?)",
            (username.strip().lower(), email.strip().lower(), ph, full_name.strip())
        )
        uid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        # Give new user ₹1,00,000 virtual cash
        conn.execute(
            "INSERT INTO wallet (user_id, virtual_cash, total_deposited) VALUES (?,?,?)",
            (uid, 100000.0, 100000.0)
        )
        conn.execute(
            "INSERT INTO transactions (user_id, tx_type, amount, description, balance_after) "
            "VALUES (?,?,?,?,?)",
            (uid, "CREDIT", 100000.0, "Initial virtual funds on signup", 100000.0)
        )
        conn.commit()
        return {"success": True, "user_id": uid}
    except sqlite3.IntegrityError as e:
        msg = str(e)
        if "username" in msg:
            return {"success": False, "error": "Username already taken."}
        if "email" in msg:
            return {"success": False, "error": "Email already registered."}
        return {"success": False, "error": "Registration failed."}
    finally:
        conn.close()


def authenticate_user(username_or_email: str, password: str) -> dict:
    conn = _connect()
    try:
        val = username_or_email.strip().lower()
        row = conn.execute(
            "SELECT * FROM users WHERE (username=? OR email=?) AND is_active=1",
            (val, val)
        ).fetchone()
        if not row:
            return {"success": False, "error": "Account not found."}
        if not _verify_password(password, row["password_hash"]):
            return {"success": False, "error": "Incorrect password."}
        conn.execute(
            "UPDATE users SET last_login=? WHERE id=?",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), row["id"])
        )
        conn.commit()
        return {"success": True, "user": dict(row)}
    finally:
        conn.close()


def get_user_by_id(user_id: int) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ── Wallet operations ────────────────────────────────────────────
def get_wallet(user_id: int) -> dict:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM wallet WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return {"virtual_cash": 100000.0, "total_deposited": 100000.0}
        return dict(row)
    finally:
        conn.close()


def update_wallet(user_id: int, new_balance: float):
    conn = _connect()
    try:
        conn.execute(
            "UPDATE wallet SET virtual_cash=?, updated_at=? WHERE user_id=?",
            (round(new_balance, 2), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user_id)
        )
        conn.commit()
    finally:
        conn.close()


def add_transaction(user_id: int, tx_type: str, amount: float,
                    description: str = "", balance_after: float = 0):
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO transactions (user_id, tx_type, amount, description, balance_after) "
            "VALUES (?,?,?,?,?)",
            (user_id, tx_type, round(amount, 2), description, round(balance_after, 2))
        )
        conn.commit()
    finally:
        conn.close()


def get_transactions(user_id: int, limit: int = 50) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ── Paper orders persistence ─────────────────────────────────────
def save_paper_order(user_id: int, order: dict):
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO paper_orders "
            "(user_id, order_id, symbol, order_type, quantity, price, ltp, product, status, pnl) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user_id, order["order_id"], order["symbol"], order["order_type"],
             order["quantity"], order["price"], order.get("ltp", 0),
             order.get("product", "MIS"), order["status"], order.get("pnl", 0))
        )
        conn.commit()
    finally:
        conn.close()


def get_paper_orders_db(user_id: int, limit: int = 60) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM paper_orders WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_order_status(order_id: str, status: str, pnl: float = 0):
    conn = _connect()
    try:
        conn.execute(
            "UPDATE paper_orders SET status=?, pnl=? WHERE order_id=?",
            (status, round(pnl, 2), order_id)
        )
        conn.commit()
    finally:
        conn.close()


# ── Activity log ─────────────────────────────────────────────────
def log_activity(user_id: int, action: str, detail: str = "", ip: str = ""):
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO activity_log (user_id, action, detail, ip_address) VALUES (?,?,?,?)",
            (user_id, action, detail, ip)
        )
        conn.commit()
    finally:
        conn.close()


def get_activity_log(user_id: int, limit: int = 20) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM activity_log WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ── Strategy config ───────────────────────────────────────────────
def save_strategy(user_id: int, config: dict) -> dict:
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO strategy_config "
            "(user_id, name, symbol, strategy_type, ema_fast, ema_slow, "
            " rsi_period, rsi_buy, rsi_sell, stop_loss, take_profit, capital) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, config.get("name","My Strategy"), config.get("symbol","NIFTY50"),
             config.get("strategy_type","ema_crossover"),
             config.get("ema_fast",20), config.get("ema_slow",50),
             config.get("rsi_period",14), config.get("rsi_buy",30),
             config.get("rsi_sell",70), config.get("stop_loss",2.0),
             config.get("take_profit",4.0), config.get("capital",100000))
        )
        conn.commit()
        return {"success": True}
    finally:
        conn.close()


def get_strategies(user_id: int) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM strategy_config WHERE user_id=? ORDER BY id DESC",
            (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# Initialise on import
init_db()


def load_orders(user_id: int) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT order_id, symbol, order_type, quantity, price, ltp, product, "
            "status, pnl, created_at AS timestamp "
            "FROM paper_orders WHERE user_id=? ORDER BY id", (user_id,)).fetchall()
        return [{**dict(r), "mode": "paper"} for r in rows]
    finally:
        conn.close()


def _notes_table(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS trade_notes (user_id INTEGER, order_id TEXT, "
                 "note TEXT, PRIMARY KEY (user_id, order_id))")


def get_notes(user_id: int) -> dict:
    conn = _connect()
    try:
        _notes_table(conn)
        rows = conn.execute("SELECT order_id, note FROM trade_notes WHERE user_id=?", (user_id,))
        return {r["order_id"]: r["note"] for r in rows}
    finally:
        conn.close()


def save_note(user_id: int, order_id: str, note: str):
    conn = _connect()
    try:
        _notes_table(conn)
        conn.execute("INSERT OR REPLACE INTO trade_notes VALUES (?,?,?)", (user_id, order_id, note))
        conn.commit()
    finally:
        conn.close()