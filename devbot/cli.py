"""Interactive command-line interface for the Memecoin Dev Assistant."""

import sys

from .disclaimer import WELCOME, DISCLAIMER, show_disclaimer, show_welcome
from . import generator, tokenomics, security, deploy, community, patterns


HELP_TEXT = """Available commands:
  help                  Show this help
  create token          Launch token creation wizard
  analyze <address>     Security & tokenomics analysis (paste contract source when prompted)
  patterns              Common memecoin patterns and anti-patterns
  secure                Security best practices guide
  deploy                Deployment script generator
  community             Community toolkit (posts, checklists, audit outline)
  disclaimer            Show full disclaimer
  exit / quit           Exit
Commands may be prefixed with '/'.
"""


def _normalize(cmd):
    cmd = cmd.strip()
    if cmd.startswith("/"):
        cmd = cmd[1:]
    return cmd


def cmd_create_token():
    print("\n--- Token Creation Wizard ---")
    chain = input("Blockchain (solana/ethereum/base) [ethereum]: ").strip() or "ethereum"
    name = input("Token name: ").strip() or "Memecoin"
    symbol = input("Token symbol: ").strip() or "MEME"
    supply = input("Total supply (number) [1000000000]: ").strip() or "1000000000"
    try:
        supply_n = int(supply)
    except ValueError:
        supply_n = 1000000000
    buy_tax = input("Buy tax % [0]: ").strip() or "0"
    sell_tax = input("Sell tax % [0]: ").strip() or "0"
    try:
        buy_tax_n = float(buy_tax)
        sell_tax_n = float(sell_tax)
    except ValueError:
        buy_tax_n = sell_tax_n = 0.0
    max_tx = input("Max tx % of supply [100]: ").strip() or "100"
    try:
        max_tx_n = float(max_tx)
    except ValueError:
        max_tx_n = 100.0

    if chain.lower() in ("solana", "sol"):
        code = generator.generate_spl_rust(name, symbol, supply_n)
        print("\n=== Generated Solana SPL (Anchor) Rust ===")
    else:
        code = generator.generate_erc20(name, symbol, supply_n, buy_tax_n, sell_tax_n, max_tx_n)
        print("\n=== Generated ERC-20 Solidity ===")
    print(code)
    print("\nLiquidity:", generator.generate_liquidity_templates())
    print(DISCLAIMER)


def cmd_analyze():
    address = input("Contract address (optional): ").strip()
    print("Paste contract source (end with a line containing only 'END'):")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        lines.append(line)
    source = "\n".join(lines)

    # tokenomics params
    print("\nTokenomics params (press enter for defaults):")
    buy_tax = input("Buy tax % [0]: ").strip() or "0"
    sell_tax = input("Sell tax % [0]: ").strip() or "0"
    amount = input("Sample amount [1000]: ").strip() or "1000"
    liquidity = input("Pool liquidity USD [10000]: ").strip() or "10000"
    try:
        bt, st, amt, liq = float(buy_tax), float(sell_tax), float(amount), float(liquidity)
    except ValueError:
        bt, st, amt, liq = 0.0, 0.0, 1000.0, 10000.0

    params = {"buy_tax": bt, "sell_tax": st, "amount": amt, "liquidity": liq,
              "remove_pct": 50, "top_holders": []}
    print("\n" + tokenomics.risk_report(params))

    if source.strip():
        print("\n" + security.scan_report(source))

    if address:
        print("\nVerification:", deploy.verification_commands(address, "solana" if "sol" in address.lower() else "ethereum"))
    print(DISCLAIMER)


def cmd_patterns():
    print(patterns.patterns_report())
    print(DISCLAIMER)


def cmd_secure():
    print("=== Security Best Practices ===")
    for p in patterns.BEST_PRACTICES:
        print(f"  * {p}")
    print("\n=== Verification Checklist ===")
    for c in patterns.CHECKLIST:
        print(f"  [ ] {c}")
    print(DISCLAIMER)


def cmd_deploy():
    print(deploy.deploy_report())
    print(DISCLAIMER)


def cmd_community():
    print(community.community_report())
    print(DISCLAIMER)


def cmd_disclaimer():
    show_disclaimer()


def run_repl():
    show_welcome()
    show_disclaimer()
    while True:
        try:
            raw = input("\ndevbot> ")
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break
        cmd = _normalize(raw)
        if not cmd:
            continue
        low = cmd.lower()
        if low in ("exit", "quit", "q"):
            print("Goodbye.")
            break
        if low == "help":
            print(HELP_TEXT)
        elif low == "create token":
            cmd_create_token()
        elif low.startswith("analyze"):
            cmd_analyze()
        elif low == "patterns":
            cmd_patterns()
        elif low == "secure":
            cmd_secure()
        elif low == "deploy":
            cmd_deploy()
        elif low == "community":
            cmd_community()
        elif low == "disclaimer":
            cmd_disclaimer()
        else:
            print(f"Unknown command: {raw}. Type 'help'.")


def main():
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    run_repl()


if __name__ == "__main__":
    main()