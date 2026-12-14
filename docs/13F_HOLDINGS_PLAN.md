# 13F Institutional Holdings — Product and Data Plan

Status: retired. The site removed holdings in December 2026 and the daily schedule is off. This plan is kept as history.
Date: 9 December 2026. Replaces the 8 December draft.

---

## 1. Short answer

Build this as a **public, open-source project** with its own repo, and let the site consume its output.

- **`tickerfile-13f` (public):** the pipeline, the schema, the docs, and the data. Public repos get free GitHub Actions minutes, so the heavy work costs nothing.
- **`tickerfile` (site, private):** pulls the data, builds, deploys. It records the exact data commit it deployed.
- **Serving:** static JSON under `public/holdings/`, served by Cloudflare as static assets. Zero D1 reads and zero Worker invocations for holdings data.
- **Freshness:** poll EDGAR every 10 minutes; publish to the site hourly; full rebuild and full deploy once a day.
- **History:** 3 years (12 quarters). WhaleWisdom gives 2 years free. This beats it on the free, no-sign-up tier.
- **Copy:** "What changed" is a fixed list of bullets. "Interpretation" is a fixed text block. Both come from tested rules, not an LLM.
- **CUSIP mapping:** OpenFIGI with **no API key**. The key needs personal details; we do not ask for it.

The product shape is:

> One page per stock: who owns it, what changed last quarter, and what the company's own filing says.

No free competitor puts ownership and the company's filing story on the same page.

---

## 2. Competitive landscape

Checked in December 2026. Focus: free access, no sign-up, 13F coverage.

| Site | Free, no sign-up? | Coverage | Free history | Strength | Weakness |
|---|---|---|---|---|---|
| **SEC EDGAR** | Yes | Every filer | 2001+ | The source. Complete and official. | Raw XML and search. No weights, changes, or holder tables. |
| **13f.info** | Yes | Every filer | 2013+ | Fastest free reader. A new filing appeared within 15 minutes. | Raw. Options count in totals and weights. No export. No interpretation. |
| **WhaleWisdom** | Free tier, no account | All filers | **2 years** | Deep analytics, alerts, backtester. | Two-year free window. Columns locked. Options counted as holdings. Paid from $90 a quarter. |
| **Dataroma** | Yes | 82 curated managers | 2007+ | Clean, fast, superinvestor focus. | Only 82 managers. Options hidden. |
| **HedgeFollow** | Free view, capped | All filers | Not stated | Options on a separate tab. | Free view capped at 50 holdings. Slow on new filings. |
| **HedgeTrace** | Yes, no account | ~10,600 funds | Not stated | Complete free reader. States the 45-day lag. | Independent review found ranking errors of ~1,000x. No analysis. |
| **Holdings Channel** | Yes | All filers | Not stated | Plain ownership lists. | Raw tables, no changes, no context. |
| **Fintel** | Partial | Broad | Long | Ownership, insider, options. | Aggressive gating. HTTP 403 in a test. Paid export. |
| **Stockzoa** | Paid | All filers | 2004+ | Alerts, charts, spreadsheets. | Paid. |
| **13Radar, GestorLens, data13f** | Free tier or curated | Narrower | Varies | Heat maps, simple UI. | Curated or paid. Not full free coverage. |

### What the free leaders get right

1. **Speed.** 13f.info shows a new filing in about 15 minutes. A quarterly rebuild cannot compete.
2. **Breadth.** Every filer, not a curated list.
3. **A plain reader.** The filing as filed, with an EDGAR link. That earns trust.
4. **No sign-up.** Dataroma and 13f.info prove that a free page is a product.
5. **Curated UX.** A short, scannable list beats 8,800 unsorted filers.

### What they get wrong

Observed problems, not guesses:

- **Options mixed into stock totals.** In an October 2026 test, 13f.info and WhaleWisdom gave Appaloosa's Apple put a 3.1% portfolio weight. A put is not Apple stock. Dataroma hid $254 million of puts instead.
- **Change labels wrong across filer changes.** WhaleWisdom showed 13 "new purchases" for Pershing Square; 9 of 14 stocks were already held in the prior quarter by a different EDGAR filer.
- **Free tiers cap the answer.** HedgeFollow reports 3,140 Renaissance holdings and shows 50.
- **Raw data is not an answer.** 13f.info tells you a fund held 835,000 Apple shares. It does not say whether that is 0.2% or 20% of the fund, or what changed.
- **Small caps are underserved.** The trackers lead with Buffett and mega-caps.
- **Data quality is unsolved at scale.** Filer identity, CUSIP errors, share classes, amendments, and confidential treatment.
- **The quarter is called complete too early.** A holder list grows every day of filing season.
- **Free history is short.** WhaleWisdom's free tier stops at 2 years. That is the easiest gap to close.

---

## 3. Must-have features

A feature is must-have if a user would close the tab without it.

| # | Feature | Why it matters | Release |
|---|---|---|---|
| 1 | Every 13F-HR filer, not a curated list | Users look up small managers | v1 |
| 2 | Fund page: holdings, value, shares, weight | "What does this fund own?" | v1 |
| 3 | Stock page: holders, value, shares, weight | "Who owns this stock?" | v1 |
| 4 | Status: new, added, trimmed, held, exited | A snapshot is not research | v1 |
| 5 | Latest filings feed | Users want new filings as they arrive | v1 |
| 6 | **3 years (12 quarters) of history** | Beat the 2-year free tier | v1 |
| 7 | Options kept apart from shares | Counting puts as stock is wrong | v1 |
| 8 | Amendments applied to effective holdings | A missed restatement is a wrong answer | v1 |
| 9 | 13F-NT notices handled | Some holdings are reported by another manager | v1 |
| 10 | Search by fund, ticker, or CUSIP | The entry point for every visit | v1 |
| 11 | Filing link, period, filed date, 45-day notice | Trust and verification | v1 |
| 12 | Free CSV/JSON export and a stable JSON path | Competitors gate export | v1 |
| 13 | **"What changed" bullets + "Interpretation" block** | The answer, not just the table | v1 |
| 14 | Fast, mobile-first, no account | The site's existing promise | v1 |
| 15 | RSS feed | Alerts without a login | v1 |
| 16 | Fund comparison and overlap | Natural next question | v1.5 |
| 17 | % of shares outstanding | Context for a position | v1.5 |
| 18 | Email alerts and watchlists | Needs accounts and a sender | Later |

### We will not build

