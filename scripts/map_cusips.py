"""OpenFIGI keyless CUSIP mapping and the committed cache. Plan section 6.6.

Status: skeleton. Phase 1 fills the bodies.

No API key and no account. `POST /v3/mapping` takes 10 jobs per request without
a key, and the limit is 25 requests per minute, so 250 CUSIPs per minute.

Keep the first US-listed common-stock match: marketSector Equity, securityType
Common Stock, a US exchange. Keep ETFs with a ticker and give them no company
page. Store shareClassFIGI and compositeFIGI. Never guess a ticker from a name.
The cache is `data/cusip-map.json`, committed, so a CUSIP is mapped once.
"""

from __future__ import annotations


def load_map(path: str = "data/cusip-map.json") -> dict:
    """Return the committed CUSIP map."""
    raise NotImplementedError("Phase 1")


def map_missing(cusips: list[str], slow: bool = False) -> dict:
    """Map only the CUSIPs that are not in the cache. Returns the new rows."""
    raise NotImplementedError("Phase 1")


def save_map(mapping: dict, path: str = "data/cusip-map.json") -> None:
    """Write the cache, sorted by CUSIP, so the diff is stable."""
    raise NotImplementedError("Phase 1")
