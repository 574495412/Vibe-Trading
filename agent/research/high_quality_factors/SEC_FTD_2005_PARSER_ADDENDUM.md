# Post-download parser addendum, before target matching

The original [protocol](SEC_FTD_2005_IDENTITY_PROTOCOL.md) was fixed before
downloading. The first parser, SHA-256
`ce5016fca0b85a0ff9cf2370e92d1a4940d222ac1e0264096bd82f22f248c2cc`,
stopped at `ValueError: invalid SEC field count`; no target-match results were
calculated or emitted. Five archives were obtained from the SEC's published
URLs; their digests and response metadata are retained in the ignored download
receipt (SHA-256
`67933d7ec2d4c96238f778ca3b4efadb0f1f51b05461a65e07ad637a7d579d72`).

An archive-wide **structural inspection only**, with no target matching,
found two single-field trailer lines at the end of each of the 15 monthly
members. Each trailer states the monthly record count or total share quantity.
Additionally, 18 rows in the 2005 Q1 archive have seven pipe-separated
fields. All 18 have an eight-digit first field, nine-character second field,
nonempty third field, integer fourth field, two nonempty intermediate fields,
and a final `.`. No non-ASCII bytes were found. These are source-format
observations, not proof about any security or price. We did not print or retain
the CUSIPs, prices or matched targets during this structural inspection.

The first protocol's exact matching keys and four result categories stay
unchanged. Before any target matching, we now fix this parser exception:

1. Accept standard six-field rows. In 2005 Q1 **only**, accept seven-field
   rows if the first four fields satisfy the same date/CUSIP/symbol/quantity
   structural requirements, both intermediate fields are nonempty, and the
   last field is `.`. Read only the first four fields for schema checking and
   exact matching; treat the remaining fields as opaque. Record the number of
   these nonstandard rows and fail if it differs from 18. No other seven-field
   row is accepted.
2. At the end of each monthly member require exactly the two observed trailers
   in their observed order. Independently verify that the first trailer's
   stated number equals the number of parsed data records and the second's
   integer equals the sum of the parsed nonnegative integer quantity fields.
   Summing quantities is an integrity check only and is not an input to a
   target match, eligibility or trading decision. Missing, duplicated,
   inconsistent or additional trailers fail the diagnostic.
3. Reject all other field counts, malformed required fields, embedded control
   characters, bad dates, non-ASCII bytes, and any row after a trailer. Keep
   archived bytes, headers, the original failure and this addendum; do not
   silently discard records. If the source violates these fixed rules, stop
   and retain that failure rather than adapting after observing a match.

The structural exception is a post-download choice made without access to
target-match outcomes. It is not a contemporaneous SEC publication-time proof,
proof of nine-character CUSIP validity, or permission to redistribute identifiers.
The results remain a post-hoc source-coverage diagnostic, not a dataset admission.
