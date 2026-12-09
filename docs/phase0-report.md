# Phase 0 report — the quarterly import

Date: 9 December 2026. Scope: plan section 15, Phase 0, step 4.

Question: does an import of one SEC quarterly 13F data set agree with EDGAR, for
fund count, position count and total value?

Answer: yes. For the 10 filers compared, position count and total value match
EDGAR exactly. The gap is zero on every row.

## What was imported

| Item | Value |
|---|---|
| File | `01jun2026-31aug2026_form13f.zip` |
| Source | SEC Form 13F Data Sets |
| Size | 100,719,015 bytes |
| Period imported | 2026-06-30 |
| Tables read | `SUBMISSION`, `COVERPAGE`, `INFOTABLE` |
| Read mode | Streaming from the ZIP. Nothing extracted. |
| Run time | about 12 seconds for 3,519,012 information table rows |

The window holds filings submitted from 1 June to 31 August 2026. Its largest
period is 2026-06-30, with 10,940 filings. The other periods in the window are
earlier quarters filed late; they are not in these counts.

## Counts for 2026-06-30

| Measure | Value |
|---|---|
| Filings | 10,940 |
| Funds (distinct CIK, base filing) | 10,792 |
| Positions (information table rows) | 3,519,012 |
| Reported value | $80,451,273,813,049 |
| Share value | $73,304,213,451,823 |
| Option value | $6,937,872,635,394 |
| Non-stock value (PRN: bonds, preferred) | $209,187,725,832 |

The three value buckets add to the reported value exactly. Options are 8.6% of
reported value, which is why counting them as stock would be wrong.

148 filings more than funds: those are amendments. An amendment is a second
filing by the same fund. This importer counts it as a filing and does not merge
it into the fund. Applying the amendment chain is `scripts/normalize.py`, Phase 1.

## The 10 filers

Each filer below has exactly one base 13F-HR in the window and no amendment, so
the comparison is one filing against one filing.

| Filer | CIK | Positions ZIP | Positions EDGAR | Value ZIP | Value EDGAR | Gap |
|---|---|---:|---:|---:|---:|---:|
| BlackRock, Inc. | 0002012383 | 49,968 | 49,968 | $6,729,538,649,155 | $6,729,538,649,155 | +0 |
| VANGUARD CAPITAL MANAGEMENT LLC | 0002100119 | 4,092 | 4,092 | $4,680,129,845,935 | $4,680,129,845,935 | +0 |
| STATE STREET CORP | 0000093751 | 4,177 | 4,177 | $3,371,239,854,465 | $3,371,239,854,465 | +0 |
| FMR LLC | 0000315066 | 13,978 | 13,978 | $2,303,878,429,723 | $2,303,878,429,723 | +0 |
| VANGUARD PORTFOLIO MANAGEMENT LLC | 0002100121 | 3,141 | 3,141 | $2,219,148,474,929 | $2,219,148,474,929 | +0 |
| MORGAN STANLEY | 0000895421 | 45,905 | 45,905 | $1,890,805,575,974 | $1,890,805,575,974 | +0 |
| GEODE CAPITAL MANAGEMENT, LLC | 0001214717 | 8,470 | 8,470 | $1,875,315,674,155 | $1,875,315,674,155 | +0 |
| JPMORGAN CHASE & CO | 0000019617 | 34,064 | 34,064 | $1,807,041,234,839 | $1,807,041,234,839 | +0 |
| BANK OF AMERICA CORP /DE/ | 0000070858 | 18,318 | 18,318 | $1,552,074,225,223 | $1,552,074,225,223 | +0 |
| SUSQUEHANNA INTERNATIONAL GROUP, LLP | 0001446194 | 15,205 | 15,205 | $1,283,997,737,803 | $1,283,997,737,803 | +0 |

## How each side is computed

ZIP side: `scripts/bootstrap.py` streams `INFOTABLE.tsv` for the accessions in
`SUBMISSION.tsv` whose `PERIODOFREPORT` is the period. A position is one
information table row. Value is `VALUE` times 1, because the period is after
2023-01-03, when 13F values became whole dollars.

EDGAR side: `scripts/compare_zip.py` reads `index.json` for the accession, then
the cover page and every information table document in the filing, and parses
them with `scripts/parse.py` — the same parser the fixture tests cover.

Both sides count rows the same way: duplicate rows for one CUSIP stay separate,
a put or call row is an option, and a PRN row is not stock. Summing duplicates is
`normalize.py`, so it is not in either number here.

## What this does not prove

- **Amendment chains.** The importer counts amendment rows separately. It does
  not yet replace or add them into effective holdings. That is Phase 1.
- **Fund identity.** Two CIKs for one manager are not merged here. Plan section
  6.7, rule 7.
- **CUSIP mapping.** No OpenFIGI call was made. The comparison uses the CUSIP as
  filed, so a wrong CUSIP in the source would match on both sides.
- **The whole file.** Ten filers were compared, not 10,792. The 10 are the
  largest that met the single-filing rule, so they are the hardest case for
  volume, not a random sample.
- **Other quarters.** Only 2026-06-30 was imported.

## Reproduce it

```bash
python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt

# 100 MB, about a minute
python3 -c "from scripts.bootstrap import download_quarter; print(download_quarter('01jun2026-31aug2026', '/tmp/13f/2026q2.zip'))"

python3 scripts/bootstrap.py --zip /tmp/13f/2026q2.zip --period 2026-06-30
python3 scripts/compare_zip.py --zip /tmp/13f/2026q2.zip --period 2026-06-30
```

`compare_zip.py` exits 1 when a filer shows a gap, so it can gate a workflow.

## Light deploy

Date: 9 December 2026. Site commit `f8ace2b` for the full deploy, `ff54bda` for
the light one. Site repo: `TycoonCoder/tickerfile-frontend`.

| Step | Evidence |
|---|---|
| Full build and deploy | Worker version `3b3d6c36-0cd0-43ef-9079-77522b0a7eaf` |
| Cache `.open-next` | 13 MB archive of the build. `worker.js` sha256 `cb45ad8f51b0…` |
| Change one holdings file | `meta.json` `generatedAt` 05:02:00Z → 05:32:00Z |
| Light deploy | `worker.js` sha256 unchanged. `CACHE_VERSION` `1796793875466` unchanged. Purged `/holdings` only. Worker version `395666a6-dfa9-4843-9563-984b94004576`. 8 seconds end to end. |
| The file changed | `/holdings/meta.json` body sha256 `5dba956c…` → `71ba29a0…`. ETag `cfb9c49f…` → `227a6245…`. |
| The HTML cache did not | `/` was `cf-cache-status: HIT` with ETag `ovzw0odc61c6r` and body sha256 `e427117e…` before and after. `age` rose from 6 s to 59 s. |

The `age` header is the proof of the last line. A new cache namespace makes the
next request a MISS with `age: 0`, because the key contains the version. Here the
key stayed the same, so the cached page kept aging across the deploy.

The light deploy must not run `scripts/patch-cdn-cache.js`. That script writes a
new `CACHE_VERSION` on every run, and a new version makes every cached HTML page
cold at once.