- **No LLM** in any path: no summaries, scores, chat, or embeddings.
- **No free-form generated prose.** The interpretation block comes from fixed templates. Same input gives the same output, byte for byte.
- No predictions, price targets, or advice.
- No fund returns or backtests. A 13F has no cost basis and we have no price history.
- No short interest or intra-quarter trades. A 13F does not report them.
- No real-time claim. Every filing is up to 45 days old.
- No paid market data. No non-US filings in v1.
- No accounts or email in v1. RSS covers "tell me when".

---

## 4. Where TickerFile wins

### 4.1 The wedge

The stock page already has the latest report, key takeaways, and the filing link. The holder section goes on the same page. The reader sees ownership, what changed, and what the business reported — together.

13f.info has the holders. We have the explanation. The combination is the product.

### 4.2 Six bets

| Bet | What we do | Why it wins | Effort |
|---|---|---|---|
| **1. Three years free** | 12 quarters of holder counts, values, and fund history. Charts on every covered stock. | WhaleWisdom's free tier stops at 2 years. Nobody free goes deeper. | Medium |
| **2. Open data, open code** | Public repo, MIT code, CC0 data, documented JSON, daily snapshots. | Trust, contributions, and links. Competitors are closed. It also makes CI free. | Low |
| **3. Deterministic copy** | "What changed" bullets and an "Interpretation" paragraph from tested rules, with the numbers in them. | Everyone else shows a table. Our text is reproducible and auditable, and costs nothing to generate. | Medium |
| **4. Correct by construction** | Options separate, amendments applied, duplicate rows summed, share change not dollar change, NT handled, unmapped CUSIPs shown and never guessed. | The leaders have visible errors. | Medium |
| **5. Small caps first** | Holder pages for companies Wall Street ignores. Short lists, easy to read. | The big trackers ignore them. | Low |
| **6. Fresh with honest labels** | Poll every 10 minutes. Say "as of 30 September, filed through 16 November" and "filings still arriving". | 13f.info is faster. Most others are unclear about completeness. | Medium |

### 4.3 Position

> The free 13F tracker for the companies Wall Street ignores, with three years of history and a plain-English reading of what changed.

Free access is the entry ticket, not the moat. The moat is history depth, correct change labels, and the company's filing story on the same page.

---

## 5. Product scope

### 5.1 Pages

1. **Stock overview section** — "Institutional owners", in the main column after "Key takeaways". **On every covered stock with at least one holder.**
   - Summary line: holders, shares, value, period.
   - **What changed** bullets (up to 4) and a short **Interpretation** paragraph.
   - Top 10 table, toggle "Biggest holders" / "Highest conviction", expand to 50.
   - Link to `/stocks/TICKER/holders`, or `/holdings?tab=stocks&stock=TICKER` when that page does not exist.
   - No data: render nothing. Never ship an empty panel.

2. **`/holdings`** — the new institutional holdings page. One indexable page with five tabs:
   - **Summary:** market-wide what-changed for the latest period (largest new positions, largest exits, most-held stocks, most-added stocks), plus the counts and the last check.
   - **Funds:** searchable table of every filer. Sort by value, name, or latest filing. 100 rows at a time.
   - **Stocks:** search a ticker or a 9-character CUSIP, then show the holder table.
   - **Latest filings:** new 13F-HR, 13F-HR/A, 13F-NT, newest first, with EDGAR links.
   - **About the data:** methodology, completeness, known limits, quality counts.
   - Server-render the intro, the top funds, and the summary for SEO. The client takes over for search and tabs.
   - Downloads: "All funds (CSV)", "All stocks (CSV)", "Full dataset (JSON)".
   - URL state: `/holdings?tab=funds`, `/holdings?tab=stocks&stock=AAPL`, `/holdings?tab=filings`.

3. **`/stocks/[ticker]/holders`** — "Who owns TICKER". Full top-50 table, 12-quarter history chart, what changed, interpretation, methodology, link back to the stock page.
   - Prerendered at build from `stocks/holders-pages.json`.
   - Start with **500** tickers, ranked by holder count. Grow to all covered tickers if build size stays acceptable.
   - Indexable when the ticker has at least 5 holders; otherwise `noindex, follow`.

4. **Fund detail** — `/funds/fund?cik=0001067983`, a `noindex` client shell opened from the fund table.
   - Header, cards (value, positions, top-10 weight, new/exited, options), holdings table, options table, exits table, filing history, 12-quarter history strip.
   - What changed + interpretation for the fund.
   - "Download holdings (CSV)".

5. **RSS:** `/holdings/feed.xml`, latest 100 filings. Linked from `/holdings` and the footer.

6. **Methodology:** on `/holdings`, the holders pages, the fund view, and `/methodology`.

### 5.2 v1.5

- Fund comparison and overlap; common owners between two stocks.
- % of shares outstanding from SEC XBRL `dei:EntityCommonStockSharesOutstanding`.
- Full holder lists for covered tickers (not only the top 50).
- Holders pages for every covered ticker.
- Sector breakdown per fund, from SEC SIC codes.

### 5.3 Later

- **N-PORT** for mutual funds and ETFs. A separate pipeline. Not in v1.
- 13D/13G and Form 4 cross-links.
- Email alerts, if accounts and a sender are added.
- History back to 2013. The data exists; the cost is the backfill run.

---

## 6. Data plan

### 6.1 Sources

| Data | Source | Cost | Use |
|---|---|---|---|
| 13F history | SEC Form 13F Data Sets, quarterly ZIP (~96 MB, ~3.8M INFOTABLE rows) | Free | Backfill, 12 quarters |
| 13F live | EDGAR `getcurrent` Atom feed, full index, `index.json`, `primary_doc.xml`, information table XML | Free | New filings within minutes |
| CUSIP → ticker/FIGI | OpenFIGI `POST /v3/mapping`, **no key** | Free | Security mapping |
| Shares outstanding | SEC XBRL `companyfacts` | Free | v1.5 only |
| Sector | SEC SIC from submissions JSON | Free | v1.5 only |

No paid data. No LLM. **No OpenFIGI key and no account.** OpenFIGI's key request asks for personal details; we decline it. The keyless path works, it is only slower.

### 6.2 Why polling is required

- The bulk data sets are posted four times a year, after February, May, August, and November.
- Documents filed after 5:30 p.m. ET on the last business day of a quarter land in the next posting.
- 13F-HR filings arrive every business day. One study found 78% on the deadline day; another found 94% in the last three business days.
- Amendments have no deadline.

Polling changes **when we learn**. It does not change **how old the snapshot is**. Every page says the period and the filed-through date.

### 6.3 Two-tier schedule

**Tier 1 — poll (every 10 minutes, 10:00–04:00 UTC, Monday–Friday).** EDGAR accepts filings 6:00–22:00 ET. This window covers both daylight-saving states. Weekend runs are daily only.

