"""Fixed rules for the "what changed" bullets and the interpretation paragraph.

Plan section 8. Every string here is a template filled with a number from the
entry. There is no model and no free text. The same facts always give the same
bytes, so a golden test can pin them.

Numbers are formatted by hand, never by a locale call, so the result is the same
on every machine.
"""

from __future__ import annotations

COPY_RULES = 1

MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")

MAX_BULLETS = 6
MAX_INTERPRETATION = 420


def fmt_int(value: int) -> str:
    """1234567 -> '1,234,567'."""
    return f"{int(value):,}"


def fmt_shares(value: int) -> str:
    """Share counts: 3610000000 -> '3.61 billion', 12340000 -> '12.3 million'."""
    value = int(value)
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f} billion"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f} million"
    return f"{value:,}"


def fmt_money(value: int) -> str:
    """928000000000 -> '$928 billion', 412000000 -> '$412 million'."""
    value = int(value)
    if value >= 1_000_000_000_000:
        return f"${value / 1_000_000_000_000:.2f} trillion"
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.0f} billion"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.0f} million"
    return f"${value:,}"


def fmt_pct(ratio: float, sign: bool = False) -> str:
    """0.034 -> '3.4%'. With sign=True, '+3.4%'."""
    text = f"{abs(ratio) * 100:.1f}%"
    if sign:
        return ("+" if ratio > 0 else "-" if ratio < 0 else "") + text
    return text


def fmt_date(iso: str) -> str:
    """2026-09-30 -> '30 September 2026'."""
    year, month, day = iso.split("-")
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def _label(row: dict) -> str:
    """A ticker when the position has one, else the issuer name."""
    return row.get("ticker") or row.get("name") or row.get("issuer") or ""


def _more_fewer(value: float, word_more: str = "more", word_fewer: str = "fewer") -> str:
    return word_more if value > 0 else word_fewer


def stock_changed(facts: dict) -> list[str]:
    """The bullets for a stock entry. Plan section 8.3, rules 1-6, 8 and 9."""
    bullets: list[str] = []
    period = fmt_date(facts["period"])
    open_period = facts.get("periodStatus") == "open"

    if open_period and facts.get("expected"):
        reported = facts.get("filedCount") or facts["holders"]
        bullets.append(
            f"{fmt_int(reported)} of {fmt_int(facts['expected'])} funds have reported "
            f"so far. The deadline is {fmt_date(facts['deadline'])}.")

    if facts.get("prevHolders"):
        bullets.append(
            f"{fmt_int(facts['holders'])} funds reported {fmt_shares(facts['shares'])} "
            f"shares worth {fmt_money(facts['value'])} at {period}.")

        delta = facts["holders"] - facts["prevHolders"]
        if delta:
            bullets.append(
                f"{fmt_int(abs(delta))} {_more_fewer(delta)} funds reported a position "
                f"than in the prior quarter.")

    comparable = facts.get("comparable")
    if comparable and comparable["count"] >= 20 and comparable.get("change"):
        change = comparable["change"]
        bullets.append(
            f"Funds that filed both quarters held {fmt_pct(change)} "
            f"{_more_fewer(change)} shares.")

    added = facts.get("added") or []
    if added:
        first = added[0]
        bullets.append(
            f"The largest increase was {first['name']}, "
            f"with {fmt_int(first['deltaShares'])} more shares.")

    trimmed = facts.get("trimmed") or []
    if trimmed:
        first = trimmed[0]
        bullets.append(
            f"The largest decrease was {first['name']}, "
            f"with {fmt_int(abs(first['deltaShares']))} fewer shares.")

    if facts.get("exited") and facts.get("largestExit"):
        largest = facts["largestExit"]
        bullets.append(
            f"{fmt_int(facts['exited'])} funds exited. "
            f"The largest was {largest['name']}, at {fmt_money(largest['value'])}.")

    if facts.get("top10Share") is not None:
        bullets.append(
            f"The 10 largest holders hold {fmt_pct(facts['top10Share'])} of reported shares.")

    return bullets[:MAX_BULLETS]


