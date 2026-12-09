# scripts/

The pipeline. Plan section 12.1 fixes the file names.

| File | Phase 0 status | Plan |
|---|---|---|
| `shard.py`, `shard.ts` | done, pinned by tests | 7.1 |
| `parse.py` | done, 20 real filings and 5 malformed ones | 12.1 |
| `bootstrap.py` | done: streaming ZIP import | 6.4, 12.1 |
| `fetch_fixtures.py` | done: one-off fixture downloader | 13.2 |
| `compare_zip.py` | done: ZIP against EDGAR | 13.2 |
| `poll.py` | skeleton | 6.3 |
| `fetch.py` | skeleton | 6.3 |
| `normalize.py` | skeleton | 6.5, 6.7 |
| `map_cusips.py` | skeleton | 6.6 |
| `build_outputs.py` | skeleton | 7 |
| `copy.py` | skeleton | 8 |
| `quality.py` | skeleton | 13.1 |
| `state.py` | skeleton | 6.3 |
| `tests/` | 48 tests. Grows with each phase. | 12.4 |

A skeleton has the module docstring, the public function names, and a body that
raises `NotImplementedError`. It is a placeholder, not a promise.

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
