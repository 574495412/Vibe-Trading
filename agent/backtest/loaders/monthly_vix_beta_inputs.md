# Lagged conditional volatility exposure

`monthly_vix_beta_inputs` owns a local adaptation of OpenSourceAP's pinned
`ZZ2_betaVIX`: stock excess return on an intercept, French Mkt-RF and the
absolute change in Cboe VIX points. Twenty exact XNYS sessions end at the last
session of the previous calendar month. At least fifteen joint observations
and an identified three-column design are required. No stale monthly fit,
zero return, market-regressor substitution or compressed calendar is used.

Caller-supplied stock returns explicitly exclude cash dividends. Existing
identity boundaries censor affected and immediately following returns. Source
missing daily pairs may be dropped inside the fixed window, never filled.
All eligibility, calendar, source-clock and alignment contracts are validated.

VIX uses the existing native 17:15 New York model. Previous-month French
observations are assumed published by the next month-end. This assumption is
mandatory and counterfactual: neither current historical vintage nor the
extra month lag certifies actual historical publication or first-seen.

This differs from OpenSourceAP's same-month last nonmissing rolling estimate,
float32 VIX preparation and CRSP total returns. Its post-2021 VIX fallback
supports using VIX rather than obsolete VXO in this study's 2023–2026 span.
No pre-2021 VXO history, complete paper portfolio, execution or profits are
provided. Registry exposes only the negative coefficient as a research input.
