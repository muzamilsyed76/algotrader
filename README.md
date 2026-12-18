# AlgoTrader — Algorithmic Trading Platform

A full-stack Flask web application for backtesting trading strategies and practising paper trading on NSE instruments with virtual money. Built as a B.Sc. IT final year project.

**Live demo:** https://algotrader-s3xj.onrender.com

> **Paper trading only.** All money is virtual and no real orders are ever sent to a broker. Nothing here is financial advice.
>
> **About the live demo:** it runs on a free hosting plan. It sleeps when idle (the first visit can take about a minute), and accounts and trades are erased when the service restarts. For regular use, run it on your own computer (see [Installation](#installation)).

## Contents
[Features](#features) · [Paper Trading](#paper-trading) · [Market Data](#market-data) · [Backtesting](#backtesting) · [Architecture](#architecture) · [Screenshots](#screenshots) · [Tech Stack](#tech-stack) · [Installation](#installation) · [Testing](#testing) · [Project Structure](#project-structure) · [Pages and API](#pages) · [Limitations](#known-limitations) · [Roadmap](#roadmap)

## Features

| Area | What it does |
|---|---|
| **Accounts & security** | Sign-up and sign-in with PBKDF2-SHA256 password hashing, CSRF protection on every POST request, login rate limiting (5 wrong attempts blocks that IP for 5 minutes) and an auto-generated session secret. |
| **Home & Dashboard** | Portfolio value, wallet balance, day P&L, equity curve, 20-instrument watchlist and strategy signals. |
| **Market Watch** | Search all 20 instruments, star favourites into a personal watchlist, and click any stock for a 90-day price chart. |
| **Paper Trading** | Market BUY/SELL orders executed at the server-side price, cancel open orders and a Kill Switch. You can only sell shares you actually hold. |
| **Portfolio** | Holdings are built from your own paper trades, with allocation and P&L charts. |
| **Trade Journal** | Every order in one table. Filter by stock and date, add a note to each trade ("why did I take this?"), and download everything as CSV. |
| **Wallet** | ₹1,00,000 virtual funds on sign-up. Deposit (up to ₹5,00,000 per transaction), withdraw, and a full transaction history. |
| **Backtesting** | 4 strategies with stop-loss, take-profit and brokerage. Reports CAGR, win rate, profit factor, Sharpe ratio, max drawdown, equity curve, monthly P&L and a trade log. |
| **Settings & Help** | Update name and password, view recent activity, searchable help and FAQ. |
| **Broker Connect** | Optional Zerodha (KiteConnect) and Upstox connection for market data. |

## Paper Trading

- You start with **₹1,00,000 of virtual funds**. No real money is involved.
- Orders are **simulated**. The server decides the price, so the browser cannot choose one.
- A paper trade does **not** represent an order executed on a real exchange.
- You can only sell shares you actually hold.
- Even with a broker connected, orders stay paper orders. The connection is used for market data only.
- Backtest results are **historical simulations**. They are not predictions and do not guarantee future returns.

## Market Data

The app tries each source in this order and drops to the next one automatically if it is unavailable.

| Data type | Source | Meaning |
|---|---|---|
| **Live** | Zerodha / Upstox WebSocket or REST | Real-time provider data. Needs a broker account. Not verified against live broker accounts. |
| **Delayed** | yfinance | Real NSE prices, about 15 minutes late. No account needed. |
| **Simulated** | Built-in price simulator | Generated demo prices. Always available, works offline. |

**Performance:** prices are downloaded in the background and cached (quotes for 60 seconds, history for 10 minutes). Pages show saved or simulated data immediately instead of waiting for the download, and prices are pre-loaded at start-up. A page can therefore show simulated prices for a moment before delayed prices arrive. Free hosting can also block or slow down yfinance, in which case the simulator keeps the app working.

## Instruments (20)
**Indices:** NIFTY50, BANKNIFTY, SENSEX
**Stocks:** RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, SBIN, WIPRO, HINDUNILVR, KOTAKBANK, AXISBANK, LT, MARUTI, SUNPHARMA, ONGC, BAJFINANCE, TATAMOTORS, ADANIENT

## Backtesting

| Strategy | Entry | Exit |
|---|---|---|
| EMA Crossover | Fast EMA crosses above slow EMA | Fast EMA crosses below slow EMA |
| RSI | RSI below the buy threshold | RSI above the sell threshold |
| MACD | MACD line crosses above signal line | MACD line crosses below signal line |
| Combined | EMA, RSI and MACD all agree | All three reverse |

Every strategy also exits on the configured stop-loss or take-profit. Brokerage is deducted on both legs. EMA, RSI and MACD are implemented in the project (no TA-Lib needed).

**Metrics:** CAGR, win rate, profit factor, Sharpe ratio, max drawdown, total P&L, final capital, equity curve, monthly P&L, win/loss distribution and a trade-by-trade log.

## Architecture

```mermaid
flowchart TD
    A["Browser<br/>HTML, CSS, JavaScript, Chart.js"] --> B["Flask app (app.py)<br/>Pages, REST API, sign-in, CSRF"]
    B --> C["BrokerClient (broker.py)<br/>Quotes, history, paper orders,<br/>signals, backtesting engine"]
    B --> D[("SQLite (database.py)<br/>users, wallet, orders,<br/>notes, strategies")]
    C --> E["Live feed<br/>Zerodha / Upstox"]
    C --> F["yfinance<br/>delayed prices<br/>(background cache)"]
    C --> G["Price simulator"]
```

**Request flow:** a page calls a REST endpoint, Flask checks the session and CSRF token, `BrokerClient` fetches prices or runs the order or backtest logic, results are saved in SQLite, and the page draws them.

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

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Flask 3, Flask-Session, gunicorn (for hosting) |
| Database | SQLite (`algotrader.db`, created automatically) |
| Frontend | HTML, CSS, vanilla JavaScript, Chart.js |
| Market data | yfinance, KiteConnect (Zerodha) and Upstox SDK (optional) |
| Indicators | EMA, RSI and MACD, implemented in the project |

## Installation

**Requirements:** Python 3.10 or newer (3.12 recommended) and Git.

**1. Clone the repository**
```bash
git clone https://github.com/muzamilsyed76/algotrader.git
cd algotrader
```

**2. Create and activate a virtual environment**
```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS
```

**3. Install dependencies**
```bash
pip install -r requirements.txt
```

**4. Configure (optional)**
The defaults work without setup. See [Configuration](#configuration) and `.env.example`.

**5. Run the app**
```bash
python app.py
```
Open http://localhost:5000, click **Create one free**, register, and you are taken straight into the app. There is no default demo user; every account is created on the sign-up page. The database is created automatically on first start.

The built-in simulator is used when no broker is connected or yfinance cannot be reached. Delayed NSE prices are used automatically when yfinance can fetch data.

### Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Flask session secret | A random key is generated once and stored in `.secret_key` |
| `DB_PATH` | Location of the SQLite database file | `algotrader.db` |
| `FLASK_DEBUG` | Set to `1` for debug mode and auto-reload | off |

The app reads these as environment variables, not from a `.env` file. `.secret_key`, `algotrader.db` and `.env` are in `.gitignore` and must never be committed. Never enable debug mode on a public server.

**Auto-reload while developing**
```bash
set FLASK_DEBUG=1            # Windows Command Prompt
$env:FLASK_DEBUG="1"         # Windows PowerShell
export FLASK_DEBUG=1         # Linux / macOS
python app.py
```

**Reset all data:** stop the server and delete `algotrader.db`. A fresh database is created on the next start.

**Usage statistics:** `python stats.py` prints sign-ups, logins, the user list and the latest activity. It shows user emails, so run it only on your own machine.

### Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognised | Reinstall Python and tick "Add python.exe to PATH" |
| Port 5000 is already in use | Close the other program using it, then start again |
| Package installation fails | Check your internet connection and run `pip install -r requirements.txt` again |
| Prices show as Simulator | yfinance could not be reached. The app keeps working with generated prices |
| Pages seem stuck on the live demo | The free service may be waking up. Wait about a minute and refresh |

## Testing

The project has no automated test suite yet. Use this checklist to verify it by hand after any change:

| Area | What to check |
|---|---|
| Registration and login | Create an account, log out, log in; a wrong password is rejected; 5 wrong attempts show the 5-minute block |
| Wallet | New account has ₹1,00,000; deposit and withdraw update the balance and transaction history; deposit above ₹5,00,000 is refused |
| Paper orders | BUY updates wallet and holdings; SELL works only for shares you hold; cancel an open order; the Kill Switch works |
| Portfolio | Holdings, allocation and P&L match your trades |
| Trade journal | Filters work, a saved note stays after refresh, CSV downloads |
| Backtesting | Each of the four strategies runs and shows metrics, equity curve and trade log |
| Market data | The badge and source label match what is really being used (live, delayed or simulated) |
| Persistence | Stop and restart the server; your account, trades and notes are still there |
| Navigation | Every page opens from the sidebar and switching pages does not freeze |

## Project Structure

```text
algotrader/
├── app.py              # Flask routes, auth, CSRF, REST API
├── broker.py           # Market data, caching, paper orders, backtesting engine
├── database.py         # SQLite layer
├── stats.py            # Local usage statistics script
├── gunicorn.conf.py    # Server settings for hosting
├── requirements.txt
├── README.md
├── screenshots/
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

## Database Tables
`users` · `wallet` · `transactions` · `paper_orders` · `trade_notes` · `activity_log` · `strategy_config`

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

## Optional: Broker Connection

Broker connection is for market data only. Orders placed in the app are always paper orders.

```bash
pip install kiteconnect              # Zerodha
pip install upstox-python-sdk        # Upstox
```

If an SDK is not installed or a connection fails, the app continues with yfinance or the simulator. The broker integration has not been verified against live broker accounts.

## Known Limitations
- Orders are paper-only and always execute at the current market price; live order execution is not implemented.
- SQLite is the only supported database. On free hosting its data is lost when the service restarts.
- The login rate limiter and the price cache are kept in memory, so they reset on restart and are not shared between multiple server processes. For this reason the server runs a single worker.
- The Market Watch watchlist is stored in the browser, so it is not shared across devices.
- yfinance data is delayed and depends on Yahoo's availability.
- No automated tests yet.

## Roadmap
- Automated tests
- PostgreSQL support for hosted deployments
- Live order execution with confirmation and risk limits
- Export reports to PDF
- More strategies and indicators (Bollinger Bands)

## Disclaimer
This project is built for educational purposes. Paper trading uses virtual funds only. Nothing in this application is financial advice. Algorithmic trading involves financial risk; test thoroughly before using any strategy with real money.

## License
Released under the [MIT License](LICENSE).

## Author
**Muzamil Syed** — B.Sc. Information Technology, Mumbai · [github.com/muzamilsyed76](https://github.com/muzamilsyed76)