"""KOL (Key Opinion Leader) follow strategy.

Buys a token shortly after watched Solana wallets buy it. This runs alongside
the momentum strategy: both produce signals in the same cycle and the risk
manager decides whether a trade can actually be opened.
"""
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from config.settings import Settings, settings
from database.models import Signal, TokenInfo
from data.kol_tracker import KOLBuyEvent, QUOTE_MINTS


class KOLFollowStrategy:
    """Follows buys made by watched KOL wallets."""

    def __init__(self, config: Optional[Settings] = None):
        self.config = config or settings

    def confidence_for(self, events: List[KOLBuyEvent]) -> float:
        """One KOL buy is enough; each extra distinct wallet adds confidence."""
        wallets = {event.wallet for event in events}
        return min(1.0, 0.85 + 0.05 * max(0, len(wallets) - 1))

    def check_buy_conditions(
        self, token: TokenInfo, events: List[KOLBuyEvent]
    ) -> Tuple[bool, str, float]:
        """Check whether a KOL-bought token is buyable.

        Returns:
            Tuple of (conditions_met, reason, confidence)
        """
        now = datetime.now(timezone.utc)
        max_age = self.config.KOL_MAX_AGE_MINUTES * 60
        recent = [event for event in events if event.age_seconds(now) <= max_age]

        reasons = []
        if not events:
            reasons.append("No KOL wallet bought this token")
        elif not recent:
            reasons.append(
                f"Last KOL buy older than {self.config.KOL_MAX_AGE_MINUTES:.0f} min"
            )
        if token.mint in QUOTE_MINTS:
            reasons.append("Token is a quote/stable asset")
        if token.price <= 0:
            reasons.append("No price data")
        if token.liquidity < self.config.KOL_MIN_LIQUIDITY_USD:
            reasons.append(
                f"Liquidity ${token.liquidity:.0f} < ${self.config.KOL_MIN_LIQUIDITY_USD:.0f}"
            )
        if token.age_hours > self.config.MAX_TOKEN_AGE_HOURS:
            reasons.append(
                f"Token age {token.age_hours:.0f}h > {self.config.MAX_TOKEN_AGE_HOURS:.0f}h"
            )

        if reasons:
            return False, "; ".join(reasons), 0.0

        wallets = sorted({event.wallet for event in recent})
        confidence = self.confidence_for(recent)
        names = ", ".join(wallet[:6] + "..." for wallet in wallets)
        return True, f"KOL buy by {len(wallets)} wallet(s): {names}", confidence

    def generate_buy_signal(
        self, token: TokenInfo, events: List[KOLBuyEvent]
    ) -> Signal:
        """Generate a buy signal when a watched wallet recently bought the token."""
        events = events or []
        conditions_met, reason, confidence = self.check_buy_conditions(token, events)

        return Signal(
            signal_id=f"kol_buy_{token.mint}_{int(datetime.now(timezone.utc).timestamp())}",
            token=token,
            signal_type="buy",
            confidence=confidence,
            timestamp=datetime.now(timezone.utc),
            price=token.price,
            reason=reason if conditions_met else f"Conditions not met: {reason}",
            indicators={
                "strategy": "kol_follow",
                "kol_wallets": sorted({event.wallet for event in events}),
                "kol_buys": len(events),
                "confidence": confidence,
            },
            isPaperTrade=self.config.PAPER_TRADING,
        )
