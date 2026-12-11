# AlgoTrader — Flask Web Application

---

## Project Overview
A Python Flask-based Algorithmic Trading Platform with:
- **Dashboard** — Live portfolio summary, equity chart, watchlist, strategy signals
- **Portfolio** — Holdings table, allocation chart, P&L breakdown
- **Paper Trading** — Simulated order placement with virtual ₹1,00,000
- **Broker Connect** — Real Zerodha (KiteConnect) & Upstox API integration
- Automatic fallback to realistic price simulator when no API key is provided

---

## Quick Start (Simulator Mode — no broker account needed)

```bash
# 1. Create & activate virtual environment
python -m venv venv
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate           # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
python app.py

# 4. Open browser
# http://localhost:5000
# Login: demo / demo123
```

---

## Real Broker Integration

### Zerodha (KiteConnect)
```bash
pip install kiteconnect
```
1. Create app at https://developers.kite.trade
2. Note your **API Key** and **API Secret**
3. In the app, go to **Broker Connect → Zerodha**
4. Enter credentials → click Connect
5. Visit the OAuth URL shown to get your `request_token`
6. The SDK handles session from there

### Upstox
```bash
pip install upstox-python-sdk
```
1. Create app at https://upstox.com/developer
2. Complete OAuth flow to get **Access Token**
3. In the app, go to **Broker Connect → Upstox**
4. Enter API Key + Access Token

---

## Project Structure
```
algotrader/
├── app.py              # Flask routes & app factory
├── broker.py           # Unified broker client (Zerodha/Upstox/Simulator)
├── requirements.txt
├── templates/
│   ├── base.html       # Shared layout, sidebar, topbar
│   ├── login.html      # Authentication page
│   ├── dashboard.html  # Main dashboard
│   ├── portfolio.html  # Holdings & P&L
│   ├── paper_trading.html  # Paper order placement
│   └── broker_connect.html # API key setup
└── static/             # (CSS/JS if extended later)
```

---

## API Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/broker/connect` | Connect Zerodha or Upstox |
| GET  | `/api/broker/status`  | Check connection status |
| POST | `/api/broker/disconnect` | Disconnect broker |
| GET  | `/api/market/quote?symbols=X,Y` | Live/simulated quotes |
| GET  | `/api/market/history?symbol=X&days=30` | OHLCV history |
| GET  | `/api/portfolio/holdings` | Holdings with live P&L |
| GET  | `/api/portfolio/summary`  | Portfolio summary |
| POST | `/api/orders/place` | Place paper order |
| GET  | `/api/orders/history` | All paper orders |
| POST | `/api/orders/cancel/<id>` | Cancel open order |
| GET  | `/api/signals/latest` | Strategy signals (EMA/RSI) |

---

## Disclaimer
This project is built for **educational purposes** as part of BSc IT curriculum.
Paper trading uses virtual funds only. Enable live trading only after thorough testing.
Algorithmic trading involves financial risk.
