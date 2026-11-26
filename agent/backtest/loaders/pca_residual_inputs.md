# Local PCA price-residual inputs

`pca_residual_window` admits one completed60-session price window and calls
the owning native `quantlib.neutralization.price_pca_residuals` helper. The
existing `pca_factors` interface still performs per-observation factor PCA;
it must not be mistaken for this historical price-window model.

The window requires exact aligned prices,boolean nonordinary-event boundaries,
known decision eligibility and nominal decision quotes. Missing/nonpositive
closes,events crossing the window and nominal close≤$5 exclude that stock;
missing values are never filled. `as_of` must be an actual supplied session.
Prices after that completed decision cannot enter the window. Canonical array
layout keeps repeated equivalent fits stable. Source price versions still
need separate provenance;the interface does not certify vendor first-seen.

The source formula is column-centered log price levels,three covariance PCA
components,OLS with a constant and those components,and last residual divided
by its temporal sampleSD. It is not PCA of returns,variance-normalized stocks,
OU estimation or proof of cointegration. Numerical-zero residuals remain
UNKNOWN. Negative zscore is the research reversal score.

The pinned QuantConnect method-page snippets omit the OLS constant,while the
linked actual complete algorithm adds it. That algorithm selects current
liquid20 stocks,rebalances every30calendar days and negates its negative
selected residual weights into longs. This study preserves the actual formula
but uses the original fixed2022US495/baseline eligibility and42monthends.
The continuous research score is not the source's−1.5threshold allocation or
a reproduction of its advertised portfolio returns.

The native Registry definition `core_pca_price_residual_reversal` consumes the
admitted model zscore;its zero Registry warmup denotes an already computed
input field,not permission to bypass the60raw-price requirement. Predictive
checks use `factor_analysis` before any combination/account. See the isolated
`pca_residual_source_native_20261113_v1` study for the actual3FA calls and
preserved input/technical failures. Statistical diagnostics are not funded
returns or bench records.
