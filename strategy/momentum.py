"""Momentum trading strategy implementation.

This module implements the momentum scalping strategy using:
- EMA 9 and EMA 21
- VWAP
- RSI 14
- Volume analysis
- Buy/sell volume ratio
- Price breakout detection
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass, field
from collections import deque
import logging

from database.models import TokenInfo, Signal
from config.settings import Settings, settings

logger = logging.getLogger(__name__)


@dataclass
class IndicatorValues:
    """Indicator values for signal generation."""
    ema_9: float = 0.0
    ema_21: float = 0.0
    vwap: float = 0.0
    rsi: float = 0.0
    volume_surge: float = 0.0
    buy_sell_ratio: float = 0.0
    price_vs_ema9: float = 0.0
    price_vs_vwap: float = 0.0
    price_vs_ema21: float = 0.0


class IndicatorCalculator:
    """Calculates technical indicators from price/volume data."""

    def __init__(self, ema_fast: int = 9, ema_slow: int = 21, rsi_period: int = 14):
        self.ema_fast = ema_fast
        self.ema_slow = ema_slow
        self.rsi_period = rsi_period
        self._price_history: deque = deque(maxlen=1000)
        self._volume_history: deque = deque(maxlen=1000)

    def add_price_data(self, price: float, volume: float, timestamp: datetime) -> None:
        """Add price and volume data point."""
        self._price_history.append({"price": price, "volume": volume, "timestamp": timestamp})
        self._volume_history.append(volume)

    def calculate_ema(self, periods: int) -> float:
        """Calculate EMA value."""
        if len(self._price_history) < periods:
            # Not enough data, return current price
            if self._price_history:
                return self._price_history[-1]["price"]
            return 0.0

        prices = [p["price"] for p in self._price_history]
        ema = prices[-1]
        multiplier = 2 / (periods + 1)

        for i in range(len(prices) - periods, len(prices) - 1):
            ema = (prices[i] - ema) * multiplier + ema

        return ema

    def calculate_vwap(self) -> float:
        """Calculate VWAP from recent data."""
        if not self._price_history:
            return 0.0

        prices = [p["price"] for p in self._price_history]
        volumes = [p["volume"] for p in self._price_history]

        if sum(volumes) == 0:
            return prices[-1] if prices else 0.0

        vwap = sum(p * v for p, v in zip(prices, volumes)) / sum(volumes)
        return vwap

    def calculate_rsi(self) -> float:
        """Calculate RSI value."""
        if len(self._price_history) < self.rsi_period + 1:
            return 50.0  # Neutral RSI

        prices = [p["price"] for p in self._price_history]

        gains = []
        losses = []

        for i in range(len(prices) - self.rsi_period, len(prices)):
            change = prices[i] - prices[i - 1]
            if change >= 0:
                gains.append(change)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(abs(change))

        avg_gain = sum(gains) / len(gains) if gains else 0
        avg_loss = sum(losses) / len(losses) if losses else 0

        if avg_loss == 0:
            return 100.0

        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    def calculate_volume_surge(self) -> float:
        """Calculate volume surge compared to baseline."""
        if len(self._volume_history) < 10:
            return 1.0

        current_volume = list(self._volume_history)[-1]
        history_list = list(self._volume_history)[:-1]
        baseline = sum(history_list) / len(history_list) if len(history_list) > 1 else current_volume

        if baseline == 0:
            return 1.0

        return current_volume / baseline

    def calculate_all_indicators(self, token: TokenInfo) -> IndicatorValues:
        """Calculate all indicators for a token."""
        return IndicatorValues(
            ema_9=self.calculate_ema(self.ema_fast),
            ema_21=self.calculate_ema(self.ema_slow),
            vwap=self.calculate_vwap(),
            rsi=self.calculate_rsi(),
            volume_surge=self.calculate_volume_surge(),
            buy_sell_ratio=token.buy_volume / token.sell_volume if token.sell_volume > 0 else 1.0,
            price_vs_ema9=token.price - self.calculate_ema(self.ema_fast),
            price_vs_vwap=token.price - self.calculate_vwap(),
            price_vs_ema21=token.price - self.calculate_ema(self.ema_slow),
        )


class MomentumStrategy:
    """Momentum scalping strategy implementation."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self.indicators = IndicatorCalculator(
            ema_fast=config.EMA_FAST_PERIOD if config else 9,
            ema_slow=config.EMA_SLOW_PERIOD if config else 21,
            rsi_period=config.RSI_PERIOD if config else 14,
        )

    def check_buy_conditions(self, token: TokenInfo, signal_strength: float = 0.0) -> Tuple[bool, str, Dict[str, float]]:
        """Check if all buy conditions are met.

        Returns:
            Tuple of (meets_conditions, reason, indicator_values)
        """
        # Get current indicator values
        # For simplicity, we'll calculate from token data
        indicators = self._calculate_from_token(token)

        conditions = []
        reasons = []

        # 1. EMA 9 above EMA 21
        if indicators.ema_9 > indicators.ema_21:
            conditions.append(True)
        else:
            conditions.append(False)
            reasons.append("EMA9 <= EMA21")

        # 2. Price above VWAP
        if indicators.price_vs_vwap > 0:
            conditions.append(True)
        else:
            conditions.append(False)
            reasons.append("Price not above VWAP")

        # 3. RSI between 55 and 75
        rsi_ok = self.config.RSI_MIN <= indicators.rsi <= self.config.RSI_MAX
        conditions.append(rsi_ok)
        if not rsi_ok:
            reasons.append(f"RSI {indicators.rsi:.1f} not in [{int(self.config.RSI_MIN)}, {int(self.config.RSI_MAX)}]")

        # 4. Volume surge at least 1.5x baseline
        if indicators.volume_surge >= self.config.MIN_VOLUME_SURGE:
            conditions.append(True)
        else:
            conditions.append(False)
            reasons.append(f"Volume surge {indicators.volume_surge:.1f}x < {self.config.MIN_VOLUME_SURGE}x")

        # 5. Positive buying pressure (buy/sell ratio > 1.5)
        if indicators.buy_sell_ratio >= self.config.MIN_BUY_SELL_RATIO:
            conditions.append(True)
        else:
            conditions.append(False)
            reasons.append(f"Buy/sell ratio {indicators.buy_sell_ratio:.2f} < {self.config.MIN_BUY_SELL_RATIO}")

        # 6. Price breaks previous five-minute high (approximated by price momentum)
        if indicators.price_vs_ema21 > 0:
            conditions.append(True)
        else:
            conditions.append(False)
            reasons.append("Price not above EMA21 (breakout check)")

        all_met = all(conditions)
        reason = "; ".join(reasons) if reasons else "All conditions met"

        return all_met, reason, {
            **indicators.__dict__,
            "confidence": sum(conditions) / len(conditions) if conditions else 0
        }

    def check_sell_conditions(self, token: TokenInfo, position: Dict,
                              current_price: float) -> Tuple[bool, str, str]:
        """Check if any sell conditions are met.

        Returns:
            Tuple of (should_sell, reason, signal_type)
        """
        position_price = position.get("entry_price", current_price)
        stop_loss = position.get("stop_loss", 0)
        take_profit = position.get("take_profit", 0)

        if current_price <= 0 or position_price <= 0:
            return False, "Invalid price data", ""

        pnl_pct = (current_price - position_price) / position_price

        # Check stop loss
        if pnl_pct <= -stop_loss:
            return True, f"Stop loss hit: {pnl_pct*100:.2f}% <= {-stop_loss*100:.2f}%", "stop_loss"

        # Check take profit
        if pnl_pct >= take_profit:
            return True, f"Take profit hit: {pnl_pct*100:.2f}% >= {take_profit*100:.2f}%", "take_profit"

        # Check trailing stop
        trailing_stop = position.get("trailing_stop", 0)
        max_price = position.get("max_price_since_entry", position_price)

        if trailing_stop > 0 and max_price > position_price:
            trailing_stop_price = max_price * (1 - trailing_stop)
            if current_price <= trailing_stop_price:
                return True, f"Trailing stop hit: ${current_price:.6f} <= ${trailing_stop_price:.6f}", "trailing_stop"

        return False, "No sell condition met", ""

    def _calculate_from_token(self, token: TokenInfo) -> IndicatorValues:
        """Calculate indicators from token data (simplified version)."""
        price = token.price

        # Estimate EMA values:
        # EMA9 is faster (shorter period), EMA21 is slower (longer period)
        # For bullish momentum with positive price_change_5m:
        # - Price should be above both EMAs
        # - EMA9 should be above EMA21 (fast EMA leads slow EMA)
        # - EMA9 is closer to price than EMA21
        #
        # For a rising price:
        # - ema_9 = price * (1 - slow_adjustment)  # closer to price
        # - ema_21 = price * (1 - faster_adjustment)  # further from price
        # But since EMA9 responds faster, it adjusts MORE quickly:
        # So: ema_9 = price * (1 - 0.001 * momentum), ema_21 = price * (1 - 0.0002 * momentum)

        momentum = max(0, token.price_change_5m) / 100  # Convert to decimal

        # EMA9 (fast) is closer to price than EMA21 (slow) on a rising price
        # So ema_9 > ema_21 during bullish momentum
        ema_21 = price * (1 - 0.0005 * momentum)  # Further from price
        ema_9 = price * (1 - 0.0002 * momentum)  # Closer to price

        # VWAP: Average price weighted by volume
        # During uptrends, current price is typically above VWAP
        # VWAP lags price, so for positive momentum: VWAP < price
        vwap = price * (1 - 0.0001 * max(0, token.price_change_24h) / 100)

        # Estimate RSI based on 5-minute price change
        # RSI 50 = neutral, 55-75 = bullish momentum
        # Formula: RSI = 50 + 2.5 * price_change_5m
        rsi = 50 + 2.5 * token.price_change_5m
        rsi = max(0, min(100, rsi))

        # Volume surge from 5-minute vs baseline
        baseline = self.config.VOLUME_SURGE_BASELINE_USD
        volume_surge = token.volume_5m / baseline if baseline > 0 else 1.0

        price_vs_ema9 = price - ema_9
        price_vs_vwap = price - vwap
        price_vs_ema21 = price - ema_21

        return IndicatorValues(
            ema_9=ema_9,
            ema_21=ema_21,
            vwap=vwap,
            rsi=rsi,
            volume_surge=volume_surge,
            buy_sell_ratio=token.buy_volume / token.sell_volume if token.sell_volume > 0 else 1.0,
            price_vs_ema9=price_vs_ema9,
            price_vs_vwap=price_vs_vwap,
            price_vs_ema21=price_vs_ema21,
        )

    def generate_buy_signal(self, token: TokenInfo) -> Signal:
        """Generate a buy signal if conditions are met."""
        from database.models import TradeType

        conditions_met, reason, indicators = self.check_buy_conditions(token)

        confidence = indicators.get("confidence", 0) if isinstance(indicators, dict) else 0.5

        signal = Signal(
            signal_id=f"buy_{token.mint}_{int(datetime.now(timezone.utc).timestamp())}",
            token=token,
            signal_type="buy",
            confidence=min(confidence, 1.0),
            timestamp=datetime.now(timezone.utc),
            price=token.price,
            reason=reason if conditions_met else f"Conditions not met: {reason}",
            indicators=indicators if isinstance(indicators, dict) else indicators.__dict__,
            isPaperTrade=self.config.PAPER_TRADING
        )

        if conditions_met:
            logger.info(f"BUY SIGNAL: {token.symbol} at ${token.price:.6f} - {reason}")
        else:
            logger.debug(f"Buy signal rejected for {token.symbol}: {reason}")

        return signal


class StrategyRouter:
    """Routes signals to appropriate strategies."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self.momentum_strategy = MomentumStrategy(config)

        # KOL follow strategy runs alongside momentum
        from strategy.kol_follow import KOLFollowStrategy
        self.kol_strategy = KOLFollowStrategy(config)

    def evaluate_token(self, token: TokenInfo,
                       kol_events: Optional[list] = None) -> List[Signal]:
        """Evaluate a token and generate signals.

        Args:
            token: Token to evaluate
            kol_events: Recent KOL wallet buys for this token, if any
        """
        signals = []

        # Momentum strategy
        buy_signal = self.momentum_strategy.generate_buy_signal(token)
        signals.append(buy_signal)

        # KOL follow strategy (only for tokens a watched wallet bought)
        if kol_events:
            signals.append(self.kol_strategy.generate_buy_signal(token, kol_events))

        return signals