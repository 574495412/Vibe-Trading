# Offline semantic review of a versioned-close export

`asof_offline_reaudit.py` independently re-runs the existing conditional
auditors from the complete `export_versioned_close_run` directory. It first
verifies the recorded bytes and bindings, then reads the sealed account input,
raw-close trace and all four net/zero-fee account outputs. It checks the frozen
calendar, membership and opening-status views, reconstructs the adjusted-price
signal audit and full score panel, and recomputes order, ledger and path audits
for candidate and benchmark in both cost scenarios. It also recomputes the net
OOS evaluation and independently checks all four accounts' annual 2005–2025
and 2022–2025 OOS comparison returns against their audited NAV paths, including
the reported differences and availability. Missing inputs, changed files or source/protocol fingerprints,
different selections, or arithmetic discrepancies raise an error. A verified
local byte hash alone is not treated as an arithmetic audit.

From the repository root:

```sh
PYTHONPATH=agent python -m research.high_quality_factors.asof_offline_reaudit /path/to/versioned-close-export
```

The return status remains **UNKNOWN** even when all conditional checks finish.
The zero-fee account and comparison returns are conditionally re-audited. The result reports effective signal dates, trace coverage,
and each account's arithmetic and order conformance plus selected-signal and
order counts. Signal or order conformance can itself be unknown, including when
the underlying inputs produce no effective selections. This process does
not validate source rights, true publication times, transformation correctness,
security identity, event completeness, execution realism, omitted actions or
the historical factor's economic quality. Checksums are not signatures, and
file hashes do not prove which code was loaded at execution. External source
and independent economic evidence remain necessary before any admission.

The auditor requires the recorded run's source and protocol file fingerprints
to match the local implementation, and requires the full 2004–2025 exchange
calendar. It is not a general-purpose adapter for historical vendor files.
The export may contain licensed or sensitive source-derived material; follow
the applicable rights before storing or sharing it.
