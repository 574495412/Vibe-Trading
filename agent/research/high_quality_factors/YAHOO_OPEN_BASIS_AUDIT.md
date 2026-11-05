# Split-adjusted open comparison: frozen source-basis audit

**Status: NOT_ADMITTED.** A retrospective undo-adjustment improves agreement
with a separate archive for many 2005–2006 observations, but material
disagreements remain. This is price-basis evidence, not a factor return,
security-identity verification, actual opening execution, or an account test.

The [pre-comparison protocol](YAHOO_OPEN_BASIS_PROTOCOL.md) and the full
[machine-readable receipt](YAHOO_OPEN_BASIS_RECEIPT.json) document the fixed
inputs, exchange calendar, selection, split-factor formula, tolerance,
coverage, disagreements and byte hashes. All input files are the previously
downloaded pinned local artifacts; no vendor prices are modified. For Yahoo
rows only, the candidate is the stored open multiplied by all recorded
same-label nonzero values in the vendor `stock_splits` field after that
session. A non-unit field value is not necessarily a verified share split and
is never booked as a share action. The initial
subgroup labels incorrectly counted unit factors as splits; see the preserved
[correction and initial receipt](YAHOO_OPEN_BASIS_CORRECTION.md). Dropping
unit factors does not change the overall product or totals below. A missing split record
is **not** evidence that there was no split. The separate CMU archive's author
believed prices were as traded; neither that claim nor either source's
security identity is independently established.

The denominator below is next-session rows with a positive Yahoo open and a
positive CMU open for the same source label and date, after excluding any
invalid known later split ratio. Agreement uses the frozen 1% or $0.01
tolerance. The same 24 month ends and source-label membership sets from the
previous coverage audit are used, with all missing values retained in the
receipt rather than filled.

| Signal year | Eligible source-label pairs | Comparable Yahoo/CMU pairs | Stored open agrees | Candidate open agrees | Candidate disagrees |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2005 | 6,000 | 2,925 | 1,474 | 2,794 | 131 |
| 2006 | 6,000 | 2,528 | 1,406 | 2,435 | 93 |

Of the comparable pairs, 1,321 in 2005 and 1,029 in 2006 move from
disagreement to agreement. One 2005 pair moves the other way: for `PTC` on
2005-02-01, the source open is about $13.475, CMU reports $13.40, and applying
the later recorded ratio 0.4 yields $5.39. This difference is unresolved;
do not assume which source is correct or that both labels refer to the same
security. One concrete matching example is AAPL: multiplying its source open
of about $1.375893 by the recorded 2, 7 and 4 split ratios gives about $77.05,
within the fixed tolerance of the CMU open $77.10. Matching points do not
prove that the adjustment works on other labels.

The original data contain non-Yahoo, missing and invalid opens as well as
retrospectively renamed or reused labels. The archive covers only through
2006, its 2007 collection may omit earlier delistings, and the comparison has
not established correct price formation, event completeness, vendor vintage,
known-at timestamps, exchange halts or rights to redistribute either source.
In particular, the later split records are used solely to undo a
retrospective vendor basis; this is not evidence those events were known at
the historical signal date. The account runner does not consume these
candidate prices.

To reproduce with the previously downloaded inputs and pinned calendar:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/yahoo_open_basis_audit.py \
  --output /tmp/yahoo-open-basis.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_yahoo_open_basis_audit.py -q --import-mode=importlib
```

The script verifies four input hashes before and after reading and records the
protocol and script hashes. Equality to the saved receipt requires unchanged
code and inputs; neither a byte hash nor the agreement count authenticates
the sources or admits the price data.
