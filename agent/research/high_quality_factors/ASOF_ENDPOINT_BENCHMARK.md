# As-of endpoint indexing: bounded synthetic comparison

This is a single-process-per-component engineering comparison, **not** a
full-US capacity test or evidence of factor profitability. The input is
invented; no downloaded market records were used.

The frozen 2004–2026 XNYS calendar has 5,536 sessions and 252 signal dates.
Their 756 current/recent/old endpoint roles refer to 532 distinct price dates.
This fixture uses 20 IDs and 111,804 version rows: 110,720 initial prices,
1,016 later revisions and 68 simultaneous conflicting revisions. The required
price dates include 10,743 of those rows. Both implementations first validate
the **whole** input; only grouping into Python objects is restricted to those
dates. Every version on a retained date remains available for its appropriate
signal-time cutoff, including future revisions, missing values and conflicts.

| Component | Before seconds | After seconds | Before peak RSS | After peak RSS |
|---|---:|---:|---:|---:|
| Factor | 0.793 | 0.378 | 240,648,192 bytes | 154,468,352 bytes |
| Independent signal audit | 0.819 | 0.510 | 220,053,504 bytes | 155,795,456 bytes |

Each value is **one observation**, collected in a separate fresh process on
macOS arm64 with Python 3.11.14, pandas 2.3.3, NumPy 2.4.6, PyArrow 26.0.0 and
exchange_calendars 4.13.2. RSS is the process high-water mark and includes the
interpreter, libraries and input; it is not solely the index. Timings exclude
fixture loading and output rehashing, and may vary with machine activity. The
pre-change source was not separately snapshotted, so these before measurements
are historical session observations, not a claim of a currently reproducible
old-code run. Twenty IDs and in-memory input do not demonstrate capacity for
the full market; tracing, input hashing, panels and input loading retain their
own memory and runtime costs.

The normalized input hash was
`56afdda62a33141efc657658742b9ab0bab873552ecf02d9a5acb676ecf1343b`.
Scores, reasons and the full trace matched the frozen pre-change outputs:

* Scores: `0a3c7eadd8b4116dda29b8f0e5f7314073c2449195436c4ae5adfdbba27df1cb`.
* Reasons: `e906bac10863dcdbdadf88ace8faa3d489888f9fd0272b61c0ee01c3ac61da20`.
* Trace: `6cc939af0623cfaff06bf93fc9818dd42191718dba43b4f03b1f42621caab48e`.
* Independent audit receipt: `796c8f3bf7c6b62f9e13586c2957b014ad614ea6683aa4b45d8d7624b53a1612`.

At the time of the measurements, the factor and independent audit file
SHA-256 values were respectively
`5df0c67ad4e98cdf741a7ccfd1597d03f80541adb2814000517435b5b2f11d02` and
`cf0e7385415f6c6770b8c1b1bb3c7de8b12c51bff1b142f82ce88e5738f41196`.
The factor's later documentation-only clarification changed its current hash
to `468366b2ffcd33185ca282d2a4cb8671db4cf306b507973cfd6bc6a9dc21244d`;
the two versions were not separately benchmarked.
The benchmark script SHA-256 is
`3103c1208ffe8ec56522f403c7eda9d0b41934c32dfe9d3b039bfc6ca9458a9a`.

To recreate the synthetic fixture and rerun the current implementation from
the repository root, choose a new directory and run:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/benchmark_asof_endpoints.py prepare /tmp/new-asof-fixture
PYTHONPATH=agent python agent/research/high_quality_factors/benchmark_asof_endpoints.py factor /tmp/new-asof-fixture
PYTHONPATH=agent python agent/research/high_quality_factors/benchmark_asof_endpoints.py audit /tmp/new-asof-fixture
```

Compare the `prepare` hashes to the fixed hashes above before interpreting a
new measurement. The script checks its saved fixture hashes and compares the
component output against the fixture in each process. Dedicated tests retain
global validation for malformed non-endpoint rows, future revisions,
withdrawals, simultaneous conflicts and a price date shared across signals.
