"""IPFS metadata upload helpers."""

import json
import httpx
from config.settings import settings


PUMP_METADATA_SHAPE = ["name", "symbol", "description", "image", "showName", "createdOn"]


def validate_metadata(meta: dict) -> list:
    errs = []
    if not isinstance(meta, dict):
        return ["metadata must be an object"]
    for k in ("name", "symbol"):
        if not meta.get(k):
            errs.append(f"missing {k}")
    if "image" in meta and not isinstance(meta["image"], str):
        errs.append("image must be a string URL")
    return errs


def build_metadata(name, symbol, description, image_uri, twitter="", telegram="", website="") -> dict:
    return {
        "name": name,
        "symbol": symbol,
        "description": description,
        "image": image_uri,
        "showName": True,
        "createdOn": "pump.fun",
        "twitter": twitter,
        "telegram": telegram,
        "website": website,
    }


def upload_json_to_pinata(meta: dict) -> str:
    if not settings.PINATA_JWT:
        raise RuntimeError("PINATA_JWT not set")
    with httpx.Client(timeout=60) as c:
        r = c.post(
            "https://api.pinata.cloud/pinning/pinJSONToIPFS",
            headers={"Authorization": f"Bearer {settings.PINATA_JWT}"},
            json={"pinataContent": meta},
        )
        r.raise_for_status()
        cid = r.json()["IpfsHash"]
        return f"https://ipfs.io/ipfs/{cid}"


def upload_file_to_pinata(file_path: str) -> str:
    if not settings.PINATA_JWT:
        raise RuntimeError("PINATA_JWT not set")
    with open(file_path, "rb") as f:
        files = {"file": (file_path.split("/")[-1], f)}
        with httpx.Client(timeout=120) as c:
            r = c.post(
                "https://api.pinata.cloud/pinning/pinFileToIPFS",
                headers={"Authorization": f"Bearer {settings.PINATA_JWT}"},
                files=files,
            )
            r.raise_for_status()
            cid = r.json()["IpfsHash"]
            return f"https://ipfs.io/ipfs/{cid}"