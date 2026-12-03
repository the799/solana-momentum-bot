"""Community toolkit: post templates, checklists, audit outline."""

TWITTER_TEMPLATE = (
    "🚀 {name} (${symbol}) is live!\n"
    "Contract: {address}\n"
    "Chain: {chain}\n"
    "⚠️ Not financial advice. DYOR. Memecoins are high risk.\n"
    "#memecoin #{symbol}\n"
)

TELEGRAM_TEMPLATE = (
    "📢 {name} (${symbol}) Announcement\n\n"
    "Contract Address: {address}\n"
    "Chain: {chain}\n"
    "Verified: {verified}\n\n"
    "⚠️ Disclaimer: This is not financial advice. Crypto is volatile.\n"
    "Always do your own research.\n"
)

AUDIT_OUTLINE = [
    "1. Scope & invariants definition",
    "2. Access control review (owner, mint authority)",
    "3. Tokenomics math verification",
    "4. Reentrancy & external call analysis",
    "5. Upgradeability & proxy review",
    "6. Event & logging completeness",
    "7. Gas & DoS considerations",
    "8. Test coverage (unit, fuzz, invariant)",
    "9. Manual review of privileged functions",
    "10. Report & remediation tracking",
]

VERIFY_CHECKLIST = [
    "Compile with solc/anchor and verify warnings",
    "Run static analyzer (slither/mythril) - Ethereum",
    "Run cargo audit / anchor verify - Solana",
    "Check ownership renounced on explorer",
    "Confirm LP locked/burned",
    "Verify source matches deployed bytecode",
    "Test buy/sell on testnet",
]


def twitter_post(name, symbol, address, chain) -> str:
    return TWITTER_TEMPLATE.format(name=name, symbol=symbol, address=address, chain=chain)


def telegram_post(name, symbol, address, chain, verified="Pending") -> str:
    return TELEGRAM_TEMPLATE.format(name=name, symbol=symbol, address=address, chain=chain, verified=verified)


def community_report() -> str:
    lines = ["=== Community Toolkit ===", "\nTwitter/X template:", TWITTER_TEMPLATE,
             "\nTelegram template:", TELEGRAM_TEMPLATE,
             "\nSecurity audit outline:"]
    for a in AUDIT_OUTLINE:
        lines.append(f"  {a}")
    lines.append("\nVerification checklist:")
    for c in VERIFY_CHECKLIST:
        lines.append(f"  [ ] {c}")
    return "\n".join(lines)