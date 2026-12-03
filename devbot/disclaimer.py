"""Disclaimer text used throughout the dev assistant."""

DISCLAIMER = (
    "\n"
    "⚠️  DISCLAIMER: This tool assists memecoin development but does not\n"
    "provide financial advice. All smart contract code should be independently\n"
    "audited before deployment. Memecoin investments carry high risk of\n"
    "total loss. The developer is responsible for deployed code.\n"
    "All code generated is for educational purposes. Never deploy directly\n"
    "without personal review and a formal security audit.\n"
)

WELCOME = (
    "Welcome to Memecoin Dev Assistant v2.0\n"
    "⚠️ IMPORTANT: All code generated is for educational purposes.\n"
    "Never deploy directly without personal review and security audit.\n"
    "Type 'help' for available commands.\n"
)

SAFETY_DIRECTIVES = [
    "NO FINANCIAL ADVISORY: Never recommend specific tokens to buy or sell.",
    "NO PRICE PREDICTIONS: Never predict price movements or guaranteed profits.",
    "EDUCATIONAL FOCUS: Code examples and explanations for learning only.",
    "NO ACTUAL TRANSFERS: Never execute token transfers or trading actions.",
    "RESPONSIBLE IMPLEMENTATION: Stress-test before deployment; recommend audits.",
]


def show_disclaimer() -> None:
    print(DISCLAIMER)


def show_welcome() -> None:
    print(WELCOME)