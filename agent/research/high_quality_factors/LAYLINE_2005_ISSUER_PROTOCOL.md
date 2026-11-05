# Historical issuer observations for 2005 candidate labels

Initial draft was written 2026-11-03 before inspecting Layline submission
rows; the final matching rules were fixed after inspecting its schema and
two non-target 2003 example rows, but before examining 2004–2005 candidates
or computing any matches. This is a data-only investigation of existing
candidate ticker spellings, not a factor return, identity mapping, portfolio
selection, fill, or account simulation. It does not change the frozen S&P
diagnostic or admission conditions.

The first draft was created at 02:03:23 Asia/Shanghai. After remotely reading
the ZIP's column header and first two 2003 example rows, and before scanning
or matching 2004–2005 records, we added the conservative date-revision,
acceptance-date and dual-CIK conditions below at 02:04:39. The
[initial draft](LAYLINE_2005_ISSUER_INITIAL_PROTOCOL.md) was reconstructed
immediately afterward from the initial draft text: its later file timestamp
is not an independently timestamped preregistration. The source sample did
not contain a 2004–2005 candidate result. A 14-digit acceptance timestamp is
used only for its stated calendar date; no UTC timezone is assumed, and
same-date agreement cannot authenticate what was actually known or published
at the historical time.

The first full scan terminated before computing any pair classification with
`ValueError: conflicting duplicate accession metadata`. Its source is retained
as `layline_2005_issuer_audit_initial.txt` (SHA-256
`f81a9bddc61ddb3740748f613a3bc7f4624e97a7b74b4e47440c4a31fa6c0694`). The
revised implementation preserves conflict groups as uncertainty and excludes
the entire conflicted group instead of choosing one row. The 713 candidates,
12-month window, and earlier temporal/CIK gates are unchanged. The revision
also filters non-target years before materializing selected rows to reduce
memory. No issuer classification was printed or saved by the failed run.

Use the published [Layline Insider Trading Dataset](https://doi.org/10.7910/DVN/VH6GVH)
version 430.0. Its unrestricted `lit_submission.zip` is file ID 13148285;
the versioned Dataverse metadata identifies 887,601,633 bytes and MD5
`79045477a390a95cc5b5749f5a82df59`, and declares CC BY 4.0. Record local
SHA-256 and metadata hash, check the publisher's size and MD5, and cite
Balogh (2023), *Insider trading*, Scientific Data 10, 237,
https://doi.org/10.1038/s41597-023-02147-6. Local archived bytes and
derived filing records remain under ignored `data/`.

The [source description](https://www.nature.com/articles/s41597-023-02147-6)
states that the table contains accession, filing date, issuer CIK and filed
trading symbol from regulatory Forms 3/4/5 and amendments. Extract only
those fields needed for this audit. Source revisions are retrospective;
issuer CIK is not a security-level identity and the filed ticker is not
guaranteed accurate. An SEC filing date is not a verified historical vendor
price identity, date-specific price basis, trading status or actual fill.

Use the previously saved `HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json` after
recording and checking its SHA-256. Fix the 713 prior candidate-label/month
pairs whose candidate opening bar was unique, positive and did not collide
with an active member under that prior **post-hoc** collision check. For
each pair, use exactly that candidate ticker; do not alter its spelling or
select it using a future return. We are investigating these existing
source-label leads after they were discovered, not retrospectively claiming a
preregistered trading universe.

For each signal date, inspect only filings with a valid accession, a decimal
issuer CIK and an original filed trading-symbol field exactly equal to the
candidate after stripping surrounding whitespace and one matching pair of
enclosing double quotes. Consider filings in `[signal date minus 12 calendar
months, signal date)`, excluding the signal day and all later dates. Dates
must come from the `filingDate` field, not the transaction date or reporting
period. Use distinct CIKs, preserving all conflicts; zero is `NONE`, exactly
one is `ONE_ISSUER_OBSERVED`, and more than one is `MULTIPLE_ISSUERS_OBSERVED`.
Retain each pair, candidate, counts, distinct issuer IDs, latest pre-signal
date and traceable accession examples; retain missing dates and invalid fields
in source diagnostics. Do not extrapolate a filing to a continuous interval.

The author notes that SEC filing dates may be revised. Before reading records,
we add this conservative temporal check: a source row may contribute to an
observation only if `dateOfFilingDateChange` is empty, `acceptanceDatetime` is
a parseable fourteen-digit timestamp, and its calendar date agrees with
`filingDate`. Both dates must be strictly before the signal date. Flag rows
with changed/missing/disagreeing dates as temporal uncertainty, separately
from observed matches; an empty change field is not proof a record was never
revised. The XML `issuerCik` is the issuer field used for the observation;
when the separate header `issuerCIK` is populated and differs after numeric
normalization, retain and count the conflict but exclude that row as an
unresolved issuer. Deduplicate repeated copies at accession, ticker and issuer
CIK grain while retaining conflicting issuer values as distinct. The publisher
describes filing metadata, but this audit does not independently authenticate
each accession or acceptance timestamp with SEC.

Report denominators and categories for the 713 pairs and by each of the 12
signal dates; also count unique original labels and candidate tickers in each
category without treating repeated months as independent securities. Preserve
all conflicts and unmatched entries. A valid filing and ticker is corroboration
of an issuer's reported label only: it does not prove which security a vendor
bar represents, share class, permanent ID, delisting, licensed price basis,
contemporary vintage or executable price. Do not splice, repair or admit any
price on this basis; the primary factor and account gates stay UNKNOWN.

Version mismatch, wrong download checksum, missing required schema, duplicate
source candidate pairs, or absent fixed candidate inputs must fail closed.
If `filingDate` or related required columns cannot be established, report
UNKNOWN without replacing them with a later-known or transaction date.
