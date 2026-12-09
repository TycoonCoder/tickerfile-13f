"""Shards, indexes, top.json, holders-pages.json, meta and RSS. Plan section 7.

Status: skeleton. Phase 1 fills the bodies.

Output is byte-identical for the same input. Plan section 13.1, invariant 13.
Sort keys, separators and encoding are fixed here so a rebuild with no new
filings produces no diff.

Shards are named by `scripts/shard.py`. The stock shard holds up to 50 holders,
`topByWeight` up to 10, `added` and `trimmed` up to 5. The fund shard holds up
to 200 positions and a `remaining` object for the rest, so
`sum(positions.value) + remaining.value == stockValue`.
"""

from __future__ import annotations


def dumps(obj) -> str:
    """Stable JSON: sorted keys, no spaces after separators, trailing newline."""
    raise NotImplementedError("Phase 1")


def build_stock_shards(stocks: list[dict]) -> dict:
    """Return {relative path: JSON text} for the 512 stock shards."""
    raise NotImplementedError("Phase 1")


def build_fund_shards(funds: list[dict]) -> dict:
    """Return {relative path: JSON text} for the 512 fund shards."""
    raise NotImplementedError("Phase 1")


def build_indexes(stocks: list[dict], funds: list[dict]) -> dict:
    """Return the index, top, holders-pages, meta, source and RSS files."""
    raise NotImplementedError("Phase 1")


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Phase 1")