1. GET `https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=13F&count=100&output=atom`.
2. Read the accession numbers. Drop the ones already in `seen/`.
3. For each new filing: GET `index.json`, then `primary_doc.xml` and the information table XML. The information table file name is filer-chosen (`holdings.xml`, `infotable.xml`, `53405.xml`), so find it by XML root tag, never by name.
4. Parse the cover page: amendment flag and type, period, manager name, report type, other managers.
5. If `13F-NT` or `13F-NT/A`, store a notice and skip the table.
6. Fetch the filer's **prior-period** filing XML when a comparison is needed. One extra request, or two for an amendment. No local database.
7. Write the fund entry (complete, from the filing itself), append to `filings/latest.json`, rewrite `feed.xml` and `meta.json`.
8. Run invariants. Commit. Dispatch the site, but only when the last dispatch was 55 or more minutes ago. The daily rebuild always dispatches.

**Tier 2 — rebuild (04:10 UTC daily).**

1. Restore the current-quarter SQLite from `actions/cache` (or rebuild it from the ZIP).
2. Replay the daily index for the last 7 days. This catches dropped polls, late index rows, and weekend filings.
3. Recompute effective holdings for every affected `(cik, period)`.
4. Rewrite all output: stock shards, fund shards, indexes, `top.json`, `holders-pages.json`, 12-quarter history, copy blocks.
5. Save the cache. Commit. Dispatch a full site build.

The fast path never needs a database. The database exists only for the daily exact rebuild and the backfill. That is what keeps the cost at zero: no D1, no KV, no R2, no always-on service.

**Why stock holder tables refresh daily, not every 10 minutes.** One filing touches up to 200 stocks, and each stock entry is about 15 KB. A deadline day brings ~3,000 filings, so instant stock updates would write ~9 GB of JSON in a day and bloat every deploy. Fund pages, the filings feed, and RSS are small, so they refresh hourly. Stock holder tables refresh on the daily rebuild. The page states the period, so the lag is visible, not hidden.

### 6.4 Backfill: 3 years

1. Download the 12 quarterly ZIPs that cover December 2023 to September 2026 (~1.15 GB). The 13F data sets go back to 2013, so this is a scope choice, not a data limit.
2. Run one matrix job per quarter in the public repo. Each job parses `SUBMISSION`, `COVERPAGE`, and `INFOTABLE` from the ZIP in streaming mode, writes per-quarter aggregates, and uploads an artifact. About 10–15 minutes per quarter, 12 jobs in parallel.
3. A merge job writes the 12-quarter `history` arrays and the fund history strips.
4. Map CUSIPs once: ~30,000–40,000 distinct CUSIPs at 250 per minute (keyless) is 2–3 hours. The result is committed to `data/cusip-map.json`, so it never runs again for the same CUSIP.
5. Validate the totals against EDGAR for 100 sampled filings.

**Units:** 13F values are dollars for filings on or after 3 January 2023 and thousands before. A 3-year window starts after that change, so no conversion is needed for the default history. Keep the branch anyway for older data.

**Output size barely changes.** History is stored as aggregates, not rows. Twelve quarters add about 12 numbers per stock and 12 per fund. The JSON tree grows by a few megabytes, not gigabytes.

### 6.5 Amendments

A quarter is a chain of filings, not one filing.

| Filing | Rule |
|---|---|
| `13F-HR` | Base holdings for the period. |
| `13F-HR/A` with `RESTATEMENT` | Replaces the period's holdings. Latest wins. |
| `13F-HR/A` with `NEW HOLDINGS` | Adds rows. Apply after the base or the latest restatement. |
| `13F-NT` | Notice. No holdings. Show the other manager names. |
| Multiple amendments | Order by filed date, then accession. A restatement supersedes earlier new-holdings amendments. |
| Late amendment | Rebuild the period, update the pages, show it in the fund's filing history. |

Never mix periods. Never apply an amendment to a different period, even when the CUSIPs match.

### 6.6 Security mapping without a key

- OpenFIGI `POST /v3/mapping`, `idType: "ID_CUSIP"`, 10 jobs per request keyless.
- Rate limit without a key: 25 requests per minute, so 250 CUSIPs per minute.
- One shared `data/cusip-map.json` cache, committed. The daily run maps only new CUSIPs, usually a few hundred, so it takes minutes.
- CI runners share IP addresses, and the keyless limit is per IP. Add backoff on 429 and a `--slow` mode at 10 requests per minute. If a large batch fails, split it across several runs or run it once from a home connection. Do not add a key.
- Keep the first US-listed common-stock match: `marketSector = Equity`, `securityType = Common Stock`, US exchange.
- Keep ETFs with a ticker but give them no company page.
- Store `shareClassFIGI` and `compositeFIGI`. They do not group different share classes, so keep a small manual company map for GOOGL/GOOG and BRK.A/BRK.B.
- Options are excluded by the put/call marker, not by the CUSIP pattern.
- Bonds and preferred go to the fund's non-stock bucket.
- Unmapped rows show issuer name and CUSIP. **Never guess a ticker from a name.**
- `data/overrides.json` holds known corporate actions and mapping fixes.

### 6.7 Position rules

1. **Sum duplicate CUSIP rows.** A manager can split one CUSIP over several rows by discretion.
2. **Separate options.** A `PUTCALL` row is not a share position. It never enters share totals, weights, or ownership.
3. **Use share type.** `SH` is shares; `PRN` is principal, usually a bond.
4. **Compare shares, not dollars.** Status comes from the share count. A dollar change is reported as a reported-value change, never as buying or selling.
5. **Detect splits.** For one CUSIP, compare `value / shares` across holders in both periods. If the median ratio is within 5% of 1/2, 1/3, 1/4, 1/5, 1/10, 1/20, or 2/3, the median share count rises by the same factor, and the CUSIP's total value is within 15%, treat it as a split. Adjust `prevShares` and set `splitAdjusted: true`. Weak signal means `no_prior`, never a wrong `added`.
6. **Compare the same filer.** No prior filing means `no_prior`, not `new`.
7. **Do not merge parent and affiliate CIKs.** Parse the report type. Mark combination reports with `combination: true` and label the count as filings, not managers. Use the latest `filingManager` name but keep the CIK as the key, so a rename does not split history.
8. **Show the filing.** Every fund and holder row links to the EDGAR accession.

**Fund value definitions.** `reportedTotal` = every information-table value (shares, options, bonds). `stockValue` = share positions only. `optionValue` = put and call notional. `nonStockValue` = `reportedTotal − stockValue − optionValue`. Weights use `reportedTotal`. The stock page total uses `stockValue`.

