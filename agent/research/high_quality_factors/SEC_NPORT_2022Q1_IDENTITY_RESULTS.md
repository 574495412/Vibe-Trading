# SEC N-PORT 2022Q1: a limited identity-observation diagnostic

**POST_HOC_NOT_ADMITTED.** We obtained the SEC's public [2022Q1 N-PORT ZIP](https://www.sec.gov/files/dera/data/form-n-port-data-sets/2022q1_nport.zip)
on 2026-11-03 (Asia/Shanghai), after freezing the
[primary protocol](SEC_NPORT_2022Q1_IDENTITY_PROTOCOL.md). The response was
HTTP 200; the ignored local file is 482,447,144 bytes with SHA-256
`9d28cad347e433f921e9154efd77c4f3755634d7c105a1dc0b9c3b72be69872e`.
The server returned `Last-Modified: Thu, 18 Jul 2024 22:29:05 GMT`. That is
server metadata, not proof of the exact change or historic release time, and
the presently downloaded file must not be treated as an authenticated 2022
snapshot. Its `SUBMISSION.tsv`, `IDENTIFIERS.tsv`, and
`FUND_REPORTED_HOLDING.tsv` were each streamed to EOF, checking their ZIP CRC;
the three fixed inputs were hashed before and after processing. Other ZIP
members were not checked for CRC in this analysis.

The SEC says the quarterly dataset consists of information in fund filings
already made public, warns that filer or extraction errors can occur, and
recommends consulting underlying filings. The ZIP's date-only `FILING_DATE`
is not an intraday timestamp and does not authenticate this extracted row's
historical vintage. `REPORT_DATE` is the holding's report date, not its public
release date. The `CIK` of the fund registrant is not the CIK of its holdings'
issuers. We did not obtain the individual XML filings or independently check
their original dates and contents, and did not infer continuous identity,
next-open tradability, prices or corporate-action settlements.

## Original fixed diagnostic

The denominator is the **505 exact textual labels** in the local Johnbrick
S&P 500 membership file at the 2022-03-31 decision. It is not all US common
stocks, a count of verified securities, or a claim that Johnbrick membership
is accurate. The original [machine-readable receipt](SEC_NPORT_2022Q1_IDENTITY_RECEIPT.json)
contains the complete counts and fixed-input hashes.

The selected archive members contain 12,321 submission rows, 7,515,668
identifier rows and 6,331,478 fund-holding rows. Of those, 11,655 filings met
the strict `2022-01-01 <= FILING_DATE < 2022-03-31` rule, with a present
`REPORT_DATE <= FILING_DATE` and form `NPORT-P`/`NPORT-P/A`. On these filings,
135,265 holding rows had at least one ticker exactly matching one of the 505
target labels. The table below classifies **labels**, not holdings; each
literal nine-character CUSIP value counts once per label across all matched
holdings and filing types, including non-equity holdings and zero strings.

| Literal nine-character values per label | Labels |
| --- | ---: |
| None | 15 |
| One | 51 |
| More than one | 439 |

The identifier table has 6,848,792 rows with an empty ticker globally; this
is a row count, not a missing-security rate. Among the 135,265 eligible
matched holdings, 2,961 contain `000000000` and 1,359 contain a nonempty
CUSIP of a length other than nine. The primary protocol counts `000000000` as
a nine-character **literal**, never as a validated security ID. More than one
literal value need not mean that a security identity changed or that an
issuer filed a conflict: fund data can include derivatives, debt, placeholders,
reporting mistakes and amendments. Conversely, one value is not proof of
identity or uninterrupted validity.

## Preserved post-hoc category sensitivity

Only after observing the primary results, the separate
[addendum](SEC_NPORT_2022Q1_EC_ADDENDUM.md) was fixed. It retains only matched
holdings reported as `ASSET_CAT=EC` and excludes the exact placeholder
`000000000`, while leaving the original counts above unchanged. The
[sensitivity receipt](SEC_NPORT_2022Q1_EC_RECEIPT.json) reports 106,064
selected holding observations and this label classification:

| Post-hoc EC/nonzero literal values per label | Labels |
| --- | ---: |
| None | 15 |
| One | 417 |
| More than one | 73 |

An SEC-archived [2021 filing](https://www.sec.gov/Archives/edgar/data/1467631/000114554921069690/primary_doc.xml)
describes `EC` as equity-common. This is the filer's reported category; it
does not verify a US exchange listing, security class, nine-character CUSIP
validity, common issuer, transaction time, or original price identity. The
sensitivity is a post-hoc **descriptive** filter; no threshold or trading
hypothesis is selected by its result, and it cannot validate either this
sample's full coverage or the 2004–2025 all-US factor.

## Reproduce

From the repository root with the ignored ZIP and membership file retained:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.sec_nport_2022q1_identity > /tmp/sec_nport_2022q1_identity.json
cmp /tmp/sec_nport_2022q1_identity.json agent/research/high_quality_factors/SEC_NPORT_2022Q1_IDENTITY_RECEIPT.json
PYTHONPATH=agent python -m research.high_quality_factors.sec_nport_2022q1_ec_sensitivity > /tmp/sec_nport_2022q1_ec.json
cmp /tmp/sec_nport_2022q1_ec.json agent/research/high_quality_factors/SEC_NPORT_2022Q1_EC_RECEIPT.json
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest agent/research/high_quality_factors/test_sec_nport_2022q1_identity.py -q --import-mode=importlib
```

The scripts validate pinned data and protocol hashes before and after reading.
Four synthetic-fixture tests cover exact matching, same-day exclusion,
open-ended membership, literal-zero handling, duplicates and the post-hoc
filter. Hashes and calculations do not authenticate SEC extraction or prove
historical availability. No market returns or factor performance were run.
