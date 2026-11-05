# Historical issuer observations for 2005 candidate labels

Frozen 2026-11-03 before inspecting the Layline `lit_submission` contents or
computing any matches. This is a data-only investigation of existing
candidate ticker spellings, not a factor return, identity mapping, portfolio
selection, fill, or account simulation. It does not change the frozen S&P
diagnostic or admission conditions.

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
