# AlgoTrader — Algorithmic Trading Platform

A full-stack Flask web application for **backtesting trading strategies** and **practising paper trading** on NSE instruments with virtual money. Built as a BSc IT final year project.

> **Live demo: https://algotrader-s3xj.onrender.com

---

## Features

| Area | What it does |
|---|---|
| **Accounts & security** | Sign-up and sign-in with PBKDF2-SHA256 password hashing, CSRF protection on every POST request, login rate limiting (5 wrong attempts blocks that IP for 5 minutes) and an auto-generated session secret. |
| **Home & Dashboard** | Portfolio value, wallet balance, day P&L, equity curve, 20-instrument watchlist and strategy signals. |
| **Market Watch** | Search all 20 instruments, star favourites into a personal watchlist, and click any stock for a 90-day price chart. |
| **Paper Trading** | Market BUY/SELL orders executed at the server-side price, cancel open orders and a Kill Switch. You can only sell shares you actually hold. |
| **Portfolio** | Holdings are built from **your own** paper trades, with allocation and P&L charts. |
| **Trade Journal** | Every order in one table. Filter by stock and date, add a note to each trade ("why did I take this?"), and download everything as CSV. |
| **Wallet** | ₹1,00,000 virtual funds on sign-up. Deposit (up to ₹5,00,000 per transaction), withdraw, and a full transaction history. |
| **Backtesting** | 4 strategies with stop-loss, take-profit and brokerage. Reports CAGR, win rate, profit factor, Sharpe ratio, max drawdown, equity curve, monthly P&L and a trade log. |
| **Settings & Help** | Update name and password, view recent activity, searchable help and FAQ. |
| **Broker Connect** | Optional Zerodha (KiteConnect) and Upstox connection for market data. |

### Market data sources (automatic fallback)

1. Zerodha / Upstox WebSocket (real-time, needs a broker account)
2. Zerodha / Upstox REST quotes
3. **yfinance** (free, about 15 minutes delayed, no account needed)
4. Built-in price simulator (always available, works offline)

If a higher source is unavailable, the app drops to the next one automatically.

**Performance:** yfinance quotes are cached for 60 seconds and price history for 10 minutes. Stale data is served instantly while a background thread refreshes it, and prices are pre-loaded at start-up so the first page does not wait.

### Instruments (20)

Indices: NIFTY50, BANKNIFTY, SENSEX
Stocks: RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, SBIN, WIPRO, HINDUNILVR, KOTAKBANK, AXISBANK, LT, MARUTI, SUNPHARMA, ONGC, BAJFINANCE, TATAMOTORS, ADANIENT

---


## Screenshots

### Home
![Home](screenshots/home.png)

### Dashboard
![Dashboard](screenshots/dashboard.png)

### Paper Trading
![Paper Trading](screenshots/paper-trading.png)

### Wallet
![Wallet](screenshots/wallet.png)

### Login and Signup
![Login and Signup](screenshots/loginsignup.png)

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Flask 3, Flask-Session |
| Database | SQLite (file `algotrader.db`, created automatically) |
| Frontend | HTML, CSS, vanilla JavaScript, Chart.js |
| Market data | yfinance, KiteConnect (Zerodha) and Upstox SDK (optional) |
| Indicators | EMA, RSI, MACD implemented in-house (no TA-Lib needed) |

---

## Quick Start

**Requirements:** Python 3.10 or newer (3.12 recommended).

```bash
# 1. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
python app.py
```

Open **http://localhost:5000**, click **Create one free**, register, and you are taken straight into the app. There is no default demo user; every account is created on the sign-up page.

The built-in simulator is used when no broker is connected or yfinance cannot be reached. Real delayed NSE prices are used automatically when yfinance can fetch data.

### Developing locally (auto-reload)

Debug mode is **off by default**. To get auto-reload and live template changes while editing, turn it on before starting:

```bash
set FLASK_DEBUG=1            # Windows Command Prompt
$env:FLASK_DEBUG="1"         # Windows PowerShell
export FLASK_DEBUG=1         # Linux / macOS

python app.py
```

Never enable debug mode on a public server.

### Reset all data

Stop the server and delete `algotrader.db`. A fresh database is created on the next start.

### Usage statistics

`python stats.py` prints total sign-ups, total logins, the user list and the latest activity from the local database. It shows user emails, so run it only on your own machine.

---

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Flask session secret | A random key is generated once and stored in `.secret_key` |
| `DB_PATH` | Location of the SQLite database file | `algotrader.db` |
| `FLASK_DEBUG` | Set to `1` for debug mode and auto-reload | off |

`.secret_key`, `algotrader.db` and `.env` are listed in `.gitignore` and must never be committed.

---

## Project Structure

