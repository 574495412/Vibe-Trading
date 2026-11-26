# Annual R&D and reported-equity proxy inputs

Local native extensions; not upstream Compustat or current-market-cap support.

`annual_filing_inputs.index_annual_rnd_facts` indexes the exact us-gaap
ResearchAndDevelopmentExpense field without aggregating components.
`admit_annual_rnd` requires the selected 10-K/10-K/A, a 330–400 day annual
period, exact accession/start/end/form, USD, known source filing date and the
annual owner's acceptance/availability clock. Maximum age defaults to550days.
Missing, conflicting, future or unrepresentable values remain UNKNOWN. Zero
and negative reported values are observations, not missingness. No old-filing
fallback or acquired-IPRD alias is supplied.

`industry_peer_inputs.admit_reported_market_proxy` validates an existing
same-decision snapshot for one historical symbol: positive integer DEI entity
shares and original fact rows, source/observation/report clocks, age<=183days,
supported existing integer-forward-split rolls, exact Decimal nominal-quote
binding and cap=rolledshares*quote. It reuses the existing private cap contract
without changing existing consumers. It returns known/unknown proof and never
certifies exact contemporary total market equity or multiclass aggregation.

`core_annual_rd_market_proxy` divides finite signed annual RD by finite positive
reported proxy. It does not fill unknowns or own filing admission itself.
Callers must provide admitted fields and retain provenance and eligible masks.

The frozen study `agent/research/intangible_source_native_20261113_v1` documents
the strict decimal-quote mask, a one-ULP cache/parser mismatch limitation, three
failed native prediction diagnostics and zero strategy accounts. These
limitations must not be silently relaxed using observed financial results.
