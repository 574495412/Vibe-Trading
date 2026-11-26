# Local monthly volume variability

The owning `volume_variability` function uses complete calendar-month rows,
36 months including the current completed month, at least24 finite observations
and sample SD(ddof1). Raw unknown months remain unknown; zeros are observations.
A current unknown can still leave24known observations, as in the source kernel.
Registry `core_neg_monthly_volume_sd36` declares this input nullable, retaining
the source negative sign and native factor-analysis lifecycle.

Reference: OpenSourceAP/CrossSection@9f053398c4995651d822e90d81526d0644c6f3e5,
VolSD.py and legacy VolSD.do; GPL reference files are read-only. Independent
native arithmetic does not execute/import the source script or its utilities.
The source metadata calls it Volume Variance but the actual calculation is
standard deviation of monthly share volume. Its NYSE filter is metadata, not
in the raw predictor kernel. A fixed495UScohort without that exchange filter
must be labeled a local diagnostic, not the source paper/CRSP reproduction.

Use the existing native full-XNYS-month volume aggregation and explicit source
units. This function cannot authenticate original tape, historical version or
share units across actions. SD scales with per-stock volume units, unlike
the existing slope/mean volume-trend ratio. Never substitute dollar volume,
turnover or coefficient of variation under this identifier. Common fixed unit
scaling preserves order; stock-specific unit changes need explicit caveats.

Factor outputs, grouped returns and actual funded strategy returns remain
separate. A combination requires a frozen hypothesis and actual supported
SignalEngine/backtest/bench workflow with unchanged account economics.
