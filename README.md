# tickerfile-13f

Open pipeline that turns SEC Form 13F filings into static JSON. TickerFile used this data for its holdings pages. The site removed those pages in December 2026, so the daily schedule is off. A run is manual only.

The pipeline builds the tree from the SEC quarterly data sets and can refresh it with an EDGAR poll. The spec is [docs/13F_HOLDINGS_PLAN.md](docs/13F_HOLDINGS_PLAN.md). The Phase 0 numbers are in [docs/phase0-report.md](docs/phase0-report.md).

## Layout

```
schema/*.json          JSON Schema for every output file
schema/examples/       one specimen per schema, validated by a test
fixtures/              hand-checked filings, golden output, malformed input
docs/methodology.md    the rules the pipeline follows
scripts/               the pipeline (see scripts/README.md for status)
.github/workflows/     tests on push, and the manual EDGAR poll
```

## Run the tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python -m unittest discover -s scripts/tests -v
node --test scripts/tests/shard.test.ts
```

## What it does

- Downloads the SEC 13F quarterly data sets and backfills 12 quarters.
- Polls EDGAR for new and amended filings on a manual run (`daily.yml`).
- Rebuilds a SQLite database in CI. SQLite stays in CI. It is not served.
- Writes the static JSON to `out/`. Nothing publishes it to the site now.
- Writes "what changed" bullets and one short interpretation from a fixed rule table. No LLM, no guessing.

## Manual update

[`.github/workflows/daily.yml`](.github/workflows/daily.yml) runs only on a
manual dispatch from the Actions tab. The daily schedule is off. It:

1. restores the database from the Actions cache; a cold cache downloads the 12
   newest quarterly data sets (about 1.2 GB) and builds the database from them;
2. reads EDGAR's full index for every quarter since the last check;
3. fetches each new 13F filing, applies the amendment chain, and re-aggregates
   the period;
4. maps new CUSIPs to tickers with OpenFIGI;
5. rebuilds `out/holdings` and validates it against the schema and invariants;
6. commits `out/`, `cusip-map.json` and `seen/last-check.json`.

The site's `deploy-holdings` workflow is deleted. Nothing deploys this tree.

A filing already in the database is skipped, so a repeated run downloads only
new filings. The run starts at the earlier of two floors: the day after the
newest period in the database, and three days before the saved check. That way
a lost cache or an interrupted first catch-up never skips a filing. The cost is
index rows, not downloads.

If any filing fails to download or parse, `poll.py` exits 1. The job stops
before the build, does not commit, and does not move the saved check. The next
run retries the same window.

The run needs about 2 GB of cache and 5 GB of runner disk. No secret is needed.
A cold run takes about two hours: 12 data sets, roughly 12,000 first-time
filings, the CUSIP mapping and one build. A warm run takes about 15 minutes.

Run it by hand from the Actions tab. The dispatch form takes an optional start
date; leave it empty to use the safe window above.

This repo does not deploy the site, and no workflow deploys the tree.

## Design limits

- No database, KV, R2 or queue is read at request time.
- No paid market data.
- No OpenFIGI API key. CUSIP to ticker mapping uses the keyless endpoint and a committed cache.
- The output is static. A CDN serves it.

## Hosted copy

TickerFile no longer hosts this tree. The site removed its holdings pages in
December 2026, and the deploy workflow is gone. The JSON in `out/` is still
here for anyone who wants it.

## Licenses

- Code: MIT. See [LICENSE](LICENSE).
- Data: CC0 1.0. See [DATA-LICENSE.md](DATA-LICENSE.md).

The data comes from public SEC filings. It is not investment advice.
