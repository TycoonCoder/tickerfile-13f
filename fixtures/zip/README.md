# zip/

A small slice of an SEC quarterly 13F data set, for the import test. Plan
sections 6.4 and 12.2.

The real data set is about 96 MB and holds about 3.8 million `INFOTABLE` rows.
It is not committed. It is downloaded to a temporary directory when the import
test runs, and the test is skipped when the file is absent:

```bash
python3 scripts/tests/test_zip_import.py --zip /tmp/13f/2026q3.zip
```

`slice/` holds a committed mini ZIP with the same three tables and a handful of
rows. It proves the streaming reader and the column names without the download.

```
slice/13f-slice.zip
  SUBMISSION.tsv
  COVERPAGE.tsv
  INFOTABLE.tsv
```

Column names follow the SEC data set (`ACCESSION_NUMBER`, `CIK`, `NAME`,
`CUSIP`, `VALUE`, `SSHPRNAMT`, `PUTCALL`, `SSHPRNAMTTYPE`, and so on). The
slice is synthetic and is marked as such in `slice/README.md`. It is a format
test, not an accuracy test. Accuracy comes from the EDGAR comparison in
`docs/phase0-report.md`.
