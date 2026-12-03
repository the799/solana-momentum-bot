"""Create token records and prepare metadata."""

from database.models import TokenRecord
from database import sqlite_db
from metadata.ipfs import build_metadata, validate_metadata


def create_token_record(name, symbol, description, image_path="", metadata_uri="") -> TokenRecord:
    tok = TokenRecord(name=name, symbol=symbol, description=description,
                      image_path=image_path, metadata_uri=metadata_uri, status="draft")
    tok.id = sqlite_db.add_token(tok)
    return tok


def prepare_metadata(tok: TokenRecord, image_uri: str, twitter="", telegram="", website="") -> dict:
    meta = build_metadata(tok.name, tok.symbol, tok.description, image_uri, twitter, telegram, website)
    errs = validate_metadata(meta)
    if errs:
        raise ValueError("; ".join(errs))
    return meta