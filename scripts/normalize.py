"""Amendments, aggregation, status and split detection. Plan sections 6.5 and 6.7.

Status: skeleton. Phase 1 fills the bodies.

The rules this file must implement, in order:

1. Sum duplicate CUSIP rows for one (cik, period, cusip, putCall).
2. Keep options out of share totals, weights and ownership.
3. Apply the amendment chain: a restatement replaces, a new-holdings amendment
   adds after the base or the latest restatement, and an amendment never crosses
   a period.
4. Compare shares, not dollars, to set status.
5. Detect splits with the median value-per-share test. A weak signal gives
   `no_prior`, never a wrong `added`.
6. Never merge two CIKs, even when one owns the other.
"""

from __future__ import annotations


def effective_positions(filings: list[dict]) -> list[dict]:
    """Apply the amendment chain for one (cik, period) and return the holdings."""
    raise NotImplementedError("Phase 1")


def aggregate_rows(rows: list[dict]) -> list[dict]:
    """Sum duplicate CUSIP rows and drop options out of the share list."""
    raise NotImplementedError("Phase 1")


def classify(current: dict, prior: dict | None) -> str:
    """Return new, added, trimmed, held, no_prior or exited for one position."""
    raise NotImplementedError("Phase 1")


def split_factor(rows_current: list[dict], rows_prior: list[dict]) -> float | None:
    """Return 0.5, 0.333, 1/4 and so on when the two periods show a split."""
    raise NotImplementedError("Phase 1")
