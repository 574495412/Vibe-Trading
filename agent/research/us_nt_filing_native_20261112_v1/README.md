# NT disclosure-event study: no demonstrated incremental event alpha

This local source-inspired characteristic flags an original SEC NT10-K or
NT10-Q notification whose filing-session age is3–182 at an original monthly
decision. Native Registry factor `core_neg_nt_notification_presence` is the
negative binary flag. This is company regulatory disclosure data, with direct
issuer CIK attribution, rather than name-matched media tone or full news coverage.

The source is Bartov/Konchitchki2017, DOI10.2308/acch-51887. Its first-time
2000–2008 Audit Analytics/Compustat/CRSP sample, management-reason partitions,
grace-period tests and dividend/delisting-adjusted abnormal returns are not
replicated. This study includes all admitted original notifications and uses
a local binary risk characteristic with unchanged monthly stock selection.
Session ages describe feature support, not a182-day holding rule; diagnostic
labels remain the existing forward calendar-month price returns.

No legal noncompliance, missed extended deadline, accounting cause or financial
distress is inferred solely from an NT label. Amendments do not create new
original notifications. Availability is conservatively the later of filing-day
New York end-of-day plus one hour and validated acceptance plus one hour.
Date conflicts and invalid acceptance stay uncertain. These clocks and current
historical source archives do not certify first dissemination or first-seen.

The cached cohort corpus contains856,579 filing rows, including140 relevant
historical index fragments for495 mapped issuers. There are94 fragment metadata
date conflicts across8 issuers. Native snapshot states distinguish20,403 known
no-event issuer-months,146 observed-positive states and241 unknown states.
Observed positive presence can be proved despite incomplete absence coverage;
zero requires full declared source support. Independent raw-column/scalar
checks match all20,790 issuer-month states and actual future-event deletions.
After original stock eligibility, there are130 risk stock-months and241 unknown
factor stock-months. No new SEC dataset, market, dividend or corporate-action
requests were needed.

Registry and15 native factor-analysis calls precede six actual native account
runs and six SQLite initial benches. The raw factor's mean IC is−0.007707 and
IR−0.1671, failing prediction gates. Binary non-event ties dominate the panels;
the tool's five-group tie splitting does not establish broad stock ranking power.
Correlations with cached baseline, operating-cost and old news characteristics
are low. Twenty-two relevant tests pass, with the initial unsupported `news:`
Registry namespace failure retained. The supported close-context plus extras
interface was corrected before diagnostics/accounts, and source snapshot bytes
were verified unchanged.

Matched account:2023-04-03 through2026-09-30, fixed2022US495, initialUSD10,000,
no leverage, native whole shares, settlement, standard/doubled fees and slippage,
and all cash dividends excluded. Top10/drop1,42 executions, eligible stocks,
quotes and original adaptive budgets remain unchanged.

| Rule | Standard net calendar CAGR | Drawdown | Stress CAGR | Drawdown |
|---|---:|---:|---:|---:|
| Original adaptive baseline |34.40%|19.98%|32.88%|20.33%|
| Known-NT priority penalty |34.40%|19.98%|32.88%|20.33%|
| Frozen75/25 NT blend |37.12%|22.90%|35.50%|23.43%|
| Subsequent coverage-only control |37.12%|22.90%|35.50%|23.43%|

The priority account exactly reproduces the original baseline's equity,
positions and targets at both cost levels. No baseline decision-close holdings
have an admitted active NT flag. The blend changes relative treatment of stocks
with known and unknown factor data. Its higher return therefore required an
additional attribution check.

The separately frozen, explicitly post-result
[coverage-only control](../nt_coverage_attribution_native_20261112_v1/README.md)
replaces all known NT values by zero while preserving the exact finite mask,
75/25 weights and unknown fallback. Both of its actual native accounts exactly
reproduce the original NT blend's complete equity, position and target paths.
Consequently this window demonstrates **no incremental funded NT-information
benefit**. The37.12% result cannot be presented as validated NT-event alpha.
The control is a diagnostic, not a newly selected investment candidate.

Combined, there are eight completed native accounts/initial benches and nine
disabled isolated research clones (one factor, eight strategies). Two original
baseline controls match exactly. All new policies fail the50%/25% target and
the raw factor fails predictive gates. Preserve signs, windows, weights,
unknowns and failures. Previously observed history is not independent OOS.
The broad goal remains incomplete; there are no orders or service changes.

Evidence: [protocol.json](protocol.json), [screen_summary.json](screen_summary.json),
[independent_verification.json](independent_verification.json), [results.json](results.json),
[held_event_and_path_audit.json](held_event_and_path_audit.json),
[native_field_audit.json](native_field_audit.json). Source PDF, hash receipt,
native document-reader records and visually inspected tables are retained in
`runtime/reference`. The initial source URL failure, document-root error,
truncated grouped reads and successful complete single-page reads are preserved.
