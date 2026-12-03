# Solana Momentum Trading Bot

A Python-based automated trading bot for Solana memecoins using momentum and volume scalping strategies.

## ⚠️ IMPORTANT SAFETY NOTICE

This bot operates in **PAPER TRADING mode by default**. 

- **Live trading is disabled unless explicitly enabled after thorough testing**
- The bot uses MOCK APIs by default - no real blockchain interactions occur
- Never use real private keys with this software
- Review all configuration settings before any live trading

## Features

- **Paper Trading Mode** (default) - Safe simulation with mock data
- **Momentum Strategy** - EMA 9/21, VWAP, RSI 14 indicators
- **Risk Management** - Position sizing, stop-loss, trailing stop, daily limits
- **Telegram Bot Interface** - Remote monitoring and control
- **FastAPI Dashboard** - Real-time status and trade history
- **SQLite Database** - Persistent storage for all trading data
- **Backtesting Engine** - Test strategies against historical data

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    main.py (Entry Point)                   │
└───────────────────────┬─────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   Data      │ │  Strategy   │ │   Risk      │
│  Scanner    │ │  Momentum   │ │  Manager    │
└───────┬─────┘ └───────┬─────┘ └───────┬─────┘
        │               │               │
        └───────────────┼───────────────┘
                        ▼
               ┌───────────────┐
               │  Execution    │
               │  Engine       │
               └───────┬───────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌─────────────┐ ┌─────────────┐ ┌──────────────┐
│  Database   │ │ Telegram    │ │  Dashboard   │
│  (SQLite)   │ │  Bot        │ │  (FastAPI)   │
└─────────────┘ └─────────────┘ └──────────────┘
```

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd solana-momentum-bot

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or
.\venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt

# Initialize environment
cp .env.example .env
# Edit .env with your preferences
```

## Configuration

Edit `.env` with your settings. Key parameters:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `PAPER_TRADING` | `true` | Always paper trade unless explicitly enabled |
| `RISK_PER_TRADE` | `0.01` | 1% of equity per trade |
| `MAX_OPEN_POSITIONS` | `2` | Maximum concurrent positions |
| `STOP_LOSS_PCT` | `0.04` | 4% stop loss |
| `TAKE_PROFIT_PCT` | `0.08` | 8% take profit target |
| `EMA_FAST_PERIOD` | `9` | Fast EMA for momentum |
| `EMA_SLOW_PERIOD` | `21` | Slow EMA for trend |
| `RSI_PERIOD` | `14` | RSI calculation period |

## Usage

### Start Paper Trading (Default)

```bash
python main.py
```

### Start Dashboard Only

```bash
python main.py --dashboard
# Dashboard available at http://localhost:8000
```

### Run with Custom Config

```bash
python main.py --config config.json
```

### Backtesting Mode

```bash
python main.py --mode backtest
```

### Command Line Options

```
usage: main.py [-h] [--mode {paper,live,backtest}] [--dashboard] 
               [--scan-interval SCAN_INTERVAL] [--config CONFIG]

Solana Momentum Trading Bot

optional arguments:
  --mode, -m        Trading mode (default: paper)
  --dashboard, -d   Run dashboard server only
  --scan-interval   Scan interval in seconds (default: 60)
  --config          Configuration file path
```

## API Endpoints

Dashboard API running at `http://localhost:8000`:

| Endpoint | Description |
|----------|-------------|
| `/` | Root status |
| `/api/health` | Health check |
| `/api/status` | Full bot status |
| `/api/balance` | Account balance |
| `/api/positions` | Open positions |
| `/api/trades` | Trade history |
| `/api/stats` | Trading statistics |
| `/api/tokens` | Token data |
| `/api/scanner` | Scanner results |
| `/api/signals` | Trading signals |
| `/api/settings` | Current configuration |
| `/ws` | WebSocket for real-time updates |

## Telegram Bot Commands

Configure `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `.env`:

- `/start` - Initialize bot
- `/status` - Show bot status
- `/balance` - Show account balance
- `/positions` - Show open positions
- `/pnl` - Show profit and loss
- `/trades` - Show recent trades
- `/scanner` - Show momentum tokens
- `/pause` - Pause trading
- `/resume` - Resume trading
- `/emergency` - Emergency stop
- `/settings` - Show configuration

## Risk Management

The bot enforces these limits:

1. **Position Sizing**: Max 1% of equity per trade
2. **Position Count**: Max 2 open positions
3. **Daily Loss**: Max 5% of equity
4. **Daily Trades**: Max 10 trades per day
5. **Stop Loss**: 4% below entry
6. **Take Profit**: 8% above entry

## Strategy

The momentum strategy uses:

1. **EMA Crossover**: BUY when EMA(9) > EMA(21)
2. **RSI Filter**: RSI(14) between 30-70
3. **Volume Confirmation**: Above-average 24h volume
4. **Token Age Filter**: Minimum 24 hours since creation
5. **Liquidity Check**: Minimum $10,000 liquidity

## Project Structure

```
solana-momentum-bot/
├── main.py                      # Entry point
├── requirements.txt             # Dependencies
├── .env.example                 # Configuration template
├── config/
│   └── settings.py              # Pydantic settings
├── database/
│   ├── __init__.py
│   ├── models.py                # Data models
│   └── sqlite_db.py             # Database operations
├── data/
│   ├── __init__.py
│   └── market_scanner.py        # Market data (mocked)
├── strategy/
│   ├── __init__.py
│   └── momentum.py              # Trading strategy
├── risk/
│   ├── __init__.py
│   └── manager.py               # Risk management
├── execution/
│   ├── __init__.py
│   └── order_manager.py         # Order execution (paper trading)
├── backtesting/
│   ├── __init__.py
│   └── backtest.py              # Backtesting engine
├── monitoring/
│   ├── __init__.py
│   └── telegram_bot.py          # Telegram interface
├── dashboard/
│   ├── __init__.py
│   └── api.py                   # FastAPI dashboard
├── tests/
│   ├── __init__.py
│   ├── test_strategy.py
│   ├── test_risk.py
│   └── test_integration.py
└── logs/
    └── trading.log              # Created at runtime
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=.

# Run specific test file
pytest tests/test_strategy.py -v
```

## Live Trading Activation

**Read this before enabling live trading:**

1. ✅ Complete 48+ hours of paper trading
2. ✅ Review all indicator parameters against historical data
3. ✅ Test emergency stop functionality
4. ✅ Verify risk settings are appropriate for your risk tolerance
5. ✅ Never use real private keys with this software
6. ✅ Review security best practices
7. ✅ Start with minimal position sizes
8. ✅ Monitor trading closely during first live trades

To enable live trading:
```bash
# Set in .env:
PAPER_TRADING=false
LIVE_TRADING_ENABLED=true

# Then run:
python main.py --mode live
```

## License

This project is for educational purposes. Use at your own risk.

## Disclaimer

> **This is NOT financial advice.** Trading cryptocurrencies is highly risky and can result in significant losses. The bot uses mock data in paper trading mode and has not been tested on live markets. Always perform your own due diligence before any trading activity.