# Native Anticor stable numerical extension

`anticorrelation_stable_allocation(relatives, *, window=30)` returns the same
labelled weight Series and final matrix/claim/transfer diagnostics as the v1
driver, adding `numeric_extension="stable_retained_plus_incoming"`.
This is an explicit native numerical extension, not a new independent alpha.
It computes neither wealth nor account NAV.

The immutable owner `anticor_allocation.py` still supplies population rolling
moments, source-oriented correlations, claims, proportional transfers, window
validation and JSON conversion. Its SHA256 remains
`1c3c210401769a521beed19d125d30abed978775b83d5abcc360f837129ee379`.
The input owner is unchanged. The source is [Marigold Anticor at
00af0d4ce30c184a212203c3dcb2cb76a820f925](https://github.com/Marigold/universal-portfolios/blob/00af0d4ce30c184a212203c3dcb2cb76a820f925/universal/algos/anticor.py)
under its complete FMIT license; references are not imported or executed.
The v1 `.md` retains full source and local-adaptation boundaries.

For nonnegative claims C, let T_i=sum_j C_ij. If T_i>0, source transfers are
F_ij=b_i*C_ij/T_i and their real-arithmetic sum is exactly b_i. If T_i=0,
all outgoing transfers are zero. Therefore

`b_i + sum_j F_ji - sum_j F_ij`

equals

`(0 if T_i>0 else b_i) + sum_j F_ji`.

The extension evaluates the second expression while preserving the exact source
claim/transfer calculations. It does not repair a negative result by clipping,
normalize mass, change thresholds or introduce optimized weights. The equality
is mathematical; floating output is not claimed bitwise identical to v1.

A synthetic donor b=0.1 with claims 0.41 and 0.25 produces outgoing float sum
0.10000000000000002. The v1 subtraction yields -1.3877787807814457e-17 for a
donor without incoming flow. Stable retained-plus-incoming yields exact zero
while preserving both outgoing transfers and the receiving stocks' weights.

All other rules remain fixed: Python30 ratios, source population moment and
current-i/previous-j direction, NaN diagonal bonus semantics, no price drift,
uniform replay on the full original calendar, whole-old-window missing skip,
strict final60 guard and final as-of update. Per-step mass error <=1e-10 and
minimum >=-1e-12, infinite-correlation UNKNOWN, and any negative terminal weight
UNKNOWN remain in force. No actual source data or economic outcomes choose
this equation or its tolerances.

V1's two actual Anticor attempts stopped at the negative-terminal-weight guard
and have UNKNOWN returns. Those owners and artifacts remain preserved. V2
requires its own frozen protocol, tests, source audit and complete native
accounts; this numerical proof does not supply financial return evidence.
