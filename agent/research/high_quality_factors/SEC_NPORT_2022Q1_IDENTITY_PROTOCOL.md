# SEC N-PORT 2022 Q1 issuer-security observations: diagnostic protocol

**Frozen 2026-11-03 before downloading the 2022 Q1 archive.** This is an
exploratory data-quality diagnostic and is not an admission or factor test.
The SEC's [N-PORT data page](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets)
publishes quarterly extracts of publicly disseminated fund holdings and warns
that filer data and SEC compilation can contain errors. The SEC's
[format and field documentation](https://www.sec.gov/files/nport_readme.pdf)
describes `FUND_REPORTED_HOLDING.ISSUER_CUSIP` and
`IDENTIFIERS.IDENTIFIER_TICKER`, joined by `HOLDING_ID`, and `SUBMISSION` by
`ACCESSION_NUMBER`. A report identifies a fund holding; the fund registrant's
CIK is not automatically the holding issuer's CIK. Ticker, CUSIP, and title
are claims in a fund filing, not proof of a unique historical security.

The source archive is the public
`https://www.sec.gov/files/dera/data/form-n-port-data-sets/2022q1_nport.zip`.
Retain its downloaded bytes under the ignored `data/sec_nport_2022q1/`, record
SHA-256, byte count, and server metadata; validate ZIP structure and CRC as
the selected files are read. Source file hashes identify downloaded bytes, not
a signed publisher release or the historical time that this ZIP appeared.
If the SEC responds 403 or another policy refusal, stop; do not bypass it.

## Fixed target and rules

* Take only the already-specified 2022-03-31 XNYS month-end decision's active
  Johnbrick index labels from its frozen `membership_intervals.parquet`, SHA-256
  `1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0`.
  Interpret intervals as `[start,end)`, missing end open-ended; reject any
  duplicated active label. This is a retrospective index-label diagnostic,
  **not** the all-US research universe or a security identity ground truth.
* For `SUBMISSION`, retain only distinct exact accession numbers with nonempty,
  strictly parseable filing and report dates where `2022-01-01 <= filing_date <
  2022-03-31` and `report_date <= filing_date`. A same-day filing cannot be
  assumed available at the signal close. Require public form `NPORT-P` or
  `NPORT-P/A`; retain originals and amendments as distinct accession facts.
  `report_date` is a holdings snapshot date, **not** publication time. No
  intraday timestamp, dissemination timestamp, precise data-vintage time, or
  provider upload timestamp may be invented from either date.
* Join the three provided tables using exact accession and holding keys. Match
  each raw `IDENTIFIER_TICKER` to a target label by **exact text**, with no
  case folding, punctuation replacement, suffix stripping, inferred renaming,
  price comparison or security-class guessing. Count records lacking ticker,
  lacking CUSIP, and unmatched targets. Retain all observations and classify a
  target by the number of distinct **literal nine-character** CUSIP strings:
  none, exactly one, or multiple; report how many exact ticker observations
  carry other-length CUSIPs or missing CUSIP. No checksum validation, padding,
  security ID normalization, forward-fill, effective date or identity claim
  follows merely from nine characters. Count conflicting/multiple mappings,
  do not select one.
* Count all filtered filings, matched holding rows, distinct ticker labels,
  and classification totals with explicit denominators. Because a single
  quarterly extract covers only filings within the fixed window, missing rows
  mean **not observed in this extract**, not a failed security or market
  absence. Do not join the result to prices, positions or returns. Freeze this
  method independently of the observed counts; preserve any necessary parser
  correction and its reason rather than changing criteria after inspection.

SEC [2019 interim rule](https://www.sec.gov/files/rules/interim/2019/ic-33384.pdf)
states public third-month reports become public at filing, while nonpublic
fields and other months have different treatment. The current SEC-compiled ZIP
is a retrospective extract; original accession content and its exact public
availability must be independently checked before any time claim. One quarter
cannot establish identity history, full universe coverage, payout, adjusted
price vintage, tradeability, or historic profit. All such gates remain UNKNOWN.
