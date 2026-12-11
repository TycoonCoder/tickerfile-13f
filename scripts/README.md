# scripts/

The pipeline. Plan section 12.1 fixes the file names.

| File | Phase 0 status | Plan |
|---|---|---|
| `shard.py`, `shard.ts` | done, pinned by tests | 7.1 |
| `parse.py` | done, 20 real filings and 5 malformed ones | 12.1 |
| `bootstrap.py` | done: streaming ZIP import | 6.4, 12.1 |
| `fetch_fixtures.py` | done: one-off fixture downloader | 13.2 |
| `compare_zip.py` | done: ZIP against EDGAR | 13.2 |
| `poll.py` | done: daily EDGAR full-index poll | 6.3 |
| `fetch.py` | done: index.json, cover page, information table | 6.3 |
| `normalize.py` | done: amendments, aggregation, splits | 6.5, 6.7 |
| `map_cusips.py` | done: OpenFIGI keyless mapping | 6.6 |
| `build_outputs.py` | done: shards, indexes, meta, RSS | 7 |
| `copy.py` | done: what-changed bullets and interpretation | 8 |
| `quality.py` | done: schema and invariants before publish | 13.1 |
| `state.py` | done: last successful check | 6.3 |
| `tests/` | 95 tests. Grows with each phase. | 12.4 |

## Run a daily update by hand

```bash
# First time only: 12 quarterly data sets, then the database.
python3 scripts/bootstrap.py --recent 12 --workdir /tmp/13f
python3 scripts/pipeline.py --zips /tmp/13f --db /tmp/13f/13f.sqlite --skip-build

# Every run: new filings, new tickers, rebuilt tree.
python3 scripts/poll.py --db /tmp/13f/13f.sqlite --summary /tmp/poll.json
LATEST=$(python3 -c "import json;print(json.load(open('/tmp/poll.json'))['latest'])")
python3 scripts/map_cusips.py --db /tmp/13f/13f.sqlite --period "$LATEST" --minutes 25
python3 scripts/build_outputs.py --db /tmp/13f/13f.sqlite --out out/holdings \
  --map cusip-map.json --last-check "$(date -u +%FT%TZ)"
python3 -m scripts.quality out/holdings
python3 scripts/state.py --date "$(date -u +%F)"
```

`poll.py` reads the full index for each quarter in its window. It skips an
accession already in the `filings` table, so a repeated run is cheap.

`quality.py` runs as a module on purpose: `scripts/copy.py` would shadow the
standard library's `copy` module for `jsonschema` if the script folder came
first on the path.

## Run the tests

```bash
pip install -r scripts/requirements.txt
python3 -m unittest discover -s scripts/tests -v
node --test scripts/tests/shard.test.ts
```

The ZIP tests use the committed slice. The accuracy check against EDGAR needs
the real 100 MB file. See [../docs/phase0-report.md](../docs/phase0-report.md).

The first command runs the Python tests. The second pins the TypeScript shard
function to the same vectors as the Python one.

## Two languages, one shard function

`shard.py` and `shard.ts` must agree. The site fetches `shard-267.json` for
AAPL, and the pipeline writes it. A disagreement sends a page to an empty file.
Both are pinned to `AAPL -> 267` and `MSFT -> 115` by tests in this repo.
