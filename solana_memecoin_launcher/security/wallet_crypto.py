"""Encrypt/decrypt wallet private keys at rest using Fernet (AES-128-CBC + HMAC)."""

import os
import base64
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


def derive_key(password: str, salt: bytes = b"solana-launcher-salt") -> bytes:
    kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))


def get_fernet(password: str) -> Fernet:
    return Fernet(derive_key(password))


def encrypt_private_key(privkey: str, password: str) -> str:
    return get_fernet(password).encrypt(privkey.encode()).decode()


def decrypt_private_key(token: str, password: str) -> str:
    return get_fernet(password).decrypt(token.encode()).decode()