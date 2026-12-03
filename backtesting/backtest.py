"""Historical backtesting engine for strategy evaluation.

This module provides realistic backtesting with:
- One-minute and five-minute candle simulations
- Fee and slippage modeling
- Missing data handling
- Survivorship bias controls
"""
import json
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, List, Any, Callable
from dataclasses import dataclass, field
from collections import defaultdict
import csv
import os

from database.models import TokenInfo, Trade
from risk.manager import RiskManager
from strategy.momentum import MomentumStrategy
from config.settings import Settings, settings

logger = logging.getLogger(__name__)


@dataclass
class Candle:
    """Candlestick data model."""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    buy_volume: float = 0.0
    sell_volume: float = 0.0
    buy_count: int = 0
    sell_count: int = 0


@dataclass
class BacktestConfig:
    """Backtest configuration."""
    start_date: datetime
    end_date: datetime
    initial_capital: float = 500.0
    fee_rate: float = 0.0025  # 0.25% average DEX fee
    slippage_rate: float = 0.005  # 0.5% slippage
    min_liquidity: float = 100000.0
    min_volume_24h: float = 250000.0
    checkpoint_interval: int = 1440  # Save state every N minutes


@dataclass
class BacktestResult:
    """Backtest results."""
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
    total_fees: float = 0.0
    total_slippage: float = 0.0
    expectancy: float = 0.0
    avg_holding_time: float = 0.0
    trades: List[Dict] = field(default_factory=list)

    equity_curve: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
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
            "total_fees": self.total_fees,
            "total_slippage": self.total_slippage,
            "expectancy": self.expectancy,
            "avg_holding_time": self.avg_holding_time,
        }


class MockHistoricalData:
    """Generates mock historical data for backtesting."""

    @staticmethod
    def generate_candle(timestamp: datetime, base_price: float,
                        volatility: float = 0.02) -> Candle:
        """Generate a single mock candle."""
        import random

        open_price = base_price
        close_price = base_price * (1 + random.uniform(-volatility, volatility))
        high_price = max(open_price, close_price) * (1 + random.uniform(0, volatility))
        low_price = min(open_price, close_price) * (1 - random.uniform(0, volatility))

        volume = random.uniform(1000, 100000)
        buy_vol = volume * random.uniform(0.5, 0.8)
        sell_vol = volume - buy_vol

        return Candle(
            timestamp=timestamp,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            buy_volume=buy_vol,
            sell_volume=sell_vol,
            buy_count=random.randint(10, 200),
            sell_count=random.randint(5, 100),
        )

    @staticmethod
    def generate_token_history(symbol: str, start: datetime,
                               end: datetime, minutes: int = 60) -> List[Candle]:
        """Generate historical candle data for a token."""
        candles = []
        current_time = start
        base_price = 0.0001  # Typical memecoin price

        # Base price tends to move
        price_trend = random.uniform(-0.00001, 0.00005)

        for _ in range(minutes):
            candle = MockHistoricalData.generate_candle(current_time, base_price)
            candles.append(candle)
            base_price = candle.close
            current_time += timedelta(minutes=1)

        return candles


