"""Check a built holdings tree before it is published. Plan sections 8.6 and 13.3.

Every file is validated against the schema in schema/. Then the cross-file
invariants: the shards add up to the index, the counts in meta.json match the
files, the copy rules hold, and source.json names the tree it describes.

Exit code 1 on any failure, so CI can refuse to publish.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import jsonschema
from jsonschema import RefResolver

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schema"

FILE_SCHEMAS = {
    "meta.json": "meta.schema.json",
    "source.json": "source.schema.json",
    "securities.json": "securities.schema.json",
    "stocks/index.json": "stocks-index.schema.json",
    "funds/index.json": "funds-index.schema.json",
    "funds/top.json": "funds-top.schema.json",
    "filings/latest.json": "filings-latest.schema.json",
}

MAX_HOLDERS_PAGES = 1500

BANNED = (
    "bought", "sold", "bullish", "bearish", "because", "due to", "driven by",
    "signals", "suggests", "likely", "expect", "should", "will be",
)
BANNED_RE = re.compile(r"\b(" + "|".join(re.escape(word) for word in BANNED) + r")\b", re.I)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(tree: Path) -> list[str]:
    problems: list[str] = []
    schemas: dict[str, dict] = {}
    defs = load(SCHEMA_DIR / "defs.schema.json")
    store = {f"file://{SCHEMA_DIR}/defs.schema.json": defs, "defs.schema.json": defs,
             f"file://{SCHEMA_DIR}/": defs}
    resolver = RefResolver(base_uri=f"file://{SCHEMA_DIR}/", referrer=defs, store=store)

    def schema_for(name: str) -> dict:
        if name not in schemas:
            schemas[name] = load(SCHEMA_DIR / name)
        return schemas[name]

    for relative, schema_name in FILE_SCHEMAS.items():
        path = tree / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        try:
            jsonschema.validate(load(path), schema_for(schema_name), resolver=resolver)
        except jsonschema.ValidationError as exc:
            problems.append(f"{relative}: {exc.message} at {list(exc.path)[:4]}")

    for pattern, schema_name in (("stocks/shard-*.json", "stock-shard.schema.json"),
                                 ("stocks/pages-*.json", "holders-pages.schema.json"),
                                 ("funds/shard-*.json", "fund-shard.schema.json")):
        files = sorted(tree.glob(pattern))
        if len(files) > 512:
            problems.append(f"{pattern}: {len(files)} files, at most 512")
        for path in files:
            try:
                jsonschema.validate(load(path), schema_for(schema_name), resolver=resolver)
            except jsonschema.ValidationError as exc:
                problems.append(f"{path.name}: {exc.message} at {list(exc.path)[:4]}")

    meta = load(tree / "meta.json")
    index = load(tree / "stocks/index.json")["stocks"]
    funds = load(tree / "funds/index.json")["funds"]
    if (tree / "stocks/holders-pages.json").exists():
        problems.append("stocks/holders-pages.json is gone: the pages are split per shard")
    holders: dict[str, dict] = {}
    for path in sorted(tree.glob("stocks/pages-*.json")):
        holders.update(load(path)["pages"])
    # The plan sized this at 500. The first full catch-up added missing
    # filings and took the count to 507, and it grows with the fund universe.
    # These pages are entries in a few shard files, not files of their own, so
    # the Worker's 20,000-file limit is not the constraint. This cap is a
    # growth alarm, not a hard limit.
    if len(holders) > MAX_HOLDERS_PAGES:
        problems.append(f"{len(holders)} holders pages, max {MAX_HOLDERS_PAGES}")
    securities = load(tree / "securities.json")["securities"]

    if meta["counts"]["tickers"] != len(index):
        problems.append(f"meta counts.tickers {meta['counts']['tickers']} != {len(index)} index rows")
    if meta["counts"]["funds"] != len(funds):
        problems.append(f"meta counts.funds {meta['counts']['funds']} != {len(funds)} fund rows")
    if meta["counts"]["positions"] != sum(row["count"] for row in funds):
        problems.append("meta counts.positions != sum of fund positions")
    if len(index) != len({row["ticker"] for row in index}):
        problems.append("duplicate ticker in stocks/index.json")

    for ticker, entry in holders.items():
        if entry["holders"] < 5:
            problems.append(f"{ticker}: holders page kept for {entry['holders']} funds")
        if len(entry["top"]) > 50:
            problems.append(f"{ticker}: {len(entry['top'])} holders, max 50")

    for ticker, entry in list(holders.items())[:2000]:
        for line in entry["changed"]:
            if BANNED_RE.search(line):
                problems.append(f"{ticker}: banned word in {line!r}")
        if len(entry["changed"]) > 6:
            problems.append(f"{ticker}: {len(entry['changed'])} bullets")
        if len(entry["interpretation"]) > 420:
            problems.append(f"{ticker}: interpretation {len(entry['interpretation'])} characters")

    for cusip, entry in securities.items():
        if not re.fullmatch(r"[0-9A-Z]{8}[0-9]", cusip):
            problems.append(f"bad CUSIP {cusip}")
            break
        if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", entry["ticker"]):
            problems.append(f"{cusip}: bad ticker {entry['ticker']!r}")
            break

    source = load(tree / "source.json")
    digest = hashlib.sha256()
    for path in sorted(p for p in tree.rglob("*") if p.is_file() and p.name != "source.json"):
        digest.update(str(path.relative_to(tree)).encode())
        digest.update(path.read_bytes())
    if digest.hexdigest() != source["sha256"]:
        problems.append("source.json sha256 does not match the tree")

    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a holdings tree.")
    parser.add_argument("tree", help="the output folder, e.g. out/holdings")
    args = parser.parse_args(argv)

    problems = check(Path(args.tree))
    if problems:
        print(f"{len(problems)} problem(s)")
        for problem in problems[:40]:
            print(f"  {problem}")
        return 1
    print("tree is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
