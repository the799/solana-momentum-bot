"""Solana wallet management."""

import json
import base58
from pathlib import Path
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solana.rpc.api import Client
from config.settings import settings


class WalletManager:
    def __init__(self):
        self.client = Client(settings.SOLANA_RPC_URL)
        self.keypair: Keypair | None = None

    def load_from_file(self, path: str) -> Keypair:
        data = json.loads(Path(path).read_text())
        self.keypair = Keypair.from_bytes(bytes(data))
        return self.keypair

    def load_from_env(self) -> Keypair | None:
        raw = settings.WALLET_PRIVATE_KEY.strip()
        if not raw:
            return None
        # Try JSON array first
        try:
            arr = json.loads(raw)
            self.keypair = Keypair.from_bytes(bytes(arr))
            return self.keypair
        except Exception:
            pass
        # base58
        try:
            self.keypair = Keypair.from_bytes(base58.b58decode(raw))
            return self.keypair
        except Exception:
            return None

    def public_key(self) -> str | None:
        if self.keypair is None:
            if settings.WALLET_KEYPAIR_PATH:
                self.load_from_file(settings.WALLET_KEYPAIR_PATH)
        if self.keypair is None:
            self.load_from_env()
        return str(self.keypair.pubkey()) if self.keypair else None

    def balance_sol(self) -> float:
        pk = self.public_key()
        if not pk:
            return 0.0
        try:
            resp = self.client.get_balance(Pubkey.from_string(pk))
            return (resp.value or 0) / 1e9
        except Exception:
            return 0.0

    def ensure_loaded(self):
        if self.keypair is None:
            if settings.WALLET_KEYPAIR_PATH:
                self.load_from_file(settings.WALLET_KEYPAIR_PATH)
            else:
                self.load_from_env()
        if self.keypair is None:
            raise RuntimeError("No wallet configured. Set WALLET_KEYPAIR_PATH or WALLET_PRIVATE_KEY in .env")