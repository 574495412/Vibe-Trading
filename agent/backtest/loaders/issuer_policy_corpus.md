# Source-class inventory for issuer policy news

`build_policy_disclosure_inventory` extends the native issuer-news input path.
It reuses `sec_nt_filings.build_nt_corpus` for SEC identity, column, reference,
count and archive-range validation, then enumerates exact Item 8.01 candidates.
It does not use the NT events as policy data.

SEC [Form 8-K](https://www.sec.gov/files/form8-k.pdf) defines Item 8.01 as
Other Events. It is a source class requiring full-text review, not a policy
classifier. [The Submissions API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
contains recent filing metadata plus explicit older file references. Reading
only the recent array is insufficient whenever relevant references exist.

The return value preserves missing/conflicting source chunks, malformed item
metadata, conflicting accession versions, and amendments. Amendments require a
separate original/version link; they cannot silently disappear or be counted
as fresh events. Co-reported earnings remain an explicit overlap flag.

`ready_for_source_review` means only an original Item 8.01 has coherent metadata,
a literal safe primary-document filename and a timezone-aware SEC acceptance
consistent with its New York filing date. Availability is conditional on a
one-hour processing buffer. An acceptance conflict has no usable publication
clock; filing/report dates cannot repair it. This does not certify a historical
API vintage, first-seen time, actual processing receipt or complete news feed.

Every candidate still has `policy_association_admitted=false`. Acquire and review
the original document through the existing `issuer_policy_news_at` contract
before asserting a company-policy relationship. Missing texts or annotations
cannot become zero sentiment, a direction, sector spillover or no-event values.
An archive marked complete does not establish complete semantic/media coverage.

The fixed 495-stock cached-metadata inventory, source receipts, independent
readback and preserved uncertainties are under
`agent/research/policy_news_corpus_native_20261113_v1/`. This is a local input
extension with zero factor-analysis calls/accounts/benches. Stock scores require
Registry/factor_analysis; strategy economics require the native hypothesis,
configuration, SignalEngine, actual backtest, link and recorded bench chain.
