# Targeted minute-bar source coverage audit

**Status: NOT_ADMITTED.** Two downloaded monthly files contain observed
minute bars, including historical examples, but do not establish permanent
security identity, complete delisting history, split/dividend conventions,
historical data vintage or account execution. This is a data-quality check,
not a factor, return or account result.

The [dataset card](https://huggingface.co/datasets/ggaddam/OHLCV-1m) describes
Finnhub-sourced minute OHLCV, with a ticker and UTC bar-start timestamp. The
pinned revision `ef1551b11d8ee3e35c7521cf36deee155b43e77d` duplicates an
earlier publisher's dataset. No redistribution or research-use license,
adjustment methodology, permanent identifiers or exhaustive delisting coverage
is specified on the inspected dataset card. The uploader's permission to
redistribute its stated upstream data is unverified; [Finnhub's terms](https://finnhub.io/terms-of-service)
and the applicable provider agreement require independent review. The raw
monthly files remain in ignored local data and are not redistributed.

The full 2005-01 file contains 20,477,055 rows, is 233,281,262 bytes, and
has SHA-256 `07dfea452f604216642f568fdcbff81f3f7f4c574bfa4c8ccc2a261e1da3bff5`.
The full 2023-03 file contains 27,576,950 rows, is 351,956,771 bytes, and
has SHA-256 `fdf67c1fe00c047b81b2c2063e35ba321509af3daa56ce014d1f5031e8bb0600`.
Each local hash matches the resolver's reported linked ETag. This proves bytes
match the pinned files, not accuracy, independent provenance or rights.

The targeted [protocol](HF_MINUTE_COVERAGE_PROTOCOL.md) was written after
inspecting the named case rows and before calculating the table below. Each
denominator is the S&P snapshot's active **source labels** on that day,
matched to minute data by exact text. Historic labels may have been renamed or
carry suffixes, so a missing match is not proof that the underlying security's
minute bars are absent. The 09:30 time is the calendar's regular session open
in New York; the count of a bar does not prove an opening auction fill.

| Date | Active labels | Any local-day bar | Exact 09:30 bar | Missing 09:30, later regular bar |
|---|---:|---:|---:|---:|
| 2005-01-03 | 500 | 275 | 149 | 126 |
| 2023-03-10 | 503 | 493 | 479 | 13 |

All exact-open bars in this targeted sample have positive finite open and
volume; none of the matched member labels has a duplicate 09:30 bar. The
[receipt](HF_MINUTE_COVERAGE_RECEIPT.json) preserves unmatched labels, sample
bars, exact timestamps and byte hashes. These dates were purposefully chosen,
and do not establish coverage for the rest of the research window.

On 2023-03-10, `SIVB` has 274 local-day premarket rows, the last at 08:35
New York, and no regular-session row. Nasdaq reported a halt at 08:35:18,
before the normal open ([Nasdaq notice](https://ir.nasdaq.com/news-releases/news-release-details/nasdaq-halts-svb-financial-group)).
The minute bar does not establish the times of individual trades within that
minute or real-time data availability. On 2005-01-03 `AAPL` has a 09:30 bar
with open 64.78 and `LEH` has its first regular bar at 09:31; the source
membership labels do not contain the exact string `LEH`, so the latter is
shown separately and never enters the S&P coverage denominator. Its 09:31
bar must not be silently treated as the opening price. The membership table
contains a distinct active label `LEHMQ-201203`; this observation alone does
not validate a mapping from that label to `LEH` in the minute file.

The first implementation accidentally restricted the five example queries to
membership labels, leaving the separately requested `LEH` example empty. The
initial protocol, implementation and receipt are retained under
`*_INITIAL_*` / `hf_minute_coverage_initial.txt`. The revised code reads
example labels separately while leaving the member denominator unchanged;
both versions yield the same overall counts for both dates. Neither version
performs any economic calculation or infers a `LEH` identity mapping.

To reproduce with the retained local files, the pinned calendar and PyArrow:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/hf_minute_coverage_audit.py /tmp/hf-minute-coverage.json
PYTHONPATH=agent python -m pytest agent/research/high_quality_factors/test_hf_minute_coverage_audit.py -q --import-mode=importlib
```

Download links for the two fixed inputs are:

- [2005-01 Parquet](https://huggingface.co/datasets/ggaddam/OHLCV-1m/resolve/ef1551b11d8ee3e35c7521cf36deee155b43e77d/data/ohlcv_2005-01.parquet)
- [2023-03 Parquet](https://huggingface.co/datasets/ggaddam/OHLCV-1m/resolve/ef1551b11d8ee3e35c7521cf36deee155b43e77d/data/ohlcv_2023-03.parquet)

The research runner continues to reject these data as an admitted account
source. Finding minute bars does not resolve the frozen diagnostic's identity
or data-semantics prerequisites.
