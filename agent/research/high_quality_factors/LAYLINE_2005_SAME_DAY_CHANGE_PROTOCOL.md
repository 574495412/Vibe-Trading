# Post-hoc same-day filing-date-change sensitivity

Written on 2026-11-03 **after** inspecting both the primary `713 NONE` result
and the separate URL/filer sensitivity. The prior 713 pairs are unchanged;
this is a further descriptive sensitivity to explain coverage loss, not a
preregistered result or a relaxed admission rule. In an independent preliminary
inspection, 24,614 of the 38,994 candidate source rows had a nonempty
`dateOfFilingDateChange` equal to `filingDate`; the frozen primary rule correctly
excluded all nonempty values. Some later signal months consequently had no
accepted observations. We do not infer from equality that no revision occurred.

Read the complete fixed URL/filer sensitivity receipt retained in ignored
`data/layline_insider_v430/url_sensitivity_full_receipt.json`, SHA-256
`10673fcc5ed25ea54a360259bb0ba4e463bc225ac6498cac3f2c49d02d451865`, and the
fixed 713-pair source receipt SHA-256
`4c35bd0492287abb0d37b6a4b08c193a86a0c65f649ddd05f2fd5350aa58e35b`.
Verify bytes and status before and after calculation.

For this sensitivity **only**, take the existing accepted accession groups and
add an excluded group only when all of these conditions hold:

1. Its complete uncertainty-reason set is exactly `filing_date_changed`;
   hence it has already passed the fixed URL, accession/filer, issuer CIK,
   metadata consistency, and valid matching filing/acceptance-date checks.
2. Every recorded version has an eight-digit `date_change_raw` equal to its
   own `filing_date` rendered `YYYYMMDD`. One differing or missing version
   excludes the entire accession. Do not choose the favorable version.
3. As before, count the observation only inside the 12-month lookback whose
   filing date is **strictly before** the signal date. Keep all candidate
   pairs, multiple-CIK conflicts, originally excluded groups and their reasons.

Report pair-level and monthly `NONE`, `ONE_ISSUER_OBSERVED`, and
`MULTIPLE_ISSUERS_OBSERVED`, compare with the earlier URL sensitivity, and
retain every changed pair, all accepted URLs/filer CIKs and uncertainty counts.
Source rows with a different change date, URL mismatch, invalid acceptance or
CIK mismatch remain excluded. Equal change and filing dates cannot prove when
the contents were first known, that they were never corrected, or that the
2026 extract was available in 2005. A single issuer observation still cannot
verify a security, ticker-to-vendor-price identity, execution or license.
No derived bar is admitted, no factor or account outcome is calculated, and
the original research gate stays UNKNOWN.
