# slice/13f-slice.zip

A synthetic three-table ZIP in the format of an SEC quarterly data set. It has
two filers, one plain 13F-HR, one 13F-NT and one restatement, and five
information table rows:

- two rows for one CUSIP, 037833100, which must be counted as two rows and one
  share position's worth of value;
- one put row on the same CUSIP;
- one PRN row, which is not stock;
- one row in the restatement.

This is a format test, not an accuracy test. The numbers are made up. Accuracy
comes from `scripts/compare_zip.py` against EDGAR, and the result is in
[../../docs/phase0-report.md](../../docs/phase0-report.md).
