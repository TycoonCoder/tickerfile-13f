#!/usr/bin/env python3
"""Compare a data set import with the EDGAR XML. Phase 0 step 4.

The quarterly data set is a copy of the filings. This tool checks the copy
against the source: for each chosen filer it reads the information table XML from
EDGAR and compares the row count and the total value with the numbers the import
made from the ZIP.

A filer is chosen only when the data set holds exactly one filing for it in the
period and that filing is a plain 13F-HR. An amendment would make the comparison
ambiguous: the copy holds both the base filing and the amendment, and the source
holds them in separate documents.

Usage:

    python3 scripts/compare_zip.py --zip /tmp/13f/2026q2.zip --period 2026-06-30
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.bootstrap import import_period  # noqa: E402
from scripts.fetch_fixtures import FetchFailed, filing_documents, get  # noqa: E402
from scripts.parse import (  # noqa: E402
    ParseError,
    is_cover_page,
    is_information_table,
    parse_cover_page,
    parse_information_table,
)


def edgar_filing(cik: str, accession: str) -> dict:
    """Read one filing from EDGAR and return its counts and values."""
    documents = filing_documents(cik, accession)
    cover = None
    tables = []
    for document in documents:
        body, status = get(document["url"])
        if status != 200:
            continue
        if cover is None and is_cover_page(body):
            cover = body
        elif is_information_table(body):
            # A large filer can split the table over more than one document.
            # Every one of them belongs to the filing.
            tables.append(body)

    if cover is None:
        raise ParseError(f"{accession} has no readable cover page")

    filing = parse_cover_page(cover)
    rows = [row for table in tables for row in parse_information_table(table)]

    reported = sum(row["value"] for row in rows)
    options = sum(row["value"] for row in rows if row["putCall"])
    stock = sum(
        row["value"] for row in rows if not row["putCall"] and row["shareType"] == "SH"
    )
    return {
        "cik": filing["cik"],
        "name": filing["name"],
        "form": filing["form"],
        "period": filing["period"],
        "positions": len(rows),
        "reportedTotal": reported,
        "stockValue": stock,
        "optionValue": options,
        "nonStockValue": reported - stock - options,
        "optionCount": sum(1 for row in rows if row["putCall"]),
        "bondCount": sum(1 for row in rows if not row["putCall"] and row["shareType"] == "PRN"),
    }


def choose(imported: dict, count: int) -> list[dict]:
    """Filers with exactly one plain 13F-HR in the period, largest first."""
    per_cik = Counter(entry["cik"] for entry in imported["byAccession"].values())
    candidates = [
        entry
        for entry in imported["byAccession"].values()
        if not entry["isAmendment"]
        and entry["form"] == "13F-HR"
        and per_cik[entry["cik"]] == 1
    ]
    candidates.sort(key=lambda entry: -entry["reportedTotal"])
    return candidates[:count]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", required=True)
    parser.add_argument("--period", required=True)
    parser.add_argument("--filers", type=int, default=10)
    parser.add_argument("--out", help="write the result as JSON")
    args = parser.parse_args(argv)

    imported = import_period(args.zip, args.period)
    print(
        f"import: {imported['funds']:,} funds, {imported['filings']:,} filings, "
        f"{imported['positions']:,} positions, ${imported['reportedTotal']:,}"
    )

    chosen = choose(imported, args.filers)
    results = []
    for entry in chosen:
        accession = next(
            acc
            for acc, row in imported["byAccession"].items()
            if row is entry
        )
        try:
            source = edgar_filing(entry["cik"], accession)
        except (FetchFailed, ParseError) as exc:
            print(f"  {entry['cik']} {entry['name'][:40]}: cannot read EDGAR: {exc}")
            continue
        results.append(
            {
                "accession": accession,
                "cik": entry["cik"],
                "name": entry["name"],
                "form": entry["form"],
                "period": imported["period"],
                "zip": {
                    "positions": entry["positions"],
                    "reportedTotal": entry["reportedTotal"],
                    "stockValue": entry["stockValue"],
                    "optionValue": entry["optionValue"],
                    "nonStockValue": entry["nonStockValue"],
                    "optionCount": entry["optionCount"],
                    "bondCount": entry["bondCount"],
                },
                "edgar": {
                    "positions": source["positions"],
                    "reportedTotal": source["reportedTotal"],
                    "stockValue": source["stockValue"],
                    "optionValue": source["optionValue"],
                    "nonStockValue": source["nonStockValue"],
                    "optionCount": source["optionCount"],
                    "bondCount": source["bondCount"],
                },
            }
        )

    print()
    print("| Filer | CIK | Positions ZIP | Positions EDGAR | Value ZIP | Value EDGAR | Gap |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for row in results:
        zp, ep = row["zip"], row["edgar"]
        gap = zp["reportedTotal"] - ep["reportedTotal"]
        print(
            f"| {row['name'][:36]} | {row['cik']} | {zp['positions']:,} | "
            f"{ep['positions']:,} | ${zp['reportedTotal']:,} | "
            f"${ep['reportedTotal']:,} | {gap:+,} |"
        )

    mismatches = [
        row
        for row in results
        if row["zip"]["positions"] != row["edgar"]["positions"]
        or row["zip"]["reportedTotal"] != row["edgar"]["reportedTotal"]
    ]
    print()
    print(f"compared {len(results)} filers, {len(mismatches)} with a gap")

    if args.out:
        Path(args.out).write_text(
            json.dumps(
                {
                    "period": args.period,
                    "import": {
                        key: value
                        for key, value in imported.items()
                        if key not in {"byCik", "byAccession"}
                    },
                    "filers": results,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"wrote {args.out}")

    return 0 if not mismatches else 1


if __name__ == "__main__":
    raise SystemExit(main())
