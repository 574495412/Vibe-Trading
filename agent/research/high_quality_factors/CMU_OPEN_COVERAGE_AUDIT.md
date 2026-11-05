# Carnegie Mellon archive: historical-open coverage check

Status: **NOT_ADMITTED**. This is a retrospective source-coverage comparison,
not factor selection, a signal, an account replay or an economic result.

## Sources

The [Carnegie Mellon archive](https://www.cs.cmu.edu/~pavlo/datasets/stocks/)
was collected in 2007 and covers daily stock records through 2006. Its author
states that coverage of major listings may be incomplete and that prices are
believed to be as traded, not that their adjustment basis has been verified.
The archive's `history.tar.gz` (174,086,097 bytes) and `history.txt` were
retrieved 2026-11-02 UTC and saved in the Git-ignored local directory
`data/cmu_stock_history_2007/`; SHA-256 is recorded in the
[machine-readable receipt](CMU_OPEN_COVERAGE_RECEIPT.json). Public download
availability does not establish redistribution rights. Its 2007 collection
universe can omit earlier delistings, so it cannot establish a survivor-free
historical universe.

The comparison source is the locally frozen [Johnbrick data package](SP500_ROLLING_DATA_AUDIT_20261031.md).
Both original files, the CMU archive and the CMU symbol list are verified by
SHA-256 before and after the audit. The archive is streamed without extraction
or executing publisher code. The script compares the **complete unchanged
ticker label** and date only; it never strips suffixes, joins prices into the
factor dataset or assumes a match proves security-level identity.

## Coverage, not an execution model

For each of the 24 XNYS month ends in 2005–2006, the audit forms the source's
reconstructed member set at signal time and separately looks for a positive
next-session open. It does not use next-session information to decide who was
eligible at the signal close. CMU ends in 2006, so the final 2006 signal's
next-session date in 2007 cannot be covered by this archive.

| Signal year | Source member-date pairs | Missing/nonpositive original next open | Same-label/date positive CMU open for missing source |
| --- | ---: | ---: | ---: |
| 2005 | 6,000 | 1,579 | 2 |
| 2006 | 6,000 | 1,283 | 0 |

Only two labels/dates are *possible* coverage leads; neither has passed a
security-identity, price-basis or execution audit. Where both sources have a
positive opening value, 1,846 of 3,299 pairs in 2005 and 1,763 of 2,886 pairs
in 2006 are within 1% or $0.01. A disagreement can reflect split adjustment,
different securities, pricing errors or other source semantics; no cause is
assumed from this count.

For example, on 2005-02-01, the archive records an AAPL open of $77.100 and
the Johnbrick Yahoo-sourced row records $1.375893. The latter multiplied by 56
is $77.050008. Apple's [documented 2-for-1, 7-for-1 and 4-for-1 splits](https://investor.apple.com/faq./default.aspx)
after the comparison date multiply to 56, consistent with different split
bases. The remaining $0.05 difference is not resolved by the split ratio; this
spot check neither validates all records nor determines which open is an
executable fill. It demonstrates why the two open series cannot be naively
spliced or combined with separate split accounting.

## Reproduce

With the two source files and frozen Johnbrick inputs retained locally,
plus pandas, pyarrow and `exchange_calendars==4.13.2` installed:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/cmu_open_coverage_audit.py \
  --output /tmp/cmu_open_coverage_receipt.json
```

The dataset remains `NOT_ADMITTED`: the few overlap candidates do not supply
historical security IDs, complete delisting terms, action knowledge/settlement
times, venue trading availability or verified raw-price conventions. All
source uncertainty and misses remain visible in the receipt.
