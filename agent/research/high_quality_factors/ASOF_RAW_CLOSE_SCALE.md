# Raw-close version selection: bounded synthetic scaling check

Status: **synthetic component benchmark only; full-market capacity UNKNOWN**.
The selector and separately reconstructed auditor avoid one pandas object or
Python list per input cell. Both still materialize the complete daily-by-ID
grid, trace and intermediate tables in memory. No claim is made that the full
US universe, the complete account runner or its exports fit in local memory.

On 2026-11-03, on this 16 GiB macOS arm64 machine with CPython 3.11.14, a
single run of 100 business dates × 100 synthetic IDs, one on-time positive
version per cell, produced the following component timings:

| Implementation | Selector | Audit | Process peak RSS |
| --- | ---: | ---: | ---: |
| Previous scalar implementation | 1.624 s | 0.588 s | 144,867,328 bytes |
| Batch implementation | 0.009 s | 0.013 s | 102,088,704 bytes |

These are single-run elapsed wall times; processes include interpreter and
input setup. Old source SHA-256 was
`52a8a02b590a7d4e7f9cf9ca664a037551a9aafbab582bc8d483629ed39c75a9`;
it is not included as a maintained alternative implementation. Current
selector SHA-256 at measurement was
`6243753dceaea751f7620a4420d77f936a24dba5314c948ac44286d869722cd9`.
Observed speed is environment-dependent; these values are not a performance
guarantee or an extrapolation to a real source.

A separate 500-date × 1,000-ID dense grid with the same simple version shape
used 0.281 s for selection, 0.468 s for audit and 379,469,824 bytes peak RSS.
It does not model missing prices, conflicting versions, corporate actions,
account state, exports or the number of IDs in a delisting-inclusive universe.
The business-day calendar is solely a selector input, not a validated exchange
calendar. The code below reproduces the shape and measurement method; timings
and memory depend on the system and active workload.

```sh
PYTHONPATH=agent /usr/bin/time -l python - <<'PY'
import time
import pandas as pd
from research.high_quality_factors.asof_raw_close import select_raw_close_asof, audit_raw_close_asof
calendar = pd.date_range('2019-01-02 16:00', periods=500, freq='B', tz='America/New_York')
ids = pd.Index([f'ID{i:04}' for i in range(1000)])
grid = pd.MultiIndex.from_product([calendar, ids], names=['price_date', 'id']).to_frame(index=False)
versions = grid.assign(known_at=grid.price_date, revision_id='v1', state='value', raw_close=100.)
t0 = time.perf_counter()
result = select_raw_close_asof(versions, calendar, ids)
t1 = time.perf_counter()
audit = audit_raw_close_asof(versions, calendar, ids, result)
t2 = time.perf_counter()
print({'sessions': len(calendar), 'ids': len(ids), 'cells': len(grid),
       'selector_seconds': round(t1-t0, 3), 'audit_seconds': round(t2-t1, 3),
       'audited_cells': audit['cells_checked']})
PY
```

The local regression tests compare the batch result against an independently
written scalar reference across randomized missing, withdrawn, late, bad and
same-time-conflicting versions, including different time zones and an early
close. The close audit also rejects modified trace and panel values. Extreme
positive values not representable as finite, positive float64 now fail closed;
the wide-floating-range test is skipped on this machine because its
`longdouble` range is not wider than float64. None of these synthetic checks
verifies source availability, the research factor's economic performance,
actual fills, a whole-market replay or production readiness.
