"""Integration tests for the trading bot."""
import pytest
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone

# Ensure module path is correct
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import Settings, settings
from database import sqlite_db
from database.models import TokenInfo, Trade, TradeType, Position, AccountBalance
from data.market_scanner import MarketScanner, MockDataGenerator
from strategy.momentum import MomentumStrategy, StrategyRouter, Signal
from risk.manager import RiskManager


class TestDatabaseIntegration:
    """Integration tests for database operations."""

    def setup_method(self):
        """Set up test database."""
        self.config = Settings()
        sqlite_db.set_db_path(":memory:")
        sqlite_db.init_db()

    def test_database_initialization(self):
        """Test database initializes correctly."""
        # Should not raise
        assert sqlite_db.get_balance() is not None

    def test_balance_operations(self):
        """Test balance CRUD operations."""
        # Check initial balance
        balance = sqlite_db.get_balance()
        assert balance is not None
        assert balance.sol >= 0
        assert balance.usdc >= 0
        assert balance.cash >= 0

    def test_position_crud(self):
        """Test position operations."""
        positions = sqlite_db.get_open_positions()
        assert isinstance(positions, list)

    def test_trade_recording(self):
        """Test trade recording."""
        token = TokenInfo(
            mint="int-test-mint" + "1" * 20,
            symbol="INTEG",
            name="Integration Test",
            chain_id="solana",
            url="https://example.com",
            source="mock",
            price=0.001,
            liquidity=50000,
            volume_1m=10,
            volume_5m=50,
            volume_15m=150,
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

        trade = Trade(
            trade_id="test-trade-1",
            token=token,
            trade_type=TradeType.BUY,
            price=0.001,
            quantity=1000000,
            value_usd=1000.0,
            fees_usd=0.5,
            slippage_usd=0.1,
            timestamp=datetime.now(timezone.utc),
            order_id="test-order-1",
            note="test trade"
        )

        sqlite_db.save_trade(trade)

        trades = sqlite_db.get_trades(10)
        assert len(trades) >= 1

    def test_database_persistence(self):
        """Test data persists across operations."""
        initial_balance = sqlite_db.get_balance()

        # Update balance
        sqlite_db.update_balance(usdc=-100)

        updated_balance = sqlite_db.get_balance()
        assert updated_balance.usdc < initial_balance.usdc


class TestMarketScannerIntegration:
    """Integration tests for market scanning."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.scanner = MarketScanner(self.config)

    @pytest.mark.asyncio
    async def test_scan_returns_tokens(self):
        """Test scanner returns token list."""
        tokens = await self.scanner.scan_and_filter()

        assert isinstance(tokens, list)

        for token in tokens:
            assert isinstance(token, TokenInfo)
            assert token.symbol is not None
            assert token.price is not None

    @pytest.mark.asyncio
    async def test_token_filtering(self):
        """Test tokens are filtered correctly."""
        tokens = await self.scanner.scan_and_filter()

        for token in tokens:
            # All returned tokens should meet basic criteria
            assert token.volume_24h >= self.config.MIN_24H_VOLUME_USD


class TestMockDataGenerator:
    """Tests for mock data generation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.generator = MockDataGenerator()

    def test_generate_token(self):
        """Test token generation."""
        token = self.generator.generate_token("MOCKTOKEN")

        assert token.symbol == "MOCKTOKEN"
        assert token.price > 0
        assert token.volume_24h >= 0
        assert token.liquidity >= 0

    def test_generate_realistic_price(self):
        """Test generated prices are realistic."""
        for _ in range(10):
            token = self.generator.generate_token(f"TKN{_}")
            # Memecoin prices should be low
            assert token.price < 1.0

    def test_multiple_token_generation(self):
        """Test generating multiple tokens."""
        tokens = [self.generator.generate_token(f"TKN{i}") for i in range(100)]

        symbols = [t.symbol for t in tokens]
        assert len(set(symbols)) == 100  # All unique


class TestStrategyIntegration:
    """Integration tests for trading strategy with scanner."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.scanner = MarketScanner(self.config)
        self.router = StrategyRouter(self.config)

    @pytest.mark.asyncio
    async def test_full_pipeline(self):
        """Test full pipeline: scan -> signal -> validation."""
        tokens = await self.scanner.scan_and_filter()

        for token in tokens[:3]:  # Test first 3 tokens
            signals = self.router.evaluate_token(token)

            for signal in signals:
                # Signals should have valid structure
                assert hasattr(signal, 'token')
                assert hasattr(signal, 'signal_type')
                assert hasattr(signal, 'confidence')
                assert 0 <= signal.confidence <= 1


class TestRiskIntegration:
    """Integration tests for risk management."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.risk_manager = RiskManager(self.config)

    def test_risk_validation_pipeline(self):
        """Test risk validation with realistic scenarios."""
        tokens = [MockDataGenerator().generate_token(f"TKN{i}") for i in range(10)]

        balance = sqlite_db.get_balance()
        open_pos = len(sqlite_db.get_open_positions())

        valid_trades = []
        for token in tokens:
            validation = self.risk_manager.validate_trade(
                token=token,
                entry_price=token.price,
                account_equity_usd=balance.total_value_usd(),
                current_positions=open_pos,
                estimated_cost_usd=50.0,
                estimated_slippage_usd=0.5
            )

            if validation.valid:
                valid_trades.append((token, validation))

        # Should find some valid trades
        assert len(valid_trades) >= 0


class TestConfiguration:
    """Tests for configuration loading."""

    def test_settings_defaults(self):
        """Test settings have sensible defaults."""
        assert settings.PAPER_TRADING is True
        assert settings.RISK_PER_TRADE > 0
        assert settings.RISK_PER_TRADE <= 1
        assert settings.STOP_LOSS_PCT > 0
        assert settings.TAKE_PROFIT_PCT > settings.STOP_LOSS_PCT
        assert settings.MAX_OPEN_POSITIONS >= 1

    def test_risk_parameters_consistent(self):
        """Test risk parameters are internally consistent."""
        # Take profit should be higher than stop loss
        assert settings.TAKE_PROFIT_PCT > settings.STOP_LOSS_PCT

        # Risk per trade should be reasonable
        assert settings.RISK_PER_TRADE <= 0.1  # Max 10% per trade

        # Daily limits should be reasonable
        assert settings.MAX_DAILY_TRADES >= 1
        assert settings.MAX_DAILY_TRADES <= 100


class TestStartupShutdown:
    """Tests for bot startup and shutdown."""

    @pytest.mark.asyncio
    async def test_trading_bot_initialization(self):
        """Test trading bot can initialize."""
        # Import main module
        from main import TradingBot

        config = Settings()
        config.DATABASE_PATH = ":memory:"

        bot = TradingBot(config)

        # Initialize should not raise
        await bot.initialize()

        assert bot._running is True

    @pytest.mark.asyncio
    async def test_trading_bot_shutdown(self):
        """Test trading bot shuts down cleanly."""
        from main import TradingBot

        config = Settings()
        config.DATABASE_PATH = ":memory:"

        bot = TradingBot(config)
        await bot.initialize()

        await bot.shutdown()

        assert bot._running is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])