# Bounded native Alpha101 inputs

`alpha101_snapshots` defaults to existing 023, 024 and 060. It owns
source OHLC consistency, completed venue clocks, declared dependency support,
current cross-sectional cohort and pre-existing unit-boundary admission, not
the alpha formulas, factor acceptance, allocation or account returns.

Required formation spans are23:high20/currentclose;24:close200;
60:close10/currenthigh-low-volume. All OHLC must be positive/consistent; volume
can be observed zero, never filled for a missing observation. Existing pure
split/nonordinary boundaries anywhere in the maximum span exclude that stock
from the snapshot. Inputs retain nominal legal price/share-volume units; no
current total-return series, dividend collection or VWAP substitute is used.

Each actual decision computes through Registry on its full past prefix and
only complete-source/unit stocks. This matters for60: ranking all stocks and
masking invalid outputs afterward would still contaminate valid stocks' ranks.
Only that prefix's CURRENT row is published. Intermediate past ranks use the
current cohort and are never reused as historical predictions. The fixed495
universe, source-vintage reconstruction, strict support and known event mask
remain research assumptions, not complete source-paper universe certification.

Native formulas/helpers stay authoritative:23/24require full warmups;safe_div
adds signed1e-12 and producesUNKNOWN at exact zero;rank is average percentile,
scaleL1,ts_argmax uses latest maximum/zero-based position. That final offset is
rank-invariant for60;tie convention and zero-range handling are explicit local
choices. The textbook60uses1e-5for zero ranges;do not claim bit-exact textbook
replication or fix these conventions after seeing results.24metadata now
states the actual200-observation piecewise rule instead of a placeholder.

Original factor formulas are not complete trading strategies. Their library
decay5 is distinct from actual5-session labels, account next-open fills and
monthly reporting. Use native price labels/factor_analysis and the supported
SignalEngine/account lifecycle before claiming funded returns.

An explicit `identifiers` list can also request 013 (close/volume5), 040
(high/volume10 and current close), 053 (high/low/close10), or
`core_alpha013_exact_rank_cov`. Empty, duplicate and unsupported selections
are rejected. Omitting the selection preserves the original three outputs.
The same source, clock, current-cohort and unit-boundary rules apply before
Registry evaluation. This is a local input extension, not upstream adoption.

Legacy013 can turn floating cancellation in rolling covariance into false
outer-rank distinctions. Its unchanged outputs remain reproduction evidence.
The explicit research alias `core_alpha013_exact_rank_cov` uses twice-average
integer ranks and an exact bounded integer covariance numerator. A positive
common denominator cancels in the outer rank; incomplete/changing source
counts remain unknown. It is a numerical repair of013, not another economic
factor. New013 research should name the corrected alias explicitly rather
than claim mathematical validation of the legacy implementation.

For053 the pinned Packt notebook's executable parentheses disagree with both
its docstring and paper. Native arithmetic follows the paper's numerator with
the existing signed epsilon/zero-denominator convention, not that notebook
expression. `alpha101_volume_range_native_20261117_v1` preserves the discrepancy,
the initial36FA calls and12corrected013FA calls. All candidates fail their frozen
predictive gates; no funded strategy or accepted alpha follows these inputs.


A separate explicit opt-in selection admits001(close25),009(close6) and
046(close21). Original defaults and earlier opt-in sets are unchanged. These
are conditional-price rules: volatility-conditioned argmax rank, continuous
five-delta direction, and a twenty-session price-curvature branch.001 retains
sample return SD and the native most-recent argmax tie convention; the
zero-based offset cancels in its cross-sectional rank.046's0.25 boundary is
in nominal price units,not a normalized return threshold. Complete declared
formation observations and existing unit boundaries apply before computation.

For001 the fixed textbook executable multiplies rank by−0.5 and mutates its
close input,where the paper specifies rank minus0.5. For046 its executable
retains the condition value in a branch whose paper output is−1. Native
001/009/046 definitions follow the paper with documented helper/warmup
conventions;they are not bit-exact textbook executable replications. No
source expression or sign is selected after seeing diagnostic outcomes.

`alpha101_conditional_native_20261117_v1` completes36nativeFA calls and
independent full-source arithmetic. All three fail frozen five-session
predictive gates;39checks and old-interface parity support implementation,
not alpha acceptance. No funded accounts or actual account benches follow.


The separate explicit interaction set admits007(close67/volume20),
008(close16/open15),017(close10/volume24),021(close8/volume20),
043(close15/volume39) and101(currentOHLC). These spans include nested rolling
operations and the extra close needed by returns,not just metadata warmups.
Earlier defaults and opt-ins remain unchanged. An observed zero volume can
be valid support;zero mean-volume denominators remain unknown under the
existing safe_div contract. All source/unit/current-cohort rules still apply.

Native time-series ranks are average percentiles. The textbook raw1..n rank
convention materially changes007's ordering relative to its constant−1
fallback;this is an explicit local adapter,not exact textbook replication.
For017 outer ranks remove the constant rank scaling;043's product differs by
a constant factor160 from raw20/8ranks. Safe divisions retain signed1e-12,
including101's separate source0.001 denominator. Packt021's actual second
branch uses the wrong channel boundary;043depends on an external v global.
Native paper formulas own this batch;downloaded notebook code is not run.

`alpha101_interactions_native_20261117_v1` completes72nativeFA and65checks;
all six fail the fixed primary five-session gate.101also duplicates cached
Alpha158KMID2 with mean absolutePearson0.99999918.601057source-score cells
match independent arithmetic,which is implementation evidence,not a funded
profit or accepted alpha. No accounts/actualbench follow this rejected batch.
