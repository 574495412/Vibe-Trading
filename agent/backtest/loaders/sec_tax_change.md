# Quarterly tax-change native inputs

This local input extension uses literal `IncomeTaxExpenseBenefit` USD quarters
and annual point `Assets`. It is not certified Compustat TXTQ/AT or the original
Thomas/Zhang2011stock universe,availability or portfolio implementation.

Quarter admission requires one exact accession/form/filed/current report end,
75–105inclusive days,consistent USD facts and original acceptance+1h. Zero and
negative tax benefits remain observations. A new missing10Qinvalidates older
taxes. An annual with no directly reported current quarter supplies no synthetic
Q4;the existing native183day period-end freshness applies to the selected
quarter. Annual Assets use the previously native-selected annual identity,
550day availability age and exact same-accession/form/filed/end point facts.
Missing common-equity amounts do not imply missing Assets,but unavailable,
conflicting,wrong-unit,negative or unrepresentable Assets remain unknown.

`calendar_tax_change_inputs` requires the full monthly XNYS snapshot grid.
Current and exact12calendar-month-old tax values use the old annual-assets
snapshot as denominator. Quarter-end spacing330–400days and both historical
decision dates provide a local fiscal-identity guard. This is not an inferred
fiscal-quarter-number mapping. Never compress missing months or import later
restatements into older as-of snapshots.

Registry `core_quarterly_tax_change_assets` owns the positive `(current-old)/
old_assets` formula with all three inputs known and denominator>0. Its definition
was already introduced as pending research;completion is not another newalpha.
Pinned source metadata PortfolioPeriod3is a holding convention;the local study
uses three actual calendar-month forward labels,with descriptive63session
metadata,separately from monthly funded rebalancing. Horizon1default is the
unchanged native label contract. Clip input prices to the declared study end,
not a later cache endpoint. Group curves from overlapping labels are diagnostic
indices and cannot provide funded profits or annualized account return claims.

The completed study has17,301factor values and9native FA calls. Primary40mature
rows giveIC.029272/IR.4861;later19rowsIC.011586/IR.1609. Frozen predictive gates
fail. The isolated factor is disabled;there are zero funded accounts/bench and
no CAGR/DD. Preserve all phases,secondary1month diagnostics and input-boundary
failures without sign/horizon/threshold/phase selection to rescue the candidate.