def fund_changed(facts: dict) -> list[str]:
    """The bullets for a fund entry. Plan section 8.3, rules 2, 7, 8 and 10."""
    bullets: list[str] = []
    period = fmt_date(facts["period"])

    bullets.append(
        f"{fmt_int(facts['count'])} positions worth {fmt_money(facts['reportedTotal'])} "
        f"reported at {period}.")

    if facts.get("new") and facts.get("largestNew"):
        largest = facts["largestNew"]
        bullets.append(
            f"{fmt_int(facts['new'])} positions opened. "
            f"The largest was {_label(largest)}, "
            f"at {fmt_money(largest.get('value') or largest.get('prevValue') or 0)}.")

    if facts.get("exited") and facts.get("largestExit"):
        largest = facts["largestExit"]
        bullets.append(
            f"{fmt_int(facts['exited'])} positions exited. "
            f"The largest was {_label(largest)}, "
            f"at {fmt_money(largest.get('value') or largest.get('prevValue') or 0)}.")

    if facts.get("top10") is not None:
        bullets.append(
            f"The 10 largest positions are {fmt_pct(facts['top10'])} of reported value.")

    if facts.get("topPosition") and facts.get("topWeight"):
        top = facts["topPosition"]
        bullets.append(
            f"{_label(top)} is {fmt_pct(facts['topWeight'])} of the portfolio, "
            f"the highest weight among the 50 largest positions.")

    return bullets[:MAX_BULLETS]


def _fit(sentences: list[str]) -> str:
    """Join sentences until the length limit. Drop whole sentences, never cut one."""
    out = ""
    for sentence in sentences:
        candidate = (out + " " + sentence).strip()
        if len(candidate) > MAX_INTERPRETATION:
            break
        out = candidate
    return out


def stock_interpretation(facts: dict) -> str:
    """One of eight shapes, then up to two sentences with a number. Plan 8.4."""
    holders = facts["holders"]
    prev_holders = facts.get("prevHolders") or 0
    comparable = facts.get("comparable") or {}
    net = facts.get("netChange") or 0.0
    top10 = facts.get("top10Share") or 0.0
    added_share = comparable.get("addedShare") or 0.0

    if facts.get("periodStatus") == "open" and facts.get("coverage") is not None \
            and facts["coverage"] < 0.4:
        opening = "Filings are still arriving, so this is a partial picture."
    elif not prev_holders:
        opening = "This is the first quarter with comparable data for this company."
    elif holders < 5:
        opening = "Few institutions report a position, so the numbers move easily."
    elif net >= 0.02 and added_share >= 0.6:
        opening = "Reported ownership rose."
    elif net <= -0.02 and added_share <= 0.4:
        opening = "Reported ownership fell."
    elif abs(net) < 0.02 and (facts.get("new", 0) + facts.get("exited", 0)) >= holders * 0.10:
        opening = "The holder list changed more than the total."
    elif top10 >= 0.5:
        opening = "Ownership is concentrated."
    else:
        opening = "Reported ownership was close to unchanged."

    sentences = [opening]

    if prev_holders:
        delta = holders - prev_holders
        if delta:
            sentences.append(
                f"{fmt_int(abs(delta))} {_more_fewer(delta)} funds reported a position "
                f"than in the prior quarter.")
        if comparable.get("count", 0) >= 20 and comparable.get("change"):
            change = comparable["change"]
            sentences.append(
                f"The funds that filed both quarters held {fmt_pct(change)} "
                f"{_more_fewer(change)} shares.")

    added = (facts.get("added") or [None])[0]
    trimmed = (facts.get("trimmed") or [None])[0]
    if added and trimmed:
        sentences.append(
            f"The largest single increase, {fmt_int(added['deltaShares'])} shares at "
            f"{added['name']}, was larger than the largest decrease.")
    elif added:
        sentences.append(
            f"The largest single increase was {fmt_int(added['deltaShares'])} shares at "
            f"{added['name']}.")

    return _fit(sentences[:3])


def fund_interpretation(facts: dict) -> str:
    """Two sentences for a fund: size, then concentration."""
    sentences = [
        f"The fund reported {fmt_int(facts['count'])} positions worth "
        f"{fmt_money(facts['reportedTotal'])} at {fmt_date(facts['period'])}."
    ]
    if facts.get("top10") is not None:
        sentences.append(
            f"Its 10 largest positions are {fmt_pct(facts['top10'])} of reported value.")
    if facts.get("optionCount"):
        sentences.append(
            f"{fmt_int(facts['optionCount'])} of the positions are options.")
    return _fit(sentences[:3])
