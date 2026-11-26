# Price-only monthly overnight input contract

`monthly_overnight_inputs` is a local native input extension. It uses the exact
XNYS calendar, a declared cash-dividend-excluded price index, and same-session
nominal OHLC. The intraday gross is `close/open`; overnight gross is the price
index gross divided by that intraday gross. It never mixes nominal opening
prices with a differently adjusted previous closing price.

Every session in the formation calendar month must have finite positive,
consistent OHLC and a valid prior price. One missing open invalidates the month;
there is no zero daily return or roll into another period. Existing nonordinary
identity boundaries on the session or its predecessor prevent admission. The
API does not claim these boundaries exhaust all corporate events.

Decisions must be actual observed XNYS month ends with aligned known boolean
eligibility. Missing months remain unknown; incomplete truncated final months
cannot become completed observations. Daily and monthly decompositions are
input diagnostics, not account profits or an execution certificate.

The associated Registry factor `core_equity_overnight_month` uses the positive
formation-month characteristic. Future returns start after the decision and
funded evidence still requires the supported SignalEngine/backtest/bench chain.
Paper TAQ first-half-hour VWAP, CRSP total returns, NYSE breakpoints and
value-weighted long-short portfolios are not reproduced by this adaptation.
