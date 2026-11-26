# Local source-bound lead-lag cluster forecasts

`LeadLagClusterModel` implements a local adaptation of Bennett, Cucuringu and
Reinert (2022), DOI10.1007/s10994-022-06250-4, and the author's MIT-licensed
`mlj-lead-lag` commit15b3fb65ddf8c1d143ededc21146d93d131e744f. The adjacent
LICENSE retains source attribution. This is not upstream Vibe-Trading or an
exact reproduction of the original CRSP study/environment/portfolio.

The caller owns the exchange calendar, publication clock and causal price
units. Fit uses252complete historical log-return rows for each admitted stock.
Missing/nonordinary returns must not be zero-filled; an input preparer should
select valid columns independently at each historical update. Do not select
columns from end-of-sample membership or fill future data backwards.

`distance_lead_lag_matrix` computes biased distance correlation for lags1..5.
For pair i,j, let A be the sum of positive-lag correlations and B the sum of
negative-lag correlations. The source CCF-AUC metric is
`max(A,B)/(A+B)*sign(A-B)`, with zero where A+B is zero. This is neither the
simple correlation difference nor `(A-B)/(A+B)`. Centered distance kernels
are contracted in batches; they are not stored as historical observations.

For S skew-symmetric, H=iS is Hermitian but D^-1H generally is not. The native
RW solver computes the Hermitian similarity D^-1/2 H D^-1/2, recovers its
right eigenvectors for D^-1H, normalizes them and checks residuals. It does
not pass the non-Hermitian row-scaled matrix to `eigh`. The source top10
absolute eigenvectors, real projection and KMeans200starts/6000iteration cap
are retained, with declared current-library compatibility and seed0.

After clustering, mean cross-cluster flow is thresholded strictly above the
90thpercentile of positive flows, then converted to binary edges. Each of
the100ordered cluster pairs gets a through-origin regression on the last250
rows with lag1of adjusted EWM(span4). Prediction uses the actual leading
cluster's own last5completed daily returns. The sum of incoming forecasts is
signed; output is exactly -1,0or1. Zero means no active incoming prediction or
an exact forecast cancellation, not no news or a neutral company outlook.
If a required leading cluster has an unknown member return in its5row input,
that incoming forecast remains unknown. No partial-member average repairs it.

The author-code predictor's target-column argument and row-normalized `eigh`
are not copied. Synthetic witnesses and local corrections are preserved in
`agent/research/lead_lag_source_native_20261113_v1/source_implementation_audit.json`.
That study uses the paper's two-month updates instead of the code's63BDay
updates, fixed2022US495 and price-only units, and no original long-short
volatility targeting or full-sample scaling.

The research Registry definition is `core_lead_lag_cluster_signal`. Evaluate
with native `factor_analysis` and literal groups[-1,0,1]; days lacking a
class are excluded from group NAV but remain eligible for ordinary IC. Keep
one-day forecast tests distinct from monthly holding-period tests. A native
model, its clustering or a grouped NAV is not funded account performance.
Portfolio claims require supported SignalEngine and the actual native strategy
lifecycle and bench. The frozen local study fails both daily and monthly
predictive gates and stops before accounts; do not reverse its signal or
retune parameters based on that outcome.
