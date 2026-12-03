"""Vamp an already-launched Pump.fun token.

Given a source token (mint address or pump.fun/coin/<mint> URL), fetch its
on-chain/frontend metadata and create a new token that copies its name,
symbol, description and image, then build (and optionally submit) a new
Pump.fun create-coin transaction.
"""

import re
import httpx
from urllib.parse import urlparse

from config.settings import settings
from monitoring.tracker import TokenMonitor
from metadata.ipfs import build_metadata, validate_metadata, upload_json_to_pinata
from token_creator.creator import create_token_record
from wallet.manager import WalletManager
from launch_engine.pumpfun import PumpFunLauncher


def parse_mint(source: str) -> str:
    """Extract a mint address from a raw mint or a pump.fun URL."""
    source = (source or "").strip()
    if not source:
        raise ValueError("source mint/URL is required")
    # pump.fun/coin/<mint>
    m = re.search(r"pump\.fun/coin/([A-Za-z0-9]+)", source)
    if m:
        return m.group(1)
    # strip query/fragment
    parsed = urlparse(source)
    path = parsed.path or source
    # last path segment
    segs = [s for s in path.split("/") if s]
    candidate = segs[-1] if segs else source
    # basic sanity: solana mint ~32-44 base58 chars
    if " " in candidate:
        raise ValueError(f"could not parse mint from: {source}")
    return candidate


def _normalize_image_uri(coin: dict) -> str:
    img = coin.get("image_uri") or coin.get("image") or ""
    if isinstance(img, str) and img.startswith("ipfs.io"):
        img = "https://" + img
    return img


def vamp(source: str, sol_lamports: int | None = None, submit: bool = False) -> dict:
    """Copy an already-launched token and prepare a new launch.

    Returns a dict with source/new mint info and status. When
    REAL_TRANSACTIONS_ENABLED is False (default) the transaction is only
    built, not submitted, unless ``submit`` is True (which still respects
    the global gate).
    """
    mint = parse_mint(source)

    monitor = TokenMonitor()
    coin = monitor.fetch_coin(mint)

    name = (coin.get("name") or "").strip()
    symbol = (coin.get("symbol") or "").strip()
    description = (coin.get("description") or "").strip()
    image_uri = _normalize_image_uri(coin)
    twitter = coin.get("twitter") or ""
    telegram = coin.get("telegram") or ""
    website = coin.get("website") or ""

    if not name or not symbol:
        raise ValueError(f"source coin {mint} missing name/symbol")

    if sol_lamports is None:
        sol_lamports = int(settings.MAX_SOL_PER_LAUNCH * 1_000_000_000)

    # Build + upload metadata
    meta = build_metadata(name, symbol, description, image_uri, twitter, telegram, website)
    errs = validate_metadata(meta)
    if errs:
        raise ValueError("; ".join(errs))

    uri = None
    try:
        uri = upload_json_to_pinata(meta)
    except Exception as e:
        # Fall back to the original (immutable) metadata URI so a launch can
        # still proceed without Pinata configured.
        orig = coin.get("metadata_uri")
        if isinstance(orig, str) and orig:
            uri = orig if orig.startswith("http") else "https://" + orig.lstrip("/")
        print(f"[vamp] Pinata upload failed ({e}); using original metadata_uri: {uri}")

    if not uri:
        uri = f"local://vamp/{mint}"

    tok = create_token_record(name, symbol, description, image_path=image_uri, metadata_uri=uri)

    result = {
        "source_mint": mint,
        "source_name": coin.get("name"),
        "name": name,
        "symbol": symbol,
        "image_uri": image_uri,
        "metadata_uri": uri,
        "token_id": tok.id,
        "sol_lamports": sol_lamports,
        "simulated": True,
    }

    # Build the create-coin transaction (requires a configured wallet)
    wallet = WalletManager()
    pk = wallet.public_key()
    if not pk:
        print("[vamp] No wallet configured; metadata vamp complete, tx not built.")
        result["wallet"] = None
        return result

    launcher = PumpFunLauncher(wallet)
    build = launcher.build_create_coin_tx(name, symbol, uri, sol_lamports)
    result["new_mint"] = build.mint_public_key
    result["build_ok"] = True

    if submit or settings.REAL_TRANSACTIONS_ENABLED:
        try:
            sig = launcher.sign_and_submit(build)
            result["signature"] = sig
            result["confirmed"] = launcher.confirm(sig)
            result["simulated"] = False
            from database import sqlite_db
            sqlite_db.update_token_status(
                tok.id,
                "launched" if result["confirmed"] else "submitted",
                mint=build.mint_public_key,
                sig=sig,
            )
        except Exception as e:
            result["error"] = str(e)
            from database import sqlite_db
            sqlite_db.update_token_status(tok.id, "failed", mint=build.mint_public_key, error=str(e))
    else:
        print("[vamp] REAL_TRANSACTIONS_ENABLED=False -> simulated build only.")
        print(f"[vamp] new mint (would be): {build.mint_public_key}")
        from database import sqlite_db
        sqlite_db.update_token_status(tok.id, "ready", mint=build.mint_public_key)

    return result


def vamp_batch(sources: list[str], sol_lamports: int | None = None) -> list[dict]:
    out = []
    for s in sources:
        try:
            out.append(vamp(s, sol_lamports=sol_lamports))
        except Exception as e:
            out.append({"source": s, "error": str(e)})
    return out
