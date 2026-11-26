# Reviewed equity event return inputs

This local extension prepares security-return inputs. It is not a portfolio
simulator, a replacement for the native backtest, or a CRSP database replica.
The stock component of an event's closing wealth is the sum of each legally
entitled stock quantity times its observed event-session closing price. Adding
reviewed cash in previous-share units and dividing by the previous-session
nominal close gives one gross security return. No trading costs or tax are
included. Fractional feature rights are valued mathematically, without claiming
that a broker delivered or sold fractional shares.

`reviewed_event_return_components` requires source bytes and SHA256, distinct
security identities bound to issuer CIK/class/currency, explicit integer-rational
legal quantities, adjacent supplied market sessions and knowledge clocks. A
distribution retains exactly one parent share plus stock rights. A successor
exchanges an old ordinary/common share for exactly one distinct ordinary/common
share. Other ratios, mixed consideration, splits and corporate-action chains
need further contracts; do not reuse a vendor price factor as legal quantity.
The caller must actually review primary terms: the function verifies declarations
and source hashes, not the legal meaning of arbitrary document prose.

Cash has explicit `reviewed` or `unknown` status. A reviewed zero needs a source
just as a positive amount does. Unknown cash does not become zero; it leaves the
full return missing while admitted stock components remain inspectable. A
publisher's explicit zero may be a separately labeled conditional source model;
it does not prove independent historical absence or broker payment. Cash-in-lieu
must not be added on top of the fractional stock value of the same entitlement.

The requested `as_of` must be no earlier than the event close. Event and quote
facts known after that observation produce a missing result. Later observations
may reconstruct earlier event components once their sources are available; keep
the returned `known_at` when building historical factor snapshots. No later
child price, backward fill or first-future-quote substitute is permitted. The
basic validation assumes a conservative 16:00 New York closing floor; quote
records supply their actual declared availability clock. Source-copy vintage
and price-unit provenance remain separate caller admission requirements.

`compose_reviewed_successor_quotes` joins two exact, date-bounded OHLCV sources
for a reviewed 1:1 successor, preserving different issuer/class epochs. It uses
an explicit 17:00 New York quote-availability model and refuses future sessions,
holes and invalid OHLCV. It does not mark the history as a same-share ticker
alias. `compose_ticker_lineage` retains its existing same-issuer/class rules.
Neither function resolves a strategy account's actual successor delivery,
liquidation, fees, cash settlement or identity-event handling.

Use these components to finish independently admitted total-return inputs,
including all ordinary cash and other actions. Run resulting factors through
Registry and `factor_analysis`, and strategies through hypothesis, configuration,
SignalEngine, actual backtest and actual bench readback. Successful component
valuation or source composition alone establishes none of those outcomes.
