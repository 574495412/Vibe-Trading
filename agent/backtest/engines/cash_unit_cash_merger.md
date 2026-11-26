# Known cash-merger unit retirement

`us_cash_unit_known_cash_merger_retirement=true` is a local explicit opt-in for
native US cash day-unit mode. It synchronizes unit custody after the owning
cash account has already processed a validated known cash-only merger. Default
off leaves earlier UNKNOWN behavior unchanged. It does not authorize orders or
certify broker cash receipt or historical first-seen data.

Retirement requires all of:the native stock position is absent;one current-
session known-merger action record exists;the original native entitlement ID
is registered;the symbol is terminated;one native claim and one unspendable
receivable match that ID;and exact summed integer unit quantity equals both
native held_size and claim parent_quantity. The action's embedded entitlement
must equal the actual claim. USD principal must be finite/positive,unpaid and
unverified,and the receivable has no confirmed payment date or spendable cash.
Conflicts,duplicates or incomplete evidence remain UNKNOWN. All candidate
retirements validate before any unit-book mutation.

Only unit state is retired. Stale campaign intents cancel and the unit journal
records the original units and copied native claim identity. No cash,claim
valuation,fee,fill,trade record or P&L is produced;native known cash principal
remains valued but unavailable for buying. Market unit-risk slots release
because the stock no longer exists in the native positions,while cash fitting
still cannot spend the unpaid claim. This is not a synthetic sale or winning
completed trade. Other action types and non-integral unit entitlements retain
their existing unsupported status.
