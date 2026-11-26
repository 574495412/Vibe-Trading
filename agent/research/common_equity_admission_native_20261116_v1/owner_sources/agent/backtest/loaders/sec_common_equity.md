# Native common permanent-equity admission

The old literal `CommonStockholdersEquity` is deprecated2013-01-31 in the
cached official SEC US-GAAP definitions. Presence in seven issuer histories
does not establish current field availability. `StockholdersEquity` is parent
permanent equity,explicitly excluding NCI and temporary equity;it can still
contain preferred interests and is never silently relabeled common equity.

`sec_common_equity` admits either the literal current same-filing common point,
or the restricted identity parent permanent equity=common permanent equity
when the same filing/fiscal-end explicitly reports both issued nonredeemable
preferred shares0 and their par/stated balance0. Issued shares include treasury
shares;outstanding0 alone is insufficient. Known outstanding/liquidation-value
controls must be0 if reported;absence of those optional controls is not filled
as measured zero. Nonzero preferred par is not subtracted as a carrying value.

Exact accession/form/filed,point end,USD/shares units,unique finite values and
acceptance+1h clocks are required. Latest fiscal period/latest known annual
version,10-K/A only,max available age550days. Missing new reports/fields never
reuse old data;parent equity including NCI is not substituted. Negative common
equity remains known negative data;each downstream source owns its positivity
filter. Literal-present errors and literal/identity disagreement remainUNKNOWN.

This is a local native input extension,not a historical Compustat CEQ or source
paper reproduction. Current CompanyFacts may contain restated/tagged values;
source hashes and filing clocks do not certify historical API first appearance.
Input coverage,Registry factor validity and funded performance remain distinct.
