# Sourced stock succession: optional close recognition

This local extension retains the existing default `open` contract. Explicit
`successor_processing_phase="close"` permits an exact legal XNYS session when
the completion publication plus one hour is available by its actual exchange
close, including early closes and daylight saving. It requires a documented
mandatory or non-election default 1:1 common-stock entitlement, with zero cash.
Source strings require independent source adjudication; validation is not proof
that a publisher or broker confirmed the supplied terms.

Close mode requires a nonempty explicit rebalance calendar excluding that day,
rebalance positioning, and disabled day orders, profit guards and cash retries.
Any actual event-day fill rejects the run. The missing former-security bar may
use the existing stale mark for opening valuation only; no opening entitlement
or cash is created. After normal bar hooks, the completed child quote validates
the right before parent holdings are changed. Close NAV uses the received stock.
The existing native policy liquidates only the received sleeve at the next
session's observed open, with unchanged commission, slippage and settlement.
Existing child holdings remain separate in quantity; their compressed cost basis
is combined under the existing position representation.

This is an explicitly modeled effective-session delivery, not broker custody
confirmation or a guarantee of next-session stock availability. A missing or
invalid child quote fails. Parent quantities must be whole shares; partial cash,
elective cash, fractions and contingent rights are outside this contract. Source
identity, actual event terms, quote units/vintage, journals, fills, cash and NAV
need a separate audit. Cross-symbol campaign statistics remain unsuitable for
strategy comparison. No default account or source event is opted in implicitly.
