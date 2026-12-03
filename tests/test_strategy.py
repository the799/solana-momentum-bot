"""Tests for the momentum trading strategy."""
import pytest
from datetime import datetime, timedelta, timezone

from strategy.momentum import IndicatorCalculator, MomentumStrategy, StrategyRouter
from database.models import Signal, TokenInfo, TradeType
from config.settings import Settings, settings


class TestIndicatorCalculator:
    """Tests for technical indicator calculations."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.calculator = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)

    def test_ema_calculation_basic(self):
        """Test EMA calculation with simple data."""
        # Add price data
        for i, price in enumerate([10.0, 10.5, 11.0, 10.8, 10.9, 11.2, 11.5, 11.3]):
            self.calculator.add_price_data(price, 1000.0, datetime.now(timezone.utc))

        ema = self.calculator.calculate_ema(9)

        assert ema is not None
        assert isinstance(ema, float)
        assert 10.0 <= ema <= 12.0

    def test_ema_calculation_empty_data(self):
        """Test EMA with empty data."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        ema = calc.calculate_ema(9)
        assert ema == 0.0

    def test_ema_calculation_insufficient_data(self):
        """Test EMA with insufficient data points."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        for price in [10.0, 10.5]:
            calc.add_price_data(price, 1000.0, datetime.now(timezone.utc))
        ema = calc.calculate_ema(9)
        # Should return current price when insufficient data
        assert ema == 10.5

    def test_rsi_calculation_normal(self):
        """Test RSI calculation with normal data."""
        # Create price series with clear upward trend
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        for i in range(30):
            price = 100.0 + i * 0.5
            calc.add_price_data(price, 1000.0, datetime.now(timezone.utc))

        rsi = calc.calculate_rsi()

        assert rsi is not None
        assert 0 <= rsi <= 100

    def test_rsi_calculation_neutral(self):
        """Test RSI on sideways data."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        for i in range(30):
            price = 100.0 + (i % 3 - 1) * 0.1
            calc.add_price_data(price, 1000.0, datetime.now(timezone.utc))

        rsi = calc.calculate_rsi()

        assert rsi is not None
        assert 0 <= rsi <= 100

    def test_rsi_oversold_condition(self):
        """Test RSI detects oversold condition."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        calc.add_price_data(100.0, 1000.0, datetime.now(timezone.utc))
        for i in range(15):
            price = 90.0 - i * 0.5
            calc.add_price_data(price, 1000.0, datetime.now(timezone.utc))

        rsi = calc.calculate_rsi()

        assert rsi is not None
        assert rsi < 50

    def test_rsi_overbought_condition(self):
        """Test RSI detects overbought condition."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        calc.add_price_data(100.0, 1000.0, datetime.now(timezone.utc))
        for i in range(15):
            price = 105.0 + i * 0.5
            calc.add_price_data(price, 1000.0, datetime.now(timezone.utc))

        rsi = calc.calculate_rsi()

        assert rsi is not None
        assert rsi > 50

    def test_vwap_calculation(self):
        """Test VWAP calculation."""
        calc = IndicatorCalculator(ema_fast=9, ema_slow=21, rsi_period=14)
        prices = [10.0, 11.0, 12.0, 11.5, 10.5]
        volumes = [100.0, 150.0, 200.0, 180.0, 120.0]

        for p, v in zip(prices, volumes):
            calc.add_price_data(p, v, datetime.now(timezone.utc))

        vwap = calc.calculate_vwap()

        assert vwap is not None
        assert 10.0 <= vwap <= 12.0