### 6.8 Completeness

- `meta.json` carries `periodStatus`: `open` or `complete`.
- A period is `open` until the deadline plus 7 days.
- While open: "X funds have reported so far. The deadline is [date]. Totals will grow."
- Never say "institutions sold" from an incomplete quarter. Say "funds that have filed so far reported fewer shares".
- Quarter-over-quarter changes compare only funds that filed both periods. That is correct per fund while the aggregate is incomplete.
- Coverage is shown as a share of the prior period's filer count, so a reader can see how complete the quarter is.

### 6.9 Known limits

- Long US-listed positions only. No shorts, cash, most bonds, most non-US shares.
- Up to 45 days after quarter end.
- Options are not stock.
- Confidential treatment can hide a position until a later amendment.
- A CUSIP can be wrong or outdated.
- A fund can file under more than one CIK.
- 13F covers institutional managers, not mutual funds or ETFs. Those file N-PORT.
- "Fund" in this plan means a 13F filer.
- Values are as filed, not audited.

---

## 7. Output design

### 7.1 File tree

```
public/holdings/
  meta.json                    # generatedAt, last check, period, counts, quality, rules version
  source.json                  # data repo commit SHA and generatedAt
  securities.json              # CUSIP -> ticker, name, FIGI
  stocks/
    index.json                 # ticker, name, CUSIP, holders, value
    holders-pages.json         # entries for the prerendered holders pages
    shard-000.json ... shard-511.json
  funds/
    index.json                 # one summary row per fund
    top.json                   # top 25 + counts, imported by /holdings at build
    <cik>.json                 # one file per fund, every share position
  filings/
    latest.json                # last 500 filings
    feed.xml                   # RSS 2.0
```

Shard function: FNV-1a 32-bit over the uppercase key, `% 512`. One implementation in Python and one in TypeScript (`Math.imul`), pinned by two vectors: `AAPL → 267`, `MSFT → 115`.

### 7.2 Stock shard

```json
{
  "v": 3,
  "AAPL": {
    "period": "2026-09-30",
    "periodStatus": "complete",
    "deadline": "2026-11-16",
    "filedThrough": "2026-11-16",
    "holders": 4321,
    "prevHolders": 4209,
    "shares": 3610000000,
    "value": 928000000000,
    "own": null,
    "top10Share": 0.284,
    "top": [
      {
        "cik": "0001067983",
        "name": "Berkshire Hathaway Inc.",
        "shares": 300000000,
        "value": 77100000000,
        "weight": 0.281,
        "prevShares": 302000000,
        "status": "trimmed",
        "splitAdjusted": false,
        "filed": "2026-11-16"
      }
    ],
    "topByWeight": [],
    "added": [
      { "cik": "0000102909", "name": "Vanguard Group Inc.", "deltaShares": 12345678, "weight": 0.062 }
    ],
    "trimmed": [
      { "cik": "0001067983", "name": "Berkshire Hathaway Inc.", "deltaShares": -2000000, "weight": 0.281 }
    ],
    "changed": [
      "4,321 funds reported 3.61 billion shares worth $928 billion at 30 September 2026.",
      "112 more funds reported a position than in the prior quarter.",
      "Funds that filed both quarters held 1.2% more shares.",
      "The largest increase was Vanguard Group, with 12,345,678 more shares."
    ],
    "interpretation": "Reported ownership was close to unchanged. 112 more funds reported a position than in the prior quarter, and the funds that filed both quarters held 1.2% more shares. The largest single increase, 12,345,678 shares at Vanguard Group, was larger than the largest decrease.",
    "history": [
      { "period": "2026-06-30", "holders": 4209, "shares": 3567600000, "value": 902000000000 },
      { "period": "2026-03-31", "holders": 4120, "shares": 3510000000, "value": 874000000000 }
    ]
  }
}
```

- `top` holds up to 50 by value; `topByWeight` up to 10 by portfolio weight; `added` and `trimmed` the top 5 by share change.
- `history` holds up to 12 quarters, newest first.
- `changed` holds up to 6 bullets, `interpretation` at most 420 characters.
- Status values: `new`, `added`, `trimmed`, `held`, `no_prior`, `exited`.

```ts
export type PositionStatus = "new" | "added" | "trimmed" | "held" | "no_prior" | "exited";

export type HolderRow = {
  cik: string;
  name: string;
  shares: number;
  value: number;
  weight: number;
  prevShares: number;
  status: PositionStatus;
  splitAdjusted: boolean;
  filed: string;
};

export type StockEntry = {
  period: string;
  periodStatus: "open" | "complete";
  deadline: string;
  filedThrough: string;
  holders: number;
  prevHolders: number;
  shares: number;
  value: number;
  own: number | null;
  top10Share: number;
  top: HolderRow[];
  topByWeight: HolderRow[];
  added: { cik: string; name: string; deltaShares: number; weight: number }[];
  trimmed: { cik: string; name: string; deltaShares: number; weight: number }[];
  changed: string[];
  interpretation: string;
  history: { period: string; holders: number; shares: number; value: number }[];
};
```

### 7.3 Fund file

`funds/<cik>.json` holds one fund, keyed by its CIK. It replaces the fund shard, so a fund page downloads only its own fund. The shard file stays readable as a fallback.

```json
{
  "v": 3,
  "0001067983": {
    "name": "Berkshire Hathaway Inc.",
    "period": "2026-09-30",
    "filed": "2026-11-16",
    "reportedTotal": 274200000000,
    "stockValue": 270000000000,
    "optionValue": 4200000000,
    "nonStockValue": 0,
    "count": 3162,
    "optionCount": 22,
    "prevCount": 3155,
    "top10": 0.87,
    "new": 3,
    "exited": 2,
    "amended": false,
    "combination": false,
    "changed": [
      "3,162 share positions worth $274.2 billion at 30 September 2026, 2 more than the prior quarter.",
      "3 new positions. The largest was $412 million in a new holding.",
      "2 positions exited. The largest was $180 million."
    ],
    "interpretation": "The portfolio was almost unchanged. 3 new positions and 2 exits changed the position count by 2. The 10 largest positions are 87.0% of reported value.",
    "positions": [],
    "options": [],
    "remaining": { "count": 2962, "value": 18000000000 },
    "exits": [],
    "filings": [],
    "history": [
      { "period": "2026-06-30", "reportedTotal": 270000000000, "stockValue": 266000000000, "count": 3160, "top": [["AAPL", 0.22], ["AXP", 0.15]] }
    ]
  }
}
```

