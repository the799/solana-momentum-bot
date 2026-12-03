"""Post-launch token monitoring."""

import httpx
from config.settings import settings


class TokenMonitor:
    def __init__(self):
        self.base = settings.PUMP_FRONTEND_API.rstrip("/")

    HEADERS = {"User-Agent": "Mozilla/5.0", "Origin": "https://pump.fun", "Accept": "application/json"}

    def fetch_coin(self, mint: str) -> dict:
        # Primary: direct coins-v2 detail endpoint.
        url = f"{self.base}/coins-v2/{mint}"
        try:
            with httpx.Client(timeout=30, headers=self.HEADERS) as c:
                r = c.get(url)
                r.raise_for_status()
                return r.json()
        except httpx.HTTPStatusError:
            pass
        # Fallback: search-v2 by mint (returns full coin object).
        surl = f"{self.base}/coins/search-v2?searchTerm={mint}&limit=5"
        with httpx.Client(timeout=30, headers=self.HEADERS) as c:
            r = c.get(surl)
            r.raise_for_status()
            data = r.json()
        for coin in (data if isinstance(data, list) else []):
            if coin.get("mint") == mint:
                return coin
        if isinstance(data, list) and data:
            return data[0]
        raise RuntimeError(f"coin not found: {mint}")

    def links(self, mint: str) -> dict:
        return {
            "solscan": f"https://solscan.io/token/{mint}",
            "pumpfun": f"https://pump.fun/coin/{mint}",
            "explorer": f"https://explorer.solana.com/address/{mint}",
        }