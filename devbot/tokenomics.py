"""Tokenomics analysis helpers for memecoin projects."""

from dataclasses import dataclass


@dataclass
class TaxImpact:
    buy_tax_pct: float
    sell_tax_pct: float
    amount: float

    def buy_net(self) -> float:
        return self.amount * (1 - self.buy_tax_pct / 100.0)

    def sell_net(self) -> float:
        return self.amount * (1 - self.sell_tax_pct / 100.0)

    def round_trip(self) -> float:
        return self.buy_net() * (1 - self.sell_tax_pct / 100.0) / self.amount * 100.0

    def report(self) -> str:
        lines = []
        lines.append(f"Buy tax: {self.buy_tax_pct}%  -> net received: {self.buy_net():.6f} of {self.amount}")
        lines.append(f"Sell tax: {self.sell_tax_pct}% -> net received: {self.sell_net():.6f} of {self.amount}")
        lines.append(f"Round-trip retention: {self.round_trip():.2f}%")
        return "\n".join(lines)


def reflection_distribution(supply: float, reflection_pct: float, holders: int, days: int) -> list:
    """Model cumulative reflection distribution over time (simplified)."""
    # Daily reflection pool = supply * reflection_pct/100 / 365 (approx)
    daily_pool = supply * (reflection_pct / 100.0) / 365.0
    out = []
    cum = 0.0
    for d in range(1, days + 1):
        cum += daily_pool
        out.append({"day": d, "daily_pool": daily_pool, "cumulative": cum, "per_holder": cum / holders if holders else 0.0})
    return out


def holder_concentration_risks(top_holders_pct: list) -> list:
    """Analyze holder concentration. top_holders_pct: list of % of supply held by top N."""
    findings = []
    if not top_holders_pct:
        return findings
    top1 = top_holders_pct[0]
    top10 = sum(top_holders_pct[:10])
    if top1 > 10:
        findings.append(("HIGH", f"Top holder owns {top1:.1f}% of supply (>10%)."))
    if top10 > 50:
        findings.append(("HIGH", f"Top 10 holders own {top10:.1f}% of supply (>50%)."))
    if top10 > 80:
        findings.append(("CRITICAL", f"Top 10 holders own {top10:.1f}% of supply (>80%) - extreme concentration."))
    if len(top_holders_pct) < 50:
        findings.append(("MEDIUM", f"Only {len(top_holders_pct)} holders tracked - low distribution."))
    if not findings:
        findings.append(("LOW", "Holder concentration appears reasonable."))
    return findings


def liquidity_removal_scenario(pool_liquidity_usd: float, remove_pct: float) -> dict:
    """Simulate removing X% of liquidity and price impact."""
    removed = pool_liquidity_usd * (remove_pct / 100.0)
    remaining = pool_liquidity_usd - removed
    # Simple price impact estimate: price drop roughly proportional to removed share
    price_impact_pct = remove_pct  # simplified 1:1
    return {
        "removed_usd": removed,
        "remaining_usd": remaining,
        "price_impact_pct": price_impact_pct,
        "severity": "CRITICAL" if remove_pct >= 50 else ("HIGH" if remove_pct >= 25 else "MEDIUM"),
    }


def risk_report(params: dict) -> str:
    lines = ["=== Tokenomics Risk Report ==="]
    ti = TaxImpact(params.get("buy_tax", 0), params.get("sell_tax", 0), params.get("amount", 1000))
    lines.append(ti.report())
    hc = holder_concentration_risks(params.get("top_holders", []))
    lines.append("\nHolder concentration:")
    for sev, msg in hc:
        lines.append(f"  [{sev}] {msg}")
    lr = liquidity_removal_scenario(params.get("liquidity", 10000), params.get("remove_pct", 50))
    lines.append("\nLiquidity removal scenario:")
    lines.append(f"  Removed: ${lr['removed_usd']:.2f}, remaining: ${lr['remaining_usd']:.2f}")
    lines.append(f"  Estimated price impact: {lr['price_impact_pct']:.1f}% [{lr['severity']}]")
    return "\n".join(lines)