# Local frozen monthly pairwise ranking

`pairwise_rank_learning` owns contiguous mature month query construction and
initial fit/search followed by label-free frozen-model inference. It produces
scores, never funded portfolio returns. Original XGBoost and Hyperopt interfaces
remain upstream; this dataset clock and short-history strategy are local.

Source: Poh et al., arXiv2012.07149v1, Appendix VII: XGBoost `rank:pairwise`,
NDCG validation, 50 Hyperopt searches over the published eta/round/depth grid.
The source calls this LambdaMART; do not silently change its actual objective
to `rank:ndcg`. CPU hist2.1.4/Hyperopt0.2.7, seed0 and average-rank decile ties
are explicit compatibility choices, not exact author-code reproduction.

Fit once before the evaluation window on the native24month/6validation clock,
with whole-month grouping, label maturity and boundary purge. No post-selection
refit on validation or future rolling updates. Every trial persists its model,
predictions and trace; repeated parameters are actual fits, not independent
strategies. Common macro columns cannot admit otherwise missing stock inputs.

Use Registry-owned input definitions and actual factor_analysis for predictive
diagnostics. A prospectively declared complete strategy proceeds through native
hypothesis/config/SignalEngine/backtest/initial bench; factor group returns are
not account returns. Existing rejected factor/ML experiments remain rejected.
The same fixed stock pool, fees, settlement, risk budget and whole-share account
must be used for matched availability controls. No live authorization implied.