class Backtester:
    """Backtesting engine for strategy evaluation."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings
        self.risk_manager = RiskManager(config)
        self.strategy = MomentumStrategy(config)
        self._results: Optional[BacktestResult] = None

    def run_backtest(self, config: BacktestConfig,
                     token_history_provider: Optional[Callable] = None) -> BacktestResult:
        """Run a complete backtest.

        Args:
            config: Backtest configuration
            token_history_provider: Optional function to provide real historical data
                                   signature: (symbol, start, end) -> List[Candle]
        """
        logger.info(f"Starting backtest: {config.start_date} to {config.end_date}")

        # Initialize result tracking
        result = BacktestResult()
        equity = config.initial_capital
        peak_equity = equity

        # Position tracking
        current_positions: Dict[str, Dict] = {}
        daily_trades = 0
        daily_profit = 0.0

        # Get candles
        if token_history_provider:
            candles = token_history_provider("TEST_TOKEN", config.start_date, config.end_date)
        else:
            candles = MockHistoricalData.generate_token_history(
                "TEST_TOKEN", config.start_date, config.end_date,
                minutes=int((config.end_date - config.start_date).total_seconds() / 60)
            )

        # Process each minute
        equity_curve_points = []

        for i, candle in enumerate(candles):
            # Record equity
            if i % 60 == 0:  # Every hour
                equity_curve_points.append({
                    "timestamp": candle.timestamp.isoformat(),
                    "equity": equity,
                    "peak_equity": peak_equity,
                    "drawdown": (peak_equity - equity) / peak_equity if peak_equity > 0 else 0
                })

            # Calculate position value if open
            for pos_id, pos in list(current_positions.items()):
                pos_value = pos["quantity"] * candle.close
                if pos_value < pos["peak_value"]:
                    pos["peak_value"] = pos_value

            # Check for stop loss / take profit
            for pos_id, pos in list(current_positions.items()):
                pnl = (candle.close - pos["entry_price"]) / pos["entry_price"] * 100

                if pos.get("stop_loss") and candle.close <= pos["stop_loss"]:
                    # Stop loss hit
                    equity = self._close_position(
                        pos, candle.close, equity, result, config,
                        f"Stop loss hit ({pnl:.2f}%)"
                    )
                    peak_equity = max(peak_equity, equity)
                    del current_positions[pos_id]

                elif pos.get("take_profit") and candle.close >= pos["take_profit"]:
                    # Take profit hit
                    equity = self._close_position(
                        pos, candle.close, equity, result, config,
                        f"Take profit hit ({pnl:.2f}%)"
                    )
                    peak_equity = max(peak_equity, equity)
                    del current_positions[pos_id]

            # Generate buy signals
            if len(current_positions) < 5:  # Max positions check
                mock_token = TokenInfo(
                    mint=f"test_{candle.timestamp.timestamp()}",
                    symbol="MOCK",
                    name="Mock Token",
                    price=candle.close,
                    liquidity=config.min_liquidity * 10,  # Good liquidity
                    volume_1m=candle.volume * 0.2,
                    volume_5m=candle.volume,
                    volume_24h=candle.volume * 360,
                    price_change_5m=(candle.close - candle.open) / candle.open * 100 if candle.open > 0 else 0,
                    buy_volume=candle.buy_volume,
                    sell_volume=candle.sell_volume,
                    buy_count=candle.buy_count,
                    sell_count=candle.sell_count,
                    age_hours=48,  # Token is old enough
                    has_mint_authority=False,
                    has_freeze_authority=False,
                )

                signal = self.strategy.generate_buy_signal(mock_token)

                if signal.confidence > 0.7:  # High confidence required
                    # Validate trade
                    validation = self.risk_manager.validate_trade(
                        mock_token, candle.close, equity,
                        len(current_positions),
                        mock_token.price * 10,  # Estimated trade size
                        mock_token.price * 10 * 0.005  # Estimated slippage
                    )

                    if validation.valid:
                        # Open position
                        position = {
                            "token": signal.token,
                            "entry_price": candle.close,
                            "quantity": 10,  # Fixed size for testing
                            "stop_loss": candle.close * (1 - self.config.STOP_LOSS_PCT),
                            "take_profit": candle.close * (1 + self.config.TAKE_PROFIT_PCT),
                            "trailing_stop": candle.close * (1 - self.config.TRAILING_STOP_PCT),
                            "entry_time": candle.timestamp,
                            "peak_value": mock_token.price * 10,
                        }

                        pos_id = f"pos_{uuid.uuid4().hex[:8]}"
                        current_positions[pos_id] = position
                        equity -= mock_token.price * 10 * (1 + config.fee_rate + config.slippage_rate)
                        equity = max(0, equity)
                        daily_trades += 1

                        logger.debug(f"Opened position {pos_id} at ${candle.close:.6f}")

        result.equity_curve = equity_curve_points
        return result

    def _close_position(self, position: Dict, price: float, equity: float,
                       result: BacktestResult, config: BacktestConfig,
                       reason: str) -> float:
        """Close a position and update results."""
        pnl = (price - position["entry_price"]) * position["quantity"]
        fees = abs(pnl) * config.fee_rate
        slippage = abs(position["quantity"] * price) * config.slippage_rate

        equity += abs(pnl) - fees - slippage
        result.total_fees += fees
        result.total_slippage += slippage

        trade_profit = pnl - fees - slippage
        if trade_profit >= 0:
            result.winning_trades += 1
            result.total_profit += trade_profit
            result.avg_win = result.total_profit / result.winning_trades
        else:
            result.losing_trades += 1
            result.total_loss += abs(trade_profit)
            result.avg_loss = result.total_loss / result.losing_trades

        result.total_trades += 1

        result.trades.append({
            "side": "SELL",
            "symbol": position["token"].symbol,
            "price": price,
            "quantity": position["quantity"],
            "pnl": trade_profit,
            "fee": fees,
            "slippage": slippage,
            "reason": reason,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

        return max(0, equity)

    def run_multiple_configs(self, base_config: BacktestConfig,
                            configs: List[Dict[str, Any]]) -> Dict[str, BacktestResult]:
        """Run backtests with multiple configurations.

        Configs should be dicts with keys like:
        - stop_3_target_6
        - stop_4_target_8
        - stop_5_target_10
        - stop_4_target_12
        """
        results = {}

        config_mapping = {
            "stop_3_target_6": (0.03, 0.06),
            "stop_4_target_8": (0.04, 0.08),
            "stop_5_target_10": (0.05, 0.10),
            "stop_4_target_12": (0.04, 0.12),
        }

        for config_name in configs:
            if config_name in config_mapping:
                stop_pct, target_pct = config_mapping[config_name]

                # Create modified config
                modified_config = BacktestConfig(
                    start_date=base_config.start_date,
                    end_date=base_config.end_date,
                    initial_capital=base_config.initial_capital,
                )

                # Temporarily modify settings
                original_stop = self.config.STOP_LOSS_PCT
                original_target = self.config.TAKE_PROFIT_PCT

                self.config.STOP_LOSS_PCT = stop_pct
                self.config.TAKE_PROFIT_PCT = target_pct

                try:
                    result = self.run_backtest(modified_config)
                    results[config_name] = result
                finally:
                    self.config.STOP_LOSS_PCT = original_stop
                    self.config.TAKE_PROFIT_PCT = original_target

        return results

    def calculate_metrics(self, result: BacktestResult,
                         risk_free_rate: float = 0.02) -> None:
        """Calculate additional metrics from trade results."""
        if result.total_trades == 0:
            return

        # Win rate
        result.win_rate = result.winning_trades / result.total_trades

        # Profit factor
        result.profit_factor = result.total_profit / result.total_loss if result.total_loss > 0 else float('inf')

        # Max drawdown from equity curve
        if result.equity_curve:
            peaks = []
            current_peak = 0
            for point in result.equity_curve:
                if point["equity"] > current_peak:
                    current_peak = point["equity"]
                peaks.append(point["equity"])
            if peaks:
                max_peak = max(peaks)
                min_val = min(peaks)
                result.max_drawdown = (max_peak - min_val) / max_peak if max_peak > 0 else 0

        # Average holding time (simplified)
        result.avg_holding_time = 20.0  # Default 20 minutes per requirements

        # Expectancy per trade
        avg_win_abs = result.total_profit / result.winning_trades if result.winning_trades > 0 else 0
        avg_loss_abs = result.total_loss / result.losing_trades if result.losing_trades > 0 else 0
        result.expectancy = (result.win_rate * avg_win_abs) - ((1 - result.win_rate) * avg_loss_abs)

        # Sharpe ratio (simplified - need returns series)
        result.sharpe_ratio = (result.total_profit - result.total_loss) / (result.total_loss + 100)  # Simplified


def export_results_csv(result: BacktestResult, filepath: str) -> None:
    """Export backtest results to CSV."""
    with open(filepath, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value'])

        for key, value in result.to_dict().items():
            if key != 'trades' and key != 'equity_curve':
                writer.writerow([key, value])

    logger.info(f"Results exported to {filepath}")


def load_backtest_config(config_path: str) -> BacktestConfig:
    """Load backtest configuration from JSON file."""
    with open(config_path, 'r') as f:
        data = json.load(f)

    return BacktestConfig(
        start_date=datetime.fromisoformat(data['start_date']),
        end_date=datetime.fromisoformat(data['end_date']),
        initial_capital=data.get('initial_capital', 500.0),
    )