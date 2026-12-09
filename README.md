# tickerfile-13f

Open pipeline that turns SEC Form 13F filings into static JSON for TickerFile.

Status: planning. There is no pipeline code yet. The spec is [docs/13F_HOLDINGS_PLAN.md](docs/13F_HOLDINGS_PLAN.md).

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
