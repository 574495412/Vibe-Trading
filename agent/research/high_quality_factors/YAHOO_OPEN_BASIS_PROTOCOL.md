# Frozen source-basis experiment: Yahoo and CMU historical opens

Frozen on 2026-11-03 before comparing any split-reconstructed opens. This is
an input quality experiment, not a factor calculation, return measurement,
account replay, tradability determination, or a data admission decision. It
tests a concrete repair candidate for the previously established mixed-basis
open prices without modifying the frozen S&P 500 data.

## Inputs and observations

Use exactly the already hashed `prices.parquet`, `membership_intervals.parquet`,
CMU `history.tar.gz`, and CMU `history_symbols.txt` from
`CMU_OPEN_COVERAGE_AUDIT.md`; require their fixed recorded hashes and the
independently compared `exchange_calendars==4.13.2` XNYS calendar. Use all 24
month-end signals in 2005–2006 and the original source-labelled membership
set on each signal date. The prospective comparison is each next session's
open, joined by exact source ticker and date only. Do not substitute or
forward-fill missing prices and do not use future price availability to
select members. No price comparison is a security-identity proof.

The source says Yahoo OHLC are split-adjusted and the CMU archive author says
prices are believed to be as traded; both are source claims, not verified
facts. For each positive Yahoo open at date d, calculate one retrospective
candidate raw open: `open * product(stock_splits)` over the same *unchanged*
source label's nonzero split ratios strictly after d, through the downloaded
price table's end. A ratio must be finite and strictly positive; missing
event rows must never be inferred to mean complete action history. The split
date itself is excluded because the split-adjusted open on that date should
already reflect the split. Report the before and after candidate agreement
with a same-label CMU positive open using a fixed tolerance of either 1% or
$0.01. Stratify by source, year and whether any later split was present;
separately retain no split, missing source/open, missing CMU, invalid ratio,
and out-of-range cases. Do not pick a more favorable subset or tune tolerance
after results. All years and failures remain in the receipt.

The candidate undo adjustment depends on later event records because the
downloaded vendor series itself is retrospectively adjusted. It is only a
reconstruction of a putative historical price level, not a signal input or
an assertion that these events or the series were contemporaneously known.
Do not treat a positive candidate as a fill or splice the datasets. The
candidate is not admitted to the research runner, even if comparisons agree:
this cannot establish event completeness, event date/time or factor vintage,
source identity, halts, valid orders, cash settlement, or data-use rights.

The full deterministic receipt must contain input hashes, the 24 signal and
next-session dates, relevant number of compared rows, before/after counts,
non-Yahoo source counts, outlier examples and limits. Preserve aggregate
counts and examples when data disagree. A positive comparison is only an
agreement with a small, potentially survivor-biased 2007 archive; the 2006
year's final next-open falls outside its coverage.
