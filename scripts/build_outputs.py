"""Write the public holdings tree from the database. Plan section 7.

The detail table holds about 3.4 million rows per quarter. Asking the database
one question per ticker is far too slow, so this reads each quarter once, in
key order, and merges the two quarters as it goes. Memory stays at one company
(or one fund) at a time.

Compact JSON: the files are machine input for a build, not something a person
reads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    # Allow `python3 scripts/build_outputs.py` as well as `python3 -m scripts.build_outputs`.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import copy as copy_rules  # noqa: E402
from scripts.cusip_map import normalize  # noqa: E402
from scripts.normalize import connect, load_splits, status  # noqa: E402
from scripts.shard import fnv1a32  # noqa: E402

SHARDS = 512
HOLDER_TOP = 50
SHARD_TOP = 10
HOLDER_WEIGHT = 10
MOVE_TOP = 5
FUND_OPTIONS = 20
FUND_EXITS = 10
LATEST_FILINGS = 500
HOLDERS_PAGES = 500

CUSIP_RE = re.compile(r"^[0-9A-Z]{8}[0-9]$")
# A real ticker: one to ten characters, a letter first. OpenFIGI answers with
# placeholder codes such as 2655389D for a CUSIP it cannot name, and those are
# not tickers.
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

SHARES_BY_CUSIP = """
SELECT cusip, cik, sum(shares) AS shares, sum(value) AS value
FROM positions
WHERE period = ? AND put_call = '' AND share_type != 'PRN' AND cusip != ''
GROUP BY cusip, cik
ORDER BY cusip
"""

SHARES_BY_CIK = """
SELECT cik, cusip, max(issuer) AS issuer, sum(shares) AS shares, sum(value) AS value
FROM positions
WHERE period = ? AND put_call = '' AND share_type != 'PRN' AND cusip != ''
GROUP BY cik, cusip
ORDER BY cik
"""

OPTIONS_BY_CIK = """
SELECT cik, cusip, max(issuer) AS issuer, max(put_call) AS put_call,
       sum(shares) AS shares, sum(value) AS value
