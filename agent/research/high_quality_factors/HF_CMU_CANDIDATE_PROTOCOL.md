# HF minute versus CMU daily candidate-open comparison

Frozen 2026-11-03 before this comparison was calculated. This is a data-quality
investigation, not a stock-identity mapping, factor test, execution model,
account replay or data-admission decision. The 713-candidate selection comes
from a previously *post-hoc* tightened label-collision check; it is not a
random or independent sample, and its economic implications are not evaluated.

Use the SHA-256 fixed `HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json` and its pinned
12 minute shards, plus the already pinned 2007 CMU archive. For each of its
1,579 frozen 2005 signal-label gaps select the candidate variants whose
`open_positive_unique` is true and whose `matches_other_active_label` and
`shared_by_active_labels` are both false. Require exactly 713 selected
source-label/session pairs and exactly one selected candidate per pair. The
selection uses a later price observation and must never be used to construct
signal-time eligibility. Do not extend it to any other labels or periods.

For each pair, re-read the HF shard's candidate ticker at the independently
checked XNYS session open, requiring exactly one row with finite positive open
and volume. Match the *candidate text* and next-session date to the CMU daily
archive's open; retain absent file, absent date, invalid CMU open and invalid
or duplicate HF row as distinct UNKNOWN outcomes. Only two positive prices
are comparable. For each comparable pair retain both prices and calculate
the ratio HF/CMU; classify numerical agreement using the previously used,
fixed absolute-or-relative tolerance of $0.01 or 1%, respectively. Report
all 12 month denominators, positive-overlap/agreement/disagreement and all
unavailable states, with per-pair evidence and no hidden exclusions. Compare
without alteration; do not estimate split factors, impute gaps, select a
better tolerance, or create joined prices.

Verify source receipt, source shards and archive byte hashes before and after
reading; stream CMU archive without execution or extraction, reject duplicate
archive filenames and CMU ticker/date rows, and independently verify the
session-open time with `exchange_calendars==4.13.2`. Preserve exact source
hashes, code hash, calendar version, date/ticker keys, raw comparison and all
outcome counts in a machine-readable receipt and human-readable summary.
Output data may include provider-derived prices; rights must be checked before
redistribution. The source datasets stay in Git-ignored local storage.

Two source records with the same ticker/date and nearby prices do not prove
that the securities, prices, corporate-action bases, data revisions or
observation timestamps match; a disagreement does not itself identify which
source is correct. CMU's 2007 archive may exclude securities delisted before
collection, and both vendors may share upstream data. Their independence,
licensing, intraday availability, halt status and fills are not established.
No result can admit the original frozen 252/21 diagnostic or account.
