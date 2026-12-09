# Output schemas

JSON Schema (draft 2020-12) for every JSON file the pipeline writes. The shapes
come from [docs/13F_HOLDINGS_PLAN.md](../docs/13F_HOLDINGS_PLAN.md) section 7.

| Schema | Output file |
|---|---|
| `meta.schema.json` | `meta.json` |
| `source.schema.json` | `source.json` |
| `securities.schema.json` | `securities.json` |
| `stocks-index.schema.json` | `stocks/index.json` |
| `stock-shard.schema.json` | `stocks/shard-000.json` to `shard-511.json` |
| `holders-pages.schema.json` | `stocks/holders-pages.json` |
| `funds-index.schema.json` | `funds/index.json` |
| `funds-top.schema.json` | `funds/top.json` |
| `fund-shard.schema.json` | `funds/shard-000.json` to `shard-511.json` |
| `filings-latest.schema.json` | `filings/latest.json` |
| `defs.schema.json` | Shared definitions. Not an output file. |

`filings/feed.xml` is RSS 2.0, not JSON. It is checked as XML, not against a
schema here.

## What the plan fixes, and what this folder adds

The plan fixes the field names and the meaning of each field. Where the plan
gives a field but not a type, this folder sets the type. These choices are the
only additions:

- `v` is always the integer `3`.
- Money is an integer in US dollars. Percentages are fractions: `0.284` is 28.4%.
- Dates are `YYYY-MM-DD`. Timestamps are UTC with a trailing `Z`.
- `prevShares` is `null` when there is no prior filing. It is an integer
  otherwise, after a split adjustment.
- `positions`, `options`, `exits` and `filings` are arrays of objects. The plan
  gives the cap for each list, not the row shape. The row shapes are in
  `defs.schema.json`.
- `securities.json` holds a `securities` object keyed by CUSIP. An unmapped
  CUSIP is absent; it is never present with a null ticker.
- `holders-pages.json` holds a `pages` object keyed by ticker, with the same
  entry shape as a stock shard.
- `funds/top.json` holds `period`, `top` and `counts`.

Ask the maintainer before you change one of these choices. They are not free to
move: the site reads them at build time.

## Validation

`scripts/tests/test_schema_examples.py` validates one example per schema in
`schema/examples/`. The examples are the specimens from plan section 7, filled
out where the plan shows only `[]`.

```bash
python3 -m unittest scripts.tests.test_schema_examples -v
```

- `fundSummary.top.ticker` accepts the literal `N/A`. It means the fund has no position with a confirmed CUSIP-to-ticker mapping. It is never a guessed ticker.
