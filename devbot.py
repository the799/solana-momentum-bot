#!/usr/bin/env python3
"""Memecoin Development Assistant Bot entry point."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from devbot.cli import main

if __name__ == "__main__":
    main()