`count` is share positions. `positions` holds every reported share position by value; `remaining` counts the rows left out (a CUSIP that is not valid), so `sum(positions.value) + remaining.value = stockValue`. `options` holds up to 20; `optionCount` is the full count. `exits` holds up to 10. `reportedTotal = stockValue + optionValue + nonStockValue` within rounding. `top10` is the share of `reportedTotal` in the ten largest share positions.

### 7.4 Index files

`funds/index.json`

```json
{
  "v": 3,
  "funds": [
    {
      "cik": "0001067983",
      "name": "Berkshire Hathaway Inc.",
      "period": "2026-09-30",
      "filed": "2026-11-16",
      "reportedTotal": 274200000000,
      "count": 3162,
      "top": { "ticker": "AAPL", "weight": 0.281 },
      "new": 3,
      "exited": 2,
      "amended": false,
      "optionCount": 22
    }
  ]
}
```

`stocks/index.json`

```json
{
  "v": 3,
  "stocks": [
    { "ticker": "AAPL", "name": "Apple Inc.", "cusip": "037833100", "holders": 4321, "value": 928000000000 }
  ]
}
```

`filings/latest.json`

```json
{
  "v": 3,
  "filings": [
    {
      "accession": "0001193125-26-463399",
      "cik": "0001067983",
      "name": "Berkshire Hathaway Inc.",
      "form": "13F-HR",
      "period": "2026-09-30",
      "filed": "2026-11-16",
      "reportedTotal": 274200000000,
      "url": "https://www.sec.gov/Archives/edgar/data/1067983/000119312526463399/0001193125-26-463399-index.htm"
    }
  ]
}
```

`meta.json`

```json
{
  "v": 3,
  "generatedAt": "2026-12-09T04:12:00Z",
  "lastEdgarCheck": "2026-12-09T04:05:00Z",
  "latestPeriod": "2026-09-30",
  "periodStatus": "complete",
  "deadline": "2026-11-16",
  "quarters": ["2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"],
  "counts": { "filings": 11852, "funds": 8810, "positions": 3800000, "tickers": 9120 },
  "quality": {
    "unmappedCusips": 214,
    "amendmentsApplied": 37,
    "noPriorFilings": 412,
    "combinationReports": 18,
    "splitAdjustedPositions": 4,
    "parseFailures": 0
  },
  "copyRules": 1,
  "source": "SEC Form 13F",
  "notes": [
    "Values are as filed.",
    "Options are shown apart from shares.",
    "13F reports long US-listed positions only."
  ]
}
```

`source.json`

```json
{
  "repo": "TycoonCoder/tickerfile-13f",
  "commit": "9f2c1ab",
  "generatedAt": "2026-12-09T04:12:00Z",
  "sha256": "b3f1c0a9e6d24f0c8d7a5b1e2c3d4f5061728394a5b6c7d8e9f0a1b2c3d4e5f6"
}
```

`source.json` is written into `public/holdings/` at build time. It is the exact data commit that was deployed, so the site repo stays honest about what it ships.

### 7.5 Size budget

| Output | Rows | Raw size |
|---|---|---|
| Stock holders, top 50 for ~9,000 tickers | 450,000 | 40–50 MB |
| Fund positions, every position for ~8,800 funds | 2,450,000 | 370–400 MB |
| Fund index | 8,800 | 2 MB |
| Stock index | 9,000 | 1 MB |
| Securities map | 40,000 | 5 MB |
| Latest filings, meta, RSS, source | 600 | 1 MB |
| Holders-pages data (500 tickers) | 500 | 5 MB |
| **Total** | | **440–480 MB raw, 85–100 MB gzipped** |

About 9,900 files, of which 8,862 are fund files and 500 are holders pages. Workers Free allows 20,000 files per version.

---

## 8. "What changed" and "Interpretation"

### 8.1 Why fixed rules

- No LLM. The constraint is cost and the promise is traceable data.
- Same input gives the same output, so a reader can check a sentence against the table.
- A rule change is a version bump (`copyRules`), not a silent drift.
- The text ships inside the JSON, so the page renders it with no client logic and the export includes it.
- Tests use golden files. A change that moves one number fails the build.

### 8.2 Where it is produced

`scripts/copy.py`, at output-build time, from the same object that fills the shard. The TypeScript side only prints strings. One implementation, one test suite.

### 8.3 "What changed" rules

Bullets are selected in this order and capped at 6. Each rule is all-or-nothing: if its facts are missing, it emits nothing.

| # | Trigger | Template |
|---|---|---|
| 1 | Period is `open` | "{filed} of {expected} funds have reported so far. The deadline is {deadline}." |
| 2 | `prevHolders > 0` | "{holders} funds reported {shares} shares worth {value} at {period}." |
| 3 | `prevHolders > 0` and count changed | "{n} more/fewer funds reported a position than in the prior quarter." |
| 4 | Comparable funds ≥ 20 | "Funds that filed both quarters held {pct} more/fewer shares." |
| 5 | `added` not empty | "The largest increase was {fund}, with {shares} more shares." |
| 6 | `trimmed` not empty | "The largest decrease was {fund}, with {shares} fewer shares." |
| 7 | `new > 0` | "{new} funds opened a new position. The largest was {fund}, at {value}." |
| 8 | `exited > 0` | "{exited} funds exited. The largest was {fund}, at {value}." |
| 9 | `top10Share` present | "The 10 largest holders hold {pct} of reported shares." |
| 10 | Fund view only | "{fund} holds {pct} of its portfolio in {ticker}, the highest weight among its 50 largest positions." |

A stock entry uses 1–6, 8, and 9. A fund entry uses 2, 7, 8, and 10, plus "The 10 largest positions are {pct} of reported value."

### 8.4 Interpretation shapes

The first matching shape wins. Thresholds are constants in `copy.py`.

| Shape | Condition | Opening sentence |
|---|---|---|
| `early` | period open and coverage < 40% of the prior period | "Filings are still arriving, so this is a partial picture." |
| `first` | no prior period | "This is the first quarter with comparable data for this company." |
| `thin` | holders < 5 | "Few institutions report a position, so the numbers move easily." |
| `accumulation` | net share change ≥ +2% and ≥ 60% of comparable funds added | "Reported ownership rose." |
| `reduction` | net share change ≤ −2% and ≥ 60% of comparable funds trimmed | "Reported ownership fell." |
| `rotation` | |net| < 2% and new + exits ≥ 10% of holders | "The holder list changed more than the total." |
| `concentrated` | top-10 share ≥ 50% | "Ownership is concentrated." |
| `stable` | otherwise | "Reported ownership was close to unchanged." |

Then two sentences, each carrying a number from the entry: the count change, the net share change, and the largest single move. Maximum 3 sentences and 420 characters. If a sentence does not fit, drop it; never truncate mid-sentence.

