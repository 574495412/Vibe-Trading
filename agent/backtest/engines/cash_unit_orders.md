# Filled unit ladder execution

This local extension of the owning native cash engine is explicitly enabled by
`us_cash_day_units=true` together with `us_cash_day_orders=true`. Default execution
does not use it. It requires the existing daily unlevered US whole-share cash hold
contract, and currently rejects the split-rebase option. It is an execution
primitive, not a complete Turtle strategy or source performance reproduction.

The supported `plan_cash_day_orders(bars,state,timestamp)` receives only the
completed bar plus detached actual funded unit state. In unit mode it returns
only `unit_ladder` and `unit_exit` requests; old aggregate day-order kinds reject.
Requests expire on the next master session. Native unit protection persists even
when no new request is submitted. Missing held quotes, unexplained native unit
identities or held non-dividend actions remain UNKNOWN. No action data collection
or fractional entitlement handling is added here.

A `unit_ladder` declares unique `id`, `symbol`, positive integer `quantity`, initial
`price`, `step_distance`, `protective_distance`, `stop_raise_distance`, and integer
`max_units` from1 through4. Distances must be positive, stop raise no larger than
step, and protection greater than step but below initial trigger. Optional
`unit_risk_budget` and `unit_cash_budget` only reduce each unit's intended quantity;
cash budgets exclude fees and the native cash fitter still binds including fees.
Metadata is bounded finite JSON. An add to an existing campaign requires its exact
`campaign_id` and a trigger equal to its last actual slipped fill plus the step.
The ceiling counts cumulative funded units in a campaign and cannot be changed
by a later request; this conservative explicit policy is not an assertion about
every possible original Turtle partial-stop replenishment interpretation.

Touched entries execute at max(open,trigger), followed by native adverse slippage.
Each further trigger uses the preceding actual slipped fill plus the step; a
gap cannot create several stale-trigger fills at the old price. New protection
is actual fill minus protective distance. Every funded addition raises prior
live unit stops by the declared amount, preserving different stops after gaps.
Whole-share cash fitting and per-unit budgets can reduce a unit; an unfunded
unit neither raises stops nor advances the filled-unit count.

`unit_exit` requires exact funded `campaign_id` and `mode=open` or `mode=stop` with
a positive `price`. Channel exits and individual protection compete at the
higher long exit level. Equal actual exit prices are grouped into one native
sale and fee calculation; different unit stops remain separate reductions.
Opening sales across all symbols precede opening entries across all symbols;
intraday entries/additions then precede intraday protection in the explicitly
modeled case. Sale proceeds remain subject to the owning cash settlement rules.
An intraday stop created or raised after buying fills at its level, never the
earlier session open. Native aggregate weighted cost basis, realized trade
records, commissions and NAV remain authoritative; unit ledgers track identity
and protection, not a parallel P&L account.

The default `intraday_ordering=reject` checks potential add/protection/channel
ambiguity before any native financial commit on that bar. It may conservatively
reject a potential path before a competing order uses the remaining cash. A
prior-close explicit `adds_then_stops` models a feasible high-then-low chronology
and preserves it in the journal; it is not a worst-case return guarantee or an
observed tick-path certificate. Opening gap exits remain earlier than buys.

Actual entry/addition/reduction/close use native accounting methods. Native
external terminal/risk closes retire matching unit state via a callback. The
existing `cash_day_orders.json` journal records detached plans, actual unit
additions, stop changes and native exit fill indices. Original source weekly N,
notional-account choices, stock-universe adaptation and portfolio/correlation
unit limits still require a separate frozen policy and complete native strategy
run before any Turtle return or promotion claim.
