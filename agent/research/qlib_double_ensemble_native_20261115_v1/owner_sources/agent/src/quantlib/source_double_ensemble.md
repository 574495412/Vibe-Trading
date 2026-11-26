# Source Double Ensemble statistical callback

`SourceDoubleEnsemble` plugs into the native `monthly_model_scores` callback.
The native owner constructs maturity-filtered train/validation/live arrays and
owns unknown eligibility; this module only fits statistical models. It owns no
portfolio, cash, fills, costs, holding schedule or backtest return.

The MIT statistical methods are vendored from Microsoft Qlib commit
54355232463878d2eebb91fe0ee5fa7fa1f5976c. The local vendor build removes Qlib
SDK base/data interfaces and instead consumes explicitly provided frames. It
retains source sample reweighting, permutation loss-based feature sampling,
loss curves and three equally weighted LightGBM submodels, with the benchmark
configuration's28 maximum rounds. Actual tree counts can be lower when no
further splits are possible; do not claim every submodel has28 trees.

The declared adaptations are a per-fit RandomState0, stable original feature
order after the source set selection, two threads including prediction, and
LightGBM4.6.0 with explicit seed/deterministic/column-wise parameters. The full
Qlib SDK/environment and CSI300 daily account are not reproduced. The existing
public monthly Alpha158 input adaptation has157 observed columns out of158;
the all-unknown VWAP0 column remains unknown, not a price proxy.

Only known train labels fit sample weights and feature selection. Source
validation metrics are recorded, but early stopping is disabled by the source
configuration. No future live values affect fitting. The wrapper records each
input hash, actual weights/features and tree counts. Degenerate predictions
are rejected by the native learning clock, never replaced by successful
baseline scores. Feature availability alone determines live eligibility.

The local study uses the existing cached LightGBM and sklearn OpenMP runtime
with process-local PYTHONPATH/DYLD_LIBRARY_PATH; no environment install or
service changes are needed. See qlib_double_ensemble_native_20261115_v1 for
the frozen configuration, source/license, actual fits and rejection evidence.
