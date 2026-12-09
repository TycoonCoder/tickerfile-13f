# Methodology

Status: stub. This page states the rules the pipeline follows. Phase 1 fills the
numbers and the examples. Every sentence here must be true of the code.

Generated from the SEC Form 13F filings by fixed rules. Not advice.

## What a 13F is

An institutional investment manager with at least $100 million under management
files Form 13F each quarter. The filing lists long positions in US-listed
securities: shares, options, and some bonds and preferred stock. It does not
list short positions, cash, most non-US shares, or most bonds.

A filing arrives up to 45 days after the quarter ends. Amendments have no
deadline. Every page shows the period and the filed-through date.

## Where the data comes from

| Data | Source |
|---|---|
| Quarterly history | SEC Form 13F Data Sets, one ZIP per quarter |
| New filings | EDGAR `getcurrent` Atom feed, `index.json`, filing XML |
| CUSIP to ticker | OpenFIGI `POST /v3/mapping`, no API key, committed cache |
| Corrections | `data/overrides.json`, reviewed by hand |

No paid data. No OpenFIGI key and no account. The keyless endpoint is slower
and that is the accepted cost.

## How positions are counted

1. **Duplicate rows for one CUSIP are summed.** A manager can split one CUSIP
   across several rows, by discretion or by other manager.
2. **Options are not shares.** A row with a put or call marker never enters a
   share total, a weight, or an ownership number. It is shown in its own table.
3. **Share type matters.** `SH` is shares. `PRN` is principal, usually a bond.
   Bonds go to the non-stock bucket.
4. **Status comes from shares, not dollars.** `added` and `trimmed` describe a
   share count. A change in reported dollars alone is not buying or selling.
5. **The same filer is compared.** A fund is keyed by CIK. No prior filing gives
   `no_prior`, never `new`.
6. **Splits are detected, not assumed.** See plan section 6.7 for the test. A
   weak signal gives `no_prior`, never a wrong `added`.

## Amendments

| Filing | Rule |
|---|---|
| `13F-HR` | Base holdings for the period. |
| `13F-HR/A` with RESTATEMENT | Replaces the period's holdings. Latest wins. |
| `13F-HR/A` with NEW HOLDINGS | Adds rows, after the base or the latest restatement. |
| `13F-NT` | Notice. No holdings. The other manager names are shown. |

A restatement supersedes earlier new-holdings amendments. An amendment is never
applied to a different period, even when the CUSIPs match.

## What changed, and the interpretation

Both come from fixed rules in `scripts/copy.py`. The rules are a table with
thresholds, not a model. Same input gives the same output, byte for byte. The
version is in `meta.json` `copyRules`. Golden fixtures in `fixtures/copy/` pin
the strings.

The text states facts only: reported shares, reported value, counts, weights,
dates. It does not say why a fund moved a position, because a 13F cannot say
that. It does not predict.

## Complete quarters

A period is `open` until its deadline plus 7 days, then `complete`. While a
period is open the page says so and the totals grow. A change is compared only
for funds that filed both periods. An incomplete quarter is never described as
institutions selling.

## Limits

- Long US-listed positions only.
- Up to 45 days old, and older during filing season.
- Options are not stock.
- Confidential treatment can hide a position until a later amendment.
- A CUSIP can be wrong or out of date.
- One manager can file under more than one CIK.
- 13F covers institutional managers, not mutual funds or ETFs.
- Values are as filed and are not audited.

## Quality counts

`meta.json` publishes the counts that show how clean the tree is: filings,
funds, positions, tickers, unmapped CUSIPs, amendments applied, no-prior
filings, combination reports, split adjustments, parse failures, last check.

A parse failure is quarantined and counted. It is never dropped silently.

## Contact

Corrections and questions: open an issue on
[TycoonCoder/tickerfile-13f](https://github.com/TycoonCoder/tickerfile-13f).
