"""Seen accessions, last check, cache handling. Plan section 6.3.

Status: skeleton. Phase 1 fills the bodies.

`seen/` holds one empty file per accession, named by the accession, so a poll
run can tell a new filing from one it already handled. The last check time and
the last dispatch time live next to it. The SQLite cache lives in `/tmp` and is
restored from `actions/cache`; it is never committed. Plan section 10.5.
"""

from __future__ import annotations


def seen_accessions(root: str = "seen") -> set[str]:
    """Return the accessions already handled."""
    raise NotImplementedError("Phase 1")


def mark_seen(accession: str, root: str = "seen") -> None:
    """Record an accession as handled."""
    raise NotImplementedError("Phase 1")


def read_last_check(path: str = "seen/last-check.json") -> dict:
    """Return the last check and last dispatch times."""
    raise NotImplementedError("Phase 1")


def write_last_check(data: dict, path: str = "seen/last-check.json") -> None:
    """Write the last check and last dispatch times."""
    raise NotImplementedError("Phase 1")
