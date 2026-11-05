# SEC fails-to-deliver 2005 candidate identity diagnostic

Fixed 2026-11-03 before downloading or inspecting the five SEC archives or
their matches. The pre-existing 713 candidates and prior cross-source results
are already known; this is a post-hoc source-coverage diagnostic, not a blind
test, a selection rule, or an economic evaluation.

## Fixed target and files

Use exactly the 713 entries from Git-ignored
`data/hf_cmu_candidate/pairs.json`, SHA-256
`0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b`.
The unit is `(signal_date, source_label, candidate, next_session)`, not an
individual security. Each has the already selected text variant `candidate`
and next-session date. These variants were selected after examining other
prices and must never be used as historical eligibility evidence.

Use five SEC quarterly archive links from the [official SEC download page](https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data)
and [data.gov catalog](https://catalog.data.gov/dataset/fails-to-deliver-data):
`https://www.sec.gov/files/data/frequently-requested-foia-document-fails-deliver-data/cnsp_sec_fails_YYYYqQ.zip`,
for 2005 Q1, Q2, Q3, Q4 and 2006 Q1. The 2006 file is required because
some December 2005 signal dates have January 2006 next sessions. Official
links are used only; a 403 is a hard stop, not a reason to use a mirror.
The SEC publishes no digest for these snapshots. Record bytes, SHA-256,
retrieval time, response status and Last-Modified as **current archive**
metadata, not proof of original publication time or immutable vintage.
Store raw files only under Git-ignored `data/sec_ftd_2005_identity/`.

## Fixed comparison

1. Verify the target hash and 713 unique target keys. Stream each monthly
   member inside each ZIP as text without executing or extracting it; enforce
   SEC's declared pipe-delimited six-column schema. Preserve schema, decoding,
   archive-member, duplicate and network errors as errors; do not silently
   skip records or substitute data.
2. For each target match `candidate` and `next_session` to SEC `SYMBOL` and
   `SETTLEMENT DATE` with exact, case-sensitive text and exact date only. No
   suffix changes, approximate joins, CIK/issuer promotion, filling, or use of
   failures quantities, prices, returns or the later outcome in this match.
3. Classify every target as `no_exact_match`, `one_nine_character_cusip`,
   `one_missing_or_other_length_cusip`, or `multiple_rows`. Nine characters
   indicate format only: no checksum, assignment or security identity is
   assumed. `multiple_rows` stays ambiguous even if a CUSIP is repeated.
   Report all 713 targets, months, and four counts. Preserve complete target
   classification privately in the ignored data directory. A shareable receipt
   may contain source hashes, method, all four totals and month totals, but
   must not publish raw CUSIPs, names, SEC prices or other data values; CUSIP
   identifiers and underlying material may carry third-party rights.
4. Do not compute candidate signals, IC, factor returns, account profits,
   trading fill likelihood, a filtered universe or an admission decision.

## Limits and time semantics

The SEC states that before 2008-09-16 files include only securities with
at least 10,000 aggregate outstanding failed shares at settlement. An absent
row is therefore neither a missing price nor evidence of no listing, failure
or delisting. A matching ticker/date does not authenticate a vendor security,
share class, historical universe or uniqueness through time. SEC securities
include non-common products, and exchange and action histories are not present.

The SEC's price field is the **previous day's close**, not the next-session
open, and can be blank under one cent or for other reasons. It is not used in
this diagnostic. The settlement date is not a publication timestamp. Before
July 2009 archived files cover calendar months grouped by quarter; the actual
first publication date and revision history of a given 2005 record have not
been verified. The 2020-or-later Last-Modified header on an archived download
does not prove 2005 availability. No contemporaneous signal may use these
records without independent publication and vintage evidence.

The government catalog labels the dataset publicly accessible; that statement
does not establish rights to redistribute CUSIP data or third-party identifiers.
This investigation proves neither full price coverage, executable opens,
adjustment basis, permanent identity, company-action completeness nor final
delisting consideration. All account and data gates remain UNKNOWN.
