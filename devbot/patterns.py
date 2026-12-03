"""Common memecoin patterns and anti-patterns reference."""

PATTERNS = {
    "successful": [
        "Fixed total supply with no mint authority (renounced).",
        "Liquidity locked/burned LP tokens.",
        "Ownership renounced or transferred to timelock/multisig.",
        "Transparent, capped fees with no hidden mint.",
        "Open source, verified contract on explorer.",
        "Clear tokenomics documentation.",
    ],
    "anti": [
        "Hidden mint function or upgradeable proxy without disclosure.",
        "Owner can change fees to 100% / blacklist sells.",
        "Unlocked liquidity removable by owner.",
        "Honeypot: buys allowed, sells blocked.",
        "Fake renounce (ownership moved to attacker-controlled contract).",
        "Unverified contract source.",
    ],
}

BEST_PRACTICES = [
    "Use a fixed supply and renounce mint authority.",
    "Lock or burn liquidity; publish lock proof.",
    "Renounce ownership or use a timelock/multisig.",
    "Cap taxes in code (e.g. max 10%) and make mutable only via timelock.",
    "Avoid blacklist/whitelist that can block sells.",
    "Verify contract source on Etherscan/Solscan.",
    "Include emergency pause only with transparent governance.",
    "Test on testnet first; fuzz and audit.",
]

CHECKLIST = [
    "Contract compiles without warnings",
    "No mint authority retained (or documented)",
    "No blacklist that blocks sells",
    "Fees capped and transparent",
    "Liquidity locked/burned",
    "Ownership renounced or timelocked",
    "Source verified on explorer",
    "Tests pass (unit + fuzz)",
    "Independent audit completed",
]


def patterns_report() -> str:
    lines = ["=== Common Memecoin Patterns ===", "\nSuccessful patterns:"]
    for p in PATTERNS["successful"]:
        lines.append(f"  + {p}")
    lines.append("\nAnti-patterns (avoid):")
    for p in PATTERNS["anti"]:
        lines.append(f"  - {p}")
    lines.append("\nBest practices:")
    for p in BEST_PRACTICES:
        lines.append(f"  * {p}")
    lines.append("\nVerification checklist:")
    for c in CHECKLIST:
        lines.append(f"  [ ] {c}")
    return "\n".join(lines)