"""Solana Momentum Trading Bot

A Python-based automated trading bot for Solana memecoins.
Default mode: Paper trading with mock data.
"""

__version__ = "0.1.0"
__author__ = "Solana Momentum Bot Team"

# Top-level exports
from config.settings import Settings, settings

__all__ = ["Settings", "settings", "__version__", "__author__"]