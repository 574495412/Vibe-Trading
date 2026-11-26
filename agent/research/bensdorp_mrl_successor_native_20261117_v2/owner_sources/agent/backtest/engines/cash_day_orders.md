# Local native US cash day-order extension

This interface is a local extension of `BaseEngine`/`GlobalEquityEngine`, not
upstream 0.1.18 functionality or evidence of profitable/live execution.

Opt in with `us_cash_day_orders=true`, daily US whole-share cash, leverage1
and `position_adjustment="hold"`. It cannot mix target-panel/optimizer/holdings
selectors, entry feasibility, profit guard or cash rebalance retries. The
default absent/false preserves normal target execution and emits no day journal.

The SignalEngine still implements `generate(data_map)`, returning zero Series
for its native quote universe, and also implements:

```python
def plan_cash_day_orders(self, bars, state, timestamp):
    return [dict(id="unique", symbol="A.US", kind="buy_limit",
                 quantity=10, price=100.0, metadata={})]
```

`bars` contains only the current completed daily bars and declared extras.
`state` is detached: close-marked native equity, settled available cash and
actual positions with funded quantity, native entry price/time, held bars and
entry request/campaign identity/metadata. Mutating either input cannot mutate
native account state or contract validation. The last observed pre-evaluation
session can bootstrap requests; no pre-evaluation fills or account returns.

Kinds: `buy_limit`, `buy_open`, `buy_stop`, `sell_stop`, `sell_open`, `sell_close`. Requests are queued
for the next master session only, then expire. Exit requests require the full
actual integer quantity and matching `campaign_id`; no shorting, scaling or
stale-campaign liquidation. Entry metadata is bounded finite JSON. IDs are
unique, quantities positive integers and trigger prices finite/positive.

Daily buy limit touch is `low<=limit`, theoretical price `min(open,limit)`.
The native adverse-price cost reference is theoretical price times
`1+slippage_us`. Execution price is capped at the limit; the difference between
cost reference and execution price is an explicit liquidity-cost fee per share.
Native commission is evaluated at the cost reference. Therefore total entry
cash is exactly quantity times the adverse-price reference plus its native
commission, without violating the limit ceiling or erasing research costs.
This fee component is modeled execution cost, not a broker commission claim.

`buy_open` fills at the observed next-session open plus adverse buy slippage.
Optional `cash_budget` and `risk_budget` can only reduce the predeclared share
quantity at that observed price; a risk budget requires `protective_stop`.
The cash budget bounds stock notional, not notional plus commissions. Native
cash fitting still includes fees. Price-to-stop risk excludes fees, gaps and
stop slippage; it is not a guaranteed account-loss limit. An open at/below the
protective stop cancels the entry. Otherwise that stop is active after the
open fill and can close the full actual position on its entry session. The
entry and protection are declared together at the prior completed close;
this does not infer a pre-submission intraday fill. Resolution journals may
therefore contain two actual fill indices for one entry intent.

`buy_stop` is a next-session stop-market entry: `high>=price` touches and its
theoretical fill is `max(open,price)`, followed by adverse native buy slippage
and commission. A gap above the trigger is an opening-phase entry, before
intraday touches; a sell stop gapped through at the open is an opening-phase
sale and precedes opening buys. Its proceeds retain the native cash lock.
Cash and risk budgets only reduce the submitted integer
quantity. Protection is either one fixed `protective_stop` below the trigger
or `protective_distance` below the actual slipped entry; distance must be
positive and below the trigger so its level remains positive. An entry whose
theoretical market price is not above its computed protection is canceled.
The same native cash fitting,fees,settlement and next-session expiry apply.

Daily OHLC cannot order an intraday stop-entry and its same-day protective
stop. `intraday_stop_ordering` defaults to `reject`: if both touch after an
intraday entry, the matcher raises `UNKNOWN_DAY_STOP_ENTRY_ORDERING` before
committing funds. An explicit prior-close `entry_then_stop` request assumes
the entry followed by the adverse stop and records the ambiguity/two fills;
this is a research assumption,not certified intraday chronology. A gap entry
at the open precedes subsequent daily lows and does not need that assumption.
No funded entry means no protective exit and no false ambiguity error.