Example (`accumulation`):

> Reported ownership rose. 112 more funds reported a position than in the prior quarter, and the funds that filed both quarters held 3.4% more shares. The largest single increase, 12,345,678 shares at Vanguard Group, was larger than the largest decrease.

### 8.5 Language rules

- Facts only: reported shares, reported value, counts, weights, dates.
- No cause. A 13F cannot tell you why a fund moved.
- No prediction, advice, rating, or score.
- No "bought", "sold", "bullish", "bearish". Use "reported more shares", "reported fewer shares", "opened a position", "exited".
- No "because", "due to", "driven by", "signals", "suggests", "likely", "expect", "will", "should".
- Always attach the period to a claim.
- Show the disclaimer line once per page: "Generated from the filings by fixed rules. Not advice."

### 8.6 Formatting and tests

- Integer with thousands separators, en-US, manual formatting (no locale calls).
- Percent with one decimal. Share counts over 1 billion as "3.61 billion"; over 1 million as "12.3 million"; below that with separators.
- Values as "$928 billion", "$412 million", or "$8,400".
- Rounded numbers are computed from the stored value, not from a previously rounded string.
- Deterministic ordering: the bullets follow the table order, never input order.
- Tests: one golden fixture per shape (8), one per bullet rule, one thin-data case, one open-period case, one no-prior case. Assert exact strings. Assert the banned-word list is absent. Assert `len(changed) ≤ 6` and `len(interpretation) ≤ 420`. Assert two runs produce byte-identical JSON.
- The analysis is not a model. It is a template with thresholds. Say that on `/holdings`.

---

## 9. UI plan

### 9.1 Stock overview section

Placement: main column, after "Key takeaways", before "All reports".

- Eyebrow "Institutional owners". Headline: "{holders} funds · {value} reported".
- Period line: "As of 30 September 2026 · Filed through 16 November 2026".
- **What changed** (up to 4 bullets) and **Interpretation** (the paragraph), then the table.
- Table: Fund, Shares, Value, % of fund, Change, Filed.
- Toggle "Biggest holders" / "Highest conviction".
- Top 10, then "Show all 50".
- "Most added" and "Most trimmed" chips.
- Footer: "13F long US positions only. Options are excluded. Filings arrive up to 45 days after quarter end." Links to the holders page, `/holdings`, and the methodology.
- When open: "Filings are still arriving. Totals will grow."

Behaviour: client component, fetch `shard-{n}.json` once, cache in memory for the session. Skeleton with no layout shift. No data or error: render nothing. The page HTML does not vary by visitor, so its CDN behaviour is unchanged.

Side column: one line in the Coverage card, "Institutional owners: 4,321 funds", linked to the anchor.

### 9.2 `/holdings`

- Server component imports `funds/top.json` and `meta.json` at build, like `lib/supply-chain-data.ts` imports the graph. The client fetches `funds/index.json` and `stocks/index.json`.
- Summary tab is server-rendered: counts, last check, market-wide what-changed from a small `summary.json`.
- Funds tab: sort, filter ("Filed this week", "Amended", "Options reported"), 100 rows at a time, in-memory search over the full index.
- Stocks tab: ticker or CUSIP autocomplete from `stocks/index.json`; `securities.json` maps CUSIP to ticker.
- Latest filings tab: from `filings/latest.json`.
- Downloads built in the browser from loaded data. No server route.
- Footer: methodology, source, last check, RSS.

### 9.3 Holders pages

- `generateStaticParams` returns the tickers in `data/holders-page-tickers.json` (start 500). The page imports `stocks/holders-pages.json` at build.
- Title: "Who owns TICKER — 13F institutional holders".
- Summary, what changed, interpretation, top-50 table, 12-quarter chart, methodology, link to the stock page.
- `index` when holders ≥ 5, else `noindex, follow`.
- Add to the sitemap. Measure indexing for 4 weeks before growing the list.

### 9.4 Fund view

- `/funds/fund?cik=`, shareable, back button works, `noindex, follow`.
- Header, cards, what changed, interpretation, holdings, options, exits, filing history, 12-quarter strip.
- Download CSV in the browser.

### 9.5 States

- No holders: no section; the holders route 404s.
- No search result: "No fund matches that name", plus the closest names.
- No prior period: "No prior filing to compare", and the copy says "first quarter with comparable data".
- Missing data file: the section hides; the rest of the page works.
- Data older than 45 days: show the period prominently.
- Split-adjusted: show "split-adjusted" beside the change, never a plain "added".

---

## 10. Cost model

### 10.1 Request path

- `public/holdings/*` are static assets. A match does not invoke the Worker. Asset requests are free and unlimited.
- Holdings data reads: **0 D1 reads, 0 Worker invocations, 0 KV, 0 R2, 0 external API calls at request time.**
- `/holdings` is one static page. First request after expiry hits the Worker; later ones come from the edge.
- Stock pages keep their existing 6-hour edge TTL. The overview data is client-fetched, so the HTML cache is untouched.

### 10.2 Cache headers

Extend `public/_headers`. Keep the existing `/_next/static/*` rule and its warning about HTML.

```
/_next/static/*
  Cache-Control: public, max-age=31536000, immutable

/holdings/*
  Cache-Control: public, max-age=300, s-maxage=3600, stale-while-revalidate=86400, stale-if-error=86400
```

Add `/holdings` to `next.config.ts` headers and to `CACHEABLE_EXACT` and `edgeTtlForPath` in `scripts/patch-cdn-cache.js`. Holders pages sit under `/stocks/`, which the existing prefix already covers. Add `/holdings` and `/funds` to the purge prefixes in `scripts/purge-cache.js`.

### 10.3 Deploy pipeline

Two deploy kinds. This is the part that makes frequency affordable.

| Kind | When | What runs | Time | Cost |
|---|---|---|---|---|
| **Code deploy** | A push to the site repo | full `opennextjs-cloudflare build`, patch, deploy, purge | 4–5 min | rare |
| **Full data deploy** | Daily 04:30 UTC, after the rebuild | full build, patch (new cache version), deploy, purge `/holdings*`, `/stocks/*/holders` | 4–5 min | 1/day |
| **Light data deploy** | Hourly, after a poll that changed data | restore `.open-next`, copy new asset files, `wrangler deploy`, purge `/holdings*` only | 60–90 s | up to 17/day |

The light deploy must **not** re-run `patch-cdn-cache.js`. That script writes a new cache namespace on every run. Bumping it hourly would make every HTML page cold every hour and burn Worker CPU. The worker stays as built; only assets change. Cloudflare uploads only changed asset files, so the upload is small.

