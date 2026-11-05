# Databento security master: documented access and scope

Checked 2026-11-03 Asia/Shanghai. **Documentation review; NOT_ADMITTED.**
No account was created, API key used or account result calculated. A public
sample was inspected subsequently; see the separate
[sample audit](DATABENTO_SECURITY_MASTER_SAMPLE_AUDIT.md). The vendor's
statements below are not independent evidence of
coverage, historical correctness, admissible rights or actual results.

The official [security-master guide](https://databento.com/docs/datasets/security-master)
says history begins on **2005-01-01**, covers listed and delisted securities,
and supplies listing-level records associated with security IDs. The frozen
research contract also needs 2004 warm-up observations, so the documented
start alone does not establish complete contract coverage. The official
[`get_range` reference](https://databento.com/docs/api-reference-data/security-master/security-master-get-range?lang=python)
shows selectable `ts_effective` and `ts_record` indexes, listing/security IDs,
symbol and identifiers. Its example includes an AAPL row with an effective
date in November 2004, apparently earlier than the guide's stated start; an
example is not a coverage guarantee. Actual 2004–2025 availability and the
meaning and completeness of historical revision/knowledge timestamps remain
unverified. Do not equate an effective date to the moment the information was
publicly available.

The guide warns that NYSE symbols with share-class or other suffixes can be
delivered without delimiters, and recommends linking on ISIN, `us_code`
(CUSIP) or FIGI rather than relying on text symbols. No source-to-price join,
identifier entitlement, share-class completeness, exchange membership or
independent event check has been performed here. The security-master service
does not by itself provide the frozen account's as-traded OHLC, point-in-time
price vintages, complete corporate actions, merger/delisting consideration or
account-specific payment availability.

The [vendor security-master page](https://databento.com/security-master)
describes subscription plans and a one-click 2024 sample of 500 Nasdaq
securities. The [general pricing page](https://databento.com/pricing) advertises
$125 of new-user credit; the separate [corporate-actions page](https://databento.com/corporate-actions)
says credit applies to historical data and subscription plans. Neither page
establishes that the reference/security-master entitlement, full-universe
scope or all resulting charges would be covered by that credit. The published
security-master page contains differing extra-symbol prices in its sample-plan
description and FAQ, so no exact offer is inferred here. Account, entitlement,
term, total cost and all use/retention rights need confirmation before use.
The vendor says internal use is permitted but external redistribution is not;
that statement does not establish the user's specific license.

The [official API documentation](https://databento.com/docs/api-reference-data/security-master)
uses a user API key. A presence-only check found neither `DATABENTO_API_KEY` nor
`DATABENTO_KEY` in the current process environment; no credential values or
private files were inspected. This does not establish whether the user has an
account or access elsewhere. No authenticated account output was obtained.

This is a potential reference-data lead requiring authorized access and a
separate source, time and coverage audit. It cannot close the frozen factor,
data or account gates; those remain **UNKNOWN**.
