# Post-hoc 2005 candidate label and issuer consistency audit

Written 2026-11-03 after the prior 713-pair and 548-pair results were known,
but before this distinct-label and cross-month analysis. This is a data-quality
audit, not an economic result, identity crosswalk, selection, or admission.

Read only the previously persisted `intersection_pairs.json`,
`LAYLINE_HF_CMU_INTERSECTION_RECEIPT.json`, and
`HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json`, fixed to these SHA-256 hashes:

* intersection detail: `3872de49c287c4a58158095bb658d555235c1ab99f785e501a868dea27987fbc`;
* intersection summary: `4a65d40ea06440f186081a442b91a9a95014c1281a7f4420e7c4dc25ab30adca`;
* initial candidate summary: `4c35bd0492287abb0d37b6a4b08c193a86a0c65f649ddd05f2fd5350aa58e35b`.

Verify hashes before and after reading. Require exactly 713 unique
`(signal_date, source_label, candidate)` keys, one of 12 expected signal
months in 2005, valid historical UTC-independent calendar dates and retained
issuer/price categories. Never count observations as independent securities.

Define the 548 rows as the existing `price_status=agree` and
`issuer_class=one_no_excluded_rows_under_relaxed_rule` intersection; verify
the count and the 713-row price-status and issuer-class totals against the
prior summary. Report exact row counts and distinct source labels, candidate
strings and CIKs; include records per month and labels per month. CIKs are
issuer identifiers, not share-class or vendor-security identifiers.

For each of the 123 source labels in all 713 rows, gather all observed CIKs
from every month of that label, including the multiple-issuer category. Mark
`issuer_changed_or_conflicted` when the union contains multiple CIKs, and
retain every contributing month/category; zero or one observed CIK is only a
description and cannot prove identity or continuity. Also count source
labels with multiple candidate strings and candidate strings shared by
multiple source labels, and record each conflict. Grouping across months uses
later observations only for this retrospective **quality audit**, never to
create a signal-time mask or decide a trade. A later CIK conflict must not be
presented as known at an earlier signal date.

The 548 rows were selected post-hoc using later-observed minute bars, a relaxed
filing-date-change rule, and same-day text collision filtering. Even repeated
one-CIK, agreed-price observations do not establish a unique security, share
class, independent source, correct price basis, historical data vintage,
rights to use vendor prices, tradeability or a fill. No codes or prices are
repaired or joined to the original account. Preserve inputs and original
results. Save counts, all cross-month conflicts, input hashes and the script
hash in a deterministic machine-readable receipt and human-readable result.

After the initial audit and a separate inspection of the selected rows, a
post-hoc reporting extension counts which of those selected rows have a
source label whose CIK union across the entire 2005 observation period has
multiple issuers. Retain its source labels and signal dates. This full-period
flag may use observations from after a particular signal and cannot be used
as a contemporaneous exclusion rule or proof that an issuer actually changed.
The initial protocol, code snapshot and receipt are retained separately under
`CANDIDATE_2005_DISTINCT_INITIAL_PROTOCOL.md`,
`candidate_2005_distinct_initial.txt` and
`CANDIDATE_2005_DISTINCT_INITIAL_RECEIPT.json`.
