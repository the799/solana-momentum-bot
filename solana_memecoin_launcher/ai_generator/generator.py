"""Generate token names, symbols, descriptions, concepts."""

import random
import os
import httpx

ADJECTIVES = ["Chill", "Moon", "Rocket", "Pepe", "Doge", "Based", "Alpha", "Hyper", "Turbo", "Nova"]
NOUNS = ["Coin", "Token", "Inu", "Cat", "Frog", "Wojak", "Ape", "Bot", "Fi", "Swap"]
THEMES = ["meme", "ai", "gaming", "defi", "community", "culture"]

TEMPLATES = [
    "{adj} {noun}",
    "{adj}{noun}",
    "{noun} {adj}",
]


def generate_name() -> str:
    return random.choice(TEMPLATES).format(adj=random.choice(ADJECTIVES), noun=random.choice(NOUNS))


def generate_symbol(name: str) -> str:
    letters = "".join(c for c in name.upper() if c.isalpha())
    if len(letters) >= 3:
        return letters[:4]
    return (letters + "MEME")[:4]


def generate_description(name: str, theme: str = "meme") -> str:
    return f"{name} is a community-driven {theme} token on Solana. For entertainment only. Not financial advice."


def generate_concept() -> dict:
    name = generate_name()
    return {
        "name": name,
        "symbol": generate_symbol(name),
        "description": generate_description(name, random.choice(THEMES)),
        "theme": random.choice(THEMES),
    }


def generate_batch(n: int = 5) -> list:
    return [generate_concept() for _ in range(n)]


def ai_generate(prompt: str) -> str | None:
    """Optional: call an OpenAI-compatible endpoint if configured."""
    url = os.getenv("OPENAI_API_BASE") or os.getenv("FREEBUFF_API_BASE")
    key = os.getenv("OPENAI_API_KEY") or os.getenv("FREEBUFF_API_KEY")
    if not url or not key:
        return None
    try:
        with httpx.Client(timeout=30) as c:
            r = c.post(f"{url.rstrip('/')}/chat/completions", headers={"Authorization": f"Bearer {key}"},
                       json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                             "messages": [{"role": "user", "content": prompt}], "max_tokens": 200})
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    except Exception:
        return None