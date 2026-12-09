# tickerfile-13f

Open pipeline that turns SEC Form 13F filings into static JSON for TickerFile.

Status: Phase 0 (proof). The output schema, the fixtures, the parser, the streaming ZIP import and the shard function exist and are tested. The pipeline stages that build the output tree are skeletons. The spec is [docs/13F_HOLDINGS_PLAN.md](docs/13F_HOLDINGS_PLAN.md). The Phase 0 numbers are in [docs/phase0-report.md](docs/phase0-report.md).

## Layout

```
schema/*.json          JSON Schema for every output file
schema/examples/       one specimen per schema, validated by a test
fixtures/              hand-checked filings, golden output, malformed input
docs/methodology.md    the rules the pipeline follows
scripts/               the pipeline (see scripts/README.md for status)
.github/workflows/     tests on push. Nothing else runs yet.
```

## Run the tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python -m unittest discover -s scripts/tests -v
node --test scripts/tests/shard.test.ts
```

## What it will do

- Download the SEC 13F quarterly data sets and backfill 12 quarters (Dec 2023 to Sep 2026).
- Poll EDGAR for new filings every 10 minutes on weekdays.
- Rebuild a SQLite database in CI once a day. SQLite stays in CI. It is not served.
- Publish the static JSON in `out/`, on the `data` branch. The site copies it into `public/holdings/`.
- Write "what changed" bullets and one short interpretation from a fixed rule table. No LLM, no guessing.
- Deploy the site automatically: a light asset deploy every hour, a full deploy every day.

## Design limits

- No database, KV, R2 or queue is read at request time. Holdings cost zero Worker requests and zero database reads.
- No paid market data.
- No OpenFIGI API key. CUSIP to ticker mapping uses the keyless endpoint and a committed cache.
- The output is static. A CDN serves it.

## Hosted copy

TickerFile will host the output at https://tickerfile.com/holdings. The site repo copies a pinned data commit and records it in `public/holdings/source.json`.

## Licenses

- Code: MIT. See [LICENSE](LICENSE).
- Data: CC0 1.0. See [DATA-LICENSE.md](DATA-LICENSE.md).

The data comes from public SEC filings. It is not investment advice.
