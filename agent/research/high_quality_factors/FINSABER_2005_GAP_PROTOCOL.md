# FINSABER exact-label 2005 next-open gap diagnostic protocol

Written and fixed 2026-11-03 before running the specified cross-source comparison.
This is a post-hoc data-availability diagnostic after the original missing-open
population, other source comparisons and security-identity conflicts were known;
it is not a blinded or pre-registration of the underlying research candidate.
The FINSABER 2005 partition had been downloaded and its total row/date/CIK counts
and two sample rows inspected before this protocol; no comparison with the 1,579
gap pairs was performed. Its 2006 partition had not yet been downloaded.

## Fixed inputs

- `HF_2005_LABEL_DIAGNOSTIC_INITIAL_RECEIPT.json`, SHA-256
  `5b52b894afb2d30f05ccbaba06cb238972cafd85c5f4814dc2c13c2fe3e8d9ad`:
  the fixed 1,579 `(signal_date, next_session, ticker, daily_category)` missing
  next-open label-month pairs, already selected without reference to FINSABER.
- FINSABER V2 public source `finsaber-team/FINSABER-V2-Data`, immutable revision
  `68bb21ef1500591c6f81e0cb934bcf079e807e38`:
  `price_daily/year=2005/part-000.parquet` (5,183,145 bytes, SHA-256
  `efd23ae6f1aa580a31dc7630ac19abb57bb46d0bbfaadc1b219bd11a95dbcddf`)
  and `price_daily/year=2006/part-000.parquet` (5,200,710 bytes, publisher LFS
  SHA-256 `477777e2b7e3cbfbfe2c18bb6bdbdf1e66e661fe82dd5a003ace49bcfcc756c7`).
  The 2006 file is needed only for the 2005-12-30 signal's next session.
  Both files are public at URLs of the form
  `https://huggingface.co/datasets/finsaber-team/FINSABER-V2-Data/resolve/68bb21ef1500591c6f81e0cb934bcf079e807e38/price_daily/year%3DYYYY/part-000.parquet`.
  Retain files only in Git-ignored `data/` and independently verify sizes/hashes.

## Fixed method

1. Verify receipt and source bytes, schema and exactly 1,579 unique pair keys;
   stop on mismatch or missing partition. Match exact, case-sensitive source
   `ticker` to FINSABER `symbol` and exact `next_session` to its date. Do not
   strip suffixes, rename, use an issuer CIK as a security key, forward-fill,
   or infer a missing price.
2. Each pair belongs to exactly one of four categories: no matching row;
   multiple matching rows regardless of values; one row with finite positive
   `open`; or one row with missing/nonfinite/nonpositive `open`. Report counts
   per signal month and in total. A record in the third category is only a
   vendor observation, not an executable bar or an identified security.
3. Save the input hashes, method, totals and each pair's text/date/category in a
   reproducible receipt, without publishing vendor prices or CIK observations.
   Preserve and count all failures, ambiguities and unknowns. Do not compute
   signals, factors, IC, portfolio returns, economic performance or change
   the frozen universe or execution rules.

The observations can depend on the same upstream price or membership sources;
independence is not established. The paper points to fja05680/sp500 for archived
index membership; the source is a narrow index universe, not the frozen full US
common-stock universe. CIK identifies an issuer, is not permanent security or
share-class identity, and the price/volume adjustment basis, eventual vendor
revisions, completeness, corporate actions, payment and delisting terms,
tradability, order fills and upstream data rights remain unverified. The
publisher notes that users must check source-derived data provider terms.
Neither a text match nor a finite positive open changes any data admission gate.
