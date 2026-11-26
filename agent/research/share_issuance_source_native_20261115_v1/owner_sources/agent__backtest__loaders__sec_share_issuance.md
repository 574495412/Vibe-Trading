# Source6/18month share issuance and local DEI adaptation

OpenSourceAP ShareIss1Y at9f053398 uses `shrout*cfacshr`, then percentage
growth between calendar-month lags18 and6. The fixed SignalDoc says division;
the executable Python kernel uses multiplication. The negative-direction
factor retains these exact lag indices and percentage formula, not a log
growth, a12/24month average, or an outcome-selected lag.

This local input uses original disclosed whole-entity DEI point shares. It is
not CRSP's contemporaneous monthly shares or its adjustment factors. Native
selection chooses the latest available reportDate/acceptance+1h/accession;
that report's missing, conflicting or stale shares invalidate older reports.
Require positive integer shares, explicit units, matching accession/form and
filing date, observation between report end and filing date, <=183days old.
Current companyfacts captures are not historical API-vintage certificates.

The endpoint layer requires complete consecutive actual XNYS month ends,
actual close+5min knowledge clocks and both original endpoints. Missing
intermediate share snapshots do not compress lags. Unknown endpoints stay
unknown. Any evidenced unit event from the earliest actual share observation
through the later endpoint makes the pair unknown; no adjustment factor is
guessed. This conditional unit screen is not an exhaustive action-source or
unreported issuance certification. Multi-listed-class issuers stay unknown.

The output supplies explicit older/newer share inputs to Registry. Source
share issuance is related to existing Conservative Formula NPY24m; measure
cache correlation rather than calling it independent information. The source
12month portfolio differs from a local next-month predictive diagnostic.
No cash dividends or monetary financing amounts enter these share ratios.
