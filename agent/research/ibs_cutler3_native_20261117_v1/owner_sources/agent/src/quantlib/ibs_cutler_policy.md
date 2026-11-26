# Native IBS/Cutler RSI cash policy

`IBSCutlerPolicy(policy='ibs_filtered'|'rsi_only').plan(bars,state,timestamp)`
is a local strategy extension using the existing `CashDayOrdersMixin` API.
It is not upstream functionality or a separate account simulator. Source,
universe, date window, indicator preparation and experiment admission belong
to the separately frozen `ibs_cutler3_native_20261117_v1` study.

The input fields are `ibs_rsi`, `ibs_latch`, `ibs_ibs`, `ibs_active`,
`ibs_priority` and nominal `close`. The independent, causal RSI latch has
already been prepared: below10 sets1, above40 clears0, intermediate values
retain that latch. This policy does not recompute it from actual holdings.
`ibs_active` is a supplied diagnostic; it does not replace the independent
latch or accidentally apply the IBS filter to the `rsi_only` control.

For actual native positions, known latch0 requests a full `sell_open`.
`ibs_filtered` also exits latch1 when finite IBS is above0.5 and retains it
at or below0.5. Unknown held RSI/latch, or unknown IBS while a filtered held
latch is1, raises `UNKNOWN_IBS_CUTLER_HELD_*`; cash availability never rescues
that state. The `rsi_only` control ignores IBS. A survivor emits no order and
keeps its actual funded share count instead of rebalancing every day.

Entries require latch1, finite RSI and priority, and positive finite nominal
close. Filtered entries additionally require finite IBS at or below0.5.
They may therefore reenter while RSI is between10and40 after IBS falls back,
without requiring another RSI threshold crossing. All currently held names
are excluded, including names scheduled to exit at the next open. Candidates
are sorted by descending supplied priority then ascending symbol. At most
`10-survivors` names are selected; a selected name whose integer quantity is
zero emits no order. This module does not invent a replacement ranking,
minimum-price screen, trend gate or protective stop.

Each entry budget is exactly10% of the native completed-close `state.equity`.
Submitted quantity is `floor(budget/prior_close)`; `cash_budget=budget` may
only reduce it at the actual next-session slipped opening price. A down gap
does not increase submitted quantity. The budget bounds stock notional and
does not include commissions. Actual fees, whole shares, settled cash,
capacity, next-session expiry and terminal liquidation remain native.
Available cash is not supplemented with expected sale receipts, and there
is no shadow cash or position state. The native fitter can reduce or reject
orders whose actual cash cost is unavailable.

The entry records its completed-close terms and declares `reference_close`
as an auditable price metadata field. This enables consistency with an
already supported, explicitly configured native split rebase; the policy
does not enable action flags, collect events or change action assumptions.

The study SignalEngine should return zero aligned Series from `generate`
and delegate `plan_cash_day_orders(bars,state,timestamp)` to this policy.
Use existing daily US whole-share cash hold mode, without a target selector,
optimizer or rebalance mask. Native observation occurs after the completed
bar, including the final pre-evaluation bootstrap observation. Requests can
only execute at a later master session, with open sales preceding open buys
and sale proceeds retaining the original settlement lock. Technical fixture
results are execution evidence, not strategy return or promotion evidence.
