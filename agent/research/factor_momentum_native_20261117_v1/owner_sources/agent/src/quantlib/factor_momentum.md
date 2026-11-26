# Local mature diagnostic-factor momentum

`factor_momentum` is a local research extension. It does not create factor
accounts, trade short legs or calculate funded portfolio returns. The source
idea is the sign of a prior-year arithmetic average factor return in the public
June2019 Ehsani/Linnainmaa AEA working draft, Table2 and section3.2. This is not
the unavailable2022publisher replication code or the paper's20nonmomentum-factor
portfolio. Original source rejection remains unchanged.

`diagnostic_group_spread` accepts five native `factor_analysis` cumulative group
indices, recovers each one-period return including the first observation's
unit base, and subtracts Group1 from Group5. It does not use the cumulative
high-minus-low index difference as a monthly payoff. These label-validity
conditioned diagnostics are not a past executable long-short portfolio.

`matured_factor_momentum_weights` takes separate economic endpoint and
availability clocks. A delayed data release must never change its economic
month. For a decision in monthD, all supplied factors require all12 exact return
end-monthsD-12..D-1 with availability no later than the decision. Missing history
or all-zero signs produces unknown weights; no factorwise/older-period rescue.
Positive/negative arithmetic means give signs+1/-1, exactzero gives0, then L1
normalization. Current-month returns are excluded, even if their close is known.

Supported `combine_factors(method='explicit',standardize=True)` owns signal
combination and its per-date sample-SD transforms. Negative feature weights do
not authorize short stock orders. A future admitted cash strategy would still
need the native hypothesis/configuration/SignalEngine/backtest/actualbench chain.

`factor_momentum_native_20261117_v1` reuses154 verified existing Registry
Alpha158 outputs over68months, excluding four raw price references including
unknownVWAP. This different price/volume factor universe retains momentum-like
features, unlike the paper's exclusions. Every current stock requires all154
feature values. Existing42month nominal-price-only labels and funded account
contract stay unchanged; component training uses native68month labels.

The154component diagnostics and9composite/control diagnostics complete, with
42mature weight decisions and465–494joint stocks/month. The dynamic composite
fails its frozen prediction gate: fullIC−.009522/IR−.0658, firsthalf−.049691/
−.3561, secondhalf.030648/.2165. No post-result sign/window/features/weights are
changed;0funded accounts/actualbench andnullCAGR/drawdown. Do not generalize this
failure to all factor momentum or claim original-paper reproduction.

Independent readback checks10,724IC rows,53,620group-index cells,33,122price
labels,6468factor-weight cells and20,346current composite values. Diagnostic
agreement,31tests and an isolated disabled record are not accepted stockalpha,
independent OOS or production qualification.