Cache `.open-next` keyed by the site commit SHA, with a restore-key fallback. If the cache is missing or stale, do a full build. Verify the light deploy in Phase 0. If it does not work, fall back to two full deploys a day (about 300 minutes a month).

### 10.4 Monthly build budget

| Item | Runs | Minutes |
|---|---|---|
| Full data deploy | 30 | 150 |
| Light data deploy | 510 (17/day) | 765 |
| Code deploys | 20 | 100 |
| Data repo (public) | ~7,500 polls, 30 rebuilds, 12 backfill jobs | free |
| **Site repo total** | | **1,015 of 2,000** |

If the site repo becomes public, all of it is free and we can move to 20-minute deploys.

### 10.5 Git growth

- Poll commits touch `filings/latest.json`, `feed.xml`, the changed fund files, and `meta.json`: usually under 500 KB.
- The daily rebuild changes most of the tree: ~30 MB compressed per day. The data repo commits each publish on its `data` branch, runs a monthly squash back to one commit, and tags a release once a quarter. The site repo commits only the files that changed.
- The site repo records `source.json`, so every deployed tree maps to one public commit. Nothing deployed is uncommitted.

### 10.6 What costs nothing

- Polling, parsing, and rebuilding run in the public repo.
- No database service. SQLite exists only inside a CI job.
- No queue, no cron service, no server.
- The only Cloudflare calls are `wrangler deploy` and one purge request.

---

## 11. Repo split and open source

### 11.1 Two repositories

```
TycoonCoder/tickerfile-13f  (public)
  LICENSE                MIT (code)
  DATA-LICENSE.md        CC0 1.0 (generated data)
  README.md              what it is, run it in 3 commands, data URL
  schema/*.json          JSON Schema for every output file
  scripts/               the pipeline
  fixtures/              hand-checked XML and golden copy files
  docs/methodology.md    rules, limits, quality counts
  out/                   generated tree (data branch only)
  .github/workflows/
    test.yml             on push: parser, copy, shard tests
    poll.yml             every 10 min, weekdays
    rebuild.yml          04:10 UTC daily
    backfill.yml         manual: 12-quarter matrix
    publish.yml          build release ZIP and refresh the data branch

tickerfile/tickerfile     (site, private)
  public/holdings/       mirror of out/, committed
  app/holdings/          the new page
  app/stocks/[ticker]/holders/
  app/funds/fund/
  components/            holder table, change list, interpretation block
  lib/holdings.ts        fetch + types + CSV
  .github/workflows/sync-holdings.yml
```

### 11.2 Open-source stance

- Code MIT. Data CC0: 13F filings are US government records, and our derived aggregates carry no personal data.
- Publish the schema so others can build on it. Publish the exact JSON URL and an example `curl`.
- The README says what the data is not: not advice, not audited, not a complete picture of ownership.
- One maintainer. No community program, no chat server, no roadmap votes. Issues and pull requests are welcome; the tests are the contract.
- Do not publish the site's private report text or any user data in this repo.

### 11.3 Site integration

> TickerFile removed its holdings pages in December 2026 and deleted the deploy workflow. This section describes the old integration and stays as history.

`sync-holdings.yml` runs on `repository_dispatch` (type `holdings`), on `workflow_dispatch`, and hourly as a fallback. Steps:

1. Resolve the data commit: the dispatch payload, or the `data` branch HEAD.
2. Download `https://codeload.github.com/TycoonCoder/tickerfile-13f/tar.gz/<sha>`.
3. Replace `public/holdings/`, write `source.json`.
4. Commit the changed files with the data SHA in the message.
5. If the payload says `full`, run the full build and deploy. Otherwise run the light deploy.
6. Purge `/holdings*`, and `/stocks/*/holders` on a full deploy.

The data repo sends `full` after the daily rebuild, and nothing for a poll with no changes.

---

## 12. Pipeline and operations

### 12.1 Scripts

```
scripts/
  bootstrap.py      download and import quarterly ZIPs
  poll.py           Atom poll, new filing detection
  fetch.py          index.json + cover page + information table
  parse.py          cover page and information table parsers
  normalize.py      amendments, aggregation, status, split detection
  map_cusips.py     OpenFIGI keyless mapping and cache
  build_outputs.py  shards, indexes, top.json, holders-pages.json, meta, RSS
  copy.py           what-changed bullets and interpretation
  shard.py          FNV-1a
  quality.py        invariants and the quality report
  state.py          seen accessions, last check, cache handling
  requirements.txt  requests, lxml
  tests/
```

### 12.2 SQLite schema

```sql
CREATE TABLE filings (
  accession TEXT PRIMARY KEY,
  cik TEXT NOT NULL,
  name TEXT,
  form TEXT NOT NULL,
  filed TEXT NOT NULL,
  period TEXT NOT NULL,
  is_amendment INTEGER NOT NULL DEFAULT 0,
  amendment_no INTEGER,
  amendment_type TEXT,
  report_type TEXT,
  other_managers TEXT,
  url TEXT
);

CREATE TABLE positions (
  id INTEGER PRIMARY KEY,
  accession TEXT NOT NULL,
  cusip TEXT,
  issuer TEXT,
  title TEXT,
  value INTEGER,
  shares INTEGER,
  share_type TEXT,
  put_call TEXT,
  discretion TEXT,
  other_manager TEXT
);

CREATE INDEX idx_positions_accession ON positions(accession);
CREATE INDEX idx_positions_cusip ON positions(cusip);
CREATE INDEX idx_filings_cik_period ON filings(cik, period);

CREATE TABLE securities (
  cusip TEXT PRIMARY KEY,
  ticker TEXT,
  name TEXT,
  share_class_figi TEXT,
  composite_figi TEXT,
  exchange TEXT,
  security_type TEXT,
  mapped_at TEXT,
  source TEXT
);
```

The database holds the current and prior quarter of raw rows, plus per-quarter aggregates for older quarters. Everything else is rebuildable from the ZIPs. It lives in `/tmp`, never in the repo.

### 12.3 Workflows

`poll.yml`
- `schedule: "*/10 10-23 * * 1-5"` and `"*/10 0-3 * * 2-6"`. Minute 0 and 10 avoid the top-of-hour load spike.
- `concurrency` group so runs do not overlap.
- `permissions: contents: write`.
- Commit only when the output changed. Dispatch the site only then.

`rebuild.yml`
- `schedule: "10 4 * * *"`.
- Restore the quarter cache, replay 7 days of index, rebuild all outputs, save the cache.
- Commit, dispatch with `full`.

