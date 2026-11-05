# Version-aware account fixture

`run_asof_fixture` is a synthetic or otherwise unadmitted research entry point.
It requires the complete frozen XNYS calendar, versioned adjusted-price rows,
point-in-time membership observations, raw opening and closing prices,
opening trade-status records and an explicit action list. It calls the
version-aware factor and independent signal auditor before the existing cash
account, ledger auditor and score-conditional order auditor. An independent
membership audit checks every security at each signal, including securities
excluded from the calculated scores. It runs the
unchanged 252 monthly signals, costs and account rules. Scores outside those
signal dates must be missing in the conditional order audit.

The two order-audit results say `order_conformance_given_scores`; they do not
certify the score source. The independent signal audit has its own status and
can remain `unknown`, including on ambiguous score ties. Neither result is a
composite economic pass. Overall status and the OOS research gate are always
`UNKNOWN`: a caller's synthetic declaration, membership, version completeness,
source publication times, adjustment coherence, execution and action coverage
are not independently authenticated here. No orders are sent to a broker.

The returned object and `summarize_asof_run` bind normalized input frames
(including all version rows), actions, scores, signal reasons and trace, both
account outputs, audit results, numerical evaluation, metadata, protocol files
and core source file hashes. Before and after computation the entry point checks
input, code and protocol hashes; summary rechecks all of those and outputs.
These are integrity checks, not signatures, original vendor-byte receipts,
proof of transformation, or proof that previously imported Python code came
from the currently hashed source files. A fresh isolated process and a
separate independently authenticated source and runtime chain remain needed.

The as-of factor and auditor loop in Python over signals, securities and
versions. Full-US memory and runtime, real-data adapter conformance, source
licensing and production capacity have not been measured. This component does
not modify or replace the original static-panel runner or existing project
code, and no real source has been admitted through it. The optional
[account export](ASOF_ACCOUNT_EXPORT.md) saves the account, version trace and
audit artifacts for local verification without admitting the input data.
The separate [zero-model-cost comparison](ASOF_ZERO_FEE_COMPARISON.md) can
replay hypothetical accounts without changing the 10bp evaluation.
