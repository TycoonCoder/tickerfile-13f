"""Download and import the quarterly 13F data sets. Plan sections 6.4 and 12.1.

Status: skeleton. Phase 1 fills the bodies.

One ZIP per quarter, about 96 MB, three tables: SUBMISSION, COVERPAGE,
INFOTABLE. The reader streams the TSV rows out of the ZIP. It never extracts the
whole archive and never holds the 3.8 million INFOTABLE rows in memory.

Values are whole dollars for periods from 2023-01-03 and thousands before. The
12-quarter window starts after that change, so the default path needs no
conversion. The branch stays for older data. Plan section 6.4.
"""

from __future__ import annotations


def quarter_from_period(period: str) -> str:
    """Return the data set name for a period, e.g. 2026-09-30 -> 2026q3."""
    raise NotImplementedError("Phase 1")


def download_quarter(quarter: str, dest: str) -> str:
    """Download one quarterly ZIP and return its path. Skips a file already there."""
    raise NotImplementedError("Phase 1")


def iter_rows(zip_path: str, table: str):
    """Yield one dict per TSV row for a named table, straight from the ZIP."""
    raise NotImplementedError("Phase 1")


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Phase 1")
