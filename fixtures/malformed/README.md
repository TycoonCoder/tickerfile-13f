# malformed/

Input that must be quarantined. A parse failure is counted in
`meta.json` `quality.parseFailures` and logged. It is never dropped silently
and never retried into a wrong answer. Plan sections 12.5 and 13.1.

Each file has a sibling `.json` note:

```json
{
  "why": "The information table ends inside a <infoTable> element.",
  "expect": "ParseError"
}
```

The test asserts that `scripts/parse.py` raises `ParseError` for each file, and
that the pipeline records one quarantine entry instead of a position row.

Files here are not real filings. They are cut-down copies of one, with one
fault each. Do not add a fault that a real EDGAR file cannot produce.
