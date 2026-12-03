#!/usr/bin/env python3
"""Solana Memecoin Launcher entry point."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import settings
from database.sqlite_db import init_db


def parse_args():
    p = argparse.ArgumentParser(description="Solana Memecoin Launcher")
    p.add_argument("--gui", action="store_true", help="Launch desktop GUI (requires PySide6)")
    p.add_argument("--cli", action="store_true", help="Launch CLI mode (default)")
    return p.parse_args()


def run_cli():
    settings.ensure_dirs()
    init_db()
    print("Solana Memecoin Launcher (CLI)")
    print("Real transactions:", settings.REAL_TRANSACTIONS_ENABLED)
    print("Type 'help' for commands (Phase 2 skeleton).")
    # Minimal REPL
    while True:
        try:
            cmd = input("launcher> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("Bye")
            break
        if cmd in ("exit", "quit"):
            break
        if cmd == "help":
            print("Commands: status, wallets, tokens, launches, vamp <mint_or_url>, vamp-batch <m1,m2,...>, exit")
        elif cmd == "status":
            from wallet.manager import WalletManager
            w = WalletManager()
            print("Wallet:", w.public_key())
            print("Balance SOL:", w.balance_sol())
        elif cmd == "tokens":
            from database import sqlite_db
            for t in sqlite_db.list_tokens():
                print(t)
        elif cmd == "launches":
            from database import sqlite_db
            for l in sqlite_db.list_launches():
                print(l)
        elif cmd == "wallets":
            from database import sqlite_db
            for w in sqlite_db.list_wallets():
                print(w)
        elif cmd.startswith("vamp-batch "):
            srcs = [s.strip() for s in cmd[len("vamp-batch "):].split(",") if s.strip()]
            from vamp.vamper import vamp_batch
            for r in vamp_batch(srcs):
                print(r)
        elif cmd.startswith("vamp "):
            src = cmd[len("vamp "):].strip()
            from vamp.vamper import vamp
            try:
                r = vamp(src)
                print(r)
            except Exception as e:
                print("Vamp failed:", e)
        else:
            print("Unknown command")


def run_gui():
    settings.ensure_dirs()
    init_db()
    from dashboard.main_window import MainWindow
    mw = MainWindow()
    mw.run()


def main():
    args = parse_args()
    if args.gui:
        run_gui()
    else:
        run_cli()


if __name__ == "__main__":
    main()