FROM positions
WHERE period = ? AND put_call != ''
GROUP BY cik, cusip, put_call
ORDER BY cik
"""


def _dump(path: Path, payload) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    path.write_text(text, encoding="utf-8")
    return len(text)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def deadline_for(period: str) -> str:
    """45 days after the quarter end. Plan section 6.8."""
    year, month, _day = (int(part) for part in period.split("-"))
    end = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
    return (end + timedelta(days=45)).isoformat()


def period_status(period: str, today: str | None = None) -> str:
    """Open until the deadline plus 7 days."""
    today = today or date.today().isoformat()
    deadline = date.fromisoformat(deadline_for(period))
    return "open" if date.fromisoformat(today) <= deadline + timedelta(days=7) else "complete"


def security_url(accession: str, cik: str) -> str:
    bare = accession.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{bare}/{accession}-index.htm"


def _weight(value: int, total: int) -> float:
    return round(value / total, 4) if total else 0.0


def shard_name(prefix: str, key: str) -> str:
    return f"{prefix}/shard-{fnv1a32(key) % SHARDS:03d}.json"


def _grouped(cursor):
    """Yield (key, rows) for a cursor whose first column is the key, in order."""
    current = None
    bucket: list[tuple] = []
    for row in cursor:
        if row[0] != current:
            if bucket:
                yield current, bucket
            current, bucket = row[0], []
        bucket.append(tuple(row[1:]))
    if bucket:
        yield current, bucket


def _merge(*cursors):
    """Merge sorted keyed cursors, yielding (key, [rows_from_each])."""
    streams = [_grouped(cursor) for cursor in cursors]
    heads = [next(stream, None) for stream in streams]
    while any(head is not None for head in heads):
        present = [head for head in heads if head is not None]
        key = min(head[0] for head in present)
        rows = [head[1] if head is not None and head[0] == key else [] for head in heads]
        for index, head in enumerate(heads):
            if head is not None and head[0] == key:
                heads[index] = next(streams[index], None)
        yield key, rows


def build(conn, map_path: Path, out: Path, *, generated_at: str | None = None,
          last_check: str | None = None, source_commit: str = "0000000",
          repo: str = "TycoonCoder/tickerfile-13f", today: str | None = None) -> dict:
    generated_at = generated_at or _now()
    last_check = last_check or generated_at

    quarters = [row[0] for row in conn.execute(
        "SELECT DISTINCT period FROM stock_period ORDER BY period")]
    if not quarters:
        raise SystemExit("no data in the database")
    period = quarters[-1]
    prev = quarters[-2] if len(quarters) > 1 else None
    deadline = deadline_for(period)
    pstatus = period_status(period, today)

    raw = json.loads(map_path.read_text(encoding="utf-8")) if map_path.exists() else {}
    mapping = normalize(raw)
    securities: dict[str, dict] = {}
    for cusip, entry in mapping.items():
        ticker = (entry or {}).get("ticker")
        if not ticker or not TICKER_RE.fullmatch(ticker):
            continue
        securities[cusip] = {**entry, "name": entry.get("name") or ticker}
    cusip_ticker = {cusip: entry["ticker"] for cusip, entry in securities.items()}

    # One primary CUSIP per ticker: the one with the largest reported value.
    primary: dict[str, str] = {}
    primary_value: dict[str, int] = {}
    for cusip, value in conn.execute(
            "SELECT cusip, value FROM stock_period WHERE period = ?", (period,)):
        ticker = cusip_ticker.get(cusip)
        if ticker and (ticker not in primary or value > primary_value[ticker]):
            primary[ticker] = cusip
            primary_value[ticker] = value

    history: dict[str, list[dict]] = {}
    for cusip, q, holders, shares, value in conn.execute(
            "SELECT cusip, period, holders, shares, value FROM stock_period ORDER BY period DESC"):
        if cusip in cusip_ticker:
            history.setdefault(cusip, []).append(
                {"period": q, "holders": holders, "shares": shares, "value": value})

    funds = {row[0]: row for row in conn.execute(
        "SELECT cik, name, filed, reported_total, stock_value, option_value, non_stock_value,"
        " position_count, option_count, top10_value, amended, combination FROM fund_period"
        " WHERE period = ?", (period,))}
    prev_funds = {row[0]: row for row in conn.execute(
        "SELECT cik, name, reported_total, position_count FROM fund_period WHERE period = ?",
        (prev,))} if prev else {}
    splits = load_splits(conn, period) if prev else {}

    filings_by_cik: dict[str, list] = {}
    for cik, accession, form, filed, amendment_type in conn.execute(
            "SELECT cik, accession, form, filed, amendment_type FROM filings"
            " WHERE period = ? ORDER BY filed DESC, accession DESC", (period,)):
        filings_by_cik.setdefault(cik, []).append((accession, form, filed, amendment_type))

    stocks_by_cusip = {(row[0], row[1]): (row[2], row[3], row[4]) for row in conn.execute(
        "SELECT cusip, period, holders, shares, value FROM stock_period")}

    stock_shards: dict[str, dict] = {}
    full_entries: dict[str, dict] = {}
    stocks_index: list[dict] = []
    split_adjusted = no_prior = 0

    now_cursor = conn.execute(SHARES_BY_CUSIP, (period,))
    prev_cursor = conn.execute(SHARES_BY_CUSIP, (prev,)) if prev else iter(())
    for cusip, streams in _merge(now_cursor, prev_cursor):
        totals = stocks_by_cusip.get((cusip, period))
        if not totals:
            continue
        entry, counts = _stock_entry(
            cusip, totals, stocks_by_cusip.get((cusip, prev)) if prev else None,
            streams[0], streams[1] if prev else [], funds, prev_funds, splits,
            history.get(cusip, []), deadline, pstatus)
        split_adjusted += counts[0]
        no_prior += counts[1]
        ticker = cusip_ticker.get(cusip)
        if not ticker or primary.get(ticker) != cusip:
            continue
        stocks_index.append({"ticker": ticker, "name": securities[cusip]["name"],
                             "cusip": cusip, "holders": entry["holders"],
                             "value": entry["value"]})
        full_entries[ticker] = entry
        stock_shards.setdefault(shard_name("stocks", ticker), {})[ticker] = {
            **entry, "top": entry["top"][:SHARD_TOP]}

    stocks_index.sort(key=lambda row: (-row["value"], row["ticker"]))
    # The holders page renders on request, not at build. The Worker reads the
    # page data from the asset store, so one small file per shard keeps the
    # read at about 20 KB instead of one 7 MB file.
    page_shards: dict[str, dict] = {}
    for row in stocks_index[:HOLDERS_PAGES]:
        # A page needs at least five holders: the site does not index a page
        # below that, and early in a new quarter a stock can have one or two.
        if row["holders"] < 5:
            continue
        ticker = row["ticker"]
        name = f"stocks/pages-{fnv1a32(ticker) % SHARDS:03d}.json"
        page_shards.setdefault(name, {})[ticker] = full_entries[ticker]

    _dump(out / "stocks/index.json", {"v": 3, "stocks": stocks_index})
    for name, pages in sorted(page_shards.items()):
        _dump(out / name, {"v": 3, "pages": pages})
    legacy_pages = out / "stocks/holders-pages.json"
    if legacy_pages.exists():
        legacy_pages.unlink()
    for name, payload in sorted(stock_shards.items()):
        _dump(out / name, {"v": 3, **payload})

    # Funds. One file per fund, so a fund page downloads only that fund.
    fund_index: list[dict] = []
    fund_top: list[dict] = []
    fund_history: dict[str, list[dict]] = {}
    for cik, q, total, stock, count in conn.execute(
            "SELECT cik, period, reported_total, stock_value, position_count FROM fund_period"
            " ORDER BY period DESC"):
        fund_history.setdefault(cik, []).append(
            {"period": q, "reportedTotal": total, "stockValue": stock, "count": count})

    share_now = conn.execute(SHARES_BY_CIK, (period,))
    share_prev = conn.execute(SHARES_BY_CIK, (prev,)) if prev else iter(())
    option_now = conn.execute(OPTIONS_BY_CIK, (period,))
    for cik, streams in _merge(share_now, share_prev, option_now):
        row = funds.get(cik)
        if row is None:
            continue
        entry = _fund_entry(cik, row, period, prev, prev_funds, fund_history.get(cik, []),
                            splits, streams[0], streams[1] if prev else [], streams[2],
                            filings_by_cik.get(cik, []), cusip_ticker)
        _dump(out / f"funds/{cik}.json", {"v": 3, cik: entry})
        top = entry["positions"][0] if entry["positions"] else None
        fund_index.append({
            "cik": cik, "name": entry["name"], "period": entry["period"], "filed": entry["filed"],
            "reportedTotal": entry["reportedTotal"], "count": entry["count"],
            "top": {"ticker": (top["ticker"] or "N/A") if top else "N/A",
                    "weight": top["weight"] if top else 0.0},
            "new": entry["new"], "exited": entry["exited"], "amended": entry["amended"],
            "optionCount": entry["optionCount"],
        })
        fund_top.append({"cik": cik, "name": entry["name"],
                         "reportedTotal": entry["reportedTotal"], "count": entry["count"],
                         "top10": entry["top10"], "new": entry["new"], "exited": entry["exited"]})

    fund_index.sort(key=lambda row: (-row["reportedTotal"], row["cik"]))
    fund_top.sort(key=lambda row: -row["reportedTotal"])
    total_value = sum(row["reportedTotal"] for row in fund_index)
    total_positions = sum(row["count"] for row in fund_index)
    _dump(out / "funds/index.json", {"v": 3, "funds": fund_index})
    _dump(out / "funds/top.json", {
        "v": 3, "period": period, "top": fund_top[:25],
        "counts": {"funds": len(fund_index), "positions": total_positions,
                   "reportedTotal": total_value, "tickers": len(stocks_index)},
    })
    # Drop the old shard files: a fund used to live in funds/shard-NNN.json.
    for stale in (out / "funds").glob("shard-*.json"):
        stale.unlink()

    _dump(out / "securities.json", {"v": 3, "securities": securities})

    latest = _latest_filings(conn, period)
    _dump(out / "filings/latest.json", {"v": 3, "filings": latest})
    (out / "filings").mkdir(parents=True, exist_ok=True)
    (out / "filings/feed.xml").write_text(_feed(latest, period), encoding="utf-8")

    unmapped = len({key[0] for key in stocks_by_cusip if key[1] == period} - set(securities))
    amendments = conn.execute(
        "SELECT count(*) FROM filings WHERE period = ? AND amendment_type IS NOT NULL",
        (period,)).fetchone()[0]
    combinations = conn.execute(
        "SELECT count(*) FROM fund_period WHERE period = ? AND combination = 1", (period,)).fetchone()[0]
    filings_count = conn.execute(
        "SELECT count(*) FROM filings WHERE period = ?", (period,)).fetchone()[0]

    meta = {
        "v": 3,
        "generatedAt": generated_at,
        "lastEdgarCheck": last_check,
        "latestPeriod": period,
        "periodStatus": pstatus,
        "deadline": deadline,
        "quarters": quarters[-12:],
        "counts": {"filings": filings_count, "funds": len(fund_index),
                   "positions": total_positions, "tickers": len(stocks_index)},
        "quality": {
            "unmappedCusips": max(unmapped, 0),
            "amendmentsApplied": amendments,
            "noPriorFilings": no_prior,
            "combinationReports": combinations,
            "splitAdjustedPositions": split_adjusted,
            "parseFailures": 0,
        },
        "copyRules": copy_rules.COPY_RULES,
        "source": "SEC Form 13F data sets and EDGAR",
        "notes": [
            "A fund is a 13F filer: an institution that manages over $100 million.",
            "Mutual funds and ETFs file N-PORT, not 13F, so they are not here.",
            "Options are shown apart from shares and never enter a share count.",
            "Values are as filed and are not audited.",
            "One CUSIP per ticker: a second share class is not merged into the entry.",
        ],
    }
    _dump(out / "meta.json", meta)

    digest = _tree_digest(out)
    _dump(out / "source.json", {"v": 3, "repo": repo, "commit": source_commit,
                                "generatedAt": generated_at, "sha256": digest})
    return {"period": period, "stocks": len(stocks_index), "funds": len(fund_index),
            "holders_pages": sum(len(pages) for pages in page_shards.values()),
            "bytes": sum(f.stat().st_size for f in out.rglob("*") if f.is_file()),
            "unmapped": max(unmapped, 0), "digest": digest}


def _stock_entry(cusip: str, totals, prev_totals, now_rows: list[tuple],
                 prev_rows: list[tuple], funds: dict, prev_funds: dict,
                 splits: dict, history: list[dict], deadline: str,
                 pstatus: str) -> tuple[dict, tuple[int, int]]:
    holders, shares, value = totals
    prev_holders = prev_totals[0] if prev_totals else 0
    prev_shares_total = prev_totals[1] if prev_totals else 0

    factor = splits.get(cusip)
    prev_by_cik = {cik: (amount, position_value) for cik, amount, position_value in prev_rows}
    split_adjusted = no_prior = 0
    holder_rows: list[dict] = []
    comparable_now = comparable_prev = comparable_count = added_share = 0
    added: list[dict] = []
    trimmed: list[dict] = []
    new_rows: list[dict] = []

    for cik, amount, position_value in now_rows:
        prior = prev_by_cik.get(cik)
        prev_shares = prior[0] if prior else None
        adjusted = False
        if prev_shares and factor:
            prev_shares = int(prev_shares * factor)
            adjusted = True
            split_adjusted += 1
        state = status(amount, prev_shares)
        if state == "no_prior":
            no_prior += 1
        fund = funds.get(cik)
        row = {
            "cik": cik,
            "name": (fund[1] if fund else None) or (prev_funds[cik][1] if cik in prev_funds else cik),
            "shares": amount,
            "value": position_value,
            "weight": _weight(position_value, fund[4] if fund else 0),
            "prevShares": prev_shares,
            "status": state,
            "splitAdjusted": adjusted,
            "filed": fund[2] if fund else "",
        }
        holder_rows.append(row)

        if prev_shares is not None:
            comparable_count += 1
            comparable_now += amount
            comparable_prev += prev_shares
            if amount > prev_shares:
                added_share += 1
            delta = amount - prev_shares
            if delta:
                move = {"cik": cik, "name": row["name"], "deltaShares": delta,
                        "weight": row["weight"]}
                (added if delta > 0 else trimmed).append(move)
        else:
            new_rows.append(row)

    exits = [
        {"cik": cik, "name": prev_funds[cik][1] if cik in prev_funds else cik,
         "prevShares": amount, "prevValue": position_value}
        for cik, (amount, position_value) in prev_by_cik.items() if cik not in
        {row["cik"] for row in holder_rows}
    ]

    holder_rows.sort(key=lambda row: (-row["value"], -row["shares"], row["cik"]))
    added.sort(key=lambda row: -row["deltaShares"])
    trimmed.sort(key=lambda row: row["deltaShares"])
    exits.sort(key=lambda row: -row["prevValue"])
    top10_shares = sum(row["shares"] for row in sorted(
        holder_rows, key=lambda row: -row["shares"])[:10])
    top10_share = round(top10_shares / shares, 4) if shares else 0.0
    net_change = ((shares - prev_shares_total) / prev_shares_total) if prev_shares_total else 0.0
    comparable_change = ((comparable_now - comparable_prev) / comparable_prev) if comparable_prev else 0.0

    facts = {
        "period": history[0]["period"] if history else deadline,
        "periodStatus": pstatus, "deadline": deadline,
        "holders": holders, "prevHolders": prev_holders, "shares": shares, "value": value,
        "top10Share": top10_share, "added": added, "trimmed": trimmed,
        "new": len(new_rows), "exited": len(exits),
        "largestNew": {"name": new_rows[0]["name"], "value": new_rows[0]["value"]} if new_rows else None,
        "largestExit": {"name": exits[0]["name"], "value": exits[0]["prevValue"]} if exits else None,
        "comparable": {"count": comparable_count, "change": comparable_change,
                       "addedShare": (added_share / comparable_count) if comparable_count else 0.0},
        "netChange": net_change,
    }
    facts["period"] = history[0]["period"] if history else deadline

    entry = {
        "period": facts["period"],
        "periodStatus": pstatus,
        "deadline": deadline,
        "filedThrough": max((row["filed"] for row in holder_rows if row["filed"]), default=deadline),
        "holders": holders,
        "prevHolders": prev_holders,
        "shares": shares,
        "value": value,
        "own": None,
        "top10Share": top10_share,
        "top": holder_rows[:HOLDER_TOP],
        "topByWeight": sorted(holder_rows, key=lambda row: -row["weight"])[:HOLDER_WEIGHT],
        "added": added[:MOVE_TOP],
        "trimmed": trimmed[:MOVE_TOP],
        "changed": copy_rules.stock_changed(facts),
        "interpretation": copy_rules.stock_interpretation(facts),
        "history": history[:12],
    }
    return entry, (split_adjusted, no_prior)


def _fund_entry(cik: str, row, period: str, prev: str | None, prev_funds: dict,
                history: list[dict], splits: dict, now_rows: list[tuple],
                prev_rows: list[tuple], option_rows: list[tuple],
                filing_rows: list[tuple], cusip_ticker: dict[str, str]) -> dict:
    (_cik, name, filed, reported_total, stock_value, option_value, non_stock_value,
     count, option_count, top10_value, amended, combination) = row

    prev_by_cusip = {cusip.upper(): shares for cusip, _issuer, shares, _value in prev_rows}
    positions = []
    for cusip, issuer, shares, value in sorted(
            now_rows, key=lambda item: (-item[3], -item[2], item[0])):
        cusip = cusip.upper()
        if not CUSIP_RE.match(cusip):
            continue
        prior = prev_by_cusip.get(cusip)
        factor = splits.get(cusip)
        adjusted = False
        if prior and factor:
            prior = int(prior * factor)
            adjusted = True
        positions.append({
            "cusip": cusip, "ticker": cusip_ticker.get(cusip), "issuer": issuer or cusip,
            "shares": shares, "value": value, "weight": _weight(value, stock_value),
            "status": status(shares, prior), "splitAdjusted": adjusted,
        })

    options = []
    for cusip, issuer, put_call, shares, value in sorted(option_rows, key=lambda item: -item[4]):
        key = cusip.upper()
        if not CUSIP_RE.match(key):
            continue
        if len(options) >= FUND_OPTIONS:
            break
        options.append({
            "cusip": key, "ticker": cusip_ticker.get(key), "issuer": issuer or key,
            "putCall": "Put" if put_call.upper().startswith("P") else "Call",
            "shares": shares, "value": value, "weight": _weight(value, reported_total),
        })

    now_cusips = {cusip.upper() for cusip, _issuer, _shares, _value in now_rows}
    exits = sorted(
        ({"cusip": cusip.upper(), "ticker": cusip_ticker.get(cusip.upper()), "issuer": issuer or cusip,
          "prevShares": shares, "prevValue": value}
         for cusip, issuer, shares, value in prev_rows if cusip.upper() not in now_cusips
         and CUSIP_RE.match(cusip.upper())),
        key=lambda item: -item["prevValue"])[:FUND_EXITS]
    exited_count = sum(1 for cusip, *_ in prev_rows if cusip.upper() not in now_cusips)
    new_count = sum(1 for cusip, *_ in now_rows if cusip.upper() not in prev_by_cusip) if prev else 0

    prev_count = prev_funds[cik][3] if cik in prev_funds else 0
    filings = [{"accession": accession, "form": form, "filed": filed_date, "period": period,
                "amendmentType": amendment_type, "url": security_url(accession, cik)}
               for accession, form, filed_date, amendment_type in filing_rows]

    facts = {
        "period": period, "count": count, "reportedTotal": reported_total,
        "top10": _weight(top10_value, reported_total), "new": new_count,
        "exited": exited_count,
        "largestNew": positions[0] if new_count and positions else None,
        "largestExit": exits[0] if exits else None, "optionCount": option_count,
        "topPosition": positions[0] if positions else None,
        "topWeight": positions[0]["weight"] if positions else 0.0,
    }

    return {
        "name": name,
        "period": period,
        "filed": filed,
        "reportedTotal": reported_total,
        "stockValue": stock_value,
        "optionValue": option_value,
        "nonStockValue": non_stock_value,
        "count": count,
        "optionCount": option_count,
        "prevCount": prev_count,
        "top10": _weight(top10_value, reported_total),
        "new": new_count,
        "exited": exited_count,
        "amended": bool(amended),
        "combination": bool(combination),
        "changed": copy_rules.fund_changed(facts),
        "interpretation": copy_rules.fund_interpretation(facts),
        "positions": positions,
        "options": options,
        # Share rows left out of `positions`: only a CUSIP that is not valid
        # reaches this list. Option rows never count as positions here.
        "remaining": {"count": max(len(now_rows) - len(positions), 0),
                      "value": max(stock_value - sum(p["value"] for p in positions), 0)},
        "exits": exits,
        "filings": filings,
        "history": history[:12],
    }


def _latest_filings(conn, period: str) -> list[dict]:
    totals = dict(conn.execute(
        "SELECT accession, sum(value) FROM positions GROUP BY accession").fetchall())
    rows = conn.execute(
        "SELECT accession, cik, name, form, period, filed FROM filings"
        " ORDER BY filed DESC, accession DESC LIMIT ?", (LATEST_FILINGS,)).fetchall()
    out = []
    for accession, cik, name, form, fperiod, filed in rows:
        total = totals.get(accession)
        if form.startswith("13F-NT"):
            total = None
        out.append({"accession": accession, "cik": cik, "name": name or f"CIK {cik}",
                    "form": form, "period": fperiod, "filed": filed,
                    "reportedTotal": total, "url": security_url(accession, cik)})
    return out


def _feed(filings: list[dict], period: str) -> str:
    from email.utils import format_datetime

    items = []
    for row in filings[:100]:
        stamp = datetime.fromisoformat(row["filed"] + "T12:00:00+00:00")
        title = f"{row['name']} filed {row['form']}"
        items.append(
            "    <item>\n"
            f"      <title>{_xml(title)}</title>\n"
            f"      <link>{_xml(row['url'])}</link>\n"
            f"      <guid isPermaLink=\"false\">{_xml(row['accession'])}</guid>\n"
            f"      <pubDate>{format_datetime(stamp)}</pubDate>\n"
            f"      <description>{_xml(row['name'])} reported holdings at {period}.</description>\n"
            "    </item>")
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<rss version="2.0">\n  <channel>\n'
        "    <title>TickerFile: latest 13F filings</title>\n"
        "    <link>https://tickerfile.com/holdings</link>\n"
        "    <description>Form 13F filings as they arrive on EDGAR.</description>\n"
        "    <language>en-us</language>\n"
        + "\n".join(items) + "\n  </channel>\n</rss>\n")


def _xml(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _tree_digest(out: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in out.rglob("*") if p.is_file() and p.name != "source.json"):
        digest.update(str(path.relative_to(out)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the holdings tree from the database.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--out", required=True, help="output folder, e.g. out/holdings")
    parser.add_argument("--map", default="cusip-map.json")
    parser.add_argument("--commit", default="0000000")
    parser.add_argument("--repo", default="TycoonCoder/tickerfile-13f")
    parser.add_argument("--last-check", default=None)
    parser.add_argument("--today", default=None, help="YYYY-MM-DD, for a reproducible rebuild")
    args = parser.parse_args(argv)

    if not Path(args.db).exists():
        raise SystemExit(f"no database at {args.db}: run the ZIP backfill and the poll first")
    conn = connect(args.db)
    result = build(
        conn, Path(args.map), Path(args.out), source_commit=args.commit,
        repo=args.repo, last_check=args.last_check, today=args.today)
    conn.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
