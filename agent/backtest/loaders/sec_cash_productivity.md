# Annual cash productivity inputs

Local native extension: `index_cash_productivity_facts` and
`admit_annual_cash_productivity` consume existing SEC CompanyFacts plus the
owning annual selector's exact selected accession/form, fiscal start/end and
acceptance-plus-one-hour clock. One 330–400-day annual period and a maximum
550-day disclosure age are required; latest missing amendments stay unknown.

All balance fields must be explicit nonnegative USD point facts at the same
fiscal end in that exact filing. Assets must be positive. Cash and short-term
investments use the literal combined tag or, only if it is absent, the sum of
explicit `CashAndCashEquivalentsAtCarryingValue` and `ShortTermInvestments`.
An absent investment disclosure is not zero. A present invalid combined tag
does not fall back; explicit combined/components disagreement stays unknown.
Cash plus investments must be positive and no greater than assets. There is
no restricted-cash, quarterly, old-filing or tag-subtype substitution.

The separate existing `industry_peer_inputs.admit_reported_market_proxy`
owns exact nominal-price binding, source-backed dated shares, single-class
identity, 183-day age and already recorded integer split checks. No new split
or shareholder action collection is implied. This is a reported-share market
proxy, not contemporaneous CRSP firm aggregate market equity. CompanyFacts
historical API vintages/first-seen are not certified. These functions cannot
certify factor efficacy, account returns or production eligibility.
