# Native funded-selector evidence trace

`research_selector_state_trace=true` opts a native backtest into an additive
`artifacts/selector_state_trace.json`. Default absent/false emits no trace.
Only a real `select_rebalance_targets_from_state` call creates a record.

Each record contains the execution timestamp, detached pre-call native state
and validated selected target weights. State is copied before the strategy
can mutate its snapshot. It includes current execution opens, funded positions,
open equity, available/initial cash and supported native state extras. It has
no current close. Nonfinite opens for unheld/unquoted names become JSON null
in the trace only; the strategy's input and native accounting remain unchanged.
Invalid target selections do not produce successful trace records.

The trace is diagnostic evidence, not new orders, a durable live checkpoint or
an independent account. Independently reconcile its inputs with actual quote,
fill, cash and position records before relying on its selections. It does not
provide a publication clock for any additional strategy feature.

`test_systematic_momentum.py` checks snapshot detachment and trace-on/off exact
financial parity. The full study `systematic_momentum_native_20261113_v1`
reproduces both frozen standard/stress baseline paths exactly, and reconciles
all42source-selector states per cost scenario with actual native cash/open
equity and independently computed targets. These tests certify this research
use, not every engine or any live execution.
