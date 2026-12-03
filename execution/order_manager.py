"""Order management and execution engine.

This module handles order creation, simulation (paper trading), and would
handle real execution when live trading is enabled.

IMPORTANT: This is designed for paper trading by default. Live trading
requires explicit configuration and should be tested thoroughly.
"""
import json
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, List, Any
from dataclasses import dataclass, field
from enum import Enum

from database.models import TokenInfo, Trade, TradeType, Position, AccountBalance
from database import sqlite_db
from config.settings import Settings, settings

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    """Order execution status."""
    PENDING = "pending"
    SIMULATED = "simulated"
    PLACED = "placed"
    FILLED = "filled"
    PARTIALLY_FILLED = "partially_filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    FAILED = "failed"


class OrderType(Enum):
    """Order types."""
    MARKET = "market"
    LIMIT = "limit"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"


@dataclass
class Order:
    """Order model."""
    order_id: str
    token: TokenInfo
    order_type: OrderType
    side: str  # "buy" or "sell"
    quantity: float
    price: float
    status: OrderStatus = OrderStatus.PENDING
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    fill_price: Optional[float] = None
    fees_usd: float = 0.0
    slippage_usd: float = 0.0
    note: str = ""
    isPaperTrade: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "order_id": self.order_id,
            "token": self.token.to_dict() if isinstance(self.token, TokenInfo) else self.token,
            "order_type": self.order_type.value if isinstance(self.order_type, OrderType) else self.order_type,
            "side": self.side,
            "quantity": self.quantity,
            "price": self.price,
            "status": self.status.value if isinstance(self.status, OrderStatus) else self.status,
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
            "filled_at": self.filled_at.isoformat() if self.filled_at else None,
            "fill_price": self.fill_price,
            "fees_usd": self.fees_usd,
            "slippage_usd": self.slippage_usd,
            "note": self.note,
            "isPaperTrade": self.isPaperTrade,
        }


