"""Application configuration using environment variables."""
import os
from functools import lru_cache
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # Application Settings
    APP_ENV: str = Field(default="development", description="Application environment")
    DEBUG: bool = Field(default=True, description="Debug mode")

    # Data Source Settings (decoupled from trading mode)
    USE_REAL_MARKET_DATA: bool = Field(
        default=False,
        description="Use real market data from DexScreener/Helius instead of mock data. Paper trading mode still applies - no real funds at risk."
    )

    # Trading Settings
    PAPER_TRADING: bool = Field(default=True, description="Enable paper trading mode")
    LIVE_TRADING_ENABLED: bool = Field(default=False, description="Enable live trading (requires explicit enable)")
    SCAN_INTERVAL: int = Field(default=60, description="Scan interval in seconds")

    # Risk Management
    RISK_PER_TRADE: float = Field(default=0.01, description="Risk per trade as percentage of equity")
    MAX_OPEN_POSITIONS: int = Field(default=2, description="Maximum number of open positions")
    STOP_LOSS_PCT: float = Field(default=0.04, description="Stop loss percentage")
    TAKE_PROFIT_PCT: float = Field(default=0.08, description="Take profit percentage")
    TRAILING_STOP_PCT: float = Field(default=0.025, description="Trailing stop percentage")
    MAX_HOLDING_MINUTES: int = Field(default=20, description="Maximum holding time in minutes")
    MAX_DAILY_LOSS_PCT: float = Field(default=0.03, description="Maximum daily loss percentage")
    MAX_CONSECUTIVE_LOSSES: int = Field(default=3, description="Maximum consecutive losses")
    MAX_DAILY_TRADES: int = Field(default=10, description="Maximum daily trades")

    # Initial Capital
    INITIAL_CAPITAL_USD: float = Field(default=500.0, description="Initial capital in USD")
    INITIAL_SOL: float = Field(default=1.0, description="Initial SOL allocation")
    INITIAL_USDC: float = Field(default=100.0, description="Initial USDC allocation")

    # Market Data Settings
    TOKEN_AGE_MIN_HOURS: float = Field(default=1.0, description="Minimum token age in hours")
    MIN_LIQUIDITY_USD: float = Field(default=10000.0, description="Minimum liquidity in USD")
    MIN_24H_VOLUME_USD: float = Field(default=50000.0, description="Minimum 24h volume in USD")
    MIN_5M_VOLUME_USD: float = Field(default=500.0, description="Minimum 5-minute volume in USD")
    MIN_BUY_SELL_RATIO: float = Field(default=1.2, description="Minimum buy/sell volume ratio")
    MIN_VOLUME_SURGE: float = Field(default=1.5, description="Minimum volume surge baseline multiplier")
    VOLUME_SURGE_BASELINE_USD: float = Field(
        default=5000.0,
        description="5-minute volume in USD treated as 1.0x when computing volume surge (volume_surge = volume_5m / baseline)"
    )
    MAX_TOKEN_AGE_HOURS: float = Field(
        default=168.0,
        description="Skip tokens older than this many hours (default 168 = 7 days)"
    )

    # KOL (Key Opinion Leader) follow strategy (runs alongside momentum)
    KOL_ENABLED: bool = Field(
        default=True,
        description="Enable the KOL follow strategy (buy shortly after a watched wallet buys)"
    )
    KOL_WALLETS: str = Field(
        default="",
        description="Comma-separated Solana wallet addresses whose buys to follow; empty disables KOL scanning"
    )
    KOL_RPC_URL: str = Field(
        default="https://api.mainnet-beta.solana.com",
        description="Solana JSON-RPC endpoint used to read watched wallets (public endpoint needs no API key)"
    )
    KOL_LOOKBACK_SIGNATURES: int = Field(
        default=10,
        description="How many recent signatures per watched wallet to inspect each scan"
    )
    KOL_MAX_AGE_MINUTES: float = Field(
        default=30.0,
        description="Ignore KOL buys older than this many minutes"
    )
    KOL_MIN_LIQUIDITY_USD: float = Field(
        default=10000.0,
        description="Skip KOL-bought tokens with less liquidity than this"
    )
    KOL_MAX_WALLETS_PER_SCAN: int = Field(
        default=20,
        description="How many watched wallets to inspect per scan (a longer list is rotated across scans)"
    )
    KOL_MAX_TX_PER_SCAN: int = Field(
        default=20,
        description="Maximum getTransaction calls per scan, keeping the public RPC under its rate limit"
    )
    KOL_RATE_LIMIT_COOLDOWN_SECONDS: float = Field(
        default=120.0,
        description="Pause KOL scanning for this many seconds after the RPC returns HTTP 429"
    )

    # Strategy Parameters
    EMA_FAST_PERIOD: int = Field(default=9, description="Fast EMA period")
    EMA_SLOW_PERIOD: int = Field(default=21, description="Slow EMA period")
    RSI_PERIOD: int = Field(default=14, description="RSI period")
    RSI_MIN: float = Field(default=55.0, description="Minimum RSI for entry")
    RSI_MAX: float = Field(default=75.0, description="Maximum RSI for entry")

    # API Settings
    HELIUS_API_KEY: Optional[str] = Field(default=None, description="Helius RPC API key")
    HELIUS_RPC_URL: str = Field(default="https://api.helius.xyz/v0", description="Helius RPC endpoint")
    DEXSCREENER_API_URL: str = Field(default="https://api.dexscreener.com", description="DexScreener API URL")
    JUPITER_API_URL: str = Field(default="https://quote-api.jup.ag", description="Jupiter API URL")

    # Data Provider Settings
    DATA_PROVIDER: str = Field(default="dexscreener", description="Market data provider: dexscreener, axiom, or pumpfun")
    AXIOM_API_KEY: Optional[str] = Field(default=None, description="Axiom API key for on-chain data indexing")

    # Telegram Bot
    TELEGRAM_BOT_TOKEN: Optional[str] = Field(default=None, description="Telegram bot token")
    TELEGRAM_CHAT_ID: Optional[str] = Field(default=None, description="Telegram chat ID for notifications")
    TELEGRAM_ENABLED: bool = Field(default=False, description="Enable Telegram notifications")

    # Database
    DATABASE_PATH: str = Field(default="data/trading.db", description="Path to SQLite database")

    # Logging
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    LOG_FILE: str = Field(default="logs/trading.log", description="Log file path")

    # API Keys (for external services)
    FREE_LLM_API_KEY: Optional[str] = Field(default=None)
    FREE_LLM_BASE_URL: Optional[str] = Field(default=None)

    # Security
    SECRET_KEY: str = Field(default="paper-trading-secret-key-change-for-production", description="Application secret key for sessions")

    # Wallet (NEVER store real private keys here for paper trading)
    WALLET_PUBKEY: Optional[str] = Field(
        default="4Nd1mY6Yq9qX7vR2wP3nK8hT5fZ4cE9sA1dU7iO0pQ2mN8vC5xB3a",
        description="Paper trading wallet public key (do NOT use real keys)"
    )
    TRADING_WALLET_SECRET: Optional[str] = Field(default=None, description="REAL wallet secret - use with extreme caution")

    @property
    def is_paper_trading(self) -> bool:
        """Check if running in paper trading mode."""
        return self.PAPER_TRADING or not self.LIVE_TRADING_ENABLED


# Global settings instance
settings = Settings()