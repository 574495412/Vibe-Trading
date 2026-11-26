# Monthly implied-minus-realized variance input

`monthly_variance_gap_inputs(spy_close, prepared_vix, decisions,
execution_sessions)` is a local macro-input extension for the frozen
`variance_gap_budget_native_20261118_v1` study. It returns observations,
knowledge and timestamps only, with no budget, portfolio target, payoff or NAV.

The caller supplies the pinned raw SPY quote-close Series. It must not select
adjusted close, total-return or dividend fields. The VIX DataFrame must come
from existing `cboe_vix_session_inputs`. The two sources require exactly equal,
unique, ordered, naive midnight XNYS axes. The actual study admits1695 source
sessions; the helper also permits complete historical prefixes for verification.
`execution_sessions` is a complete XNYS grid (877 sessions in this study), not
the sparse monthly dates. Decisions are actual completed calendar-month ends,
and each exact next session must belong to the supplied execution grid.

The owning `vix_inputs_at_open` runs on that full execution grid before monthly
rows are selected. Each selected source session must equal the decision; no
older VIX can replace a missing immediately preceding observation. Before the
native call, prepared VIX is clipped through the final requested decision so
future values/clocks cannot affect its source validation. Input axes remain
strict; raw numerical SPY values are inspected only inside requested windows.

For every decision, RV uses the preceding month's final actual session close
plus every close in the completed calendar month. Each return ending inside
that month is `log(C[u]/C[previous_XNYS_session])`. The squared returns are
summed without demeaning, sample-variance division, annualization, square root,
missing-row deletion or filling. A valid constant-price month has RV=0.
Missing/nonpositive/nonfinite prices or unrepresentable ratios invalidate the
month. The first monthly return includes its close-to-previous-close overnight
and weekend component; this daily proxy does not observe within-day variation.

IV is `(VIX_points/100)^2/12`, and variance_gap=IV−RV. Both are decimal monthly
variance, not percentage-point variance or volatility. Division by12 is the
fixed local approximate monthly convention. Unknown inputs keep the gap NaN
and observation_known=False with a reason; a separately known IV or RV remains
available for diagnosis. Unknown values never become a0.5 budget here.

SPY availability is the actual exchange close plus one hour; VIX retains the
native17:15 America/New_York model. joint_available_at is their maximum and
must precede the actual next exchange open, including DST and early closes.
This does not certify historical first reception or make the joint observation
known at the16:00 stock ranking close. Source-clock tampering is rejected by
the native VIX contract. Nullable Boolean knowledge flags are supported;
an unknown selected flag is an unknown observation, not False-as-a-trade-rule.

Output index is execution; columns are decision, source_session, vixpoint,
iv, rv, variance_gap, observation_known, reason, spy_available_at,
vix_available_at, joint_available_at, execution_at and rv_session_count.
Date labels are naive Timestamp values; availability/execution timestamps
are timezone-aware UTC. rv_session_count counts finite actual monthly returns,
equal to that month's session count only when its price window is complete.

This raw-SPY daily proxy differs from the source paper's SPX five-minute plus
overnight variance. SPY ex-dividend price moves remain in the raw proxy; no
dividend data is added. It is not exact paper VRP, expected VRP, a variance
swap/short-volatility P&L or a source return reproduction. The separately
frozen wrapper owns the zero cutoff and budget rule; the native stock account
retains its original all-cash-dividend-excluded return basis and costs.
