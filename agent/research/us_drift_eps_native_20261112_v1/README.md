# Monthly drift-adjusted SEC EPS research

The new characteristic and its fixed combination fail the50%net calendar CAGR/25%drawdown target. All8native accounts and actual SQLite initial benches complete;two unchanged baseline paths exactly reproduce daily equity,positions and targets. Nine isolated research clones are disabled. The old QCmonthly-SUE,learning-model and portfolio failures remain unchanged.

| Policy | Standard net calendar CAGR | Drawdown | Stress CAGR | Drawdown |
|---|---:|---:|---:|---:|
| Original adaptive baseline |34.40%|19.98%|32.88%|20.33%|
| Drift-adjusted EPS ranking |0.97%|23.49%|−0.85%|24.37%|
| Original score on identical EPS coverage |20.89%|24.29%|18.35%|24.69%|
| Fixed75/25baseline/EPSrank blend |32.04%|20.72%|31.76%|17.88%|

Matched account:2023-04-03 through2026-09-30,USD10000,fixed2022US495cohort,no leverage,all funded cash dividends excluded,monthly Top10/dropout1,original0.5-1adaptive budget,native whole-share cash/settlement/terminal liquidation. Standard costs are30bp notional with$1minimum and10bp slippage;stress doubles them. Native bar annualization is recorded separately from actual-calendar CAGR. Costs are the inherited research contract,not a broker tariff claim.

The direct-source ranking and coverage control share the exact same finite eligible mask. Their return difference is−19.92percentage points under standard costs. The blend preserves baseline eligibility:available EPScells receive75%baseline percentile+25%EPSpercentile,while unavailable cells retain baseline percentile. Every original quote/source field string is preserved;the intended score columns alone change. No sign,lag,missing rule,weight,cost or risk parameter is tuned after these outcomes.

## Formula and source boundary

The pinned [OpenSourceAP implementation](https://raw.githubusercontent.com/OpenSourceAP/CrossSection/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/EarningsSurprise.py) uses monthly calendar lags. Define `g_t=EPS_t−EPS_(t−12)` and `u_t=g_t−mean(g_(t−3),...,g_(t−24))`;the characteristic is `u_t/sampleSD(u_(t−3),...,u_(t−24))`. Means and SDskip missing as in the code,SDusesddof1and must exceed1e−10. Current innovation is excluded from its historical SD. At least two finite prior innovations can suffice;this is not eight distinct earnings announcements. Recursive maximum support is61monthly snapshots.

This differs mathematically from the already-rejected QCmonthly-SUE rule,which includes the current seasonal change in a population SDand does not subtract this historical drift. SECbasicEPS substitutes for Compustatepspxq. Neither is analyst-consensus surprise or an exact original-paper/CRSP portfolio replication. Reference GPL2source/license is retained and read;no external source code was imported,vendored into implementation or executed. Native arithmetic was independently implemented and checked.

Reuse covers81monthly EPSsnapshots from498linked issuers in the prior frozen500issuer source collection. Only a single historical listed class maps into this study;multiple-class EPSidentity remains unknown. Direct75-105day quarters,accession/acceptance+1h,183day freshness,conflict handling and prior-quarter retention when annual Q4is absent remain unchanged. No annual-minus-YTD EPSor invented expectation is used. Known effective unit changes anywhere in finite3-month-lattice input support exclude that output;prospective split announcements are not exhaustively authenticated. Current-vintage companyfacts are not historical API snapshots or full original-filing authentication.

## Validation and predictive evidence

25854raw native formula cells match an independent scalar implementation,including unknown states.36251EPSsnapshots pass source-value,quarter and availability checks. Future-value mutation and truncated-history prefixes match exactly. Monthly admitted coverage is190—424stocks. Raw evaluation-cell historical innovation counts range2—8;13231raw cells have8,not all cells. Counts and full source dependencies remain in `runtime/inputs_recent/input_verification.json`.

15native factor-analysis calls cover baseline,EPS,coverage control,blend and a QCformula diagnostic across full/first-half/second-half observations. The last is a diagnostic comparator and does not reopen its old strategy rejection. Overall EPSIC=0.013992,IR=0.1663,positive ratio57.14%;blendIC=0.023244,IR=0.1707. Raw predictive gates fail. Forward labels are conditional gross next-month economic-close references with known nonordinary windows censored;diagnostic group products are not funded net returns. Account eligibility never uses future label availability.

17tests pass. The initial generic registry recovery test incorrectly assumed missing data could not change a later finite estimate. Its retained failure and the corrected bounded61month recovery test expose the pinned skip-missing behavior;the factor formula was unchanged. A generic inherited lifecycle reason incorrectly said share-volume;native SDMcorrects it to EPSresearch after completion,with financial artifact hashes unchanged. The original executed source version is archived.

Native account audits reconstruct actual fills,actions,holdings,cash,fees,claims and NAV. Same universe/cost/risk rules do not imply identical holdings,turnover or funded quantity paths. The inherited material-event and data-vintage assumptions remain conditional research evidence. No independent OOS,promotion,orders,deployment or service change is established. The50%/25%goal remains active.

Evidence: [results.json](results.json), [protocol.json](protocol.json), [source_reference.json](source_reference.json), [screen_summary.json](screen_summary.json), [evidence_manifest.json](evidence_manifest.json).
