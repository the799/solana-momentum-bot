"""Database models for the trading bot."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any, List
from enum import Enum
import json


class TradeType(Enum):
    """Trade types."""
    BUY = "BUY"
    SELL = "SELL"
    STOP_LOSS = "STOP_LOSS"
    TAKE_PROFIT = "TAKE_PROFIT"
    TRAILING_STOP = "TRAILING_STOP"


class TokenDataEnum(Enum):
    """Token data sources."""
    DEXSCREENER = "dexscreener"
    JUPITER = "jupiter"
    HELIUS = "helius"
    MOCK = "mock"


@dataclass
class TokenInfo:
    """Token information model."""
    mint: str
    symbol: str
    name: str
    chain_id: str = "solana"
    url: str = ""
    source: str = "mock"

    # Market data
    price: float = 0.0
    liquidity: float = 0.0
    volume_1m: float = 0.0
    volume_5m: float = 0.0
    volume_15m: float = 0.0
    volume_24h: float = 0.0
    price_change_1m: float = 0.0
    price_change_5m: float = 0.0
    price_change_24h: float = 0.0

    # Trading metrics
    buy_volume: float = 0.0
    sell_volume: float = 0.0
    buy_count: int = 0
    sell_count: int = 0

    # Token status
    age_hours: float = 0.0
    freeze_authority: Optional[str] = None
    mint_authority: Optional[str] = None
    has_mint_authority: bool = False
    has_freeze_authority: bool = False
    last_updated: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "mint": self.mint,
            "symbol": self.symbol,
            "name": self.name,
            "chain_id": self.chain_id,
            "url": self.url,
            "source": self.source,
            "price": self.price,
            "liquidity": self.liquidity,
            "volume_1m": self.volume_1m,
            "volume_5m": self.volume_5m,
            "volume_15m": self.volume_15m,
            "volume_24h": self.volume_24h,
            "price_change_1m": self.price_change_1m,
            "price_change_5m": self.price_change_5m,
            "price_change_24h": self.price_change_24h,
            "buy_volume": self.buy_volume,
            "sell_volume": self.sell_volume,
            "buy_count": self.buy_count,
            "sell_count": self.sell_count,
            "age_hours": self.age_hours,
            "freeze_authority": self.freeze_authority,
            "mint_authority": self.mint_authority,
            "has_mint_authority": self.has_mint_authority,
            "has_freeze_authority": self.has_freeze_authority,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TokenInfo":
        """Create from dictionary."""
        return cls(**data)


@dataclass
class Position:
    """Open position model."""
    token: TokenInfo
    entry_price: float
    quantity: float
    entry_time: datetime
    stop_loss: float
    take_profit: float
    trailing_stop: float = 0.0
    current_stop_loss: float = 0.0
    max_price_since_entry: float = 0.0
    id: Optional[str] = None
    order_id: Optional[str] = None
    isPaperTrade: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "token": self.token.to_dict() if isinstance(self.token, TokenInfo) else self.token,
            "entry_price": self.entry_price,
            "quantity": self.quantity,
            "entry_time": self.entry_time.isoformat() if self.entry_time else None,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "trailing_stop": self.trailing_stop,
            "current_stop_loss": self.current_stop_loss,
            "max_price_since_entry": self.max_price_since_entry,
            "id": self.id,
            "order_id": self.order_id,
            "isPaperTrade": self.isPaperTrade,
        }


@dataclass
class Trade:
    """Trade record model."""
    trade_id: str
    token: TokenInfo
    trade_type: TradeType
    price: float
    quantity: float
    value_usd: float
    fees_usd: float
    slippage_usd: float
    timestamp: datetime
    order_id: Optional[str] = None
    note: str = ""
    isPaperTrade: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "trade_id": self.trade_id,
            "token": self.token.to_dict() if isinstance(self.token, TokenInfo) else self.token,
            "trade_type": self.trade_type.value,
            "price": self.price,
            "quantity": self.quantity,
            "value_usd": self.value_usd,
            "fees_usd": self.fees_usd,
            "slippage_usd": self.slippage_usd,
            "timestamp": self.timestamp.isoformat(),
            "order_id": self.order_id,
            "note": self.note,
            "isPaperTrade": self.isPaperTrade,
        }


@dataclass
class AccountBalance:
    """Account balance model."""
    sol: float = 0.0
    usdc: float = 0.0
    cash: float = 0.0  # USD equivalent

    def total_value_usd(self, positions_value: float = 0.0) -> float:
        """Get total account value in USD.

        Args:
            positions_value: Value of open positions at current market price.
                           If positive, it's unrealized gains; if negative, unrealized losses.
        """
        return self.usdc + self.cash + positions_value

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "sol": self.sol,
            "usdc": self.usdc,
            "cash": self.cash,
            "total_usd": self.total_value_usd(),
        }


@dataclass
class TradingStats:
    """Trading statistics model."""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_profit: float = 0.0
    total_loss: float = 0.0
    max_drawdown: float = 0.0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    sharpe_ratio: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    fees_paid: float = 0.0
    slippage_paid: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "total_profit": self.total_profit,
            "total_loss": self.total_loss,
            "max_drawdown": self.max_drawdown,
            "win_rate": self.win_rate,
            "profit_factor": self.profit_factor,
            "sharpe_ratio": self.sharpe_ratio,
            "avg_win": self.avg_win,
            "avg_loss": self.avg_loss,
            "fees_paid": self.fees_paid,
            "slippage_paid": self.slippage_paid,
        }


@dataclass
class Signal:
    """Trading signal model."""
    signal_id: str
    token: TokenInfo
    signal_type: str  # "buy", "sell", "stop_loss", "take_profit"
    confidence: float  # 0.0 to 1.0
    timestamp: datetime
    price: float
    reason: str = ""
    indicators: Dict[str, float] = field(default_factory=dict)
    isPaperTrade: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "signal_id": self.signal_id,
            "token": self.token.to_dict() if isinstance(self.token, TokenInfo) else self.token,
            "signal_type": self.signal_type,
            "confidence": self.confidence,
            "timestamp": self.timestamp.isoformat(),
            "price": self.price,
            "reason": self.reason,
            "indicators": self.indicators,
            "isPaperTrade": self.isPaperTrade,
        }