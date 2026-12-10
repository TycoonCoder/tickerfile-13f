"""One CUSIP key, one answer.

The map file is a cache keyed by the CUSIP as it appeared in a filing. CUSIPs
are upper-case, but a filing can use lower case, and an earlier mapping run can
store that spelling as a second key. The map then holds two answers for one
security: one with a ticker and one with null. A plain ``dict.update`` keeps
the last key, so a null can hide a real ticker.

Rule: compare upper-case keys, and never let a null answer replace a ticker.
"""

from __future__ import annotations


def ticker_of(entry) -> str | None:
    """Return the ticker in a map entry, or None."""
    if not isinstance(entry, dict):
        return None
    ticker = entry.get("ticker")
    return ticker.strip() if isinstance(ticker, str) and ticker.strip() else None


def normalize(entries: dict) -> dict:
    """Collapse case-duplicate CUSIP keys, preferring an entry with a ticker.

    A later entry can replace an earlier one only when the earlier one has no
    ticker and the later one has a ticker. Two tickers for the same CUSIP keep
    the first, so the result does not depend on file order.
    """
    out: dict = {}
    for cusip, entry in (entries or {}).items():
        key = str(cusip).strip().upper()
        if not key:
            continue
        current = out.get(key)
        if key not in out or (ticker_of(current) is None and ticker_of(entry)):
            out[key] = entry
    return out
