#!/usr/bin/env python3
"""Main entry point for the Solana Momentum Trading Bot.

This is a PAPER TRADING ONLY bot by default.
Live trading requires explicit configuration and should be tested thoroughly.

Usage:
    python main.py              # Start with defaults
    python main.py --mode live  # Enable live trading (requires proper configuration)

⚠️ WARNING: Never use real private keys with this software without proper security review.
"""
import argparse
import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import Settings, settings
from database import sqlite_db
from database.models import TokenInfo
from data.market_scanner import MarketScanner, MarketDataClient
from data.kol_tracker import KOLTracker
from strategy.momentum import StrategyRouter, MomentumStrategy
from risk.manager import RiskManager
from execution.order_manager import ExecutionEngine, OrderType
from monitoring.telegram_bot import get_telegram_bot


def setup_logging(config: Settings) -> None:
    """Configure logging."""
    level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)

    # Create log directory if needed
    log_path = Path(config.LOG_FILE)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Configure root logger
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(config.LOG_FILE),
            logging.StreamHandler(sys.stdout),
        ],
    )

    # Set specific log levels
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


class TradingBot:
    """Main trading bot orchestrator."""

    def __init__(self, config: Settings):
        self.config = config
        self.logger = logging.getLogger(__name__)

        self._running = False
        self._main_task: asyncio.Task | None = None
        self._scanner = MarketScanner(config)
        self._strategy = StrategyRouter(config)
        self._risk_manager = RiskManager(config)
        self._execution_engine = ExecutionEngine(config)
        self._telegram_bot = get_telegram_bot(config)

        self._scan_interval = config.SCAN_INTERVAL
        self._last_scan = datetime.now(timezone.utc)

        self._strategy_engine = MomentumStrategy(config)

        # KOL follow strategy: follows a watchlist of Solana wallets
        self._kol_tracker = (
            KOLTracker(config)
            if config.KOL_ENABLED and config.USE_REAL_MARKET_DATA
            else None
        )
        self._kol_market_client = (
            MarketDataClient(use_mock=False, config=config)
            if self._kol_tracker
            else None
        )

    async def initialize(self) -> None:
        """Initialize all components."""
        self.logger.info("Initializing Solana Momentum Bot...")

        # Initialize database
        self.logger.info("Initializing database...")
        sqlite_db.init_db()

        # Initialize balance if empty or invalid (for paper trading)
        balance = sqlite_db.get_balance()
        # Reset if balance is corrupted (negative USDC) or total is <= 0
        if balance.total_value_usd() <= 0 or balance.usdc < 0:
            self.logger.info(f"Resetting balance (usdc={balance.usdc:.2f}). Setting initial balance: {self.config.INITIAL_CAPITAL_USD} USD")
            sqlite_db.reset_balance(
                sol=self.config.INITIAL_SOL,
                usdc=self.config.INITIAL_USDC,
                cash=self.config.INITIAL_CAPITAL_USD - self.config.INITIAL_USDC
            )

        # Initialize execution engine
        self.logger.info("Initializing execution engine...")
        await self._execution_engine.initialize()

        # Reset daily stats
        self._risk_manager._should_check_daily_limits()

        self.logger.info("Initialization complete")
        self._running = True

    async def shutdown(self) -> None:
        """Gracefully shutdown."""
        self.logger.info("Shutting down trading bot...")
        self._running = False

        # A scan can spend a while talking to the RPC/wallet APIs; cancelling
        # the main loop task makes Ctrl+C take effect immediately instead of
        # waiting for the in-flight scan cycle to finish.
        task = self._main_task
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def calculate_equity_with_positions(self) -> float:
        """Calculate total equity including open positions.

        Returns:
            Total equity = cash + value of open positions (at current market price if available, else entry price)
        """
        balance = sqlite_db.get_balance()
        positions = sqlite_db.get_open_positions()

        # Position value at current market price
        positions_value = 0.0
        for pos in positions:
            # Get the token mint from the position's token attribute
            # Token can be a TokenInfo object or a dict (when loaded from DB)
            if isinstance(pos.token, TokenInfo):
                token = pos.token
                token_price = token.price if token.price > 0 else None
            elif isinstance(pos.token, dict):
                # Token was loaded from DB as dict
                mint = pos.token.get('mint')
                if mint:
                    token = sqlite_db.get_token(mint)
                    token_price = token.price if token and token.price > 0 else None
                else:
                    token_price = None
            else:
                token_price = None

            # Use current price if available, otherwise use entry price
            effective_price = token_price if token_price else pos.entry_price
            positions_value += pos.quantity * effective_price

        return balance.total_value_usd(positions_value)

    async def check_position_exits(self) -> None:
        """Check all open positions for exit conditions."""
        positions = sqlite_db.get_open_positions()

        for pos in positions:
            # Get current token price - handle both TokenInfo and dict formats
            token_price = None
            token_symbol = "UNKNOWN"
            mint_address = None

            if isinstance(pos.token, TokenInfo):
                token_price = pos.token.price if pos.token.price > 0 else None
                token_symbol = pos.token.symbol
            elif isinstance(pos.token, dict):
                mint_address = pos.token.get('mint')
                if mint_address:
                    token = sqlite_db.get_token(mint_address)
                    token_price = token.price if token and token.price > 0 else None
                    token_symbol = pos.token.get('symbol', 'UNKNOWN')

            if not token_price:
                continue

            current_price = token_price
            entry_price = pos.entry_price

            # Calculate P&L percentage
            if entry_price > 0:
                pnl_pct = (current_price - entry_price) / entry_price

                # Check stop loss
                if current_price <= pos.stop_loss:
                    self.logger.info(f"[STOP LOSS] {token_symbol}: {pnl_pct*100:.2f}% <= {-self.config.STOP_LOSS_PCT*100:.1f}%")
                    await self.close_position(pos, "stop_loss", current_price, token_symbol)

                # Check take profit
                elif current_price >= pos.take_profit:
                    self.logger.info(f"[TAKE PROFIT] {token_symbol}: {pnl_pct*100:.2f}% >= {self.config.TAKE_PROFIT_PCT*100:.1f}%")
                    await self.close_position(pos, "take_profit", current_price, token_symbol)

                # Update max price for trailing stop
                elif current_price > pos.max_price_since_entry:
                    # Update the position's max price
                    sqlite_db.update_position_max_price(pos.id, current_price)

                    # Check trailing stop
                    trailing_stop_price = current_price * (1 - self.config.TRAILING_STOP_PCT)
                    if current_price <= trailing_stop_price:
                        self.logger.info(f"[TRAILING STOP] {token_symbol}: {pnl_pct*100:.2f}%")
                        await self.close_position(pos, "trailing_stop", current_price, token_symbol)

    async def close_position(self, position, reason: str, current_price: float, token_symbol: str = None) -> None:
        """Close a position and update balance."""
        # Handle both TokenInfo and dict formats for token
        if isinstance(position.token, TokenInfo):
            token = position.token
            symbol = position.token.symbol
        elif isinstance(position.token, dict):
            symbol = position.token.get('symbol', token_symbol or 'UNKNOWN')
            mint = position.token.get('mint', 'UNKNOWN')
            # Try to create TokenInfo from dict, or create minimal one if missing fields
            try:
                if all(k in position.token for k in ['mint', 'symbol', 'name']):
                    token = TokenInfo.from_dict(position.token)
                else:
                    # Create a minimal TokenInfo for the sell order
                    token = TokenInfo(
                        mint=mint,
                        symbol=symbol,
                        name=f"{symbol} Token",
                        price=current_price
                    )
            except Exception:
                # Fallback: create minimal TokenInfo
                token = TokenInfo(
                    mint=mint,
                    symbol=symbol,
                    name=f"{symbol} Token",
                    price=current_price
                )
        else:
            symbol = token_symbol or 'UNKNOWN'
            token = position.token

        self.logger.info(f"Closing position {symbol}: {reason}")

        quantity = position.quantity
        fee_rate = 0.0025  # 0.25% fee
        fees = quantity * current_price * fee_rate

        # Sell the position
        order = await self._execution_engine.execute_sell(
            token, quantity, current_price
        )

        # Calculate P&L
        entry_value = quantity * position.entry_price
        exit_value = quantity * current_price
        pnl = exit_value - entry_value - order.fees_usd - order.slippage_usd

        # Add proceeds to cash (paper trading accounting)
        sqlite_db.update_balance(cash_delta=exit_value - fees)

        # Close position in database
        sqlite_db.close_position(position.id)

        self.logger.info(
            f"[POSITION CLOSED] {symbol} | "
            f"Sell {quantity:.6f} @ ${current_price:.8f} | "
            f"PnL: ${pnl:.4f} (fees: ${order.fees_usd:.4f})"
        )

    async def scan_kol_buys(self) -> dict:
        """Return {mint: [KOLBuyEvent, ...]} for new buys by watched wallets."""
        if not self._kol_tracker:
            return {}

        try:
            return await self._kol_tracker.scan_new_buys()
        except Exception as e:
            self.logger.warning(f"KOL scan failed: {e}")
            return {}

    async def run_paper_trading_cycle(self) -> None:
        """Run a complete paper trading cycle."""
        # 1. Scan for momentum candidates
        candidates = await self._scanner.scan_and_filter()
        self.logger.info(f"Found {len(candidates)} candidate tokens")

        # 1b. Add tokens a watched KOL wallet bought (KOL follow strategy)
        kol_buys = await self.scan_kol_buys()
        if kol_buys:
            open_mints = {
                pos.token.mint
                for pos in sqlite_db.get_open_positions()
                if isinstance(pos.token, TokenInfo)
            }
            candidate_mints = {token.mint for token in candidates}

            for mint, events in kol_buys.items():
                wallets = ", ".join(sorted({event.wallet[:6] + "..." for event in events}))

                if mint in open_mints:
                    self.logger.info(f"[KOL] {mint[:6]}... bought by {wallets} - already holding, skipped")
                    continue
                if mint in candidate_mints:
                    self.logger.info(f"[KOL] {mint[:6]}... bought by {wallets}")
                    continue

                token = await self._kol_market_client.get_token_data(mint)
                if token is None or token.price <= 0:
                    self.logger.info(f"[KOL] {mint[:6]}... bought by {wallets} - no market data, skipped")
                    continue

                self.logger.info(f"[KOL] {token.symbol} bought by {wallets}")
                candidates.append(token)
                candidate_mints.add(mint)

        # 2. Generate signals (momentum + KOL follow)
        for token in candidates:
            signals = self._strategy.evaluate_token(token, kol_buys.get(token.mint))

            for signal in signals:
                # Always show why a candidate did or did not produce a trade,
                # otherwise rejections are silent and look like nothing happened.
                self.logger.info(
                    f"[SIGNAL] {token.symbol} | {signal.signal_type} | "
                    f"confidence={signal.confidence:.2f} | {signal.reason}"
                )

                if signal.confidence > 0.8 and signal.signal_type == "buy":
                    # 3. Check risk limits
                    # Use total equity (cash + open positions at current market value)
                    account_equity = self.calculate_equity_with_positions()
                    balance = sqlite_db.get_balance()
                    estimated_cost = account_equity * self.config.RISK_PER_TRADE
                    estimated_slippage = estimated_cost * 0.01  # 1% estimated slippage
                    validation = self._risk_manager.validate_trade(
                        token, signal.price, account_equity,
                        len(sqlite_db.get_open_positions()),
                        estimated_cost, estimated_slippage
                    )

                    if validation.valid:
                        # Log position sizing details
                        position_size = validation.suggested_size
                        entry_cost = position_size * signal.price
                        stop_loss = signal.price * (1 - self.config.STOP_LOSS_PCT)
                        take_profit = signal.price * (1 + self.config.TAKE_PROFIT_PCT)
                        risk_per_trade = account_equity * self.config.RISK_PER_TRADE

                        self.logger.info(
                            f"[POSITION SIZE] {token.symbol} | "
                            f"Qty: {position_size:.6f} | "
                            f"Entry: ${signal.price:.8f} | "
                            f"Stop Loss: ${stop_loss:.8f} | "
                            f"Take Profit: ${take_profit:.8f} | "
                            f"Risk: ${risk_per_trade:.2f} (${entry_cost:.4f} total)"
                        )

                        # 4. Execute trade
                        # Open position first
                        entry_price = signal.price
                        stop_loss = entry_price * (1 - self.config.STOP_LOSS_PCT)
                        take_profit = entry_price * (1 + self.config.TAKE_PROFIT_PCT)
                        trailing_stop = entry_price * (1 - self.config.TRAILING_STOP_PCT)

                        position = sqlite_db.open_position(
                            token=token,
                            entry_price=entry_price,
                            quantity=validation.suggested_size,
                            stop_loss=stop_loss,
                            take_profit=take_profit,
                            trailing_stop=trailing_stop
                        )

                        order = await self._execution_engine.execute_buy(
                            token, validation.suggested_size, signal.price
                        )

                        # Record result
                        self.logger.info(f"[EXECUTED] Paper trade: {order.order_id}")

                        # Deduct cost from cash (paper trading accounting)
                        cost = order.quantity * order.price + order.fees_usd + order.slippage_usd
                        sqlite_db.update_balance(cash_delta=-cost)

                    else:
                        self.logger.info(
                            f"[TRADE REJECTED] {token.symbol}: "
                            f"{', '.join(validation.rejected_reasons)}"
                        )

    async def run_single_cycle(self) -> None:
        """Run a single trading cycle."""
        try:
            await self.run_paper_trading_cycle()
        except Exception as e:
            self.logger.error(f"Error in trading cycle: {e}", exc_info=True)

    async def start(self) -> None:
        """Start the main trading loop."""
        await self.initialize()

        self.logger.info(f"Starting trading bot in {'PAPER' if self.config.PAPER_TRADING else 'LIVE'} mode")

        self._main_task = asyncio.current_task()
        try:
            await self._run_loop()
        finally:
            self._main_task = None

    async def _run_loop(self) -> None:
        """Inner trading loop, split out so start() can clear the task handle."""
        while self._running:
            try:
                # Check if it's time for a new scan
                now = datetime.now(timezone.utc)
                if (now - self._last_scan).total_seconds() >= self._scan_interval:
                    await self.run_single_cycle()
                    # Check positions for exit conditions after each cycle
                    await self.check_position_exits()
                    self._last_scan = now

                # Check emergency conditions
                should_stop, reason = self._risk_manager.should_stop_trading()
                if should_stop:
                    self.logger.warning(f"Emergency stop: {reason}")
                    await self._execution_engine.emergency_stop()

                # Sleep briefly
                await asyncio.sleep(1)

            except asyncio.CancelledError:
                self._running = False
                raise
            except Exception as e:
                self.logger.error(f"Error in main loop: {e}")
                await asyncio.sleep(5)

    def request_stop(self) -> None:
        """Request to stop the bot."""
        self.logger.info("Stop requested")
        self._running = False


