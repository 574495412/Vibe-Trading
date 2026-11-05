# SEC N-PORT selected filings: local claims and blocked original verification

**UNKNOWN; original-filing and acceptance-time checks not completed.** This
spot check was fixed by [the protocol](SEC_NPORT_ORIGINALS_SAMPLE_PROTOCOL.md)
before sample selection. It reads the already downloaded SEC 2022Q1 extract,
does not inspect prices or factor outcomes, and does not admit any identity.
The exploratory EC/nonzero filter used for selection was defined after the
broader 505-label diagnostic, so this sample is not a preregistered estimate
of source-wide accuracy or representative market coverage.

The [fixed selection receipt](SEC_NPORT_ORIGINALS_SAMPLE_SELECTION.json) is
SHA-256 `775ffdb4c7c20e9e3a43299cbcf4b55c8cf352226be374fbb0f8ab85c57b40e5`.
It records 505 target labels, the existing EC classifications (417 with one
literal value and 73 with multiple), the hashes of every input and the local
source row for each of nine selected label/CUSIP pairs. The first three labels
from each of the two strata produced three one-value pairs and six multi-value
pairs, covering six filing accessions and five **fund registrant** CIKs.
Those CIKs identify filers, not the issuers of held securities. Each pair's
issuer name, title, ticker, CUSIP and `EC` category are only assertions in
the bulk extract; no exchange, issuer, share-class or security ID has been
independently established here.

The multiple-value stratum illustrates why an exact ticker is not enough:

| Ticker text | First two literal CUSIP values | Filer-reported issuer names |
| --- | --- | --- |
| AAL | `02376R102`, `B1XZS8907` | AMERICAN AIRLINES GROUP INC; ANGLO AMERICAN PLC |
| ABT | `002824100`, `00386B109` | Abbott Laboratories; Absolute Software Corp |
| ADM | `039483102`, `B02J63904` | Archer-Daniels-Midland Co; ADMIRAL GROUP PLC |

The samples were selected by text sorting, not by observed price, return or
importance. The names and strings above are reproduced from different fund
holdings; this does not prove either is correct, that the nine-character
strings are valid CUSIPs, or why they differ. In particular, a single
remaining value is not proof that a label has a unique economic security.

## Original and acceptance-time access

The normal direct-access preflight to an unrelated public SEC archive XML
returned HTTP **403** to the local research client on 2026-11-02 UTC. A HEAD
request to the official `data.sec.gov/submissions/CIK0001683471.json` endpoint
returned **200**, but an actual GET to the same endpoint returned **403**.
HEAD success was not treated as access to the JSON. In accordance with the
frozen protocol, no further SEC requests or attempts to bypass these refusals
were made. No selected original XML, accession index, fund submission JSON or
`acceptanceDateTime` was obtained. Consequently the sample's original XML
agreement, actual acceptance time and historical dissemination remain
**UNKNOWN**; the date-only extract was not promoted to a timestamp. The
preflight against an unrelated XML does not establish that each selected
filing would return the same status.

## Reproduce the frozen local selection

With the pinned archive and membership parquet already in the ignored data
directory and pandas/PyArrow installed:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.sec_nport_originals_select \
  > /tmp/sec_nport_originals_selection.json
cmp /tmp/sec_nport_originals_selection.json \
  agent/research/high_quality_factors/SEC_NPORT_ORIGINALS_SAMPLE_SELECTION.json
shasum -a 256 agent/research/high_quality_factors/SEC_NPORT_ORIGINALS_SAMPLE_SELECTION.json
```

The extractor streams the relevant archive members through EOF and checks
fixed source and protocol hashes before and after reading. A checksum is only
local byte integrity, not source authentication. Original filing review,
historical publication and revision history, security-level identifier
validity, data rights, all-US coverage, delisting settlements and trading
execution remain unresolved.
