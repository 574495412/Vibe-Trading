# Native long-only efficient-frontier allocation

`portfolio.compounded_sample_moments` and `portfolio.long_only_frontier` extend
the owning native portfolio module. Source rules are pinned PyPortfolioOpt
`a6638d2e06dae6f444fd022cfd4b3c528902a85b`, declared1.6.0: geometric annual
mean, sample covariance, default riskfree0, min_volatility/max_sharpe,
weight_bounds(0,1),sumweights1,no additional objectives. Source code/license
and local computation remain separately identified;this is a local extension.

For PD covariance C, solve min(.5*y'C*y-a'y),y>=0, where a=ones for minvariance
and a=mu-rf for maxSharpe. Scaling a/C by positive constants leaves normalized
weights unchanged. With C=LL', this is nonnegative least squares on L' and
L^-1*a. Normalize y by its sum. KKT C*y-a=0onpositive coordinates and>=0on
inactive coordinates certifies the global convex optimum. Native uses SciPy
NNLS rather than the source CVXPY solver; no third-party account engine runs.

Only complete jointly observed simple-return rows, values>-1, are accepted by
the moment estimator. The input owner still admits actual source clocks,
legal units and complete formation calendar. The current research reuses
`hrp_inputs`252-return/min126joint-row price window, not a new totalwealth
series. Price-only returns omit cash dividends. Source actual adjusted-price
and broad portfolio results have not been replicated.

PD covariance is required; no ridge, PSD projection, shrinkage or silent
equal-weight fallback is inserted. Source can support singular covariances,
so this native restriction is explicit. Source requires at least one expected
return>rf for maxSharpe; all-nonpositive forecasts remain UNKNOWN. Individual
zero weights are valid and can change future actually funded drop1 membership.
No per-stock cap beyond1, leverage, shorting or additional cash yield is added.

Source maxSharpe rounds returned weights to16digits;native keeps certified
floating weights. Mathematical tolerances and independent source-QP tests
must be retained rather than claiming bit-exact source solver output. Positive
expected-return estimates and optimal weights are not validated future alpha
or account profit. SignalEngine/native backtest/actualbench establish only the
specified historical funded result; production needs separate authorization.
