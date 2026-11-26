# System2 cash-equity research policy

This is a local native research extension, not upstream certified Turtle profit
or a complete futures/short replication. The source permits all equity in
System2:55-day breakouts,20-day exits,1% notional/N units,half-N actual-fill adds,
2N protection and4/6/10/12 unit limits. Source weekly sheets and subjective annual
notional decisions are unavailable, so stock adaptations must be explicit.

`system2_inputs` consumes aligned admitted nominal OHLC, causal pure-split close
and explicit nonordinary boundaries. It resets on invalid input/boundaries,
seeds N from20 true ranges requiring a known previous close, then uses Wilder's
(19*N+TR)/20 recursion. Channels include the just-completed bar for the next
session.56 consecutive valid observations also support the55-session strength
return. The fixed nominal model tick is$0.01, not a claim about every historical
US venue's actual tick. No missing price or fiscal values are fabricated.

Weekly N comes from the preceding ISO week's last completed NYSE session. A
fixed exchange calendar, including holiday weeks, makes prefix and future-price
invariance possible; looking at the next available price row is not sufficient.
The N sheet is retained in causal units and converted to current nominal units
after splits. Quantity is floor(1%*notional/current-sheet-N), with immediate
notional-loss reductions and whole-share re-expression after a unit change.

`TurtleSystem2Policy.plan` receives actual detached funded state and emits prior-
close `unit_ladder`/`unit_exit` intents. Initial and annual notional references
use actual account equity; annual reset is on the first execution session of a
new calendar year. Each10% loss step reduces then-current notional by20% until
the annual starting equity is recovered. At/below50% of that reference the
limiting notional is zero; this edge policy is an explicit stock adaptation,
not an original source quotation or a forced sale. Simultaneous intents rank
by completed55-session return, with ticker ties. Source strongest-market advice
does not specify that lookback, so it too is an adaptation.

Native cash-unit options added for this policy:

- Per-order `unit_ceiling_mode=live` bounds simultaneous units; the old default
  cumulative ceiling remains. Unit IDs still use monotonic actual-add counts.
- `us_cash_unit_limits` declares market/close/loose/direction positive integer
  limits plus exact symbol group maps. Limits bind actual funded units at every
  commit, not reservations for untouched submitted triggers. Fixed2022 sectors
  serve as descriptive close groups and all US stocks as one loose group;
  neither is an empirical correlation estimate.
- `us_cash_unit_split_rebase` handles only forward splits with exact integral
  entitlements for every live unit and pending quantity. It delegates account
  shares/cash/actions to the existing cash owner and only changes unit price
  fields/quantities. Other actions remain UNKNOWN until their native unit
  custody contract is implemented; total-account integrality alone is not
  enough to certify individual-unit entitlements.
- Optional compact resolve records and lossless gzip journal writing reduce
  diagnostic storage. They do not change cash fitting, fills, fees or net NAV.
  Default storage remains unchanged. The gzip writer has isolated round-trip
  tests; unfinished source accounts do not certify full-account gzip artifacts.

The explicit daily `adds_then_stops` chronology is modeled, not an observed tick
path or guaranteed worst case. All funded money remains in the original native
cash engine. `turtle_system2_native_20261114_v1` completes inputs and controls but
both source accounts are UNKNOWN. A native traceback replay locates standard-
cost failure at2023-10-13ATVI:cash owner removed the stock and credited a known
unpaid cash-merger claim, while the unit helper retained5old shares. No primary
source performance is available until the existing claim custody is integrated
with unit retirement and a fresh full-window run completes. No new action or
dividend data is required to address this specific gap.
