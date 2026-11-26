# Qlib-source daily price labels

`source_daily_price_labels` produces the source expression
`Ref(close,-2)/Ref(close,-1)-1` on the complete XNYS grid. A Friday label may
start Monday and end Tuesday; exchange holidays are not counted as sessions.
The return spans one future close-to-close interval, with endpoints at lags1
and2. It does not imply a two-session holding or a same-close execution.

All current/next/following prices must be finite and positive. Known
nonordinary events on either future session censor that stock's target.
Cash distributions are not added to prices. The caller owns nominal units,
security identity, quote currency and event completeness. Current-vintage
files do not certify historical first availability.

Future calendar endpoints are declared even when prices are unavailable.
Last source rows whose future prices are missing stay UNKNOWN, not zero.
Native learning must require label_end <= decision and purge train/validation
boundary crossings. Targets cannot establish current eligibility or enter
live decisions before their endpoint.
