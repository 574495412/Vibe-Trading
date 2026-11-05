# Public S&P 500 data: signal-date coverage preflight

Status: **dataset NOT_ADMITTED; candidate economic quality UNKNOWN**. This is
data coverage, not a factor calculation, portfolio replay, rank IC or return.
The scope is the downloaded 2026-10-31 [Johnbrick rolling-release package](https://github.com/Johnbrick123/sp500-data/releases/tag/data),
not the exchange-wide universe required by the frozen account protocol.

## What was checked

Using `exchange_calendars==4.13.2` XNYS sessions from 2004 through the first
sessions of 2026, the script identifies all 252 month-end signal sessions in
2005–2025 and expands the publisher's `[start,end)` membership intervals on
each signal date. It checks positive finite adjusted-close values on the
signal date and its 21- and 252-session endpoints, and separately counts
publisher-labelled no-trade observations at each point. It also inspects the
next session's open solely as **retrospective data coverage**, never to form
or filter the signal-time universe.

All three input files are SHA-256 checked against fixed expected hashes both
before reading and again before writing the output. The [JSON receipt](SP500_ADMISSION_PREFLIGHT_20261031.json)
contains their hashes, the third-party calendar version and schedule hash,
the audit script hash and runtime versions, annual counts, next-open source
counts and explicit evidence states. The script hash records the file before
and after the run; it is not proof of the code loaded into the interpreter.
Identical
hashes before and after do not prove provider accuracy, source licensing,
point-in-time availability or broker execution.

## Results

| Data-only measure | Count | Denominator |
| --- | ---: | ---: |
| Reconstructed source-label/member signal pairs | 126,559 | 252 month ends |
| Three adjusted-close endpoints positive and finite | 125,900 | 126,559 pairs (99.48%) |
| Next-session open positive and finite, observed retrospectively | 121,176 | 126,559 pairs (95.75%) |
| Publisher-labelled no-trade at signal date | 1 | 126,559 pairs |
| Publisher-labelled no-trade at next session | 1 | 126,559 pairs |

The publisher-labelled no-trade rows happen not to alter the positive-price
counts above because those particular prices already fail the numeric endpoint
or open test. The no-trade file is not known to be exhaustive. For 2005,
4,421 of 6,000 source-label/member signal pairs have a positive finite
next-session open; the rest are missing, nonpositive or nonfinite.

The **95.75% figure is not a fill rate or tradability rate**. Yahoo, CRSP and
other sources have different price bases; a positive value may be adjusted,
stale, halted, untradeable, or unavailable to a real order. Future open
availability is not used to choose securities. The denominator uses
reconstructed source labels; it is not verified permanent identity, complete
historical membership or all US common stocks.

A concrete example is the [SIVB halt case](SIVB_HALT_CASE_AUDIT.md): its
2023-03-10 source row has positive open and volume and no vendor no-trade flag,
while Nasdaq's public notice reports a halt before the regular open. This case
is a targeted check, not an estimated error rate for the dataset.

The frozen contract remains unadmitted because security-level identity and
historical publication/revision times are unverified, split and raw-open
conventions are mixed, and distribution payment times and delisting terms are
incomplete. Missing evidence is not a candidate failure or a profitable result.

## Reproduce

With pandas, NumPy, pyarrow and `exchange_calendars==4.13.2` installed and the
three pinned source files available under `data/sp500_20261031/`:

```sh
PYTHONPATH=agent python agent/research/high_quality_factors/sp500_admission_preflight.py \
  --output /tmp/sp500_admission_preflight.json
```

All numerical counts can be reproduced from the local hash-checked package;
the embedded third-party XNYS calendar is a comparison source, not proof of
individual stock trading or an official stock-specific halt record. Raw source
files stay ignored by Git; their redistribution permissions remain unresolved.
