# Post-hoc N-PORT common-equity category sensitivity

Defined **after** the original frozen diagnostic was run and its
[original receipt](SEC_NPORT_2022Q1_IDENTITY_RECEIPT.json) retained. The
original 505-label denominator, classifications and unfiltered counts remain
unchanged; these additional counts are exploratory, not a preregistered
test, security mapping, correction of the original result or admission.

For the same pinned archive, targets, dates and exact-label accession/holding
joins, report raw `ASSET_CAT` counts for eligible matched holdings. Separately
classify all target labels using **only** holdings with the filer-reported
`ASSET_CAT` exactly `EC`, and CUSIP exactly nine characters other than the
observed placeholder `000000000`. Other nonempty nine-character strings are
retained verbatim, with no checksum, identity, class, exchange, US listing,
or leading-zero assertions. The primary protocol's all-asset nine-character
classification and counts must remain equal to the retained primary receipt.

The SEC [field specification](https://www.sec.gov/files/nport_readme.pdf)
defines `ASSET_CAT` as a reported asset type but does not certify a filer's
classification. A [2021 N-PORT filing explanatory note](https://www.sec.gov/Archives/edgar/data/1467631/000114554921069690/primary_doc.xml)
uses `EC` for equity-common. An `EC` label does not establish that a holding is
a US-listed common security or that it matches a source price series.
Excluding zeros only removes that exact observed placeholder, not other
invalid or inapplicable CUSIPs. Filer errors, amendments, ticker reuse,
identity ambiguity, delayed dissemination, original content and source revision
remain unresolved. **No** one-value category proves identity or point-in-time
availability, and no economic or source admission is granted.
