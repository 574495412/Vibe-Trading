# High-quality factor research: frozen first candidate

Status: **research engineering only; economic quality unknown**. This is a
single-candidate protocol, frozen on 2026-11-02 before inspecting its economic
results. Neither an IC category nor the tests in this branch establish a
profitable strategy. Real orders and deployment are outside this protocol.

The [2026-11-04 public data supplement](public_backfill_20261104/README.md)
records new GitHub/direct-download packages, a complete missing-input inventory,
source price candidates and corporate-action evidence. It preserves the original
inputs and keeps source coverage separate from admission to the frozen account.

## Objective and source selection

Develop a reproducible, causally evaluated factor with an auditable path from
source definition to costed account evidence. The first hypothesis is that US
stocks with higher past 12-minus-1-month returns have higher subsequent returns
than the eligible universe. Higher is better; no direction flip or parameter
retuning is permitted after results are observed. The candidate is a frozen
research proxy inspired by the existing `academic_carhart_mom`, not an exact
copy. The original implementation adds `1e-12` to its division denominator;
the research formula below does not, and also applies explicit current-price
and point-in-time eligibility checks. Very small prices can therefore produce
different rankings. The existing project code remains unchanged.

Its signal at close of trading day `t` is the cross-sectional sample z-score
of `adjusted_close[t-21] / adjusted_close[t-252] - 1`. It is a stock-level
ranking proxy, not the published Carhart or French factor return. The
[French daily momentum construction](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_mom_factor_daily.html)
uses six size/momentum portfolios, NYSE breakpoints and value weighting; a
price-only z-score cannot reproduce that portfolio. The skipped month is a
fixed trading-bar approximation, not a calendar-month replication.
The [Carhart paper](https://doi.org/10.1111/j.1540-6261.1997.tb03808.x)
likewise describes a winner-minus-loser portfolio, rather than this
stock-level z-score or the long-only account below.

The [Qlib Alpha158 source, pinned to a7d5a9b500de5df053e32abf00f6a679546636eb](https://github.com/microsoft/qlib/blob/a7d5a9b500de5df053e32abf00f6a679546636eb/qlib/contrib/data/loader.py)
is a useful library of precisely specified features, not proof that an
individual feature is profitable. [AQR QMJ](https://www.aqr.com/Insights/Datasets/Quality-Minus-Junk-Factors-Daily)
requires point-in-time fundamental information; it is not implemented by
renaming a price proxy. A [Qlib YouTube demonstration](https://www.youtube.com/watch?t=6s&v=X4DK2QZKaKY)
was discovered but its contents were not accessible for verification. TikTok
search was access-limited; social posts are leads, not performance evidence.

## Frozen evaluation contract

* Market: US common stocks, long-only, USD cash account, no leverage or shorts.
  Use a point-in-time exchange universe with permanent security IDs, historical
  membership, delistings, corporate actions and publication/availability
  timestamps. Selection uses information available at the signal close only.
* History: warm-up from 2004; training signals 2005-01-01 through 2017-12-31;
  validation 2018-01-01 through 2021-12-31; untouched OOS 2022-01-01 through
  2025-12-31. Purge any training/validation outcome whose realization crosses
  its period end. Preserve all periods, including poor ones. No dataset has
  been accepted or economically evaluated under this contract yet.
* Form signals on the last trading day of each month after close. Eligible
  securities have valid positive current and endpoint prices, and are members
  of the point-in-time universe at signal time. Do not use future return
  availability to decide eligibility. Rank descending; ties are resolved by
  permanent ID. Equal-weight the top 10% (round down; minimum one), without
  borrowing. If fewer than two securities have valid returns or their
  cross-sectional variance is zero, the signal is undefined: submit no new
  orders and retain existing holdings and cash. Insufficient or missing data
  are recorded, not silently filled; unknown membership is excluded and
  recorded as unknown, not treated as proven non-membership.
* Submit a day order for the next session's open, with unadjusted tradable
  prices and corporate actions accounted for separately. An order without a
  valid executable bar remains unfilled and expires; it is not carried forward.
  Determine requested shares from signal-close NAV and prices before seeing
  next-session prices; execute sells first and proportionally scale executable
  buys when the available cash, including fees, is insufficient.
  In the limited research replay, a split or cash delisting on execution day
  cancels the affected security's pending order. Dividends and delisting
  proceeds are receivables on the event date. Cash is spendable at the open
  only if its separately evidenced availability time is no later than that
  open; cash arriving during the session is recorded after open orders and
  before the close. After-close payments are recorded at the next open.
  Record orders, partial/unfilled orders, cash,
  positions, distributions, splits, delisting outcomes and daily marked NAV.
  Opening cash is USD 1,000,000; fractional shares are permitted as a research
  execution assumption. A positive position is marked even if its share count
  is very small, and a nonzero requested quantity is recorded; an unfilled
  order is never classified as filled solely because its quantity is small.
  Charge 10 basis points per executed notional
  per side as a fixed research assumption including commission and slippage;
  it is not a quote from a broker. Do not retroactively add back costs.
* Compare with an equal-weight portfolio of the same eligible universe,
  rebalanced on the same dates under the same cash, fill and cost rules.
  Report both account NAV series, gross and net returns, turnover, fees,
  drawdown, yearly performance, exposures, unfilled trades and coverage.
  Overlapping forward-return labels are diagnostics, never account returns.
* Minimum research gate: complete, independently reconstructed ledger; no
  lookahead or unexplained corporate-action discrepancies; positive OOS net
  excess return versus the stated benchmark; OOS maximum drawdown no worse
  than 35%; and positive net excess return in at least three of the four OOS
  calendar years. Failure of any gate rejects this frozen candidate. Missing
  or unverifiable inputs make the gate **unknown**, not passed or failed.
  These are research thresholds, not a guarantee of future returns.
* Record every tested hypothesis, parameter, dataset version and result;
  control for multiple testing across the actual attempted family before
  interpreting significance. This first candidate cannot be rescued by
  changing dates, signs, selection fraction or costs after viewing results.

## Implementation and evidence gates

1. Verify formula, input validity and prefix causality using deterministic
   fixtures and the factor zoo's purity/lookahead tests.
2. Purge split leakage in the independent research path: training label end
   must be at or before the cutoff; test signal dates must be strictly later.
   The existing strict bench remains unchanged and can include training labels
   that cross the cutoff. It is a close-to-close **prediction diagnostic**,
   not an executable account; random shuffles do not correct for multiple
   hypothesis testing, and selecting by full-sample scores compromises OOS.
3. Before an economic run, record immutable dataset URI/version/hash, schema,
   observed date range, security mapping, membership, delisting coverage,
   corporate-action treatment, calendar and data quality audit. The existing
   current-constituent S&P 500 loader is not sufficient for this gate.
4. Implement and independently audit the actual next-open cash account and
   frozen benchmark against the contract above, then run the fixed splits.
   Preserve receipts for passed, failed and unavailable checks.
5. Only after a successful historical account and independent review consider
   separate capacity, paper-forward and operational gates. Historical results
   do not establish paper or live readiness.

**Current blockers:** a suitable point-in-time, delisting-inclusive dataset and
the contract-specific complete account replay have not been verified. The
limited replay supports restricted fixed-ratio cash-plus-stock and stock-only
mergers and a restricted stock distribution without due-bill transfers, but
not taxes, withholding, elections, cash-in-lieu or other unmodelled
actions. The factor and evaluator tests exercise implementation, not
economic performance.

## Running the offline checks

The [direct requirements](requirements-research.txt) and the
[resolved environment snapshot](requirements-research-resolved.txt) record
the packages used with CPython 3.11.14 on macOS arm64. The latter pins
transitive versions but has no distribution hashes and is not a portable lock.
With a fresh virtual environment and the resolved snapshot installed, from the
repository root run:

```sh
PYTHONPATH=agent PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest agent/research/high_quality_factors -q --import-mode=importlib
PYTHONPATH=agent python agent/research/high_quality_factors/synthetic_multiasset_stress.py
```

`momentum_252_21` accepts an aligned point-in-time membership mask; without
one, its output is only a price diagnostic. `purged_forward_split` requires the
complete price-bar calendar used by the labels, not a sparse IC index. It
partitions timestamps only: callers must separately verify individual prices,
membership and sufficient observations. Cutoffs are exact timestamps: use the
correct exchange-session close with matching timezone, or normalize all labels
and cutoffs consistently to session dates. A bare date is not an inclusive
end-of-day instruction. These standalone modules have not been
registered in the default project factor zoo or connected to trading. A
separate [external zoo adapter](REGISTRY_ZOO_ADAPTER.md) allows the existing
project registry to load this research factor explicitly without modifying
the default zoo.

The separate [version-aware factor prototype](ASOF_MOMENTUM.md) selects price
observations as of each signal time and retains revision, missing and conflict
reasons. Its separate [account fixture](ASOF_RESEARCH_RUNNER.md) and
[versioned input bundle](ASOF_INPUT_BUNDLE.md) retain the frozen account rules
and UNKNOWN evidence status. They cannot establish the provenance or
completeness of a historical revision stream. Its optional [account export](ASOF_ACCOUNT_EXPORT.md)
saves full descriptive ledgers and audits for local verification.
The separate [zero-model-cost comparison](ASOF_ZERO_FEE_COMPARISON.md) replays
candidate and benchmark accounts independently; it is a hypothetical gross
diagnostic and does not alter the frozen 10bp net evaluation gate.

`membership.py` converts explicitly timestamped membership to an as-of-close
mask and retains distinct reasons for unknown, unavailable and nonmember
records. Timezone-aware timestamp columns use a vectorized comparison; object
columns retain strict scalar validation. It cannot establish source completeness or validate the correctness
of timestamps. In particular, verify close timestamps against an independent
exchange calendar, including early closes, and ensure each `known_at` is the
publication time of that exact data vintage, not of an overwritten version.
`cash_replay.py` accepts that mask and supports splits, cash dividends,
cash-only delistings, [restricted fixed-ratio mergers](STOCK_MERGER_MODEL.md) and the
[restricted stock distribution model](STOCK_SPINOFF_MODEL.md), under an
explicit caller declaration of complete event coverage. It cannot verify
that declaration. Undelivered shares are marked as receivables and cannot be
sold; unsupported or ambiguous events fail closed. Event runs
require explicit timezone-aware session opens and closes, announcement times
known by the event open, actual cash-availability timestamps and, for a merger,
actual stock-availability timestamps. It assumes unlimited opening liquidity,
fractional shares and no cash interest; its results do not prove real fills.

`tradability.py` independently masks the next-open execution price unless an
aligned status is explicitly allowed and known by the opening time. Blocked,
unknown, late and invalid-price cases retain distinct reasons. This mask is
applied only to execution, not to the previous close's signal or order target.
The status is caller-supplied: it is not proof that the underlying halt feed,
publication time, market liquidity or fill is correct. Open status does not
establish a valid close or a fresh mark; the current replay cannot prove that
a positive close is not stale. Both coverage and mark freshness remain unknown.

`ledger_audit.py` independently reconstructs reported cash, receivables,
positions and NAV from event and order rows. It cannot establish that the rows
include every required event or that the source and fills are realistic.
`strategy_audit.py` separately reconstructs monthly scores, selections,
requested orders, fills and fees from the supplied prices, membership and
action records. It reports no effective signal as unknown, rather than a tested
pass. It still relies on independently checked calendars, ledger arithmetic
and complete source data; it does not prove their provenance or completeness.
`evaluation.py` computes the fixed OOS gate from continuous aligned account
ledgers; `numeric_status` describes the arithmetic criteria only. Unverified
caller assertions are retained as reasons but cannot establish an overall PASS
or FAIL; a numeric FAIL remains visible as a separate arithmetic result. Neither
component alone establishes economic quality.
The small [public-event sample audit](PUBLIC_SAMPLE_EVENT_AUDIT.md) validates
specific source semantics; it is too short and narrow for the factor gate.

`research_runner.py` connects the fixed monthly signals, point-in-time mask,
continuous candidate and benchmark accounts, calendar checks, arithmetic and
strategy reconstruction, and numerical evaluation. Its `run_research_fixture` entry
point requires explicit `trade_status` and `trade_status_known_at` panels, is
for synthetic or unadmitted inputs and returns UNKNOWN as the overall
evidence status. The [input bundle](INPUT_BUNDLE.md) adds a local, byte-bound
file format and fresh-process fixture entry point. Its source and synthetic
declarations are not independently authenticated; the input-to-source
transformation, data rights, vintage and completeness remain unverified.
Only caller-declared synthetic bundles can be run through that entry point.
It cannot admit a real dataset or establish economic results.
`summarize_research_run` builds a JSON-safe, mutation-checked receipt;
`safe_run_research_fixture` returns a JSON-safe UNKNOWN receipt even when the
run fails. Callers must persist either receipt themselves. Hashes bind the
normalized in-memory content and recorded files, not the authenticity,
historical availability, completeness or licensing of a source. Input hashes
recorded after a failure cannot prove what a failed calculation consumed.

`calendar_check.py` compares timezone-aware open and close instants against
`exchange_calendars==4.13.2` for an explicitly supplied window and records a
schedule hash. This optional dependency must be installed separately for those
checks; absence or a different version prevents calendar verification. Its
third-party schedule is not itself official exchange confirmation and does not
prove a stock traded or a dataset was available at the stated time.
`provenance.py` creates and verifies SHA-256 receipts for local input files;
hashes establish byte identity, not rights, completeness or data validity.

The separately downloaded [S&P 500 data audit](SP500_ROLLING_DATA_AUDIT_20261031.md)
identifies material execution-price and security-identity limitations. The
[SIVB halt case](SIVB_HALT_CASE_AUDIT.md) shows why a positive vendor row and
absent no-trade flag cannot alone establish an executable open; the
[CMU archive comparison](CMU_OPEN_COVERAGE_AUDIT.md) records limited missing-open
overlap without splicing the sources. The [SEC identity leads](SEC_IDENTITY_LEADS_AUDIT.md)
retain source conflicts without promoting exact-label matches into identities.
The [source event spot checks](SOURCE_IDENTITY_CASES.md) illustrate renamed and
delisted symbols without inferring a price join. The
[cross-source membership comparison](CROSS_SOURCE_MEMBERSHIP_AUDIT.md) retains
unmatched labels and does not assume the two sources are independent. The
[monthly data preflight](SP500_ADMISSION_PREFLIGHT_20261031.md) measures input
coverage without using future prices for signal selection, and the
[identity-sample audit](IDENTITY_SAMPLE_AUDIT.md) records a small external
sample's overlap without treating same-name labels as security identity. The
[French daily MOM reference](FRENCH_REFERENCE_RESULTS.md) is an independently
reproducible publisher-aggregate arithmetic check; it is not a backtest of
this candidate or the frozen account. The separately frozen
[S&P signal diagnostic](SP500_DIAGNOSTIC_PROTOCOL.md) has not been run because
the package has not established unambiguous historical security identities.
The diagnostic's final input session is returned as `unverified_tail` when the
next session is absent; it is not silently counted as a month end. Its caller
must verify the whole session calendar and explicitly resolve that tail before
claiming a complete period.

The [OpenSourceAP stock-level reference audit](open_source_ap_audit/README.md)
documents a downloaded, fixed-version PERMNO/month/Mom12m projection. The
publisher's monthly formula and missing-value treatment differ from this
candidate, and the projection does not supply the prices or security mapping
needed for this account. The separate
[publisher portfolio reference](OPEN_SOURCE_AP_PORTFOLIO_RESULTS.md) checks
arithmetic consistency of the published aggregate series; it does not
replicate the constituent portfolio or this account. The
[published momentum comparison](MOMENTUM_PUBLISHER_COMPARISON_RESULTS.md)
contrasts two differently constructed long-short aggregates, not two
independent account results. The [French long-only reference](FRENCH_LONG_ONLY_REFERENCE_RESULTS.md)
compares a published winner group with a group-weighted comparator, not the
frozen account benchmark. The
[PERMNO return source audit](PERMNO_RETURN_SOURCE_AUDIT.md) records why the
other inspected downloadable sources did not supply an admitted matching
stock-return panel. A [SEC filing snapshot audit](SEC_FORM345_IDENTITY_SNAPSHOT.md)
provides limited issuer-level identity leads, not a verified security master.
The [longitudinal issuer-observation audit](sec_ownership_longitudinal/README.md)
documents 2006–2025 coverage and conflicts; its first year has incomplete
lookback and its matches cannot establish security identity. The
[historical open-basis audit](YAHOO_OPEN_BASIS_AUDIT.md) compares a
retrospective source-basis reconstruction with a separate archive and retains
disagreements; its candidates are not admitted as executable prices. The
[AXP/AMP price case](AXP_AMP_PRICE_CASE.md) uses an issuer document published
after the event to show why a price adjustment must not be treated as a share
entitlement or counted twice. The
[minute-data coverage audit](HF_MINUTE_COVERAGE_AUDIT.md) records two-date
source-label checks without treating minute bars as proof of execution. A
[2005 next-open supplement](HF_2005_OPEN_SUPPLEMENT.md) checks all 12 fixed
signal dates and retains the original daily-price gaps and label uncertainty.
The subsequent [2005 label diagnosis](HF_2005_LABEL_DIAGNOSTIC_RESULTS.md)
identifies text-format leads, not verified security mappings; the
[DoltHub gap audit](DOLTHUB_OPEN_GAPS_AUDIT.md) similarly retains exact and
post-hoc suffix-only results separately. The [HF/CMU candidate comparison](HF_CMU_CANDIDATE_RESULTS.md)
compares prices only within the previously selected leads; agreement does not
establish identity or execution. The [Layline 2005 issuer audit](LAYLINE_2005_ISSUER_RESULTS.md)
records its strict result, post-hoc sensitivities and their intersections
with those price comparisons without promoting issuer observations to
security-level identities.
The [distinct-candidate and conflict audit](CANDIDATE_2005_DISTINCT_RESULTS.md)
counts labels separately from label-month observations and retains cross-month
issuer conflicts. The [BUD identity lead](FORMAL_SECURITY_IDENTITY_BUD_LEAD.md)
documents historical identifiers without claiming continuity to a vendor price
series. The [Nasdaq snapshot audit](NASDAQ_20050809_BLOCKED.md) records an
unavailable original PDF and does not report an unperformed full comparison.
The [FINSABER 2005 gap diagnostic](FINSABER_2005_GAP_RESULTS.md) retains a
separate exact-text coverage check; positive observations are not security
identity or executable-fill evidence.
The [S&P source projection](SP500_SOURCE_PROJECTION.md) independently checks
that the 2026-10-31 snapshot's eleven source columns survived a local,
row-preserving transformation. Its output remains unadmitted.
The [SEC 2005 settlement-record comparison](SEC_FTD_2005_IDENTITY_RESULTS.md)
is a post-hoc sparse identity lead, not evidence of a complete universe,
contemporaneous availability or executable prices.
The [Sharadar third-party pipeline source audit](SHARADAR_PIPELINE_SOURCE_AUDIT.md)
records its authentication requirement and a synthetic example of its
future-dependent historical filtering. It does not evaluate the upstream
vendor's raw data.
The [QuantConnect data lead](QUANTCONNECT_CLOUD_DATA_LEAD.md) distinguishes
the provider's cloud access and local licensing; its data have not been
obtained or admitted by this research.
The [halt-history audit](HALT_HISTORY_QA.md) describes
a separate historical archive whose records do not establish contemporaneous
availability or complete tradability.

The [account path diagnostics and export](ACCOUNT_PATH_DIAGNOSTICS.md) report
turnover, exposure, recorded-fee contributions and coverage for a supplied
replay and can explicitly export its account outputs to a new directory.
They do not admit source data or establish economic performance.
