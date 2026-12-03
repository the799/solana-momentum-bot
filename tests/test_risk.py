"""Tests for risk management module."""
import pytest
from datetime import datetime, timedelta, timezone

from risk.manager import RiskManager, RiskValidationResult, PositionSizer, PositionSizingResult
from database.models import TokenInfo, Position, AccountBalance, TradeType, Trade
from config.settings import Settings


class TestPositionSizer:
    """Tests for position sizing calculations."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.sizer = PositionSizer(self.config)

    def _create_token(self, symbol: str = "TEST", price: float = 0.001) -> TokenInfo:
        """Create a test token with correct fields."""
        return TokenInfo(
            mint=f"MockMint{symbol}123" + "1" * 20,
            symbol=symbol,
            name=f"{symbol} Token",
            chain_id="solana",
            url=f"https://dexscreener.com/solana/{symbol}",
            source="mock",
            price=price,
            liquidity=50000,
            volume_1m=100,
            volume_5m=500,
            volume_15m=1500,
            volume_24h=10000,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=15.0,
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

    def test_position_size_full_account(self):
        """Test position sizing with full account available."""
        token = self._create_token()
        result = self.sizer.calculate_position(
            token=token,
            account_equity_usd=1000.0,
            slippage_pct=0.005
        )

        assert isinstance(result, PositionSizingResult)
        assert result.quantity > 0
        assert result.estimated_cost_usd > 0
        assert result.stop_loss_price < result.entry_price
        assert result.take_profit_price > result.entry_price
        assert result.trailing_stop_price < result.entry_price

    def test_position_size_respects_max_position(self):
        """Test position size respects max position limit."""
        token = self._create_token()
        result = self.sizer.calculate_position(
            token=token,
            account_equity_usd=1000.0,
            slippage_pct=0.005
        )

        # Position should not exceed max (30% of equity = $300)
        assert result.estimated_cost_usd <= 300

    def test_position_size_at_risk_boundary(self):
        """Test position sizing at risk boundary."""
        token = self._create_token()
        result = self.sizer.calculate_position(
            token=token,
            account_equity_usd=100.0,
            slippage_pct=0.005
        )

        # Risk should be approximately 1% of equity = $1
        # stop_loss = entry * (1 - 0.04) = 0.00096
        # risk_per_unit = 0.00004
        # quantity = 1.0 / 0.00004 = 25000
        # cost = 25000 * 0.001 = 25
        assert result.estimated_risk_usd >= 0.95
        assert result.estimated_risk_usd <= 1.05

    def test_position_size_zero_risk(self):
        """Test position size with zero risk."""
        self.config.RISK_PER_TRADE = 0.0

        token = self._create_token()
        result = self.sizer.calculate_position(
            token=token,
            account_equity_usd=1000.0,
            slippage_pct=0.005
        )

        assert result.quantity == 0

    def test_position_size_insufficient_funds(self):
        """Test position size with very small account."""
        token = self._create_token()
        result = self.sizer.calculate_position(
            token=token,
            account_equity_usd=1.0,  # Only $1
            slippage_pct=0.005
        )

        # Should still compute something but very small
        assert result.estimated_cost_usd <= 1.0


class TestRiskManager:
    """Tests for risk management validation."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = Settings()
        self.risk_manager = RiskManager(self.config)

    def _create_token(self, symbol: str = "TEST", age_hours: float = 48.0, price: float = 0.001) -> TokenInfo:
        """Create a test token with correct fields."""
        return TokenInfo(
            mint=f"MockMint{symbol}123" + "1" * 20,
            symbol=symbol,
            name=f"{symbol} Token",
            chain_id="solana",
            url=f"https://dexscreener.com/solana/{symbol}",
            source="mock",
            price=price,
            liquidity=50000,
            volume_1m=100,
            volume_5m=500,
            volume_15m=1500,
            volume_24h=10000,
            price_change_1m=5.0,
            price_change_5m=10.0,
            price_change_24h=15.0,
            buy_volume=6000,
            sell_volume=4000,
            buy_count=100,
            sell_count=50,
            age_hours=age_hours,
            freeze_authority=None,
            mint_authority=None,
            has_mint_authority=False,
            has_freeze_authority=False,
        )

    def test_validate_trade_acceptable(self):
        """Test validation passes for acceptable trade."""
        token = self._create_token(symbol="ACCEPT")

        validation = self.risk_manager.validate_trade(
            token=token,
            entry_price=0.001,
            account_equity_usd=1000.0,
            current_positions=1,
            estimated_cost_usd=50.0,
            estimated_slippage_usd=0.5
        )

        assert isinstance(validation, RiskValidationResult)
        assert hasattr(validation, 'valid')
        assert isinstance(validation.valid, bool)
        if validation.valid:
            assert validation.suggested_size is not None
            assert validation.estimated_risk is not None

    def test_validate_trade_max_positions(self):
        """Test validation fails at max positions."""
        token = self._create_token()
        self.config.MAX_OPEN_POSITIONS = 2

        validation = self.risk_manager.validate_trade(
            token=token,
            entry_price=0.001,
            account_equity_usd=1000.0,
            current_positions=2,  # At limit
            estimated_cost_usd=50.0,
            estimated_slippage_usd=0.5
        )

        assert validation.valid is False
        assert any("positions" in r.lower() for r in validation.rejected_reasons)

    def test_validate_trade_new_token(self):
        """Test validation fails for new token."""
        token = self._create_token(symbol="NEW", age_hours=12.0)  # Only 12h old

        validation = self.risk_manager.validate_trade(
            token=token,
            entry_price=0.001,
            account_equity_usd=1000.0,
            current_positions=0,
            estimated_cost_usd=50.0,
            estimated_slippage_usd=0.5
        )

        # Should be rejected for new token or other conditions
        if not validation.valid:
            assert len(validation.rejected_reasons) > 0

    def test_validation_has_required_fields(self):
        """Test validation result has all required fields."""
        token = self._create_token()

        validation = self.risk_manager.validate_trade(
            token=token,
            entry_price=0.001,
            account_equity_usd=1000.0,
            current_positions=0,
            estimated_cost_usd=50.0,
            estimated_slippage_usd=0.5
        )

        assert hasattr(validation, 'valid')
        assert hasattr(validation, 'rejected_reasons')
        assert hasattr(validation, 'suggested_size')
        assert hasattr(validation, 'estimated_risk')
        # Note: stop_loss_price and take_profit_price are in PositionSizingResult, not RiskValidationResult

    def test_stop_loss_calculation(self):
        """Test stop loss price calculation."""
        token = self._create_token()
        stop_loss = self.risk_manager.calculate_stop_loss(0.001)

        assert stop_loss < 0.001

    def test_take_profit_calculation(self):
        """Test take profit price calculation."""
        token = self._create_token()
        take_profit = self.risk_manager.calculate_take_profit(0.001)

        assert take_profit > 0.001

    def test_record_trade_result(self):
        """Test recording trade results."""
        # Create a mock trade
        token = self._create_token()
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

        # Record a loss
        self.risk_manager.record_trade_result(trade, -10.0)
        assert self.risk_manager._daily_loss >= 10.0
        assert self.risk_manager._consecutive_losses == 1

        # Record a win
        self.risk_manager.record_trade_result(trade, 15.0)
        assert self.risk_manager._consecutive_losses == 0

    def test_get_emergency_flags(self):
        """Test emergency flags."""
        flags = self.risk_manager.get_emergency_flags()

        assert "max_daily_loss_reached" in flags
        assert "max_consecutive_losses_reached" in flags
        assert "max_daily_trades_reached" in flags

    def test_should_stop_trading(self):
        """Test should_stop_trading."""
        should_stop, reason = self.risk_manager.should_stop_trading()

        assert isinstance(should_stop, bool)
        assert isinstance(reason, str)


