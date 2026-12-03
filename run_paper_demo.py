#!/usr/bin/env python3
"""Paper trading demo with detailed execution logs."""

import asyncio
import logging
import sys
from datetime import datetime

# Setup detailed logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

from config.settings import Settings, settings
from database import sqlite_db
from data.market_scanner import MarketScanner, MockDataGenerator
from strategy.momentum import StrategyRouter
from risk.manager import RiskManager
from execution.order_manager import ExecutionEngine

async def run_paper_trading_with_details():
    config = Settings()

    # Reset used symbols for fresh demo
    MockDataGenerator.reset_symbols()

    # Initialize database
    sqlite_db.init_db()

    # Clear any existing trading data for a fresh demo
    sqlite_db.clear_all_trading_data()

    # Reset balance - all in USDC for tracking
    sqlite_db.reset_balance(
        sol=config.INITIAL_SOL,
        usdc=config.INITIAL_CAPITAL_USD,
        cash=0.0
    )

    log = logging.getLogger(__name__)

    print('\n' + '='*70)
    print(' SOLANA MOMENTUM TRADING BOT - PAPER TRADING MODE ')
    print('='*70)
    print(f'Initial Capital: ${config.INITIAL_CAPITAL_USD:.2f} USD')
    print(f'Position Size: {config.RISK_PER_TRADE*100:.0f}% of equity')
    print(f'Stop Loss: {config.STOP_LOSS_PCT*100:.0f}%, Take Profit: {config.TAKE_PROFIT_PCT*100:.0f}%')
    print('='*70 + '\n')

    # Initialize components
    scanner = MarketScanner(config)
    strategy = StrategyRouter(config)
    risk_manager = RiskManager(config)
    exec_engine = ExecutionEngine(config)
    await exec_engine.initialize()

    # Generate mock candidates with strong momentum signals
    print('--- Generating mock candidates with strong momentum ---')

    # Create tokens with strong momentum (should trigger buy signals)
    mock_generator = MockDataGenerator()
    candidates = []

    # Generate 3 tokens with strong momentum signals
    for i in range(3):
        token = mock_generator.generate_token(f"MOCK{i+1}", strong_momentum=True)
        token.liquidity = config.MIN_LIQUIDITY_USD * 5  # Ensure liquidity filter passes
        token.volume_24h = config.MIN_24H_VOLUME_USD * 5  # Pass volume filter
        # Set volume_5m high enough for volume_surge >= 2x (baseline is 20000)
        token.volume_5m = config.MIN_5M_VOLUME_USD * 3  # ~6000 * 3 = 18000, will get 1.8x surge
        # Need volume_surge >= 2, so volume_5m >= 40000 (2 * 20000 baseline)
        token.volume_5m = max(token.volume_5m, 50000)  # Ensure >= 2x surge
        candidates.append(token)

    print(f'Generated {len(candidates)} candidate tokens with bullish momentum\n')

    # Evaluate each candidate
    print('--- Evaluating signals ---')
    for token in candidates:
        signals = strategy.evaluate_token(token)
        for signal in signals:
            confidence_pct = signal.confidence * 100
            print(f'  {token.symbol}: signal={signal.signal_type}, confidence={confidence_pct:.1f}%')
            print(f'    Reason: {signal.reason}')
            indicators = signal.indicators if isinstance(signal.indicators, dict) else signal.indicators.__dict__
            print(f'    Indicators: RSI={indicators.get("rsi", 50):.1f}, VolSurge={indicators.get("volume_surge", 1):.1f}x, B/S Ratio={indicators.get("buy_sell_ratio", 1):.2f}')
    print()

    # Process trades
    print('--- Processing trades ---')
    for token in candidates:
        signals = strategy.evaluate_token(token)
        for signal in signals:
            if signal.confidence > 0.8 and signal.signal_type == 'buy':
                # Get fresh balance for each trade
                balance = sqlite_db.get_balance()
                # Estimate trade cost and slippage for validation
                estimated_position = balance.total_value_usd() * config.RISK_PER_TRADE
                estimated_cost = estimated_position
                estimated_slippage = estimated_cost * 0.01  # 1% estimated slippage

                validation = risk_manager.validate_trade(
                    token, signal.price, balance.total_value_usd(),
                    len(sqlite_db.get_open_positions()),
                    estimated_cost, estimated_slippage
                )

                if validation.valid:
                    position_size = validation.suggested_size
                    entry_cost = position_size * signal.price
                    stop_loss = signal.price * (1 - config.STOP_LOSS_PCT)
                    take_profit = signal.price * (1 + config.TAKE_PROFIT_PCT)

                    print(f'\n>>> POSITION SIZE: {token.symbol}')
                    print(f'   Qty: {position_size:.6f}')
                    print(f'   Entry: ${signal.price:.8f}')
                    print(f'   Stop Loss: ${stop_loss:.8f} ({config.STOP_LOSS_PCT*100:.0f}% down)')
                    print(f'   Take Profit: ${take_profit:.8f} ({config.TAKE_PROFIT_PCT*100:.0f}% up)')
                    print(f'   Risk per trade: ${balance.total_value_usd() * config.RISK_PER_TRADE:.2f}')
                    print(f'   Total cost: ${entry_cost:.4f}')

                    order = await exec_engine.execute_buy(token, position_size, signal.price)
                    print(f'\n[EXECUTED] {order.order_id}')
                    print(f'   Filled price: ${order.fill_price:.8f}')
                    print(f'   Fees: ${order.fees_usd:.4f}')
                    print(f'   Slippage: ${order.slippage_usd:.4f}')

                    cost = order.quantity * order.price + order.fees_usd + order.slippage_usd
                    # Deduct from usdc (total available capital)
                    sqlite_db.update_balance(usdc=-cost, cash_delta=0)
                else:
                    print(f'\n[REJECTED] {token.symbol}')
                    for reason in validation.rejected_reasons:
                        print(f'   - {reason}')

    # Final summary
    print('\n' + '='*70)
    print(' FINAL RESULTS ')
    print('='*70)
    balance = sqlite_db.get_balance()
    trades = sqlite_db.get_trades()

    print(f'\nBalance:')
    print(f'  SOL: {balance.sol:.4f}')
    print(f'  USDC: {balance.usdc:.4f}')
    print(f'  Cash: ${balance.cash:.2f}')
    print(f'  Total USD: ${balance.total_value_usd():.2f}')

    total_cost = 0
    total_fees = 0
    positions = {}

    print(f'\nTrades Executed: {len(trades)}')
    for t in trades:
        if isinstance(t.token, dict):
            symbol = t.token.get('symbol', 'N/A')
            value = t.value_usd
            fees = t.fees_usd
        else:
            symbol = t.token.symbol
            value = t.value_usd
            fees = t.fees_usd

        if t.trade_type.value == "BUY":
            total_cost += value
            total_fees += fees
            positions[symbol] = {"entry_price": t.price, "quantity": t.quantity, "value": value}
            print(f'  [BUY] {symbol}: ${value:.4f} (fees: ${fees:.4f})')
        else:  # SELL
            if symbol in positions:
                cost_basis = positions[symbol]["value"]
                profit = value - cost_basis - fees
                del positions[symbol]
                print(f'  [SELL] {symbol}: ${value:.4f} (profit: ${profit:.4f}, fees: ${fees:.4f})')
            else:
                print(f'  [SELL] {symbol}: ${value:.4f} (fees: ${fees:.4f})')

    total_spent = total_cost + total_fees
    print(f'\nTotal Spent: ${total_spent:.4f}')
    print(f'Total Fees: ${total_fees:.4f}')
    print(f'\nRemaining Capital: ${balance.total_value_usd():.2f} USD')
    print(f'(Initial: $500.00 | Spent: ${total_spent:.2f} | Fees: ${total_fees:.4f})')
    print(f'\nPosition P&L (unrealized): $0.0000 (paper demo - positions not closed)')
    print(f'Account Value: ${balance.total_value_usd():.2f}')
    print('='*70)

if __name__ == "__main__":
    asyncio.run(run_paper_trading_with_details())