"""SQLite database operations for the trading bot."""
import sqlite3
import json
from pathlib import Path
from contextlib import contextmanager
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
import uuid

from database.models import TokenInfo, Trade, Position, AccountBalance, TradingStats, Signal, TradeType
from config.settings import settings


# Default database path (can be overridden by config)
DATABASE_PATH = Path(__file__).parent.parent / "data" / "trading.db"
DATABASE_PATH.parent.mkdir(exist_ok=True)

# Allow override for testing
_db_override: Optional[str] = None
# Persistent connection for in-memory database
_mem_db_conn: Optional[sqlite3.Connection] = None


def set_db_path(path: str) -> None:
    """Set database path override (for testing)."""
    global _db_override, _mem_db_conn
    _db_override = path
    # Close existing persistent connection if any
    if _mem_db_conn:
        _mem_db_conn.close()
        _mem_db_conn = None


def get_db_connection() -> sqlite3.Connection:
    """Get a database connection with row factory."""
    global _mem_db_conn
    if _db_override:
        # Use persistent in-memory database for testing (allows multiple connections)
        if _db_override == ":memory:":
            if _mem_db_conn is None:
                _mem_db_conn = sqlite3.connect("file:memdb?mode=memory&cache=shared", uri=True)
                _mem_db_conn.row_factory = sqlite3.Row
            return _mem_db_conn
        else:
            conn = sqlite3.connect(_db_override)
            conn.row_factory = sqlite3.Row
            return conn
    else:
        # Use settings if available, otherwise default path
        db_path = getattr(settings, 'DATABASE_PATH', str(DATABASE_PATH))
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn


@contextmanager
def get_db():
    """Context manager for database sessions."""
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize database with default tables."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Tokens table - current token data
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tokens (
            mint TEXT PRIMARY KEY,
            symbol TEXT NOT NULL,
            name TEXT,
            chain_id TEXT DEFAULT 'solana',
            url TEXT,
            source TEXT DEFAULT 'mock',
            price REAL,
            liquidity REAL,
            volume_1m REAL,
            volume_5m REAL,
            volume_15m REAL,
            volume_24h REAL,
            price_change_1m REAL,
            price_change_5m REAL,
            price_change_24h REAL,
            buy_volume REAL,
            sell_volume REAL,
            buy_count INTEGER,
            sell_count INTEGER,
            age_hours REAL,
            freeze_authority TEXT,
            mint_authority TEXT,
            has_mint_authority BOOLEAN,
            has_freeze_authority BOOLEAN,
            last_updated TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Trades table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            trade_id TEXT PRIMARY KEY,
            token_mint TEXT NOT NULL,
            token_symbol TEXT NOT NULL,
            trade_type TEXT NOT NULL,
            price REAL NOT NULL,
            quantity REAL NOT NULL,
            value_usd REAL NOT NULL,
            fees_usd REAL DEFAULT 0,
            slippage_usd REAL DEFAULT 0,
            timestamp TEXT NOT NULL,
            order_id TEXT,
            note TEXT,
            isPaperTrade BOOLEAN DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (token_mint) REFERENCES tokens(mint)
        )
    """)

    # Positions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS positions (
            id TEXT PRIMARY KEY,
            token_mint TEXT NOT NULL,
            entry_price REAL NOT NULL,
            quantity REAL NOT NULL,
            stop_loss REAL NOT NULL,
            take_profit REAL NOT NULL,
            trailing_stop REAL DEFAULT 0,
            current_stop_loss REAL DEFAULT 0,
            max_price_since_entry REAL DEFAULT 0,
            entry_time TEXT NOT NULL,
            order_id TEXT,
            isPaperTrade BOOLEAN DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (token_mint) REFERENCES tokens(mint)
        )
    """)

    # Account balance table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS account_balance (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            sol REAL DEFAULT 0,
            usdc REAL DEFAULT 0,
            cash REAL DEFAULT 0,
            last_updated TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Trading stats table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trading_stats (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            total_trades INTEGER DEFAULT 0,
            winning_trades INTEGER DEFAULT 0,
            losing_trades INTEGER DEFAULT 0,
            total_profit REAL DEFAULT 0,
            total_loss REAL DEFAULT 0,
            max_drawdown REAL DEFAULT 0,
            win_rate REAL DEFAULT 0,
            profit_factor REAL DEFAULT 0,
            sharpe_ratio REAL DEFAULT 0,
            avg_win REAL DEFAULT 0,
            avg_loss REAL DEFAULT 0,
            fees_paid REAL DEFAULT 0,
            slippage_paid REAL DEFAULT 0,
            last_updated TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Signals table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            signal_id TEXT PRIMARY KEY,
            token_mint TEXT NOT NULL,
            signal_type TEXT NOT NULL,
            confidence REAL NOT NULL,
            price REAL NOT NULL,
            reason TEXT,
            indicators TEXT,
            isPaperTrade BOOLEAN DEFAULT 1,
            timestamp TEXT NOT NULL,
            rejected BOOLEAN DEFAULT 0,
            rejection_reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (token_mint) REFERENCES tokens(mint)
        )
    """)

    # Configuration table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            description TEXT
        )
    """)

    # Signatures already inspected by the KOL wallet tracker
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS kol_seen_signatures (
            signature TEXT PRIMARY KEY,
            wallet TEXT NOT NULL,
            mint TEXT,
            seen_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Create triggers for auto-updating timestamps
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS update_tokens_timestamp
        AFTER UPDATE ON tokens
        BEGIN
            UPDATE tokens SET last_updated = CURRENT_TIMESTAMP WHERE mint = NEW.mint;
        END
    """)

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


# ============ Token Operations ============

def save_token(token: TokenInfo) -> None:
    """Save or update token data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO tokens
        (mint, symbol, name, chain_id, url, source, price, liquidity,
         volume_1m, volume_5m, volume_15m, volume_24h,
         price_change_1m, price_change_5m, price_change_24h,
         buy_volume, sell_volume, buy_count, sell_count,
         age_hours, freeze_authority, mint_authority, has_mint_authority, has_freeze_authority)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        token.mint, token.symbol, token.name, token.chain_id, token.url, token.source,
        token.price, token.liquidity,
        token.volume_1m, token.volume_5m, token.volume_15m, token.volume_24h,
        token.price_change_1m, token.price_change_5m, token.price_change_24h,
        token.buy_volume, token.sell_volume, token.buy_count, token.sell_count,
        token.age_hours, token.freeze_authority, token.mint_authority,
        token.has_mint_authority, token.has_freeze_authority
    ))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def get_token(mint: str) -> Optional[TokenInfo]:
    """Get token by mint address."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM tokens WHERE mint = ?", (mint,))
    row = cursor.fetchone()
    if _db_override != ":memory:":
        conn.close()

    if row:
        return TokenInfo.from_dict(dict(row))
    return None


def get_all_tokens() -> List[TokenInfo]:
    """Get all tokens."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM tokens")
    rows = cursor.fetchall()
    if _db_override != ":memory:":
        conn.close()

    return [TokenInfo.from_dict(dict(row)) for row in rows]


