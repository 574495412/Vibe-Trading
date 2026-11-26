# Native annual operating history

The reader rebuilds exact as-of annual sales and literal SG&A from original
cached annual accession metadata plus current CompanyFacts. Selection uses
latest fiscal period then latest known version,accepted time+1h,filing date
and550day availability age. Unsupported new annual forms or missing/conflicting
fields never reuse an older filing. Annual periods must agree and span330–400
days. USD sales aliases must agree; full SG&A has one literal tag. Reported
negative/zero values stay signed/measured; missing values are never zero.

`annual_operating_calendar_lags` binds exact calendar-month observations at
0/12/24months, including month-end holiday differences. It neither shifts by
12tradingdays nor replaces old snapshots with current-filing comparative
years. The owning research pipeline must verify cached source/metadata
coverage. Current historical API data is not first-seen certification.

This local native extension supplies inputs to Registry/factor_analysis and
supported SignalEngine workflows. It computes no funded account return.
