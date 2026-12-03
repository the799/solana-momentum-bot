"""Pump.fun launch integration.

Uses the Pump.fun agent API (fun-block.pump.fun) to build a create+buy
transaction, then signs locally and submits via Solana RPC. Real submission
is gated by settings.REAL_TRANSACTIONS_ENABLED.
"""

import base64
import json
from dataclasses import dataclass

import httpx
from solders.transaction import VersionedTransaction
from solders.keypair import Keypair

from config.settings import settings
from wallet.manager import WalletManager


@dataclass
class BuildResult:
    transaction_b64: str
    mint_public_key: str
    quote_token_amount: str = ""
    sol_lamports: str = ""


class PumpFunLauncher:
    def __init__(self, wallet: WalletManager):
        self.wallet = wallet
        self.api_base = settings.PUMP_API_BASE.rstrip("/")

    def build_create_coin_tx(self, name: str, symbol: str, uri: str,
                             sol_lamports: int, mayhem_mode: bool = False,
                             cashback: bool = False) -> BuildResult:
        pk = self.wallet.public_key()
        if not pk:
            raise RuntimeError("Wallet not configured")
        payload = {
            "user": pk,
            "name": name,
            "symbol": symbol,
            "uri": uri,
            "solLamports": str(sol_lamports),
            "mayhemMode": mayhem_mode,
            "cashback": cashback,
            "encoding": "base64",
            "feePayer": pk,
            "creator": pk,
        }
        with httpx.Client(timeout=60) as c:
            r = c.post(f"{self.api_base}/agents/create-coin", json=payload)
            r.raise_for_status()
            data = r.json()
        return BuildResult(
            transaction_b64=data["transaction"],
            mint_public_key=data["mintPublicKey"],
            quote_token_amount=data.get("quoteTokenAmount", ""),
            sol_lamports=data.get("solLamports", str(sol_lamports)),
        )

    def sign_and_submit(self, build: BuildResult) -> str:
        if not settings.REAL_TRANSACTIONS_ENABLED:
            raise RuntimeError(
                "REAL_TRANSACTIONS_ENABLED is False. Enable in .env only after review."
            )
        self.wallet.ensure_loaded()
        tx_bytes = base64.b64decode(build.transaction_b64)
        vtx = VersionedTransaction.deserialize(tx_bytes)
        msg = vtx.message
        sig = self.wallet.keypair.sign_message(bytes(msg))
        sigs = list(vtx.signatures)
        account_keys = list(msg.account_keys)
        pk = self.wallet.keypair.pubkey()
        if pk in account_keys:
            idx = account_keys.index(pk)
            if idx < len(sigs):
                sigs[idx] = sig
            else:
                sigs.append(sig)
        else:
            sigs.append(sig)
        signed = VersionedTransaction.populate(msg, sigs)
        raw = bytes(signed)
        client = self.wallet.client
        from solana.rpc.types import TxOpts
        resp = client.send_raw_transaction(raw, opts=TxOpts(skip_preflight=False, preflight_commitment="confirmed"))
        sig_str = str(resp.value)
        return sig_str

    def confirm(self, signature: str, timeout: int = 60) -> bool:
        client = self.wallet.client
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                st = client.get_signature_statuses([signature])
                val = st.value[0]
                if val is not None and val.confirmation_status in ("confirmed", "finalized"):
                    return True
                if val is not None and val.err:
                    return False
            except Exception:
                pass
            time.sleep(2)
        return False