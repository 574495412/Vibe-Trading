# Descriptive diagnostics for the observed account path

`account_path_diagnostics.py` summarizes the candidate and benchmark account
paths produced by the frozen research replay. The runner passes each account's
actual daily ledger, positions, orders and undelivered-stock claims, the
unadjusted closing-price panel, the timestamped membership and execution
reason panels, and the frozen signal dates. Both sets of summaries appear in
the research receipt; the full daily output remains accessible through the
in-memory `ResearchRun` object. Full daily diagnostics and the module source
are included in the runner's output and code hashes.

For each session:

* **Turnover** is filled buys plus filled sells in currency notional divided by
  the preceding session's NAV. The first session uses the frozen initial
  capital. A period's turnover is the sum of these ratios; it is neither
  divided by two nor annualized. The order ledger's notional and recorded
  fees must reconcile to the daily totals.
* **Exposure** partitions NAV into marked holdings, cash, cash receivables and
  undelivered stock receivables. Closing prices are required for every positive
  held or receivable share quantity. Their components must reconcile to NAV.
  Period exposure is the unweighted mean across all sessions only when every
  daily exposure is available; it is not capacity or liquidity evidence.
* **Net return** is the change in recorded NAV divided by the previous NAV.
  The *same-path before-recorded-fees contribution* adds back the replay's
  recorded trading fee for that day before dividing by previous NAV. It uses
  the **same actual simulated fills and cash constraints**. It is not a
  separate zero-fee simulation or a return that can be compounded into a
  fee-free account. The period monetary contribution is ending NAV minus
  starting NAV plus recorded fees; its simple contribution rate divides that
  monetary amount by the period's starting NAV. This is not a compounded
  return or a zero-fee counterfactual. No additional taxes or market impact are
  asserted. The frozen replay's 10 bp per-side fee is a research assumption.
* **Orders** retain filled, partial, unfilled and event-cancelled counts.
  Coverage reports the source membership reasons at every frozen signal date
  and pairs each order's status with its opening tradability reason. A filled
  or partially filled order must have an allowed status; non-cancelled orders
  with allowed status require an observed positive open. An event-cancelled
  order has no price, regardless of its opening status.

The full period and each calendar year use their own preceding NAV as anchor;
open positions and cash carry continuously across years. A missing or invalid
ledger, price, holding, reason panel or order reconciliation makes the
affected measurement **UNKNOWN**, not zero. A valid, fully populated output
is labelled **DESCRIPTIVE_ONLY**, never an economic admission or a pass.
These computations assume the frozen replay's absence of external cash flows;
they do not establish that source data, fills, accounting events or actions
are accurate or complete. The separate strategy and ledger reconstructions,
source admission and research evidence gates remain necessary.

## Explicit local export

The runner does not write files. A caller can explicitly persist an existing
`ResearchRun` to a new directory using:

```python
from research.high_quality_factors.account_export import export_research_run, verify_research_export

export_research_run(run, "/tmp/vibe-research-output")  # must not already exist
verification = verify_research_export("/tmp/vibe-research-output")
```

The parent directory must exist; an existing destination is never overwritten.
The export contains both accounts' daily ledgers, positions, orders, events,
stock receivables, selections and complete daily path diagnostics, plus the
compact research receipt and a manifest. It does **not** package the full raw
input price panels or original third-party files. However, order prices and
corporate-action event terms are source-derived values and may be subject to
the provider's applicable usage or redistribution terms. Preserve the original
inputs separately if their terms allow it: the receipt records normalized
in-memory input hashes, not original source file bytes. Existing source-file
provenance receipts remain necessary.

Before and after writing, the exporter revalidates the run's output hashes,
metadata, current code and protocol. It reads Parquet output back and checks
the normalized hash; it records byte hashes for each file and writes a
completion manifest only after all checks succeed. If a write fails after the
new directory is created, it may leave incomplete files without a manifest;
inspect that directory before removing it and choose a new destination to retry.
`verify_research_export` checks both file bytes and output/receipt hashes.
It checks the included account tables, selections and path diagnostics. The
scores, membership and tradability reason panels and execution-open/allowed
panels are omitted, so their hashes in the receipt cannot be recomputed from
this export alone. Selection records contain dates, but the signal dates are
not exported as an independent sequence or checked against their receipt hash.
These local checks are not signatures or independent attestations, and do not
prove source authenticity, real fills, historical availability or an
economic pass.

Run the deterministic hand-calculation and missingness checks with:

```sh
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_account_path_diagnostics.py -q --import-mode=importlib
```
