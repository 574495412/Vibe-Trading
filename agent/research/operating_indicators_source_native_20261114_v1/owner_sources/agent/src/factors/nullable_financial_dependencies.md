# Explicit nullable financial dependencies

Local `AlphaMeta.nullable_columns` defaults to empty. An opt-in name must be a
unique already-declared dependency in the fund:/val: namespace. Columns still
must exist and have identical unique axes. Price columns, undeclared fields
and duplicate names are rejected. Required nonnullable inputs retain the NaN
mask and the existing output finite/95%NaN checks remain unchanged.

This supports a source's explicit fallback arithmetic while preserving raw
unknowns. It does not fill data, relax units or dates, grant optional column
absence, certify a factor or change existing alpha behavior. New consumers
still discover all fields through columns_required/extras_required.

`core_sales_growth_overhead_growth` declares only the two24month fields
nullable;current and12month sales/SGA remain nonnullable. Source primary
arithmetic uses0/12/24,then the12month formula only when primary isNaN. The
two missing24month raw fields stay unknown. Prior98core computations are
checked with the saved previous Registry and current Registry on existing
synthetic contracts;that check is not funded-return evidence.
