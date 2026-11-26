# Local source industry-leader return inputs

`industry_peer_inputs.prepare_industry_leader_inputs` extends the owning native
industry/SEC reported-share admission. It prepares source-clocked four-digit
SIC-to-FF48 categories, same-month nominal price-bound reported cap proxies,
and completed monthly price-return inputs. It never ranks or chooses leaders;
Registry `core_industry_leader_return` owns that signal calculation.

Primary fixed source: OpenSourceAP/CrossSection
`9f053398c4995651d822e90d81526d0644c6f3e5`, Python `IndRetBig.py`, source
relative-rank helper and FF48 mapping. Average tied rank divided by nonmissing
cap count defines rank. Leaders have rank strictly above 0.7; only rank below
0.7 receives their equal-weight same-month return. Exact 0.7 receives no score
and does not contribute. This is the literal pinned Python boundary; original
Stata uses >=0.7 for leaders. Preserve the difference rather than silently
mixing implementations. There is no extra return lag or cap-weighted mean.

An existing 2022 original SEC header supplies its source-bound SIC only after
its available clock. The fixed taxonomy comes from pinned source integer
classification facts; unknown or unlisted codes do not become an Other group.
No current company classification is backfilled. Reported-share observation,
age<=183days, original rows, split arithmetic, exact quote and available clocks
reuse the native strict `admit_reported_market_proxy`; missing current snapshots
or newer invalid source states never fall back to old caps.

The local fixed2022US495 cohort omits many true industry peers. Reported shares
are not exact current company-level market equity; fixed SEC SIC is not dynamic
CRSP classification. Completed price-only returns exclude cash dividends,
unlike source CRSPret. Own cap/return and baseline eligibility are required for
local recipients; source code can propagate means to missing own data. Source
skips missing leader returns; observed counts and rank cohort must remain
inspectable. A one-leader industry is source-allowed, not broad industry proof.

This is an information-transmission price proxy, not an issuer's measured
policy/news exposure, sentiment, market-consensus surprise or Hou's complete
portfolio replication. Current source/capture clocks do not certify historical
first-seen. `EarnSupBig` additionally requires source EPS before extraordinary
items and long seasonal histories, unavailable under this input contract; do
not substitute net income or a price response for those earnings surprises.