# ============ Trade Operations ============

def save_trade(trade: Trade) -> None:
    """Save a trade record."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO trades
        (trade_id, token_mint, token_symbol, trade_type, price, quantity, value_usd,
         fees_usd, slippage_usd, timestamp, order_id, note, isPaperTrade)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        trade.trade_id,
        trade.token.mint if isinstance(trade.token, TokenInfo) else trade.token.get("mint", ""),
        trade.token.symbol if isinstance(trade.token, TokenInfo) else trade.token.get("symbol", ""),
        trade.trade_type.value,
        trade.price,
        trade.quantity,
        trade.value_usd,
        trade.fees_usd,
        trade.slippage_usd,
        trade.timestamp.isoformat(),
        trade.order_id,
        trade.note,
        trade.isPaperTrade
    ))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def get_trades(limit: int = 100) -> List[Trade]:
    """Get recent trades."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trades ORDER BY timestamp DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    if _db_override != ":memory:":
        conn.close()

    trades = []
    for row in rows:
        d = dict(row)
        token_data = get_token(d["token_mint"])
        # Handle field mapping from DB to Trade model
        d["token"] = token_data.to_dict() if token_data else {"mint": d["token_mint"], "symbol": d["token_symbol"]}
        d["trade_type"] = TradeType(d["trade_type"])
        d["timestamp"] = datetime.fromisoformat(d["timestamp"])

        # Remove DB-specific fields that aren't in Trade dataclass
        if "token_mint" in d: del d["token_mint"]
        if "token_symbol" in d: del d["token_symbol"]
        if "created_at" in d: del d["created_at"]

        trades.append(Trade(**d))

    return trades


# ============ Position Operations ============