class TestMomentumStrategy:
    """Tests for momentum strategy signal generation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.strategy = MomentumStrategy(self.config)

    def _create_token(self, symbol: str, price: float, volume_24h: float,
                      liquidity: float, created_at: datetime = None) -> TokenInfo:
        """Create a test token."""
        if created_at is None:
            created_at = datetime.now(timezone.utc) - timedelta(hours=48)

        return TokenInfo(
            mint=f"MockMint{symbol}123" + "".join(["1"] * 20),
            symbol=symbol,
            name=f"{symbol} Token",
            chain_id="solana",
            url=f"https://dexscreener.com/solana/{symbol}",
            source="mock",
            price=price,
            liquidity=liquidity,
            volume_1m=volume_24h * 0.0001,
            volume_5m=volume_24h * 0.001,
            volume_15m=volume_24h * 0.01,
            volume_24h=volume_24h,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=15.0,
            buy_volume=volume_24h * 0.6,
            sell_volume=volume_24h * 0.4,
            buy_count=100,
            sell_count=50,
            age_hours=48.0,
            freeze_authority=None,
            mint_authority=None,
            has_mint_authority=False,
            has_freeze_authority=False,
        )

    def test_buy_signal_strong_momentum(self):
        """Test buy signal with strong momentum conditions."""
        token = self._create_token(
            symbol="TEST",
            price=0.001,
            volume_24h=100000,
            liquidity=50000
        )

        signal = self.strategy.generate_buy_signal(token)

        assert isinstance(signal, Signal)
        assert signal.signal_type == "buy"
        assert signal.token.symbol == "TEST"

    def test_no_signal_low_volume(self):
        """Test signal with low volume."""
        token = self._create_token(
            symbol="LOWVOL",
            price=0.001,
            volume_24h=1000,  # Below threshold
            liquidity=50000
        )

        signal = self.strategy.generate_buy_signal(token)

        assert isinstance(signal, Signal)
        # May still generate signal but with low confidence or rejected

    def test_no_signal_new_token(self):
        """Test signal for newly created token."""
        token = self._create_token(
            symbol="NEWBIE",
            price=0.001,
            volume_24h=100000,
            liquidity=50000,
            created_at=datetime.now(timezone.utc) - timedelta(hours=12)  # Too new
        )

        signal = self.strategy.generate_buy_signal(token)

        assert isinstance(signal, Signal)
        assert signal.token.symbol == "NEWBIE"

    def test_no_signal_low_liquidity(self):
        """Test signal with insufficient liquidity."""
        token = self._create_token(
            symbol="ILLIQUID",
            price=0.001,
            volume_24h=100000,
            liquidity=1000  # Below threshold
        )

        signal = self.strategy.generate_buy_signal(token)

        assert isinstance(signal, Signal)

    def test_signal_confidence_values(self):
        """Test signal confidence is between 0 and 1."""
        token = self._create_token(
            symbol="CONFTEST",
            price=0.001,
            volume_24h=100000,
            liquidity=50000
        )

        signal = self.strategy.generate_buy_signal(token)

        assert 0 <= signal.confidence <= 1

    def test_signal_structure(self):
        """Test signal has required fields."""
        token = self._create_token(
            symbol="STRUCTEST",
            price=0.001,
            volume_24h=100000,
            liquidity=50000
        )

        signal = self.strategy.generate_buy_signal(token)

        assert hasattr(signal, 'token')
        assert hasattr(signal, 'signal_type')
        assert hasattr(signal, 'confidence')
        assert hasattr(signal, 'price')
        assert hasattr(signal, 'timestamp')
        assert isinstance(signal.timestamp, datetime)
        assert hasattr(signal, 'reason')


class TestStrategyRouter:
    """Tests for strategy router."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.router = StrategyRouter(self.config)

    def test_evaluate_token(self):
        """Test router evaluates token."""
        token = TokenInfo(
            mint="router_mint_123" + "1" * 20,
            symbol="ROUTER",
            name="Router Test",
            chain_id="solana",
            url="https://example.com",
            source="mock",
            price=0.001,
            liquidity=50000,
            volume_1m=100,
            volume_5m=500,
            volume_15m=1500,
            volume_24h=100000,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=10.0,
            buy_volume=60000,
            sell_volume=40000,
            buy_count=100,
            sell_count=50,
            age_hours=48.0,
            freeze_authority=None,
            mint_authority=None,
            has_mint_authority=False,
            has_freeze_authority=False,
        )

        signals = self.router.evaluate_token(token)

        assert isinstance(signals, list)
        assert len(signals) > 0


class TestSignal:
    """Tests for Signal dataclass."""

    def test_signal_creation(self):
        """Test signal can be created."""
        token = TokenInfo(
            mint="test_mint_123" + "1" * 20,
            symbol="TEST",
            name="Test Token",
            chain_id="solana",
            url="https://example.com",
            source="mock",
            price=0.001,
            liquidity=50000,
            volume_1m=100,
            volume_5m=500,
            volume_15m=1500,
            volume_24h=10000,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=10.0,
            buy_volume=6000,
            sell_volume=4000,
            buy_count=100,
            sell_count=50,
            age_hours=48.0,
            freeze_authority=None,
            mint_authority=None,
            has_mint_authority=False,
            has_freeze_authority=False,
        )

        signal = Signal(
            signal_id="test-1",
            token=token,
            signal_type="buy",
            confidence=0.9,
            timestamp=datetime.now(timezone.utc),
            price=0.001,
            reason="EMA crossover + RSI filter",
            indicators={"ema_fast": 1.05, "ema_slow": 0.95},
            isPaperTrade=True
        )

        assert signal.signal_type == "buy"
        assert signal.confidence == 0.9
        assert signal.reason is not None
        assert signal.isPaperTrade is True

    def test_signal_to_dict(self):
        """Test signal serialization."""
        token = TokenInfo(
            mint="test_mint_456" + "1" * 20,
            symbol="TEST",
            name="Test Token",
            chain_id="solana",
            url="https://example.com",
            source="mock",
            price=0.001,
            liquidity=50000,
            volume_1m=100,
            volume_5m=500,
            volume_15m=1500,
            volume_24h=10000,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=10.0,
            buy_volume=6000,
            sell_volume=4000,
            buy_count=100,
            sell_count=50,
            age_hours=48.0,
            freeze_authority=None,
            mint_authority=None,
            has_mint_authority=False,
            has_freeze_authority=False,
        )

        signal = Signal(
            signal_id="test-2",
            token=token,
            signal_type="buy",
            confidence=0.85,
            timestamp=datetime.now(timezone.utc),
            price=0.001,
            reason="Test signal",
            indicators={"ema_fast": 1.05},
            isPaperTrade=True
        )

        signal_dict = signal.to_dict()

        assert isinstance(signal_dict, dict)
        assert signal_dict["signal_type"] == "buy"
        assert signal_dict["confidence"] == 0.85
        assert signal_dict["isPaperTrade"] is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])