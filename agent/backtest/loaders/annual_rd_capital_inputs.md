# Local R&D-capital input research

`annual_rd_capital_inputs` is a local native input extension. It selects the
latest known annual period and its latest known amendment using the existing
annual filing index, acceptance+1h, and a550-day availability age. It admits only
literal `ResearchAndDevelopmentExpense` current330–400-day USD flows and
same-accession/form/filed/end `Assets` instantaneous values. Missing new fields
invalidate old values; comparative years in a new filing never substitute for
separately dated historical snapshots. Unsupported foreign annual forms remain
unknown. Observed zero and negative R&D remain signed data.

`rd_capital_calendar_lags` binds month ordinals0/12/24/36/48, including missing
months without compressing dates. It does not compute returns. The supported
Registry definition `core_rd_capital_small_proxy` applies source weights
1/.8/.6/.4/.2 over current assets, then the smallest `pandas.qcut(q=3,
duplicates='drop')` market-size tertile. Size bins use all valid supplied market
proxies before R&D/history or final baseline eligibility masks. Positive finite
assets and complete observed R&D inputs are local admission rules.

Source: OpenSourceAP/CrossSection RDcap, commit
`9f053398c4995651d822e90d81526d0644c6f3e5`, full Python/legacyStata/SignalDoc
and GPL2 reference read through native DocReader; external code is not imported
or executed. Source imputes missing R&D as zero and uses a historical broad
market, whereas the local strict SEC and fixed2022US495 proxy cohort does not.
Source June12-month value-weighted half-tail portfolios are not replicated by
local monthly price-only diagnostics or a future Top10/drop1 combination.

The separate opt-in native `reported_proxy_close` computes a new close-time
research proxy from verified original components. It preserves the original
close+5m formation snapshot, requires exact actual XNYS close and same-session
quote, validates the old identity/units/arithmetic, and refuses any selected
share disclosure not available at that close. Original clock is never relabeled,
nor is historical feed first-seen certified. Existing industry/R&D consumers
are unchanged. In this study one real MLM.US/2025-04-30 share fact is too late;
16,885 others remain source-valid with unchanged numerical values.

`rd_capital_source_native_20261117_v1` covers90 actual month-ends2019Mar–2026Aug,
495issuers/44,550snapshots and42formations. Seven initial Registry calls and
seven supplemental real-future-output perturbation calls complete. Its1778
finite values cover32–51stocks/month, jointly31–51with labels, below the frozen
50permonth rule. No factor_analysis, funded accounts, actualbench, CAGR or
drawdown follows. A source-sized stock subset is not silently expanded and
missing R&D is not zero-filled to rescue coverage.

Independent raw-SEC/Decimal verification covers89,100annual field cells,
124,740calendar-lag cells,16,885size proxies and1778factor values; the latter
match exactly. The greatest cached-peer mean absolute Pearson is.687877against
the failed singleyear R&D/market definition: related family, not accepted new
independent alpha. Modern pandas' percentile rounding at a tercile edge is
preserved, not replaced by ideal-rational boundaries. Source version, raw
capture, clock and audit failures remain explicit in the study folder.
