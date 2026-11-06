# Paper-first factor batch, 2026-11-06

The owning workflow is HKUDS/Vibe-Trading's `factor-research` and
`strategy-dev-manager`: document reader, factor Registry, factor_analysis,
hypothesis/config/scaffold, native backtest, link, and recorded bench history.
The three new Registry modules and cash-account adapter are **local extensions**,
not an upstream-endorsed strategy or a claim that official quant always beats SPY.
The previously audited upstream reference is
`8172827ec537146920e112a9952e8e7e063e218b`; no latest-remote claim is made.

## Source extraction and fixed implementations

| Source | Paper definition and evidence | This batch |
|---|---|---|
| Bali, Cakici, Whitelaw (2011), *Maxing out: Stocks as lotteries and the cross-section of expected returns*, JFE 99, 427–446; [author PDF](https://pages.stern.nyu.edu/~rwhitela/papers/max%20jfe11.pdf), DOI 10.1016/j.jfineco.2010.08.014 | Section 2.2: maximum arithmetic daily return within the preceding calendar month; compare low/high MAX portfolios. US NYSE/Amex/Nasdaq, July 1962–December 2005. Reported low-minus-high value-weight spread exceeds 1% monthly; this is a historical paper result, not our account return. | MAX_LOW = negative MAX. Month-end observation, next-session execution; 20 highest scores, 5% per issuer. No rolling-21 approximation or MAX5 parameter search. |
| Da, Gurun, Warachka (2014), *Frog in the Pan: Continuous Information and Momentum*, RFS 27(7), 2171–2218; [author PDF](https://academicweb.nd.edu/~zda/Frog.pdf), DOI 10.1093/rfs/hhu003 | Equation (1), PDF p7: ID = sign(PRET) × (fraction negative days − fraction positive days). Twelve-month formation, most recent month skipped; zero-return days remain in denominator. Section 2: sequential PRET then ID quintiles, $5 filter, six-month momentum outcomes, 1927–2007. | At December month-end, formation is preceding December through November. FIP_CONT selects lowest ID within the top PRET quintile. FIP_PRET selects highest PRET within the identical eligible/winner pool, isolating the incremental continuity contribution. Monthly long-only adaptation, not the paper's six-month long-short portfolios. |

Original PDFs, per-page native `read_document` receipts, and complete text hashes
are bound by `source_manifest.json`. Initial whole-document responses were
truncated; each of all 68 pages was subsequently read individually without
truncation. Equation (1) was also checked against a rendered page. No third-party
strategy source code was copied: formulas were implemented locally in native
Registry modules.

## Deduplication

George–Hwang (2004) 52-week high and Novy-Marx gross profitability were already
researched in `trend_structure_combinations_20261105_v1` and
`broad_factor_inputs_20261105_v1`; neither counts as new here. The existing crypto
7-day negative maximum log-return factor has a related mechanism, with a different
market, return definition and calendar contract. FIP is adjacent to existing
path-efficiency research. Feature correlations against EQ, M12, native low
volatility 63 and path efficiency 63 are retained in `prepared.json`.

## Data and interpretation boundaries

`protocol.json` fixes two candidates before their metrics are inspected. It
inherits the previous 2022 issuer cohort and point-in-time common mask, then
requires all three paper features and each share class's known month-end nominal
close to be at least $5. It is not a full CRSP population or a Compustat
negative-book-equity screen. Adjusted-close daily changes approximate total
returns; material nonordinary corporate-action returns remain unknown, propagating
through formation windows. Data revisions, complete delistings, capacity and
independent OOS remain unverified.

All accounts use the same USD 10,000 native cash execution contract, nominal OHLC,
whole shares, settled cash, action journal and final liquidation. Standard cost:
30 bp commission, $1 minimum and 10 bp slippage; stress: 60 bp, $2, 20 bp.
Unpaid unknown cash claims receive both gross and zero valuation cases.
Dates: 2023-01-03 through 2026-09-30; 2022-12-30 is warmup only.

Native SignalEngine owns issuer grouping, ranks and targets. Preparation scripts
only supply observable features and independent expected target checks. The
verifier reconstructs wealth from recorded fills/actions; it does not generate
trades. Automatic basket benchmarks are not substitutes for the separate native
SPY/MTUM cash accounts.

The sample has been viewed previously. Passing a historical comparison would
not establish independent alpha or paper/live readiness. Failed signs, costs,
incomplete actions and all original artifacts remain recorded; there is no
post-result sign flip, issuer deletion, new parameter grid or failed-factor blend.
