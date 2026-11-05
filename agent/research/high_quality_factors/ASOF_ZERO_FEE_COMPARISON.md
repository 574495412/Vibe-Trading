# Zero-model-cost account counterfactual

`asof_zero_fee_comparison.py` is a synthetic or otherwise unadmitted companion
to an existing completed `AsOfResearchRun`. It separately replays candidate
and benchmark from the same signals, membership mask, raw execution prices,
actions and initial cash with the modeled 10bp-per-side commission/slippage
set to zero. Each counterfactual has its own cash, holdings, orders and NAV;
the absence of the modeled charge can change position sizes and fills. This is
not the existing path diagnostic that adds recorded fees back to the same
executed path. Zero model cost does not establish an executable price or a
guaranteed return, and it need not outperform the net account in every period.

The counterfactual accounts have separate zero-fee ledger and conditional
order audits. The original net accounts and their frozen OOS `evaluation` are
not recomputed, changed or promoted. Annual returns for 2005–2025 use each
account's own preceding-year NAV; the 2022–2025 OOS return uses each account's
own last 2021 NAV. Excess and zero-minus-net comparisons are arithmetic
differences of those separately computed returns, not the recorded fee total.
An undefined return stays `UNKNOWN`/null rather than becoming zero.

`run_zero_fee_comparison` first and last validates the source run receipt,
then binds the full counterfactual accounts, selections, audits, path records,
comparison, original net evaluation, core source hashes and this protocol.
`summarize_zero_fee_comparison` rechecks those objects before producing a
`NOT_ADMITTED` receipt. Hashes do not authenticate data rights, source-to-panel
transformation, version completeness, historical availability, imported code,
corporate-action coverage, capacity, execution, economic quality, paper or live
performance. The original source is still unknown or unadmitted.

An optional local export can contain source-derived prices, dates, securities
and action terms. The caller must verify the data's actual use and
redistribution rights; a synthetic label alone is not proof. No downloaded
third-party source archive is included automatically.

Given an existing, unchanged `AsOfResearchRun`, the companion can be run and
explicitly exported from Python:

```python
from research.high_quality_factors.asof_zero_fee_comparison import run_zero_fee_comparison
from research.high_quality_factors.asof_zero_fee_export import export_zero_fee_comparison, verify_zero_fee_export

comparison = run_zero_fee_comparison(run)
export_zero_fee_comparison(comparison, "/path/to/new-output", source_bundle="/path/to/input-bundle")
verification = verify_zero_fee_export("/path/to/new-output", source_bundle="/path/to/input-bundle")
```

The output directory must not already exist and must be outside the input
bundle. Providing the source bundle is optional; without it the original
source bytes are not checked by the verifier. Even with it, matching bytes do
not prove data rights, provenance or that a conversion to the input panels was
correct. Exported zero-cost accounts do not replace the full net account export.

The local verifier compares 2022–2025 net annual numbers to the linked net
evaluation when those values are available, and checks that its evaluation
hash equals the linked net run's recorded output hash. The net research
receipt is included so its metadata, input, code and output hashes can be
cross-checked locally. The complete net account ledger is not included.
Without the net daily
account, 2005–2021 net annual values are not independently verified by this
export. A match is internal consistency only; checksums are not signatures.
