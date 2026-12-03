"""Risk management module for the trading bot.

Implements position sizing, stop-loss, take-profit, and risk limit checks.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass
from enum import Enum
import logging

from database.models import TokenInfo, Trade
from config.settings import Settings, settings

logger = logging.getLogger(__name__)


class RiskValidationError(Enum):
    """Types of risk validation failures."""
    POSITION_LIMIT = "position_limit_exceeded"
    DAILY_LOSS_LIMIT = "daily_loss_limit_exceeded"
    CONSECUTIVE_LOSSES = "consecutive_losses_exceeded"
    DAILY_TRADE_LIMIT = "daily_trade_limit_exceeded"
    RISK_PER_TRADE = "risk_per_trade_exceeded"
    PRICE_IMPACT = "price_impact_too_high"
    INSUFFICIENT_FUNDS = "insufficient_funds"
    MAX_HOLDING_TIME = "max_holding_time_exceeded"


@dataclass
class RiskValidationResult:
    """Result of risk validation."""
    valid: bool
    errors: List[RiskValidationError]
    rejected_reasons: List[str]
    suggested_size: Optional[float] = None
    estimated_risk: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "valid": self.valid,
            "errors": [e.value for e in self.errors],
            "rejected_reasons": self.rejected_reasons,
            "suggested_size": self.suggested_size,
            "estimated_risk": self.estimated_risk,
        }


class RiskManager:
    """Manages risk for the trading bot."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self._daily_loss: float = 0.0
        self._consecutive_losses: int = 0
        self._daily_trades: int = 0
        self._last_trade_day: Optional[str] = None

    def calculate_position_size(self, token: TokenInfo, entry_price: float,
                                stop_loss_price: float,
                                account_equity_usd: float) -> Tuple[float, float]:
        """Calculate position size based on risk management rules.

        Returns:
            Tuple of (quantity, estimated_risk_usd)
        """
        if entry_price <= 0:
            return 0.0, 0.0

        if stop_loss_price <= 0:
            stop_loss_price = entry_price * (1 - self.config.STOP_LOSS_PCT)

        # Risk per trade as percentage of equity
        max_risk_usd = account_equity_usd * self.config.RISK_PER_TRADE

        # Calculate position size based on stop loss distance
        risk_per_unit = abs(entry_price - stop_loss_price)

        if risk_per_unit <= 0:
            risk_per_unit = entry_price * 0.01  # Minimum 1% risk per unit

        # Quantity based on risk
        quantity = max_risk_usd / risk_per_unit if risk_per_unit > 0 else 0

        # Apply position multiplier for smaller positions
        position_value = quantity * entry_price

        # Don't risk more than available equity
        max_position_value = account_equity_usd * 0.5  # Max 50% of equity per position
        if position_value > max_position_value and max_position_value > 0:
            quantity = max_position_value / entry_price

        # Ensure minimum viable position
        # Use a smaller minimum to allow trading with small token prices
        # $0.10 minimum allows positions with entry prices as low as $0.01
        min_position_value = 0.10  # At least $0.10 worth
        if quantity * entry_price < min_position_value:
            # Scale down quantity instead of setting to 0
            quantity = min_position_value / entry_price

        estimated_risk = quantity * risk_per_unit

        logger.debug(f"Position size calc: qty={quantity:.6f}, risk=${estimated_risk:.2f} for {token.symbol}")

        return max(0, quantity), max(0, estimated_risk)

    def calculate_stop_loss(self, entry_price: float) -> float:
        """Calculate stop loss price."""
        return entry_price * (1 - self.config.STOP_LOSS_PCT)

    def calculate_take_profit(self, entry_price: float) -> float:
        """Calculate take profit price."""
        return entry_price * (1 + self.config.TAKE_PROFIT_PCT)

    def calculate_trailing_stop(self, current_price: float, max_price: float) -> float:
        """Calculate trailing stop price."""
        if max_price <= 0:
            return current_price

        return max_price * (1 - self.config.TRAILING_STOP_PCT)

    def validate_trade(self, token: TokenInfo, entry_price: float,
                       account_equity_usd: float, current_positions: int,
                       estimated_cost_usd: float, estimated_slippage_usd: float) -> RiskValidationResult:
        """Validate a trade against all risk rules.

        Returns:
            RiskValidationResult with validation outcome
        """
        errors = []
        rejected_reasons = []
        suggested_size = None
        estimated_risk = None

        # Check position limit
        if current_positions >= self.config.MAX_OPEN_POSITIONS:
            errors.append(RiskValidationError.POSITION_LIMIT)
            rejected_reasons.append(f"Maximum positions ({self.config.MAX_OPEN_POSITIONS}) reached")

        # Check daily loss limit
        if self._should_check_daily_limits():
            if self._daily_loss >= self.config.MAX_DAILY_LOSS_PCT * account_equity_usd:
                errors.append(RiskValidationError.DAILY_LOSS_LIMIT)
                rejected_reasons.append(f"Daily loss limit exceeded (${self._daily_loss:.2f})")

        # Check daily trade limit
        if self._should_check_daily_limits():
            if self._daily_trades >= self.config.MAX_DAILY_TRADES:
                errors.append(RiskValidationError.DAILY_TRADE_LIMIT)
                rejected_reasons.append(f"Daily trade limit ({self.config.MAX_DAILY_TRADES}) reached")

        # Check consecutive losses
        if self._consecutive_losses >= self.config.MAX_CONSECUTIVE_LOSSES:
            errors.append(RiskValidationError.CONSECUTIVE_LOSSES)
            rejected_reasons.append(f"Consecutive losses ({self.config.MAX_CONSECUTIVE_LOSSES}) exceeded")

        # Check position sizing risk
        stop_loss = self.calculate_stop_loss(entry_price)
        quantity, risk = self.calculate_position_size(token, entry_price, stop_loss, account_equity_usd)

        if risk > account_equity_usd * self.config.RISK_PER_TRADE + 0.01:  # Small tolerance for float precision
            errors.append(RiskValidationError.RISK_PER_TRADE)
            rejected_reasons.append(f"Risk per trade (${risk:.2f}) exceeds 1% of equity")

        # Check estimated cost vs available funds
        total_cost = estimated_cost_usd + estimated_slippage_usd
        available = account_equity_usd * 0.5  # Can use up to 50% for a trade

        if total_cost > available:
            errors.append(RiskValidationError.INSUFFICIENT_FUNDS)
            rejected_reasons.append(f"Insufficient funds: ${total_cost:.2f} > ${available:.2f}")

        # Check price impact (simplified)
        if estimated_cost_usd > 0 and token.liquidity > 0:
            price_impact = estimated_cost_usd / token.liquidity
            if price_impact > 0.005:  # 0.5% threshold
                errors.append(RiskValidationError.PRICE_IMPACT)
                rejected_reasons.append(f"Price impact ({price_impact*100:.2f}%) exceeds 0.5%")

        is_valid = len(errors) == 0

        if is_valid:
            suggested_size = quantity
            estimated_risk = risk

        return RiskValidationResult(
            valid=is_valid,
            errors=errors,
            rejected_reasons=rejected_reasons,
            suggested_size=suggested_size,
            estimated_risk=estimated_risk
        )

    def _should_check_daily_limits(self) -> bool:
        """Check if we need to reset/update daily limits."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if self._last_trade_day != today:
            self._daily_loss = 0.0
            self._daily_trades = 0
            self._consecutive_losses = 0
            self._last_trade_day = today
        return True

    def record_trade_result(self, trade: Trade, pnl_usd: float) -> None:
        """Record the result of a trade for subsequent risk management."""
        self._daily_trades += 1

        if pnl_usd < 0:
            self._daily_loss += abs(pnl_usd)
            self._consecutive_losses += 1
            logger.info(f"Trade loss recorded. Daily loss: ${self._daily_loss:.2f}, Consecutive: {self._consecutive_losses}")
        else:
            self._consecutive_losses = 0
            logger.info(f"Trade win recorded. Daily profit: ${pnl_usd:.2f}")

    def get_emergency_flags(self) -> Dict[str, bool]:
        """Get emergency trading flags."""
        flags = {
            "max_daily_loss_reached": self._daily_loss >= self.config.MAX_DAILY_LOSS_PCT * 100,
            "max_consecutive_losses_reached": self._consecutive_losses >= self.config.MAX_CONSECUTIVE_LOSSES,
            "max_daily_trades_reached": self._daily_trades >= self.config.MAX_DAILY_TRADES,
        }
        return flags

    def should_stop_trading(self) -> Tuple[bool, str]:
        """Check if trading should be stopped due to risk limits."""
        flags = self.get_emergency_flags()

        if flags["max_daily_loss_reached"]:
            return True, "Maximum daily loss reached"
        if flags["max_consecutive_losses_reached"]:
            return True, "Maximum consecutive losses reached"
        if flags["max_daily_trades_reached"]:
            return True, "Maximum daily trades reached"

        return False, "Trading allowed"

    def reset_daily_stats(self) -> None:
        """Reset daily statistics (called at midnight UTC)."""
        logger.info("Resetting daily statistics")
        self._daily_loss = 0.0
        self._consecutive_losses = 0
        self._daily_trades = 0


@dataclass
class PositionSizingResult:
    """Result of position sizing calculation."""
    quantity: float
    entry_price: float
    stop_loss_price: float
    take_profit_price: float
    trailing_stop_price: float
    estimated_risk_usd: float
    estimated_cost_usd: float
    estimated_slippage_usd: float
    total_estimated_cost: float
    fee_estimate_usd: float

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "quantity": self.quantity,
            "entry_price": self.entry_price,
            "stop_loss_price": self.stop_loss_price,
            "take_profit_price": self.take_profit_price,
            "trailing_stop_price": self.trailing_stop_price,
            "estimated_risk_usd": self.estimated_risk_usd,
            "estimated_cost_usd": self.estimated_cost_usd,
            "estimated_slippage_usd": self.estimated_slippage_usd,
            "total_estimated_cost": self.total_estimated_cost,
            "fee_estimate_usd": self.fee_estimate_usd,
        }


class PositionSizer:
    """Calculates position sizes with detailed cost estimates."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings

    def calculate_position(self, token: TokenInfo,
                          account_equity_usd: float,
                          slippage_pct: float = 0.005) -> PositionSizingResult:
        """Calculate full position details with cost estimates.

        Args:
            token: Token to calculate position for
            account_equity_usd: Available account equity in USD
            slippage_pct: Expected slippage as percentage (default 0.5%)
        """
        entry_price = token.price
        stop_loss = entry_price * (1 - self.config.STOP_LOSS_PCT)
        take_profit = entry_price * (1 + self.config.TAKE_PROFIT_PCT)
        trailing_stop = entry_price * (1 - self.config.TRAILING_STOP_PCT)

        # Base position size
        max_risk_usd = account_equity_usd * self.config.RISK_PER_TRADE
        risk_per_unit = entry_price - stop_loss

        if risk_per_unit <= 0:
            risk_per_unit = entry_price * 0.01

        quantity = max_risk_usd / risk_per_unit if risk_per_unit > 0 else 0

        # Cost calculations
        estimated_cost_usd = quantity * entry_price
        estimated_slippage_usd = estimated_cost_usd * slippage_pct
        fee_estimate_usd = estimated_cost_usd * 0.0025  # 0.25% average DEX fee
        total_estimated_cost = estimated_cost_usd + estimated_slippage_usd + fee_estimate_usd

        # Ensure position doesn't exceed reasonable size
        max_position = account_equity_usd * 0.3  # Max 30% of equity
        if estimated_cost_usd > max_position:
            quantity = max_position / entry_price
            estimated_cost_usd = quantity * entry_price
            estimated_slippage_usd = estimated_cost_usd * slippage_pct
            fee_estimate_usd = estimated_cost_usd * 0.0025
            total_estimated_cost = estimated_cost_usd + estimated_slippage_usd + fee_estimate_usd

        return PositionSizingResult(
            quantity=quantity,
            entry_price=entry_price,
            stop_loss_price=stop_loss,
            take_profit_price=take_profit,
            trailing_stop_price=trailing_stop,
            estimated_risk_usd=max_risk_usd,
            estimated_cost_usd=estimated_cost_usd,
            estimated_slippage_usd=estimated_slippage_usd,
            total_estimated_cost=total_estimated_cost,
            fee_estimate_usd=fee_estimate_usd,
        )