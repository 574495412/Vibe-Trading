# Nonannual monthly return inputs

Local native input extension for a source lag-template study, not upstream
CRSP support or a strategy account. `momrev_inputs.offseason_monthly_inputs`
reuses the existing complete-XNYS-month owner. The old MomRev API retains all
existing values and adds the `monthly_events` intermediate; its signal and
windows are unchanged. The sealed pre-change owner and full-data parity are
preserved in `offseason_reversal_source_native_20261113_v1`.

Inputs are the existing daily pure-split price index, aligned known boolean
nonordinary boundaries, original month-end decisions and original baseline
eligibility. Every exchange session in a price month must be observed, finite
and positive. Monthly return requires adjacent known monthly closes; an event
in its return month makes it unknown. Nothing is forward-filled or replaced
with a zero return. The existing source vintage/identity limits remain.

The native `offseason_reversal` arithmetic uses calendar lags12–59 excluding
23/35/47/59:44 possible nonannual-month returns, maximum retained lag58.
It takes the negative mean over finite admitted observations; all missing is
unknown. This follows the source's available-lag averaging and negative
metadata direction, with a disclosed difference from its observed-return
fillna0. Date gaps cannot compress. There is no optimized minimum sample.

The local identity guard rejects a boundary between the oldest potential
return endpoint and the decision, including the skipped recent year. It only
describes supplied history; it does not certify event absence before the cache.
Registry also requires current admitted input validity. Eligibility and
identity clearance are explicit aligned booleans, not inferred zero masks.

The cache starts2020Jan. Early original decisions use partial historical
support; this is not a certified complete five-year or CRSP/NYSE-AMEX
replication. It is distinct from the existing three-year same-calendar-month
factor and source MomRev's momentum/reversal quintile intersection.

The current local candidate fails three frozen native factor_analysis gates.
Retain its research definition and negative evidence; do not reverse its
direction, change lags or claim funded CAGR from unfunded group curves.