```
algotrader/
├── app.py                  # Flask routes, auth, CSRF, REST API
├── broker.py               # Market data client, caching, paper orders, backtesting engine
├── database.py             # SQLite layer
├── stats.py                # Local usage statistics script
├── requirements.txt
├── README.md
└── templates/
    ├── base.html           # Shared layout, sidebar, topbar
    ├── login.html
    ├── signup.html
    ├── home.html
    ├── dashboard.html
    ├── market.html
    ├── portfolio.html
    ├── journal.html
    ├── wallet.html
    ├── paper_trading.html
    ├── backtest.html
    ├── broker_connect.html
    ├── settings.html
    └── help.html
```

### Database tables

`users` · `wallet` · `transactions` · `paper_orders` · `trade_notes` · `activity_log` · `strategy_config`

---

## Pages

| URL | Page |
|---|---|
| `/` | Sign in |
| `/signup` | Create account |
| `/home` | Overview after login |
| `/dashboard` | Watchlist, equity curve, signals |
| `/market` | Market Watch with search, watchlist and charts |
| `/portfolio` | Holdings and P&L |
| `/journal` | Trade journal, notes and CSV export |
| `/wallet` | Deposit, withdraw, transactions |
| `/paper-trading` | Orders and order book |
| `/backtest` | Strategy backtesting |
| `/broker-connect` | Broker API setup |
| `/settings` | Profile and password |
| `/help` | Documentation and FAQ |

## API Endpoints

All endpoints require a signed-in session. Every POST also requires the CSRF token (sent automatically by the pages).

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/market/quote?symbols=X,Y` | Quotes (live, delayed or simulated) |
| GET | `/api/market/history?symbol=X&days=90` | OHLCV history |
| GET | `/api/portfolio/holdings` | Your holdings with P&L |
| GET | `/api/portfolio/positions` | Open positions |
| GET | `/api/portfolio/summary` | Portfolio summary and day P&L |
| POST | `/api/orders/place` | Place a paper order |
| GET | `/api/orders/history` | Order history |
| POST | `/api/orders/cancel/<id>` | Cancel an open order |
| GET | `/api/signals/latest` | EMA / MACD / RSI signals |
| POST | `/api/backtest/run` | Run a backtest |
| POST | `/api/strategies/save` | Save a strategy configuration |
| GET | `/api/strategies/list` | List saved strategies |
| GET | `/api/journal` | All trades with notes |
| POST | `/api/journal/note` | Save a note on a trade |
| GET | `/api/wallet/summary` | Wallet and recent transactions |
| POST | `/api/wallet/deposit` | Add virtual funds |
| POST | `/api/wallet/withdraw` | Withdraw virtual funds |
| GET | `/api/wallet/transactions` | Transaction history |
| POST | `/api/settings/update` | Update name or password |
| POST | `/api/broker/connect` | Connect Zerodha or Upstox |
| GET | `/api/broker/status` | Connection status |
| POST | `/api/broker/disconnect` | Disconnect broker |

---

## Backtesting

| Strategy | Entry | Exit |
|---|---|---|
| EMA Crossover | Fast EMA crosses above slow EMA | Fast EMA crosses below slow EMA |
| RSI | RSI below the buy threshold | RSI above the sell threshold |
| MACD | MACD line crosses above signal line | MACD line crosses below signal line |
| Combined | EMA, RSI and MACD all agree | All three reverse |

Every strategy also exits on the configured **stop-loss** or **take-profit**. Brokerage is deducted on both legs.

**Metrics:** CAGR, win rate, profit factor, Sharpe ratio, max drawdown, total P&L, final capital, equity curve, monthly P&L, win/loss distribution and a trade-by-trade log.

---

## Optional: Broker Connection

Broker connection is intended for **market data**. Orders placed in the app are always **paper orders**; the app does not send real orders to a broker.

```bash
pip install kiteconnect              # Zerodha
pip install upstox-python-sdk        # Upstox
```

If an SDK is not installed or a connection fails, the app continues with yfinance or the simulator.

> The broker integration has not been verified against live broker accounts.

---

## Known Limitations

- Orders are paper-only and always execute at the current market price; live order execution is not implemented.
- SQLite is the only supported database at the moment.
- The login rate limiter and the price cache are kept in memory, so they reset when the server restarts and are not shared between multiple server processes.
- The Market Watch watchlist is stored in the browser, so it is not shared across devices.
- yfinance data is delayed and depends on Yahoo's availability.

## Roadmap

- PostgreSQL support for hosted deployments
- Live order execution with confirmation and risk limits
- Export reports to PDF
- More strategies and indicators (Bollinger Bands)

---

## Disclaimer

This project is built for educational purposes. Paper trading uses virtual funds only. Nothing in this application is financial advice. Algorithmic trading involves financial risk; test thoroughly before using any strategy with real money.