async def run_dashboard():
    """Run the dashboard server."""
    from dashboard.api import app
    import uvicorn

    config = settings

    # uvicorn's reloader requires an import string rather than an app instance
    uvicorn.run(
        "dashboard.api:app",
        host="0.0.0.0",
        port=8000,
        log_level=config.LOG_LEVEL.lower(),
        reload=config.DEBUG,
    )


async def run_trading_bot(config: Settings):
    """Run the trading bot."""
    bot = TradingBot(config)

    # Setup signal handlers
    def handle_signal(signum, frame):
        logging.getLogger(__name__).info(f"Received signal {signum}")
        asyncio.create_task(bot.shutdown())

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    try:
        await bot.start()
    except asyncio.CancelledError:
        pass
    finally:
        logging.getLogger(__name__).info("Trading bot stopped")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Solana Momentum Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py                    # Paper trading mode
    python main.py --mode live        # Live trading mode (requires wallet config)
    python main.py --dashboard        # Run dashboard only
    python main.py --help             # Show help

WARNING: Live trading is disabled by default for safety.
        """
    )

    parser.add_argument(
        "--mode", "-m",
        choices=["paper", "live", "backtest"],
        default="paper",
        help="Trading mode (default: paper)"
    )

    parser.add_argument(
        "--dashboard", "-d",
        action="store_true",
        help="Run dashboard server only"
    )

    parser.add_argument(
        "--scan-interval", "-s",
        type=int,
        default=60,
        help="Scan interval in seconds (default: 60)"
    )

    parser.add_argument(
        "--config", "-c",
        type=str,
        default=None,
        help="Configuration file path"
    )

    parser.add_argument(
        "--trading", "-t",
        action="store_true",
        help="Run the legacy Solana momentum trading bot instead of the dev assistant"
    )

    return parser.parse_args()


def main():
    """Main entry point."""
    # Solana Memecoin Launcher is now the default entry point.
    # Legacy Solana momentum trading bot runs only with --trading.
    if "--trading" not in sys.argv and "-t" not in sys.argv:
        import subprocess
        from pathlib import Path
        launcher_dir = Path(__file__).resolve().parent / "solana_memecoin_launcher"
        subprocess.run([sys.executable, "main.py"] + sys.argv[1:], cwd=str(launcher_dir))
        return

    args = parse_args()

    # Load config if provided
    if args.config:
        from pathlib import Path
        import json
        config_path = Path(args.config)
        if config_path.exists():
            with open(config_path) as f:
                config_data = json.load(f)
                for key, value in config_data.items():
                    setattr(settings, key.upper(), value)

    # Override scan interval from command line
    if args.scan_interval:
        settings.SCAN_INTERVAL = args.scan_interval

    # Set mode
    if args.mode == "live":
        settings.PAPER_TRADING = False
        settings.LIVE_TRADING_ENABLED = True
    elif args.mode == "paper":
        settings.PAPER_TRADING = True
        settings.LIVE_TRADING_ENABLED = False

    if args.dashboard:
        # Run dashboard only
        setup_logging(settings)
        logging.info("Starting dashboard server...")
        asyncio.run(run_dashboard())
    else:
        # Run trading bot
        setup_logging(settings)

        logging.info("=" * 60)
        logging.info("Solana Momentum Trading Bot")
        logging.info(f"Mode: {'PAPER TRADING' if settings.PAPER_TRADING else 'LIVE TRADING'}")
        logging.info(f"Start: {datetime.now(timezone.utc).isoformat()}")
        logging.info("=" * 60)

        if settings.PAPER_TRADING:
            logging.warning("[PAPER TRADING MODE] No real funds at risk")

        if args.mode == "live":
            logging.critical("[LIVE TRADING ENABLED] Review configuration carefully!")

        asyncio.run(run_trading_bot(settings))


if __name__ == "__main__":
    main()