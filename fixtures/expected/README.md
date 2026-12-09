# expected/

Golden parser output, one JSON file per filing:

```
expected/<accession>.json
```

The shape is the output of `scripts/parse.py`:

```json
{
  "filing": {
    "accession": "...",
    "cik": "...",
    "name": "...",
    "form": "13F-HR",
    "period": "2026-09-30",
    "filed": "2026-11-16",
    "isAmendment": false,
    "amendmentType": null,
    "reportType": "13F HOLDINGS REPORT",
    "otherManagers": [],
    "signatureDate": "2026-11-14"
  },
  "positions": [
    {
      "cusip": "037833100",
      "issuer": "APPLE INC",
      "title": "COM",
      "value": 77100000000,
      "shares": 300000000,
      "shareType": "SH",
      "putCall": null,
      "discretion": "SOLE",
      "otherManager": null
    }
  ]
}
```

Positions keep the row order of the information table. Duplicate rows are not
summed here; that is `scripts/normalize.py`. Tests compare the whole document.

Do not regenerate a golden file with the parser under test. Read it, check it
against the filing, then commit it.
