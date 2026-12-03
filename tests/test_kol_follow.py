"""Tests for the KOL follow strategy and the KOL wallet tracker parsing."""
import asyncio
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

from config.settings import Settings
from database import sqlite_db
from database.models import TokenInfo
from data.kol_tracker import (
    KOLTracker,
    KOLBuyEvent,
    QUOTE_MINTS,
    extract_kol_buy,
    parse_balance_deltas,
)
from strategy.kol_follow import KOLFollowStrategy


WALLET = "831yhv67QpKqLBJjbmw2xoDUeeFHGUx8RnuRj9imeoEs"
WALLET_B = "97U63t3nNboovws4FXwFxLwJzgJPrjHntQUppqR1mEFD"
WALLET_C = "525LueqAyZJueCoiisfWy6nyh4MTvmF4X9jSqi6efXJT"
MINT = "TokenMint1111111111111111111111111111111111"
SOL_MINT = "So11111111111111111111111111111111111111112"


@pytest.fixture(autouse=True)
def isolated_db(tmp_path):
    """Keep the KOL signature bookkeeping out of the real trading database."""
    sqlite_db.set_db_path(str(tmp_path / "kol_test.db"))
    sqlite_db.init_db()
    yield
    sqlite_db.set_db_path("")


def make_tx(pre_balances, post_balances, block_time=1700000000):
    return {
        "meta": {
            "err": None,
            "preTokenBalances": pre_balances,
            "postTokenBalances": post_balances,
        },
        "blockTime": block_time,
    }


def make_token(price=0.01, liquidity=50000.0, age_hours=5.0):
    return TokenInfo(
        mint=MINT, symbol="KOLT", name="KOL Token",
        price=price, liquidity=liquidity, age_hours=age_hours,
    )


def make_event(minutes_ago=1.0, wallet=WALLET):
    return KOLBuyEvent(
        wallet=wallet,
        mint=MINT,
        signature="sig",
        timestamp=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
    )


def test_parse_balance_deltas_detects_increase():
    tx = make_tx([], [{"owner": WALLET, "mint": MINT, "uiTokenAmount": {"uiAmount": 1500.0}}])
    assert parse_balance_deltas(tx, WALLET)[MINT] == pytest.approx(1500.0)


def test_parse_balance_deltas_ignores_other_owners():
    tx = make_tx([], [{"owner": "someone-else", "mint": MINT, "uiTokenAmount": {"uiAmount": 1500.0}}])
    assert parse_balance_deltas(tx, WALLET) == {}


def test_extract_kol_buy_returns_event_for_purchase():
    tx = make_tx([], [{"owner": WALLET, "mint": MINT, "uiTokenAmount": {"uiAmount": 100.0}}])
    event = extract_kol_buy(tx, WALLET, "sig123")

    assert event is not None
    assert event.mint == MINT
    assert event.token_amount == pytest.approx(100.0)
    assert event.signature == "sig123"


def test_extract_kol_buy_ignores_sells():
    tx = make_tx([{"owner": WALLET, "mint": MINT, "uiTokenAmount": {"uiAmount": 100.0}}], [])
    assert extract_kol_buy(tx, WALLET, "sig") is None


def test_extract_kol_buy_ignores_quote_mints():
    tx = make_tx([], [{"owner": WALLET, "mint": SOL_MINT, "uiTokenAmount": {"uiAmount": 5.0}}])
    assert SOL_MINT in QUOTE_MINTS
    assert extract_kol_buy(tx, WALLET, "sig") is None


def test_watched_wallet_list_is_parsed():
    config = Settings(KOL_WALLETS=f"{WALLET}, {WALLET_B};{WALLET_C}")
    assert KOLTracker(config).wallets == [WALLET, WALLET_B, WALLET_C]


def test_wallet_json_export_is_parsed():
    raw = json.dumps([
        {"trackedWalletAddress": WALLET, "name": "Trey", "alertsOnFeed": True},
        {"trackedWalletAddress": WALLET_B, "name": "Other"},
    ])
    assert KOLTracker(Settings(KOL_WALLETS=raw)).wallets == [WALLET, WALLET_B]


def test_invalid_wallet_entries_are_ignored():
    tracker = KOLTracker(Settings(KOL_WALLETS=f"{WALLET}, not-a-wallet, {{junk}}"))
    assert tracker.wallets == [WALLET]


def test_wallets_rotate_across_scans():
    config = Settings(
        KOL_WALLETS=f"{WALLET},{WALLET_B},{WALLET_C}",
        KOL_MAX_WALLETS_PER_SCAN=2,
    )
    tracker = KOLTracker(config)
    assert tracker._next_wallet_batch(tracker.wallets) == [WALLET, WALLET_B]
    assert tracker._next_wallet_batch(tracker.wallets) == [WALLET_C, WALLET]


def test_scan_is_skipped_during_rate_limit_cooldown():
    tracker = KOLTracker(Settings(KOL_WALLETS=WALLET))
    tracker._cooldown_until = time.monotonic() + 60
    assert asyncio.run(tracker.scan_new_buys()) == {}


def test_extra_wallets_raise_confidence():
    strategy = KOLFollowStrategy(Settings())
    assert strategy.confidence_for([make_event(), make_event()]) == pytest.approx(0.85)
    assert strategy.confidence_for([make_event(), make_event(wallet="other")]) == pytest.approx(0.90)


def test_strategy_accepts_fresh_kol_buy():
    config = Settings(KOL_MIN_LIQUIDITY_USD=1000, KOL_MAX_AGE_MINUTES=30)
    signal = KOLFollowStrategy(config).generate_buy_signal(make_token(), [make_event(minutes_ago=2)])


    assert signal.signal_type == "buy"
    assert signal.confidence > 0.8
    assert "KOL" in signal.reason


def test_strategy_rejects_stale_kol_buy():
    config = Settings(KOL_MIN_LIQUIDITY_USD=1000, KOL_MAX_AGE_MINUTES=30)
    signal = KOLFollowStrategy(config).generate_buy_signal(make_token(), [make_event(minutes_ago=120)])

    assert signal.confidence < 0.8
    assert "older" in signal.reason


def test_strategy_rejects_illiquid_token():
    config = Settings(KOL_MIN_LIQUIDITY_USD=100000)
    signal = KOLFollowStrategy(config).generate_buy_signal(make_token(liquidity=500.0), [make_event()])

    assert signal.confidence < 0.8


def test_seen_signatures_are_remembered():
    assert not sqlite_db.is_kol_signature_seen("sig-1")
    sqlite_db.save_kol_signature("sig-1", WALLET, MINT)
    assert sqlite_db.is_kol_signature_seen("sig-1")
