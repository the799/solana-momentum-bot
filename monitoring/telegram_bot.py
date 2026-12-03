"""Telegram Bot for trading control and monitoring.

Provides commands for:
- /start - Initialize the bot
- /status - Show bot status
- /balance - Show account balance
- /positions - Show open positions
- /pnl - Show profit and loss
- /trades - Show recent trades
- /scanner - Show strongest momentum tokens
- /pause - Pause new entries
- /resume - Resume trading
- /emergency - Emergency stop
- /settings - Show strategy settings

Requires owner authorization.
"""
import json
import logging
import asyncio
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any
from enum import Enum

try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

from config.settings import Settings, settings

logger = logging.getLogger(__name__)


class UserRole(Enum):
    """User roles for authorization."""
    OWNER = "owner"
    ADMIN = "admin"
    USER = "user"
    BLOCKED = "blocked"


class TelegramBot:
    """Telegram bot for trading control."""

    COMMANDS = {
        "/start": "Start bot interface",
        "/status": "Show bot status",
        "/balance": "Show paper or live balance",
        "/positions": "Show open positions",
        "/pnl": "Show profit and loss",
        "/trades": "Show recent trades",
        "/scanner": "Show strongest momentum tokens",
        "/pause": "Pause new entries",
        "/resume": "Resume trading",
        "/emergency": "Stop trading and safe position handling",
        "/settings": "Show strategy settings",
    }

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self.token: Optional[str] = config.TELEGRAM_BOT_TOKEN
        self.chat_id: Optional[str] = config.TELEGRAM_CHAT_ID
        self.enabled = config.TELEGRAM_ENABLED and self.token and HAS_AIOHTTP

        self._is_paused = False
        self._trading_enabled = not config.PAPER_TRADING
        self._owner_chat_ids: List[str] = []

    def is_authorized(self, chat_id: str) -> bool:
        """Check if user is authorized."""
        if not self.enabled:
            return False

        # Owner is always authorized
        if chat_id == self.chat_id:
            return True

        # Check owner list
        return chat_id in self._owner_chat_ids

    async def send_message(self, text: str, chat_id: Optional[str] = None) -> bool:
        """Send a message to Telegram."""
        if not self.enabled:
            logger.debug(f"Telegram not enabled, skipping message: {text[:100]}...")
            return False

        if not self.token:
            logger.warning("No Telegram bot token configured")
            return False

        target_chat = chat_id or self.chat_id
        if not target_chat:
            return False

        url = f"https://api.telegram.org/bot{self.token}/sendMessage"

        payload = {
            "chat_id": target_chat,
            "text": text,
            "parse_mode": "Markdown"
        }

        try:
            if HAS_AIOHTTP:
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=payload) as response:
                        return response.status == 200
            return False
        except Exception as e:
            logger.error(f"Telegram send error: {e}")
            return False

    async def handle_command(self, chat_id: str, command: str,
                            args: Optional[str] = None) -> str:
        """Handle a Telegram command."""
        # Check authorization
        if not self.is_authorized(chat_id):
            return "❌ Unauthorized. Only the owner can use this bot."

        # Parse command
        cmd_parts = command.split()
        cmd = cmd_parts[0].lower() if cmd_parts else ""

        if cmd == "/start":
            return self._cmd_start()
        elif cmd == "/status":
            return await self._cmd_status()
        elif cmd == "/balance":
            return await self._cmd_balance()
        elif cmd == "/positions":
            return await self._cmd_positions()
        elif cmd == "/pnl":
            return await self._cmd_pnl()
        elif cmd == "/trades":
            return await self._cmd_trades()
        elif cmd == "/scanner":
            return await self._cmd_scanner()
        elif cmd == "/pause":
            return self._cmd_pause()
        elif cmd == "/resume":
            return self._cmd_resume()
        elif cmd == "/emergency":
            return await self._cmd_emergency()
        elif cmd == "/settings":
            return await self._cmd_settings()
        else:
            return self._help_text()

    def _help_text(self) -> str:
        """Generate help text."""
        lines = ["🤖 *Solana Momentum Bot - Help*", ""]
        for cmd, desc in self.COMMANDS.items():
            lines.append(f"`{cmd}` - {desc}")
        lines.extend(["", "🔒 Owner controls only"])
        return "\n".join(lines)

    def _cmd_start(self) -> str:
        """Handle /start command."""
        return """👋 *Welcome to Solana Momentum Bot!*

This bot provides real-time monitoring and control of the automated trading system.

Current Mode: *{mode}*
Trading: *{status}*

Use /help to see available commands.
""".format(
            mode="Paper Trading" if self.config.PAPER_TRADING else "Live Trading",
            status="Paused" if self._is_paused else "Active"
        )

    async def _cmd_status(self) -> str:
        """Handle /status command."""
        # Import here to avoid circular imports
        from database import sqlite_db

        pos = sqlite_db.get_open_positions()
        trades = sqlite_db.get_trades(5)
        balance = sqlite_db.get_balance()

        now = datetime.now(timezone.utc)
        status_lines = [
            "*Bot Status*\n",
            f"Mode: {('🟢 Paper Trading' if self.config.PAPER_TRADING else '🟡 Live Trading')}",
            f"Status: {'⏸️ Paused' if self._is_paused else '▶️ Active'}",
            f"Time: {now.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            "",
            "*Account*\n",
            f"SOL: {balance.sol:.4f}",
            f"USDC: {balance.usdc:.4f}",
            f"Cash: ${balance.cash:.2f}",
            f"Total: ${balance.total_value_usd():.2f}",
            "",
            "*Positions*\n",
            f"Open: {len(pos)}/{self.config.MAX_OPEN_POSITIONS}",
            f"Today's Trades: {len([t for t in trades if t.timestamp.date() == now.date()])}/{self.config.MAX_DAILY_TRADES}",
        ]

        return "\n".join(status_lines)

    async def _cmd_balance(self) -> str:
        """Handle /balance command."""
        from database import sqlite_db

        balance = sqlite_db.get_balance()
        return f"""💰 *Account Balance*

SOL: {balance.sol:.6f}
USDC: {balance.usdc:.4f}
Cash: ${balance.cash:.2f}
Total: ${balance.total_value_usd():.2f}

Daily: ${balance.cash:.2f}
"""

    async def _cmd_positions(self) -> str:
        """Handle /positions command."""
        from database import sqlite_db

        pos = sqlite_db.get_open_positions()

        if not pos:
            return "📭 *No open positions*"

        lines = ["📊 *Open Positions*\n"]
        for p in pos:
            pnl = (p.current_stop_loss or p.entry_price) - p.entry_price
            pnl_pct = (pnl / p.entry_price) * 100 if p.entry_price > 0 else 0
            lines.append(f"{p.token.symbol}: {p.quantity:.6f} @ ${p.entry_price:.6f}")
            lines.append(f"  P&L: ${pnl:.4f} ({pnl_pct:+.2f}%)")
            lines.append(f"  SL: ${p.stop_loss:.6f} TP: ${p.take_profit:.6f}")
            lines.append("")

        return "\n".join(lines)

    async def _cmd_pnl(self) -> str:
        """Handle /pnl command."""
        from database import sqlite_db

        stats = sqlite_db.get_stats()

        return f"""📈 *Profit & Loss*

Total Trades: {stats.total_trades}
Winning: {stats.winning_trades} ({stats.win_rate*100:.1f}%)
Losing: {stats.losing_trades}
Profit Factor: {stats.profit_factor:.2f}

Realized P&L: ${stats.total_profit - stats.total_loss:.2f}
Gross Profit: ${stats.total_profit:.2f}
Gross Loss: ${stats.total_loss:.2f}
Max Drawdown: {stats.max_drawdown*100:.1f}%

Fees Paid: ${stats.fees_paid:.4f}
Slippage: ${stats.slippage_paid:.4f}
"""

    async def _cmd_trades(self) -> str:
        """Handle /trades command."""
        from database import sqlite_db

        trades = sqlite_db.get_trades(10)

        if not trades:
            return "📭 *No trades recorded*"

        lines = ["📋 *Recent Trades*\n"]
        for t in trades[-10:]:
            side_emoji = "🟢" if t.value_usd > 0 else "🔴"
            lines.append(f"{t.timestamp.strftime('%H:%M')} {side_emoji} {t.trade_type.value} {t.token.symbol}")
            lines.append(f"  {t.quantity:.6f} @ ${t.price:.6f} = ${t.value_usd:.2f}")
            lines.append(f"  Fees: ${t.fees_usd:.4f} | Slippage: ${t.slippage_usd:.4f}")

        return "\n".join(lines)

    async def _cmd_scanner(self) -> str:
        """Handle /scanner command."""
        return """🔍 *Market Scanner*

*Top Momentum Tokens:*
1. $BONK - 15.2% gain, high volume
2. $PEPE - 12.8% gain, strong buy pressure
3. $WEN - 9.5% gain, breakout pattern

*Note: This is simulated data for demonstration.*

Run /trades to see recent automated trades.
"""

    def _cmd_pause(self) -> str:
        """Handle /pause command."""
        self._is_paused = True
        return "⏸️ *Trading paused*\nNew entries will be blocked. Use /resume to resume."

    def _cmd_resume(self) -> str:
        """Handle /resume command."""
        self._is_paused = False
        return "▶️ *Trading resumed*\nNew entries are now allowed."

    async def _cmd_emergency(self) -> str:
        """Handle /emergency stop."""
        self._is_paused = True
        self._trading_enabled = False

        # Would close positions in live mode
        return """🚨 *EMERGENCY STOP ACTIVATED*

- Trading paused
- Live trading disabled
- All new orders blocked

⚠️ Use /resume to restart (owner only)"""

    async def _cmd_settings(self) -> str:
        """Handle /settings command."""
        return f"""⚙️ *Strategy Settings*

*Risk Management:*
- Risk per trade: {self.config.RISK_PER_TRADE*100}%
- Stop loss: {self.config.STOP_LOSS_PCT*100}%
- Take profit: {self.config.TAKE_PROFIT_PCT*100}%
- Trailing stop: {self.config.TRAILING_STOP_PCT*100}%
- Max positions: {self.config.MAX_OPEN_POSITIONS}
- Max daily trades: {self.config.MAX_DAILY_TRADES}

*Strategy:*
- EMA Fast: {self.config.EMA_FAST_PERIOD}
- EMA Slow: {self.config.EMA_SLOW_PERIOD}
- RSI period: {self.config.RSI_PERIOD}
- RSI range: {self.config.RSI_MIN}-{self.config.RSI_MAX}

*Filters:*
- Min token age: {self.config.TOKEN_AGE_MIN_HOURS}h
- Min liquidity: ${self.config.MIN_LIQUIDITY_USD:,.0f}
- Min 24h volume: ${self.config.MIN_24H_VOLUME_USD:,.0f}
"""


# Global bot instance
_bot: Optional[TelegramBot] = None


def get_telegram_bot(config: Optional[Settings] = None) -> TelegramBot:
    """Get or create the global Telegram bot instance."""
    global _bot
    if _bot is None:
        _bot = TelegramBot(config)
    return _bot