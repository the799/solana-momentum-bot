"""Data models for the launcher."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class TokenRecord:
    id: Optional[int] = None
    name: str = ""
    symbol: str = ""
    description: str = ""
    image_path: str = ""
    metadata_uri: str = ""
    mint_address: str = ""
    creator_wallet: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "draft"  # draft | ready | launched | failed
    launch_signature: str = ""
    error: str = ""


@dataclass
class LaunchRecord:
    id: Optional[int] = None
    token_id: Optional[int] = None
    mint_address: str = ""
    signature: str = ""
    sol_spent: float = 0.0
    status: str = "pending"  # pending | submitted | confirmed | failed
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    confirmed_at: Optional[datetime] = None
    error: str = ""


@dataclass
class WalletRecord:
    id: Optional[int] = None
    label: str = "default"
    public_key: str = ""
    encrypted_private_key: str = ""
    is_default: bool = False
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class TransactionRecord:
    id: Optional[int] = None
    wallet_public_key: str = ""
    signature: str = ""
    kind: str = ""  # launch | transfer | fee
    amount_sol: float = 0.0
    status: str = "pending"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))