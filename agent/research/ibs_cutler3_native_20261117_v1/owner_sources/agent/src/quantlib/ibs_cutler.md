# Pagonidis IBS / Cutler RSI(3), local interpretation A

`ibs_cutler_inputs(ohlc, price, blocked)` independently implements the daily
signal arithmetic only. It does not rank stocks, allocate holdings, generate
fills, or compute account returns. Native SignalEngine/backtest/bench evidence
is required for economic conclusions.

The primary method is Alexander Soffronow Pagonidis, [The IBS Effect: Mean
Reversion in Equity ETFs](https://www.naaim.org/wp-content/uploads/2014/04/00V_Alexander_Pagonidis_The-IBS-Effect-Mean-Reversion-in-Equity-ETFs-1.pdf).
The [publisher's catalogue](https://www.naaim.org/wp-content/uploads/2021/08/USE_ALL-founders-award-paper-list_2009-2021.pdf)
lists it as the 2014 entry 2014-00V. The hosted 27-page PDF has no explicit
publication date on its title page. Its data section on printed page 2 gives
the end date literally as `5/12/2013`; no locale-dependent date interpretation
is required by this implementation. Read-only capture on 2026-11-17 returned
426125 bytes, SHA256
`87089e97997b470d069c7e4514473ba3ec413abb7267716c1dd0172c5ab87ed3`,
HTTP Last-Modified `Tue, 29 Apr 2014 05:20:14 GMT`. That header is server
metadata, not proof of the initial publication date or original first-seen bytes.

Printed page 3 (PDF index 2) defines IBS as `(close-low)/(high-low)`.
Printed page 6 (PDF index 5), **IBS as Filter**, defines Cutler RSI using
three-day simple averages of positive and negative close differences; this is
neither Wilder RSI nor the prior Connors source EMA-RSI(2). If summed negative
differences are zero, RSI is 100, including three unchanged differences.
The long-only RSI rule enters below 10 and maintains exposure at or below 40.
Its additional IBS condition is at or below 0.5. The original evaluates the
completed daily bar and trades near that same closing auction (printed pages
6-7); its return evidence concerns US-listed equity ETFs and close-to-close
returns. Table 15 is on printed page 23 (PDF index 22).

The paper gives prose rather than executable state code. Before any economic
result, local interpretation **A** fixes an independent RSI latch: RSI below
10 sets it to 1; RSI above 40 sets it to 0; the inclusive interval [10,40]
retains it. It starts unknown until one of those strict boundaries resolves
the state. Daily eligible exposure is `latch == 1 and IBS <= 0.5`; high IBS
can remove exposure and later low IBS can restore it while the RSI latch
remains 1. IBS does not reset the RSI latch. This is an explicit interpretation
of the paper's separate RSI-return filtering, not an assertion that executable
source code disambiguates all possible readings. No alternate state reading
or changed thresholds may rescue this frozen experiment after results.

All panels must share complete, ordered, unique, naive-midnight XNYS session
and instrument axes. `price` is the already admitted causal continuous-unit
close; nominal OHLC is scaled by `price/nominal_close`. RSI uses that causal
close, while same-day IBS is invariant to the positive scale and is evaluated
in nominal units to avoid extra floating-point threshold error. The function
does not infer adjustments or authenticate the supplied price provenance.
Missing, nonfinite, nonpositive, inconsistent OHLC or a known blocked row
clears both RSI history and latch; the row is excluded. Four following valid
consecutive closes are needed to calculate the next three-delta RSI. A valid
zero-range bar still supplies a close and can change the RSI latch, but its
IBS and active exposure remain unknown. No denominator epsilon or zero-range
imputation is used. `known` requires valid input and finite RSI/IBS/latch;
`latch` and `active` preserve unknown as NaN rather than silently returning 0.

For an explicit implementation comparison, QuantConnect/Lean is pinned at
[`ebaf128758c128ff72ed1a58993ee787b7a3b63a`](https://github.com/QuantConnect/Lean/tree/ebaf128758c128ff72ed1a58993ee787b7a3b63a),
with [InternalBarStrength.cs](https://github.com/QuantConnect/Lean/blob/ebaf128758c128ff72ed1a58993ee787b7a3b63a/Indicators/InternalBarStrength.cs#L54-L63)
and [Apache-2.0 license](https://github.com/QuantConnect/Lean/blob/ebaf128758c128ff72ed1a58993ee787b7a3b63a/LICENSE).
Indicator blob is `7be248dd2617eac9c7cf9a74801e506a46a8bbd9`, SHA256
`5d91f2f8de34f2dfa62b4a84666bd3bee4b1a38422ec025668504664024e3fd0`.
Lean returns 0.5 when high equals low; this local paper method retains UNKNOWN
because the paper's ratio is undefined there. Lean is a referenced indicator
implementation, not the owner of the combined RSI/IBS strategy. Its license
does not relicense the paper, and no paper text or third-party code is vendored.

The associated local US495 / USD10000 / unlevered whole-share cash experiment
uses next-session open execution, at most ten holdings and the frozen existing
monthly-baseline priority. These stock selection, capacity, account and timing
choices are local adaptations. Next-open execution omits part of the source's
overnight opportunity and cannot be called a paper ETF reproduction. Original
fees, full window and stress contract must remain fixed; source narrative
returns do not establish local predictive validity or funded performance.
