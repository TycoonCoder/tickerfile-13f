"""Invariants and the quality report. Plan section 13.1.

Status: skeleton. Phase 1 fills the bodies.

The job fails on any of these:

1. A 13F-HR with no information table.
2. A negative share count or value.
3. A broken total identity:
   reportedTotal = stockValue + optionValue + nonStockValue.
4. A position lost from `positions + remaining`.
5. A shard that will not write.
6. A copy test that fails.

Parse failures are quarantined and counted, never dropped silently.
"""

from __future__ import annotations


class InvariantError(Exception):
    """The output tree breaks a rule in plan section 13.1."""


def check_fund(fund: dict) -> None:
    """Check one fund entry. Raises InvariantError."""
    raise NotImplementedError("Phase 1")


def check_stock(stock: dict) -> None:
    """Check one stock entry. Raises InvariantError."""
    raise NotImplementedError("Phase 1")


def quality_report(tree: dict) -> dict:
    """Return the counts that go into `meta.json` `quality`."""
    raise NotImplementedError("Phase 1")
