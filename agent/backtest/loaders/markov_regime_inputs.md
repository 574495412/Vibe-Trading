# Source Markov regime at an equity open

Local research extension of the final QuantConnect HMM demonstration. The
actual source is statsmodels MarkovRegression on daily returns, not hmmlearn,
and not a model fitted to standard deviations. The native input uses756 closes
(755 returns), two switching means/variances, BFGS with source EM starts and no
random restart/search. Its iteration ceiling is fixed at1000 prospectively,
versus the installed backend's default100; all other model settings remain.

Each execution uses the exact previous completed XNYS close. Its whole window
must be observed, positive and complete; no current-open/current-close feature,
row compression or missing-price fill. The publication model is close+1h,
known by the following actual market open. The last smoothed posterior of this
past-only fit equals its last filtered posterior; historical smoothed labels
inside a fit must never be backfilled into earlier trading decisions.

The source trades state0 as low variance. Native admission checks that fitted
sigma2[0]<sigma2[1], valid transition/posterior probabilities and successful
optimization. Failures are unknown, without state relabeling, parameter rescue,
or automatic cash fallback. Market states are common inputs, not independent
cross-sectional stock factors or stock-IC observations.

Component probability bounds, sum and endpoint equivalence use the same1e-10
floating tolerance. Raw fitted probabilities are retained without clipping;
the source argmax is unchanged. One-ULP overshoot is numerical roundoff, while
nonfinite or materially invalid probabilities remain unknown. The roundoff
amount is included in fresh model records.

SPY source adjusted history is admitted via the existing native Yahoo parser,
after clipping future timestamps before validation. Explicit adjustment values
are required. Current captures do not certify historical API vintages or source
publication before the evaluation window. Signal adjustment does not credit
dividends to the unchanged stock cash account. A gate-only stock/cash study
differs from source SPY/TLT, intraday execution and brokerage/capital settings.
