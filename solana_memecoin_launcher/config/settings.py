"""Application settings loaded from environment."""

from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path


class Settings(BaseSettings):
    APP_NAME: str = "Solana Memecoin Launcher"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "logs/launcher.log"

    # Solana
    SOLANA_RPC_URL: str = "https://api.mainnet-beta.solana.com"
    SOLANA_CLUSTER: str = "mainnet-beta"  # mainnet-beta | devnet | testnet
    WALLET_PRIVATE_KEY: str = ""  # base58 or JSON array; never commit
    WALLET_KEYPAIR_PATH: str = ""  # path to keypair JSON file (preferred)

    # Pump.fun
    PUMP_API_BASE: str = "https://fun-block.pump.fun"
    PUMP_FRONTEND_API: str = "https://frontend-api-v3.pump.fun"
    IPFS_PROVIDER: str = "pinata"  # pinata | nftstorage | local
    PINATA_JWT: str = ""

    # Spending controls
    MAX_SOL_PER_LAUNCH: float = 0.05
    DAILY_SPEND_LIMIT_SOL: float = 0.5
    WALLET_BALANCE_PROTECT_SOL: float = 0.01

    # Database
    DATABASE_PATH: str = "data/launcher.db"

    # Mode
    REAL_TRANSACTIONS_ENABLED: bool = False  # must be explicitly enabled

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    def ensure_dirs(self):
        Path(self.DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
        Path(self.LOG_FILE).parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()