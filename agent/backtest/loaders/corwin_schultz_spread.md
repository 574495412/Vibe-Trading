# Monthly Corwin–Schultz high-low spread inputs

`monthly_corwin_schultz` is a local native input extension. It independently
implements the mathematical estimator in pinned OpenSourceAP/CrossSection
`9f053398c4995651d822e90d81526d0644c6f3e5`, specifically the preprocessing in
`Signals/pyCode/PrepScripts/corwin_schultz_edit.sas`. The source `BidAskSpread`
predictor consumes that monthly estimate; its SignalDoc direction is positive.
This is not the existing EDGE estimator or a validated upstream strategy.

For consecutive sessions, shift the current high/low range additively when the
previous close lies outside it, then compute the source two-day beta/gamma and
alpha. Each daily estimate is `2*tanh(alpha/2)`, mathematically equivalent to
the source exponential expression. Set negative daily estimates to zero before
forming the monthly mean; at least12 finite pairs are required. Averaging raw
estimates and then truncating the monthly result is a different measure.

The input grid must contain every XNYS session between its endpoints and the
complete decision month. Quotes/volumes have identical local axes. Positive
finite price/volume, high>low, high/low<=8 and an in-range close are required.
Bad or stale ranges and the following pairs remain unknown. Unlike the CRSP
source, the public-data adaptation has no bid/ask-average flags and performs
no retained-range replacement. It does not infer that a bar is a trade from a
CRSP flag absent in the input. Caller-declared known nonordinary events in the
source month or preceding session invalidate the entire monthly feature.

The caller owns currency, nominal-share units, security identity, event
completeness and historical quote admission. The estimate is not an observed
quote, execution-cost model, tradable capacity or account profit. Do not replace
native fees/slippage with it. Current archive hashes do not certify historical
first availability. The original1986 quote-based paper and this high-low source
replacement are distinct; OpenSourceAP itself marks this replication2_fair.