def open_position(token: TokenInfo, entry_price: float, quantity: float,
                  stop_loss: float, take_profit: float,
                  trailing_stop: float = 0.0) -> Position:
    """Open a new position."""
    position = Position(
        token=token,
        entry_price=entry_price,
        quantity=quantity,
        entry_time=datetime.now(timezone.utc),
        stop_loss=stop_loss,
        take_profit=take_profit,
        trailing_stop=trailing_stop,
        current_stop_loss=stop_loss,
        isPaperTrade=True
    )
    position.id = str(uuid.uuid4())

    conn = get_db_connection()
    cursor = conn.cursor()

    # Save token data first (so it can be retrieved later for position equity calculation)
    cursor.execute("""
        INSERT OR REPLACE INTO tokens
        (mint, symbol, name, chain_id, url, source, price, liquidity,
         volume_1m, volume_5m, volume_15m, volume_24h,
         price_change_1m, price_change_5m, price_change_24h,
         buy_volume, sell_volume, buy_count, sell_count,
         age_hours, freeze_authority, mint_authority, has_mint_authority, has_freeze_authority)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        token.mint, token.symbol, token.name, token.chain_id, token.url, token.source,
        token.price, token.liquidity,
        token.volume_1m, token.volume_5m, token.volume_15m, token.volume_24h,
        token.price_change_1m, token.price_change_5m, token.price_change_24h,
        token.buy_volume, token.sell_volume, token.buy_count, token.sell_count,
        token.age_hours, token.freeze_authority, token.mint_authority,
        token.has_mint_authority, token.has_freeze_authority
    ))

    cursor.execute("""
        INSERT INTO positions
        (id, token_mint, entry_price, quantity, stop_loss, take_profit,
         trailing_stop, current_stop_loss, max_price_since_entry, entry_time, isPaperTrade)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        position.id, token.mint, entry_price, quantity, stop_loss, take_profit,
        trailing_stop, stop_loss, entry_price, position.entry_time.isoformat(), True
    ))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()

    return position


def update_position_max_price(position_id: str, current_price: float) -> None:
    """Update the max price since entry for trailing stop calculation."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE positions
        SET max_price_since_entry = ?
        WHERE id = ?
    """, (current_price, position_id))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def get_open_positions() -> List[Position]:
    """Get all open positions."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM positions")
    rows = cursor.fetchall()
    if _db_override != ":memory:":
        conn.close()

    positions = []
    for row in rows:
        d = dict(row)
        token_data = get_token(d["token_mint"])
        if token_data:
            d["token"] = token_data
        else:
            # Create a minimal TokenInfo for positions where token data is missing
            d["token"] = TokenInfo(
                mint=d["token_mint"],
                symbol="UNKNOWN",
                name="Unknown Token",
                price=0.0
            )
        d["entry_time"] = datetime.fromisoformat(d["entry_time"])

        # Remove DB-specific fields
        if "token_mint" in d: del d["token_mint"]
        if "created_at" in d: del d["created_at"]

        positions.append(Position(**d))

    return positions


def close_position(position_id: str) -> None:
    """Close a position by deleting it."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM positions WHERE id = ?", (position_id,))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


# ============ KOL Tracking Operations ============

def is_kol_signature_seen(signature: str) -> bool:
    """Check if a KOL wallet transaction was already inspected."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT 1 FROM kol_seen_signatures WHERE signature = ?", (signature,))
    row = cursor.fetchone()
    if _db_override != ":memory:":
        conn.close()

    return row is not None


def save_kol_signature(signature: str, wallet: str, mint: Optional[str] = None) -> None:
    """Remember a KOL wallet transaction so it is not parsed twice."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR IGNORE INTO kol_seen_signatures (signature, wallet, mint)
        VALUES (?, ?, ?)
    """, (signature, wallet, mint))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


# ============ Account Balance Operations ============

def get_balance() -> AccountBalance:
    """Get current account balance."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM account_balance WHERE id = 1")
    row = cursor.fetchone()
    if _db_override != ":memory:":
        conn.close()

    if row:
        return AccountBalance(
            sol=row["sol"],
            usdc=row["usdc"],
            cash=row["cash"]
        )
    return AccountBalance()