This kind still cannot increase an existing campaign. Full Turtle pyramiding,
per-unit stop records,correlation limits and a stock-adaptation contract are
separate unfinished requirements;stop-entry mechanics alone are not a
completed Turtle implementation or evidence of alpha.

Sell stops touch at `low<=stop`, theoretical price `min(open,stop)`, then native
adverse sell slippage. Open sales precede intraday touches. Predeclared next
session close sales execute after intraday orders. A source fourth-session
age exit can thus be declared after the third close while its standing stop
remains active; a stop execution invalidates the later close by campaign ID.
Any close-dependent profit trigger must request a next-open sale, not claim an
earlier intraday target fill. Entry-day stops must not exist before submission.

All commits use native `_OpenOrder`, cash fitting, `_execute_open_order` and
`_close_position`; sale receipts retain native settlement locks. Cash-fitting
never increases intent or borrows cash. Source requests retain their order
priority. Fully affordable integer requests are committed without routing
through a fractional basket scale; insufficient cash uses the native fitter.

Corporate actions run first. An affected unheld pending entry is canceled;
held order units without a compatible explicit contract fail UNKNOWN. Existing
material-action, quote, capacity, settlement and terminal guards remain. A
missing unheld next-session quote expires without a fabricated fill; a missing
held quote fails. No stale quote is executable. End liquidation remains native.

`us_cash_day_split_rebase=true` optionally supports one already admitted
positive integer forward split per held symbol/session. The entry must declare
`unit_price_fields` naming its finite positive price metadata. After the native
cash owner transforms actual shares, campaign quantity and declared prices are
rebased consistently; pending exit quantities/trigger prices are transformed
only in the runtime copy. Prior-close plan journal terms remain immutable.
Multiple, reverse/fractional or undeclared events still fail UNKNOWN. This
option does not collect or certify new event data; its default remains false.

`us_cash_day_integral_entitlement_rebase=true` additionally requires the above
split opt-in. It permits an existing forward noninteger ratio only when exact
rational arithmetic produces integral shares and agrees with the native cash
owner's actual resulting quantity. For example,8shares times3/2 produces12;
7times3/2 remains unsupported. The day policy does not round shares, invent
fractional cash, or add reverse/multiple-event support. The default false
preserves the integer-ratio guard and the v1 historical UNKNOWN attempts.

The additional open-entry/protection/split fixtures under
`vcp_source_native_20261113_v1` currently validate mechanics only. That study has
not completed source-strategy accounts. Both new baseline controls have since
matched four original financial artifacts byte-for-byte; the two v1 source
accounts remain UNKNOWN at the existing WRB3-for-2 event. See the separate v2
study for the integral-entitlement extension; tests alone are not economics.

`cash_day_orders.json` records plans, bootstrap status, expiry/cancellation,
order/campaign identities, touched theoretical/executed/cost-reference prices
and actual fill indices. `positions.csv`, fills and cash journals are funded
account evidence. The zero target panel is an unused compatibility artifact,
not a statement that the order policy requested zero actual holdings.

These are daily touch-model research assumptions, not a certificate of queue
priority, intraday ordering, partial liquidity or live brokerage behavior.
Inspect actual native artifacts and benches. Synthetic technical fixtures and
default-off parity do not validate a strategy's predictive or economic merit.

`us_cash_day_successor_retirement=true` adds a separate, default-off local
contract for sourced one-for-one common-stock conversion at legal-session
close. It requires non-unit US whole-share cash day orders in hold mode, no
rebalance mask, and the existing stock-successor source/time validations.
The matcher cancels only parent/child event-day orders; unrelated orders run
normally. Native close conversion precedes the completed-close planner and
retires the funded parent campaign. The engine-owned child remains in NAV
and is excluded from discretionary campaign state until native next-open
liquidation. Its proceeds retain normal settlement locks; conversion creates
no cash. Mixing a discretionary child holding, fractional shares or another
successor processing phase fails. This is modeled historical delivery, not
broker-confirmed custody; existing behavior without the flag stays unchanged.