`backfill.yml`
- `workflow_dispatch` with a quarter list. Matrix of 12 jobs, one artifact each, then a merge job.
- 6-hour job limit is not an issue because each quarter is separate.

`test.yml`
- On push: fixtures, copy golden files, shard vectors, JSON Schema validation of the output tree.

### 12.4 Local run

```bash
python3 scripts/bootstrap.py --quarters 12 --workdir /tmp/13f
python3 scripts/poll.py --since 2026-09-01
python3 scripts/build_outputs.py
python3 -m unittest discover scripts/tests
npm run build
```

### 12.5 Monitoring and failure

- `meta.json` is the public health card: last check, counts, unmapped CUSIPs, parse failures.
- The site shows "Last checked {time}" from `meta.json`, and a warning when the data is older than 36 hours. A silent failure becomes visible.
- The job fails on: a 13F-HR with no information table, a negative share count, a broken total identity, a position lost from `positions + remaining`, a shard that will not write, or a copy test that fails.
- Parse failures are quarantined and counted, never dropped silently.
- Retry 429 and 5xx with backoff. `User-Agent` includes a contact address. Stay at or below 5 requests per second to SEC.
- GitHub disables scheduled workflows in a public repo after 60 days without activity. Bot pushes may not count. Mitigation: the site shows stale data, and a monthly owner commit or any release keeps the repo active. Note this in the README.

---

## 13. Accuracy rules and tests

### 13.1 Invariants

1. Every position has an accession, a period, and a CIK.
2. `reportedTotal = stockValue + optionValue + nonStockValue`, and `sum(positions.value) + remaining.value = stockValue`, within rounding.
3. No negative shares or values.
4. No duplicate `(cik, period, cusip, put_call)` after aggregation.
5. Options never enter `stockValue`, share totals, or weights.
6. A restatement replaces; a new-holdings amendment adds.
7. No prior filing gives `no_prior`, not `new`.
8. Top lists sort by value, then shares, then CIK. Deterministic.
9. Every share position is in `positions` or `remaining`.
10. `splitAdjusted` rows have adjusted `prevShares`.
11. Combination reports are flagged and never merged.
12. The shard function returns `AAPL → 267` and `MSFT → 115` in Python and TypeScript.
13. Two builds of the same input give byte-identical output.
14. Copy output contains no banned word and no number that is absent from the entry.

### 13.2 Fixtures

- A normal 13F-HR with 5 positions.
- Two rows for one CUSIP (discretion split).
- A put and a call.
- A bond with `PRN`.
- A restatement amendment.
- A new-holdings amendment.
- A 13F-NT.
- Two share classes of one company.
- An unmapped CUSIP.
- A pre-2023 filing in thousands.
- A 4:1 split across two quarters.
- A combination report.
- A fund with options and bonds.
- A fund with more than 200 positions.
- A fund with no prior period.
- A malformed XML that must be quarantined.
- One golden copy fixture per interpretation shape.

### 13.3 Quality report

Publish in `meta.json` and explain on `/holdings`: filings, funds, positions, tickers, unmapped CUSIPs, amendments applied, no-prior filings, combination reports, split adjustments, parse failures, last check. This is a trust feature. Most competitors hide it.

---

## 14. SEO and content

- `/holdings` is indexable and server-rendered. It is a real page, not a shell.
- `/stocks/[ticker]/holders` starts with 500 indexable pages (when holders ≥ 5). Grow after 4 weeks of indexing data.
- Ticker pages stay `noindex, follow`, as they are now. The holder section adds value for readers, not a new indexing decision.
- Fund views stay `noindex` in v1. Pre-render the top 500 if search demand appears.
- Add `/holdings` and the holders pages to the sitemap. `lib/sitemap.ts` currently omits `/stocks/`; add a separate inclusion path for `/stocks/*/holders` and keep the stock pages out. Add "Holdings" to the header and footer.
- Two articles: "How to read a 13F filing" and "Why 13F options are not stock".
- Every page carries the period, the filed-through date, and the "not advice" line.

---

## 15. Phases

### Phase 0 — proof (2–3 days)

1. Create the public repo with the license, README, and schema.
2. Write the parser against 20 real filings, including one amendment, one NT, and one option row.
3. Run the shard vectors in Python and TypeScript.
4. Import one ZIP. Compare counts with EDGAR for 10 filers.
5. Prove the light deploy: cache `.open-next`, change one JSON file, deploy, confirm only the asset changed and the HTML cache was not invalidated.

Exit: counts match, the light deploy works, the test workflow is green.

### Phase 1 — data (4–6 days)

1. 12-quarter backfill in the matrix job.
2. Amendment chains, split detection, combination flags.
3. Keyless CUSIP mapping with the committed cache.
4. All outputs, 12-quarter history, quality report.
5. Copy engine and golden tests.

Exit: full tree builds in one run; every invariant passes; the output is under 40 MB gzipped.

### Phase 2 — site (4–6 days)

1. `/holdings` with five tabs, summary server-rendered.
2. Stock overview section for all covered stocks.
3. Holders pages for 500 tickers, sitemap, metadata.
4. Fund view.
5. RSS, cache headers, purge prefixes, nav.

Exit: `tsc --noEmit`, `npm run build`, `npm test`, preview reviewed.

### Phase 3 — automation (2–3 days)

1. Poll, rebuild, publish workflows.
2. `sync-holdings.yml` with light and full deploys.
3. Stale-data warning and failure notices.
4. Two weeks of observation before trusting it unattended.

Exit: a real filing appears on the site within the hour without a human step.

### Phase 4 — open-source polish (1 day)

README with the 3-command quick start, schema docs, data URL, methodology page, and a quarterly release.

---

## 16. Open decisions

1. **Repo name and owner:** `TycoonCoder/tickerfile-13f` is live and public (created 9 Dec 2026). This is the repo to use.
2. **Licenses:** MIT for code and CC0 for data. Confirm before publishing.
3. **Site repo visibility:** if it goes public, deploys are free and the interval can drop to 20 minutes.
4. **Holders-page count at launch:** 500 is the proposal. More pages mean a longer build and a bigger `holders-pages.json`.
5. **Nav label:** "Holdings", next to "Supply Chain".
6. **Deploy window:** 10:00–04:00 UTC, to match EDGAR's filing hours. Confirm the owner will not deploy code in that window.

---

## 17. What this plan deliberately does not do

- No LLM, no model, no embeddings, no chat.
- No D1, KV, R2, Queue, or cron service for holdings.
- No paid data, no price history, no returns.
- No accounts, email, or alerts.
- No N-PORT in v1.
- No claim of real-time data.
- No attempt to beat 13f.info at raw speed. We beat it on history depth, correctness, and the reading.
