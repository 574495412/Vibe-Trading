# Native macro and news research checkpoint

The requested macro/event/news mechanisms are integrated and tested;none meets50% net calendar CAGR with drawdown<=25%. This report reads completed native research;it creates no new account or bench.

Matched contract:2023-04-03 to2026-09-30,USD10000,fixed2022US495cohort,no leverage,all funded cash dividends excluded,original whole-share cash settlement and standard/stress costs. Adaptive baseline34.40%CAGR/19.98%drawdown.

| Frozen policy | Standard net CAGR | Drawdown | Stress net CAGR | Drawdown |
|---|---:|---:|---:|---:|
| FOMC event rule | 35.21% | 19.94% | 33.38% | 20.32% |
| Inflation exposure cap | 33.64% | 19.87% | 32.14% | 20.28% |
| Stagflation exposure cap | 34.82% | 19.98% | 33.28% | 20.33% |
| Stagflation style blend | 28.26% | 19.98% | 26.43% | 20.33% |
| Static low-volatility control | 7.11% | 12.07% | 6.13% | 12.53% |
| Completed macro-response blend | 29.29% | 22.32% | 28.48% | 22.94% |
| Recent-price control | 16.63% | 22.02% | 15.34% | 22.40% |
| Lagged-price control | 29.00% | 21.48% | 26.81% | 22.61% |
| Literal-name low-coverage blend | 18.56% | 21.02% | 18.76% | 19.21% |
| Literal-name document-tone blend | 18.82% | 11.55% | 17.27% | 11.11% |
| Coverage and tone blend | 21.36% | 19.51% | 18.95% | 18.98% |

30 completed native accounts and actual initial benches include8 repeated baseline controls and22 candidate/ablation accounts across4 studies. All11 policies fail the target. FOMC improves the adaptive baseline by0.82 percentage points of CAGR;this small observed-window difference does not prove independent alpha. Macro-response is a stock-price reaction after known publications,not a macro surprise. News tone is whole-document tone from literal-name matching.

Unknowns:uncertified historical first-seen,missing one news source day,imperfect issuer matching and no independently held-out history. Analyst consensus surprise and historically admissible semantic model inputs remain separate unfinished hypotheses. Preserve frozen failures;do not tune them into apparent success.

Evidence: [summary.json](summary.json) links all completed account directories and checks actual success,SQLite initial bench and matched contract.
