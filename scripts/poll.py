"""Atom poll and new filing detection. Plan section 6.3, Tier 1.

Status: skeleton. Phase 1 fills the bodies.

Read the `getcurrent` Atom feed, drop accessions already in `seen/`, then write
the fund entry, append to `filings/latest.json`, rewrite the feed and `meta.json`.
Dispatch the site only when the last dispatch was 55 or more minutes ago.
"""

from __future__ import annotations


def current_feed() -> str:
    """Return the Atom feed body for type 13F."""
    raise NotImplementedError("Phase 1")


def new_accessions(feed_xml: str, seen: set[str]) -> list[str]:
    """Return the accessions in the feed that are not in `seen`, oldest first."""
    raise NotImplementedError("Phase 1")


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Phase 1")
