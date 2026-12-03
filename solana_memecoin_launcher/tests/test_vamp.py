"""Tests for the vamp module."""
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vamp.vamper import parse_mint


def test_parse_mint_raw():
    m = "EwUVBpdM5vw1CJHRMSLywzVjyQSJZpy6qboxEPBKpump"
    assert parse_mint(m) == m


def test_parse_mint_url():
    m = "EwUVBpdM5vw1CJHRMSLywzVjyQSJZpy6qboxEPBKpump"
    assert parse_mint(f"https://pump.fun/coin/{m}") == m
    assert parse_mint(f"https://pump.fun/coin/{m}?foo=bar") == m


def test_parse_mint_empty():
    try:
        parse_mint("")
        assert False, "expected ValueError"
    except ValueError:
        pass
"""
"""