class OrderManager:
    """Manages order execution for the trading bot."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self._orders: Dict[str, Order] = {}
        self._simulated_balances: Dict[str, float] = {}

    def _generate_order_id(self) -> str:
        """Generate unique order ID."""
        return f"ord_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}"

    def _estimate_fees(self, value_usd: float) -> float:
        """Estimate transaction fees."""
        # Jupiter + DEX fees + priority fee
        return value_usd * 0.0025  # 0.25% average

    def _estimate_slippage(self, value_usd: float, liquidity_usd: float) -> float:
        """Estimate slippage based on trade size vs liquidity."""
        if liquidity_usd == 0:
            return value_usd * 0.01  # 1% worst case

        impact = value_usd / liquidity_usd
        slippage = impact * 0.5  # 50% of theoretical impact
        return min(slippage * value_usd, value_usd * 0.02)  # Cap at 2%

    def submit_buy_order(self, token: TokenInfo, quantity: float,
                        price: float, order_id: Optional[str] = None) -> Order:
        """Submit a buy order (simulated for paper trading)."""
        order_id = order_id or self._generate_order_id()
        value_usd = quantity * price
        fees = self._estimate_fees(value_usd)
        slippage = self._estimate_slippage(value_usd, token.liquidity)

        order = Order(
            order_id=order_id,
            token=token,
            order_type=OrderType.MARKET,
            side="buy",
            quantity=quantity,
            price=price,
            status=OrderStatus.SIMULATED if self.config.PAPER_TRADING else OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            fees_usd=fees,
            slippage_usd=slippage,
            isPaperTrade=self.config.PAPER_TRADING
        )

        # For paper trading, immediately "fill" the order
        if self.config.PAPER_TRADING:
            self._simulate_fill(order, price)

        logger.info(f"Submitted BUY order {order_id}: {quantity:.6f} {token.symbol} @ ${price:.6f}")
        return order

    def submit_sell_order(self, token: TokenInfo, quantity: float,
                         price: float, order_id: Optional[str] = None) -> Order:
        """Submit a sell order (simulated for paper trading)."""
        order_id = order_id or self._generate_order_id()
        value_usd = quantity * price
        fees = self._estimate_fees(value_usd)
        slippage = self._estimate_slippage(value_usd, token.liquidity)

        order = Order(
            order_id=order_id,
            token=token,
            order_type=OrderType.MARKET,
            side="sell",
            quantity=quantity,
            price=price,
            status=OrderStatus.SIMULATED if self.config.PAPER_TRADING else OrderStatus.PENDING,
            submitted_at=datetime.now(timezone.utc),
            fees_usd=fees,
            slippage_usd=slippage,
            isPaperTrade=self.config.PAPER_TRADING
        )

        if self.config.PAPER_TRADING:
            self._simulate_fill(order, price)

        logger.info(f"Submitted SELL order {order_id}: {quantity:.6f} {token.symbol} @ ${price:.6f}")
        return order

    def _simulate_fill(self, order: Order, fill_price: float) -> None:
        """Simulate order fill for paper trading."""
        order.fill_price = fill_price
        order.filled_at = datetime.now(timezone.utc)
        order.status = OrderStatus.FILLED

        # Record the trade
        trade = Trade(
            trade_id=f"trade_{order.order_id}",
            token=order.token,
            trade_type=TradeType.BUY if order.side == "buy" else TradeType.SELL,
            price=fill_price,
            quantity=order.quantity,
            value_usd=order.quantity * fill_price,
            fees_usd=order.fees_usd,
            slippage_usd=order.slippage_usd,
            timestamp=order.filled_at,
            note=order.note,
            isPaperTrade=order.isPaperTrade
        )

        # Save to database
        try:
            sqlite_db.save_trade(trade)
            if order.side == "buy":
                logger.info(
                    f"[PAPER TRADE EXECUTED] {order.token.symbol} | "
                    f"BUY {order.quantity:.6f} @ ${fill_price:.8f} | "
                    f"Cost: ${trade.value_usd:.4f} (fees: ${order.fees_usd:.4f}, slippage: ${order.slippage_usd:.4f})"
                )
            else:
                logger.info(
                    f"[PAPER TRADE EXECUTED] {order.token.symbol} | "
                    f"SELL {order.quantity:.6f} @ ${fill_price:.8f} | "
                    f"Value: ${trade.value_usd:.4f} (fees: ${order.fees_usd:.4f}, slippage: ${order.slippage_usd:.4f})"
                )
        except Exception as e:
            logger.error(f"Failed to save trade: {e}")

        self._orders[order.order_id] = order

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order."""
        order = self._orders.get(order_id)
        if order and order.status in [OrderStatus.PENDING, OrderStatus.SIMULATED]:
            order.status = OrderStatus.CANCELLED
            return True
        return False

    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID."""
        return self._orders.get(order_id)

    def get_orders(self, status: Optional[OrderStatus] = None) -> List[Order]:
        """Get all orders, optionally filtered by status."""
        orders = list(self._orders.values())
        if status:
            orders = [o for o in orders if o.status == status]
        return orders


class ExecutionEngine:
    """Main execution engine coordinating order management."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self.order_manager = OrderManager(config)
        self._is_initialized = False

    async def initialize(self) -> None:
        """Initialize the execution engine."""
        logger.info("Initializing execution engine")
        self._is_initialized = True

    async def execute_buy(self, token: TokenInfo, quantity: float,
                          price: Optional[float] = None) -> Order:
        """Execute a buy order."""
        if not self._is_initialized:
            await self.initialize()

        price = price or token.price
        return self.order_manager.submit_buy_order(token, quantity, price)

    async def execute_sell(self, token: TokenInfo, quantity: float,
                          price: Optional[float] = None) -> Order:
        """Execute a sell order."""
        if not self._is_initialized:
            await self.initialize()

        price = price or token.price
        return self.order_manager.submit_sell_order(token, quantity, price)

    async def process_position_open(self, position: Position,
                                    risk_manager: Any = None) -> Optional[Order]:
        """Process opening of a new position (after validation)."""
        logger.info(f"Processing position open for {position.token.symbol}")

        order = await self.execute_buy(
            token=position.token,
            quantity=position.quantity,
            price=position.entry_price
        )

        return order

    async def process_position_close(self, position: Dict,
                                   current_price: float,
                                   reason: str = "manual") -> Optional[Order]:
        """Process closing of a position."""
        token_data = position.get("token")
        if isinstance(token_data, dict):
            token = TokenInfo.from_dict(token_data)
        else:
            token = token_data

        quantity = position.get("quantity", 0)

        logger.info(f"Processing position close for {token.symbol}: {reason}")

        order = await self.execute_sell(
            token=token,
            quantity=quantity,
            price=current_price
        )

        return order

    def is_trading_enabled(self) -> bool:
        """Check if live trading is enabled."""
        return self.config.LIVE_TRADING_ENABLED and not self.config.PAPER_TRADING

    async def emergency_stop(self) -> None:
        """Emergency stop for all trading."""
        logger.warning("EMERGENCY STOP ACTIVATED")
        # Would cancel all open orders in live mode
        # In paper trading mode, just log the event


# Global execution engine instance (lazy initialization)
_engine: Optional[ExecutionEngine] = None


def get_execution_engine() -> ExecutionEngine:
    """Get or create the global execution engine instance."""
    global _engine
    if _engine is None:
        _engine = ExecutionEngine()
    return _engine