# Explicit Alpha013 covariance repair

This local research definition retains paper1601.00991v3 Alpha013's negative
cross-sectional covariance rank. It does not modify legacy `alpha101_013`.
For five complete rows, let x,y be twice-average cross-sectional integer ranks.
The covariance is proportional to `5*sum(x*y)-sum(x)*sum(y)`. With constant,
equal close/volume cohort sizes, the denominator is positive and common across
stocks, so it does not affect the outer rank. Integer arithmetic stays exact
in float64 under the declared100000-column bound. Missing/nonfinite inputs,
incomplete five-row pairs or unequal/changing cohort counts remain unknown.

The legacy covariance helper can produce small floating cancellation errors
which become large ordering differences after outer ranking. In an eight-stock
constant-close-rank toy, every true covariance is zero and every score must be
−0.5625. The legacy helper breaks that tie. Tests independently use Fraction
covariance, including ties, scaling and unsupported cohorts; the study's
separate data audit uses pairwise integer differences instead of this rolling
formula. All100361 observed corrected scores match that independent reference
exactly.21717 legacy scores differ, maximum rank difference0.0698381.

The corrected definition is the same economic hypothesis, not an independent
new alpha. A separately frozen repeat retains signs, source masks, dates and
gates: full five-session IC−0.000940/IR−0.0159 fails, as do both half-periods.
Monthly diagnostics do not rescue it. No funded accounts/actualbench follow.
Registry inventory119 includes research definitions and does not count accepted
alphas. Default input selection and legacy output anchors remain byte-exact.
