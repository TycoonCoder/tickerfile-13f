# filings/

One directory per real SEC filing: `<accession>/`.

```
filings/0001067983-26-012345/
  primary_doc.xml
  infotable.xml            (the name EDGAR used)
  fixture.json
```

`fixture.json`:

```json
{
  "accession": "0001067983-26-012345",
  "cik": "0001067983",
  "form": "13F-HR",
  "period": "2026-09-30",
  "filed": "2026-11-16",
  "retrievedAt": "2026-12-09T00:00:00Z",
  "source": "https://www.sec.gov/Archives/edgar/data/1067983/000106798326012345/",
  "cases": ["normal"],
  "notes": "Five share positions."
}
```

Case tags used by the Phase 0 tests:

| Tag | Meaning |
|---|---|
| `normal` | A plain 13F-HR with share positions only. |
| `restatement` | 13F-HR/A with `amendmentType` RESTATEMENT. Replaces the period. |
| `new-holdings` | 13F-HR/A with `amendmentType` NEW HOLDINGS. Adds rows. |
| `notice` | 13F-NT. No information table. |
| `option` | At least one row with `putCall` set. |
| `bond` | At least one row with share type `PRN`. |
| `split-cusip` | One CUSIP across two or more rows. |
| `unmapped` | A CUSIP with no committed mapping. |

A filing can carry more than one tag.
