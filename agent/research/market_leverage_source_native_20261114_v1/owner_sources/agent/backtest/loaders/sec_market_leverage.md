# Annual total liabilities and market leverage

Local native extension `index_annual_liabilities` / `admit_annual_liabilities`
uses the exact selected10-K/A accession/form, current fiscal end, a330–400day
annual period, acceptance+1h clock and550day maximum disclosure age. It reads
only literal `us-gaap:Liabilities` USD point facts. The existing native
`sec_cash_productivity._point` owns finite/nonnegative value, duplicate,
currency, point/duration and filed-date checks. Explicit zero is a known value.

No total debt or current liabilities subtag substitutes, liabilities derived
from assets less equity, missing-zero assumptions, older filing/amendment
fallback or quarter conversion are permitted. No ordinary/common equity
equivalence is inferred.

The separate existing `industry_peer_inputs.admit_reported_market_proxy`
continues to validate dated source shares, exact nominal-price binding and
existing unit adjustments. Its result is not exact current CRSP company MVE.
The factor is corporate market leverage;the funded account remains unlevered.
These inputs do not establish factor efficacy,paper replication or returns.
