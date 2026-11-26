# Local month-reference price stop

`equity_profit_guard=true` with `equity_profit_guard_mode=month_reference_loss10`
opts US cash accounts into a distinct local mode. Defaults and legacy modes
are unchanged. Existing SignalEngine monthly selection and native accounting,
costs, cash fitting, capacity, settlement and liquidation remain authoritative.

The source reference is the October2014 HZZ conference manuscript's10% monthly
price boundary. This implementation is a causal adaptation: observe a completed
close at/below90% of the exact prior-XNYS-month close; queue the normal native
next-open liquidation. It does not assume a same-day threshold fill, monitor
unseen intraday paths, implement the paper's short leg, earn T-bill interest,
or reproduce the later2016 stop-limit revision.

The reference resets each calendar month even for retained positions. Already
admitted positive splits divide the reference consistently with native shares;
future rows/events are ignored. Cash dividends are excluded. Other surviving
or incoming material actions cannot supply a valid relative-price reference
without an explicit lineage contract and fail UNKNOWN. A known cash merger
may already have removed the position before this observer runs.

Pending exits are sticky for the observed month and use actual native full
quantities. Capacity/settlement/gaps remain binding. Same-month scheduled
selection cannot refill a stopped name. At the next month the old intent and
block expire before new selection; a last-day close breach does not force a
redundant sell/rebuy at the new monthly formation open. Sales are actual open
prices with adverse costs, not the90% reference. It is not a guaranteed10%
trade-loss or25% account-drawdown cap. `profit_guard.json` records observations,
reference transformations, month resets and links to actual exit fills.