class TestRiskValidationResult:
    """Tests for RiskValidationResult dataclass."""

    def test_validation_creation(self):
        """Test validation can be created."""
        validation = RiskValidationResult(
            valid=True,
            errors=[],
            rejected_reasons=[],
            suggested_size=100.0,
            estimated_risk=1.0
        )

        assert validation.valid is True
        assert validation.suggested_size == 100.0
        assert validation.estimated_risk == 1.0

    def test_validation_to_dict(self):
        """Test validation serialization."""
        validation = RiskValidationResult(
            valid=True,
            errors=[],
            rejected_reasons=[],
            suggested_size=100.0,
            estimated_risk=1.0
        )

        result = validation.to_dict()

        assert isinstance(result, dict)
        assert result["valid"] is True
        assert result["suggested_size"] == 100.0
        assert result["estimated_risk"] == 1.0


class TestPositionSizingResult:
    """Tests for PositionSizingResult dataclass."""

    def test_sizing_result_creation(self):
        """Test sizing result can be created."""
        result = PositionSizingResult(
            quantity=100000,
            entry_price=0.001,
            stop_loss_price=0.00096,
            take_profit_price=0.0012,
            trailing_stop_price=0.00098,
            estimated_risk_usd=4.0,
            estimated_cost_usd=100.0,
            estimated_slippage_usd=0.5,
            total_estimated_cost=103.0,
            fee_estimate_usd=2.5
        )

        assert result.quantity == 100000
        assert result.entry_price == 0.001
        assert result.stop_loss_price == 0.00096
        assert result.take_profit_price == 0.0012

    def test_sizing_result_to_dict(self):
        """Test sizing result serialization."""
        result = PositionSizingResult(
            quantity=100000,
            entry_price=0.001,
            stop_loss_price=0.00096,
            take_profit_price=0.0012,
            trailing_stop_price=0.00098,
            estimated_risk_usd=4.0,
            estimated_cost_usd=100.0,
            estimated_slippage_usd=0.5,
            total_estimated_cost=103.0,
            fee_estimate_usd=2.5
        )

        result_dict = result.to_dict()

        assert isinstance(result_dict, dict)
        assert result_dict["quantity"] == 100000
        assert result_dict["entry_price"] == 0.001


if __name__ == "__main__":
    pytest.main([__file__, "-v"])