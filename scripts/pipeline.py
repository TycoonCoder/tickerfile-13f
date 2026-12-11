"""Run the whole build in order: ingest, aggregate, splits, outputs.

Plan section 12.9. One command rebuilds the tree from the ZIPs on disk. The
ZIPs are the only input besides the CUSIP map, so a run in CI and a run on a
laptop give the same files.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    # Allow `python3 scripts/pipeline.py` as well as `python3 -m scripts.pipeline`.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import build_outputs, normalize  # noqa: E402

DETAIL_PERIODS = 2


def discover(zips: Path) -> list[tuple[str, Path]]:
    """Period/ZIP pairs, oldest first. The file name is the period."""
    pairs = []
    for path in sorted(zips.glob("*.zip")):
        try:
            _ = [int(part) for part in path.stem.split("-")]
        except ValueError:
            continue
        if len(path.stem.split("-")) != 3:
            continue
        pairs.append((path.stem, path))
    return pairs


def ingest_all(db: Path, zips: Path, log=print) -> list[str]:
    conn = normalize.open_db(db)
    pairs = discover(zips)
    if not pairs:
        raise SystemExit(f"no data set ZIPs in {zips}")
    for index, (period, path) in enumerate(pairs):
        info = normalize.ingest_period(conn, path, period)
        aggregate = normalize.aggregate_period(conn, period)
        splits = normalize.detect_splits(conn, period, pairs[index - 1][0]) if index else 0
        keep = tuple(p for p, _ in pairs[max(0, index - DETAIL_PERIODS + 1):index + 1])
        normalize.drop_detail_before(conn, keep)
        log(f"{period}  filings {info['filings']:,}  effective {info['effective']:,}"
            f"  rows {info['rows']:,}  stocks {aggregate['stocks']:,}"
            f"  funds {aggregate['funds']:,}  splits {splits}")
    conn.close()
    return [period for period, _ in pairs]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the public holdings tree.")
    parser.add_argument("--zips", default="/tmp/13f", help="folder of period ZIPs")
    parser.add_argument("--db", default="/tmp/13f/13f.sqlite")
    parser.add_argument("--out", help="output folder, e.g. out/holdings; required unless --skip-build")
    parser.add_argument("--map", default="cusip-map.json")
    parser.add_argument("--commit", default="0000000")
    parser.add_argument("--skip-ingest", action="store_true")
    parser.add_argument("--skip-build", action="store_true",
                        help="ingest only; the daily poll builds the tree after mapping")
    args = parser.parse_args(argv)

    if not args.skip_ingest:
        periods = ingest_all(Path(args.db), Path(args.zips))
    else:
        periods = []
    if args.skip_build:
        print(json.dumps({"periods": periods, "built": False}, indent=1))
        return 0
    if not args.out:
        parser.error("--out is required unless --skip-build")

    conn = normalize.connect(args.db)
    result = build_outputs.build(
        conn, Path(args.map), Path(args.out), source_commit=args.commit)
    conn.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
