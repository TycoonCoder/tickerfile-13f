"""The last successful EDGAR check. Plan section 6.3.

One small JSON file in `seen/`, committed with the output tree. It tells the
next poll where to start: a few days before the last successful check, so a
late index row or a filing that arrived after the run is still picked up.

The file moves forward only after a run that built a valid tree. A failed
build leaves it alone, so the next run covers the same days again. The
database is the other half of the state: an accession already in the
`filings` table is skipped, so the overlap costs one index request, not a
second download.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

DEFAULT_PATH = "seen/last-check.json"
OVERLAP_DAYS = 3


def read_last_check(path: str | Path = DEFAULT_PATH) -> dict:
    """Return the state file, or an empty dict when it does not exist."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_last_check(data: dict, path: str | Path = DEFAULT_PATH) -> None:
    """Write the state file atomically."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".last-check-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=1, sort_keys=True)
            stream.write("\n")
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def overlaps(last_check: str, days: int = OVERLAP_DAYS) -> str:
    """The start date for a run: a little before the last successful check."""
    try:
        day = date.fromisoformat(last_check)
    except (TypeError, ValueError):
        raise ValueError(f"not a date: {last_check!r}")
    return (day - timedelta(days=days)).isoformat()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record the last successful EDGAR check.")
    parser.add_argument("--path", default=DEFAULT_PATH)
    parser.add_argument("--date", required=True, help="YYYY-MM-DD of the check")
    parser.add_argument("--accessions", type=int, default=0,
                        help="how many new filings this run wrote")
    args = parser.parse_args(argv)
    if not args.date:
        parser.error("--date is empty")
    previous = read_last_check(args.path)
    write_last_check(
        {
            "lastCheck": args.date,
            "newFilings": args.accessions,
            "previousCheck": previous.get("lastCheck"),
        },
        args.path,
    )
    print(f"last check {args.date}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
