# Explicit as-of account export

`asof_account_export.py` is an opt-in local Python interface for an existing
`AsOfResearchRun`. It exports candidate and benchmark daily accounts,
positions, orders, actions, stock receivables, selections, path diagnostics,
signal dates, score and eligibility/tradability panels, version-selection
reasons and trace, independent audit results, and numerical evaluation. It
retains negative and unknown numerical results. The completion marker is
always `COMPLETE_DESCRIPTIVE_ASOF_EXPORT_NOT_ADMITTED`; it does not establish
economic quality, a paper account, live trading, source validity or admission.

Given an existing in-memory `run` and, optionally, the v2 input bundle used to
produce it:

```python
from research.high_quality_factors.asof_account_export import export_asof_run, verify_asof_export

export_asof_run(run, "/path/to/new-output", source_bundle="/path/to/input-bundle")
receipt = verify_asof_export("/path/to/new-output", source_bundle="/path/to/input-bundle")
assert receipt["status"] == "VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED"
```

The destination must not exist and must be outside the supplied bundle tree,
including resolved aliases. A failed export may leave an incomplete directory
without its manifest; it is not silently overwritten or declared complete.
The exporter checks every output named by the runner's normalized output hash
table, refuses missing or newly introduced unmapped output keys, performs
Parquet/JSON round trips, records file-byte SHA-256 and creates a manifest last.
Verification rechecks the exact file set, hashes, normalized content, fixed
unverified-evidence labels and UNKNOWN overall evaluation. It rejects a
self-description that promotes provenance or removes limitations even if local
hashes were recomputed. A matching optional input bundle is independently rechecked;
its manifest hash, source-file fingerprints, origin statements and normalized
input hashes are recorded, but source files themselves are not copied.

**The output can contain source-derived prices, dates, identities and action
terms.** The caller must separately establish applicable use and redistribution
rights. A synthetic label is an unauthenticated caller assertion. Hashes do not
establish source-to-panel transformation, historical availability, security
identity, adjustment coherence, fill realism, source completeness or licensing;
they are not signatures or proof of the Python code imported at runtime.
Checks are not an adversarial filesystem snapshot. A party able to rewrite
the entire bundle and all hashes can still fabricate a self-consistent record;
these semantic checks are not authentication. Independent verification
without the original input bundle verifies only the recorded local output bytes.

The path diagnostics' `same_path_before_recorded_fees` measure adds back
recorded fees along the same executions. It is not the return of a separate
zero-fee account: a true zero-fee counterfactual may change cash, target sizing
and fills. This export does not include that account; the separate
[zero-model-cost comparison](ASOF_ZERO_FEE_COMPARISON.md) can replay and export
it as an unadmitted hypothetical. Do not describe either measure as a verified
or executable gross return.