def update_balance(sols: float = 0, usdc: float = 0, cash_delta: float = 0) -> None:
    """Update account balance (delta-based)."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get current balance
    cursor.execute("SELECT sol, usdc, cash FROM account_balance WHERE id = 1")
    row = cursor.fetchone()

    if row:
        new_sol = row["sol"] + sols
        new_usdc = row["usdc"] + usdc
        new_cash = row["cash"] + cash_delta

        cursor.execute("""
            UPDATE account_balance
            SET sol = ?, usdc = ?, cash = ?, last_updated = CURRENT_TIMESTAMP
            WHERE id = 1
        """, (new_sol, new_usdc, new_cash))
    else:
        cursor.execute("""
            INSERT INTO account_balance (sol, usdc, cash, id)
            VALUES (?, ?, ?, 1)
        """, (sols, usdc, cash_delta))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def reset_balance(sol: float = 0.0, usdc: float = 0.0, cash: float = 0.0) -> None:
    """Reset account balance to specific values (useful for paper trading initialization)."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO account_balance (id, sol, usdc, cash, last_updated)
        VALUES (1, ?, ?, ?, CURRENT_TIMESTAMP)
    """, (sol, usdc, cash))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


# ============ Stats Operations ============

def update_stats(trade: Trade) -> None:
    """Update trading statistics after a trade."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get current stats
    cursor.execute("SELECT * FROM trading_stats WHERE id = 1")
    row = cursor.fetchone()

    if row:
        stats = dict(row)
        stats["total_trades"] += 1

        profit = trade.value_usd - trade.fees_usd - trade.slippage_usd
        if profit > 0:
            stats["winning_trades"] += 1
            stats["total_profit"] += profit
            stats["avg_win"] = stats["total_profit"] / stats["winning_trades"]
        else:
            stats["losing_trades"] += 1
            stats["total_loss"] += abs(profit)
            stats["avg_loss"] = stats["total_loss"] / stats["losing_trades"]

        stats["fees_paid"] += trade.fees_usd
        stats["slippage_paid"] += trade.slippage_usd

        # Calculate derived metrics
        stats["win_rate"] = stats["winning_trades"] / stats["total_trades"] if stats["total_trades"] > 0 else 0
        stats["profit_factor"] = stats["total_profit"] / stats["total_loss"] if stats["total_loss"] > 0 else 0

        cursor.execute("""
            UPDATE trading_stats
            SET total_trades = ?, winning_trades = ?, losing_trades = ?,
                total_profit = ?, total_loss = ?, win_rate = ?, profit_factor = ?,
                avg_win = ?, avg_loss = ?, fees_paid = ?, slippage_paid = ?, last_updated = CURRENT_TIMESTAMP
            WHERE id = 1
        """, (
            stats["total_trades"], stats["winning_trades"], stats["losing_trades"],
            stats["total_profit"], stats["total_loss"], stats["win_rate"], stats["profit_factor"],
            stats["avg_win"], stats["avg_loss"], stats["fees_paid"], stats["slippage_paid"]
        ))
    else:
        profit = trade.value_usd - trade.fees_usd - trade.slippage_usd
        is_win = profit > 0

        cursor.execute("""
            INSERT INTO trading_stats
            (total_trades, winning_trades, losing_trades, total_profit, total_loss,
             win_rate, profit_factor, avg_win, avg_loss, fees_paid, slippage_paid)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            1, 1 if is_win else 0, 0 if is_win else 1,
            max(0, profit), max(0, -profit),
            1.0 if is_win else 0.0,
            max(0, profit) / max(0, -profit) if not is_win else 0,
            max(0, profit), max(0, -profit),
            trade.fees_usd, trade.slippage_usd
        ))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def get_stats() -> TradingStats:
    """Get trading statistics."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM trading_stats WHERE id = 1")
    row = cursor.fetchone()
    if _db_override != ":memory:":
        conn.close()

    if row:
        return TradingStats(**dict(row))
    return TradingStats()


# ============ Signal Operations ============

def save_signal(signal: Signal) -> None:
    """Save a trading signal."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO signals
        (signal_id, token_mint, signal_type, confidence, price, reason, indicators,
         isPaperTrade, timestamp, rejected, rejection_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        signal.signal_id,
        signal.token.mint if isinstance(signal.token, TokenInfo) else signal.token.get("mint", ""),
        signal.signal_type,
        signal.confidence,
        signal.price,
        signal.reason,
        json.dumps(signal.indicators),
        signal.isPaperTrade,
        signal.timestamp.isoformat(),
        False,  # rejected default
        ""  # rejection_reason default
    ))

    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def get_recent_signals(limit: int = 100) -> List[Signal]:
    """Get recent signals."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM signals ORDER BY timestamp DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    if _db_override != ":memory:":
        conn.close()

    signals = []
    for row in rows:
        d = dict(row)
        token_data = get_token(d["token_mint"])
        d["token"] = token_data.to_dict() if token_data else {"mint": d["token_mint"]}
        d["timestamp"] = datetime.fromisoformat(d["timestamp"])
        d["indicators"] = json.loads(d["indicators"]) if d["indicators"] else {}

        # Remove DB-specific fields
        if "token_mint" in d: del d["token_mint"]
        if "created_at" in d: del d["created_at"]

        signals.append(Signal(**d))

    return signals


# ============ Clear Operations ============

def clear_trades() -> None:
    """Clear all trades from the database (for demo/reset)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM trades")
    cursor.execute("DELETE FROM positions")
    conn.commit()
    if _db_override != ":memory:":
        conn.close()


def clear_all_trading_data() -> None:
    """Clear all trading data (trades, positions, signals, stats) for a fresh start."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM trades")
    cursor.execute("DELETE FROM positions")
    cursor.execute("DELETE FROM signals")

    # Reset stats
    cursor.execute("""
        INSERT OR REPLACE INTO trading_stats
        (id, total_trades, winning_trades, losing_trades, total_profit, total_loss,
         win_rate, profit_factor, avg_win, avg_loss, fees_paid, slippage_paid)
        VALUES (1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    """)

    conn.commit()
    if _db_override != ":memory:":
        conn.close()