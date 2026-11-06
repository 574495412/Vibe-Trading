"""Source screening, before any new local account-return calculations."""

from datetime import datetime, timezone
from pathlib import Path
import json
from capture_sources import HERE, sha, save

M = json.loads((HERE / "source_manifest.json").read_text())
repos = {r["repo"]: r for r in M if "repo" in r}
selection = json.loads((HERE / "selection_sources.json").read_text())
repos[selection["additional_repo"]["repo"]] = selection["additional_repo"]
old = HERE.parent / "multisource_factor_rd_20261106_v1"
for r in json.loads((old / "github_sources.json").read_text()):
    repos[r["repo"]] = r
repos["kernc/backtesting.py"] = json.loads((HERE / "kernc_source.json").read_text())

rows = []


def add(
    id,
    title,
    author,
    categories,
    url,
    universe,
    entry,
    exit,
    sizing,
    risk,
    data,
    status,
    reason,
    scope,
    repo=None,
    files=(),
    differences=(),
):
    source_files = []
    for file in files:
        p = Path(file)
        if not p.is_absolute():
            p = HERE / p
        source_files.append({"path": str(p), "sha256": sha(p)})
    r = dict(
        id=id,
        title=title,
        author=author,
        categories=categories,
        url=url,
        universe=universe,
        entry_rules=entry,
        exit_rules=exit,
        position_sizing=sizing,
        risk_management=risk,
        data_required=data,
        screen_status=status,
        reason=reason,
        actual_read_scope=scope,
        source_files=source_files,
        differences=list(differences),
        local_economic_result_viewed=False,
        independent_oos=False,
        production_eligible=False,
    )
    if repo:
        r.update(
            repo=repo,
            commit=repos[repo]["commit"],
            version_url=f"https://github.com/{repo}/tree/{repos[repo]['commit']}",
        )
    rows.append(r)


add(
    "faber_timing",
    "A Quantitative Approach to Tactical Asset Allocation: 10-month timing",
    "Meb Faber",
    ["paper", "creator_article"],
    "https://mebfaber.com/timing-model/",
    "S&P 500 total-return index; separate GTAA extension has five asset-class indices",
    "At month end, buy when total-return index exceeds its 10-month mean.",
    "At month end, move sleeve to cash when below its 10-month mean; equality not specified.",
    "Single-index example: 100% risk or cash. GTAA: five independent 20% sleeves.",
    "Long/cash trend filter; no price stop; paper also discusses separate leveraged extensions, excluded here.",
    ["monthly total returns", "90-day Treasury bill return", "GFD long history"],
    "SOURCE_READY_ACCOUNT_ADAPTATION_REQUIRED",
    "Complete monthly strategy. Exact GFD historical replication unavailable; ETF, next-open execution and idle-cash yield differences must be explicit.",
    "Native reader extracted all 70 pages; method pp15,21-22,29 and FAQ inspected. Figures are not used as numerical evidence.",
    files=["sources/faber.pdf", "sources/faber.txt", "sources/faber_faq.html"],
    differences=[
        "Original uses signal-day closing fills, T-bill cash returns, no taxes/fees/slippage. Tradable cash-account implementation must disclose these differences.",
        "The author calls this an illustrative model and says client funds do not use these exact parameters.",
    ],
)

add(
    "antonacci_gem",
    "Global Equities Momentum",
    "Gary Antonacci",
    ["author_research"],
    "https://www.optimalmomentum.com/global-equities-momentum/",
    "S&P 500, MSCI ACWI ex-US, US aggregate bonds; Treasury bills absolute-momentum reference",
    "Relative and absolute momentum; monthly reevaluation. Full decision ordering/lookback not disclosed on this captured page.",
    "Switch assets monthly according to book rules; complete rule source not yet acquired.",
    "Not specified by captured public page; do not infer from third-party implementations.",
    "Absolute momentum defensive allocation; exact public-page risk contract incomplete.",
    ["original book/rule source", "index total returns", "Treasury bill returns", "investable ETF distributions"],
    "BLOCKED_SOURCE_COMPLETENESS",
    "Public author page points to book for rules; interview body requires subscription. Do not present search snippets as a complete read.",
    "Author GEM page and book landing page; no book text or full subscription interview read.",
    files=["sources/antonacci.html", "sources/antonacci_gem.html"],
)

QC = "QuantConnect/Tutorials"
qcbase = "sources/QuantConnect__Tutorials/04 Strategy Library/"


def qc(id, folder, title, universe, entry, exit, sizing, risk, data, status, reason, differences=()):
    files = [qcbase + folder + "/" + n for n in ["01 Introduction.html", "02 Method.html", "03 Algorithm.html"]]
    files += [str(p.relative_to(HERE)) for p in (HERE / "sources/qc_embedded").glob(folder + "*")]
    add(
        id,
        title,
        "QuantConnect tutorial authors; Quantpedia source attribution",
        ["github", "platform_tutorial"],
        f"https://github.com/{QC}/tree/{repos[QC]['commit']}/04%20Strategy%20Library/{folder.replace(' ', '%20')}",
        universe,
        entry,
        exit,
        sizing,
        risk,
        data,
        status,
        reason,
        "Read pinned introduction/method/source links and all embedded Python files. Embedded snapshot hashed separately: repository commit pins iframe URL, not remote iframe bytes.",
        repo=QC,
        files=files,
        differences=differences,
    )


qc(
    "qc_asset_momentum",
    "13 Asset Class Momentum",
    "Asset-class rotational momentum",
    "SPY,EFA,BND,VNQ,GSG",
    "Monthly rank by MOM(close,252), select three.",
    "Liquidate assets leaving selection.",
    "Method says equal thirds; code only sizes newly added assets to 1 / number newly added.",
    "Long only; no absolute-momentum filter or explicit stop.",
    ["five ETF OHLCV", "distribution/split records", "MOM semantics"],
    "DEFER_SOURCE_CODE_CONFLICT",
    "Rebalancing code can allocate a new constituent 100% while retaining old holdings; conflicts with stated unlevered equal-weight method.",
    [
        "MOM is a price difference, not percentage return. Correcting it or sizing is a separately declared implementation."
    ],
)
qc(
    "qc_sector_momentum",
    "14 Sector Momentum",
    "Sector ETF momentum",
    "VNQ,XLK,XLE,XLV,XLF,KBE,VAW,XLY,XLP,VGT",
    "Monthly rank MOM; code uses 63 bars, text says 12 months.",
    "Sell dropped ETFs monthly.",
    "Top three, each 1/3.",
    "Long only, no absolute filter or stop.",
    ["ten ETF OHLCV and actions"],
    "DEFER_SOURCE_CODE_CONFLICT",
    "12-month description conflicts with 3*21 code; dollar MOM creates price-scale dependence. Freeze a declared interpretation before any trial.",
    ["Do not silently call repaired 252-day percentage momentum the unchanged source implementation."],
)
qc(
    "qc_country_reversal",
    "23 Mean Reversion Effect in Country Equity Indexes",
    "Country-index long-short reversal",
    "19 named country ETFs including ERUS,AUD,BRAQ",
    "Every 36 months long worst four and short best four by 756-bar ROC.",
    "Exit constituents that leave selected long/short sets at scheduled rotation.",
    "Code targets +0.4/4 and -0.4/4 per new constituent; continuing holdings not fully reweighted.",
    "Long-short; no stop.",
    "borrow availability/fees and delisted ETF lifecycle",
    "INCOMPATIBLE_ACCOUNT",
    "Shorting unavailable in frozen long-cash mandate; missing borrow and ETF lifecycle evidence. Do not delete shorts and retain original strategy label.",
)
qc(
    "qc_paired_switch",
    "33 Paired Switching",
    "Quarterly SPY/AGG paired switching",
    "SPY,AGG",
    "Quarterly compare (current-first history price)/current using last 90 calendar days; higher wins, tie AGG.",
    "Liquidate other ETF when switching.",
    "100% selected ETF.",
    "Unlevered long one asset; no stop or guaranteed negative correlation.",
    ["SPY/AGG minute history for exact source", "daily OHLCV for explicitly daily adaptation", "issuer actions"],
    "SOURCE_READY_ACCOUNT_ADAPTATION_REQUIRED",
    "Complete source; daily next-open adaptation and quarter anchor must be separately specified. AGG data not present in workspace.",
    [
        "Original executes first month session one minute after open; quarterly anchor comes from initial start month March, not automatically January.",
        "Return denominator is current rather than old price; ranking is monotone-equivalent only for positive prices.",
    ],
)
qc(
    "qc_turn_month",
    "35 Turn of the Month in Equity Indexes",
    "Turn-of-the-month SPY",
    "SPY",
    "Buy last trading day of each month one minute after market open.",
    "Daily bar counter includes entry session; liquidation request after counter >3, normally next open after third next-month session.",
    "SetHoldings(SPY,1).",
    "Long/cash; no stop.",
    [
        "exchange calendar",
        "minute entry quote for exact source",
        "daily OHLCV for declared open approximation",
        "actions",
    ],
    "SOURCE_READY_ACCOUNT_ADAPTATION_REQUIRED",
    "Complete calendar strategy. Daily-open version and Hong Kong calendar transfer are explicit adaptations, not exact minute-price replication.",
    [
        "Description says wait three days; implementation counter and daily market-order execution define actual held sessions."
    ],
)
qc(
    "qc_residual",
    "136 Residual Momentum",
    "Fama-French residual momentum long-short",
    "Fundamental coarse/fine market-cap universe",
    "Fit 36 months FF regression; rank sum/std residuals over trailing 12 excluding latest; long top and short bottom deciles.",
    "Monthly insight/portfolio refresh.",
    "Framework equal-weight long-short.",
    "Dollar long-short exposure; no explicit stop.",
    ["PIT fundamentals", "36 monthly stock returns", "FF release timestamps", "borrow costs"],
    "INCOMPATIBLE_ACCOUNT_AND_DATA",
    "Cash mandate cannot short; point-in-time universe and borrow absent. Static cohort cannot prove original reproduction.",
    [
        "Text says coarse400; main calls100. Monthly live return denominator differs from warmup; residual subtraction has potential numpy broadcasting issue. Review before any reuse."
    ],
)

add(
    "koker_clenow",
    "Stocks on the Move: Koker complete strategy implementation",
    "Teddy Koker, based on Andreas Clenow",
    ["creator_article"],
    "https://teddykoker.com/2019/05/momentum-strategy-from-stocks-on-the-move-in-python/",
    "Historical S&P 500 cohort with survivorship-free source claimed by article",
    "Weekly top20% by 90d log-regression slope/R2; market above SMA200; spend remaining cash.",
    "Weekly sell below SMA100 or outside top20%.",
    "Shares = NAV*.001/ATR20; resize every other week.",
    "Market trend gates new exposure; equity trend/rank exits; no universal fixed stop.",
    ["PIT S&P500 membership/delistings", "unadjusted OHLCV with full actions"],
    "BLOCKED_DATA_AND_CODE_DIFFERENCES",
    "No admitted PIT membership/exit-price dataset matching original universe. Source article code differs from its narrative; prior CLENOW90 factor duplicate is retained, not revived as alpha.",
    "Full article, formulas and code read; no original book full-text claim.",
    files=["sources/koker_clenow.html"],
    differences=[
        "Code checks self.data position in stock loop rather than d; every5/10 bars instead of Wednesday/fortnight; same-close execution; slope annualization differs from Clenow author slides."
    ],
)
add(
    "chad_rsi",
    "AlgoTrading For Beginners: RSI testnet example",
    "Chad Thackray",
    ["github", "creator_video_reference"],
    "https://github.com/ChadThackray/algotrading-for-beginners-2022",
    "BTCUSDT 1-minute",
    "Bot: RSI14 crosses below25; tutorial searches a 10x10 threshold grid.",
    "Bot: RSI14 crosses above74.",
    "Fixed0.01BTC per trade.",
    "Spot testnet; no stop; execution loop is not robust account reconciliation.",
    ["one-minute crypto history", "fee/lot data", "closed-bar semantics"],
    "INCOMPATIBLE_MARKET",
    "Crypto/minute tutorial and data-mined thresholds do not establish a complete US/HK cash-equity scheme.",
    "README names video; read backtest and bot code. No video playback or transcript claimed; exact video URL not verified.",
    repo="ChadThackray/algotrading-for-beginners-2022",
    files=[
        "sources/ChadThackray__algotrading-for-beginners-2022/README.md",
        "sources/ChadThackray__algotrading-for-beginners-2022/2-backtesting/tutorial.py",
        "sources/ChadThackray__algotrading-for-beginners-2022/3-bot/bot.py",
    ],
    differences=[
        "Backtest vectorbt RSI and bot pandas_ta RSI are not assumed identical; polling can include incomplete bars."
    ],
)
add(
    "larry_orb",
    "Opening-range breakout in fullstack trading app",
    "Part Time Larry / hackingthemarkets",
    ["github"],
    "https://github.com/hackingthemarkets/fullstack-trading-app",
    "Per-stock US regular-session minute bars",
    "First15min range; after range, close above high; at most one buy/day.",
    "Close above high+range, below high-range, or at/after15:45.",
    "95% PercentSizer; each stock tested independently.",
    "Intraday range exits and end-of-day flat.",
    ["minute OHLCV", "exact session/timezone rules", "PIT stock selection"],
    "BLOCKED_INTRADAY_DATA",
    "No admitted historical minute data; daily candles cannot reproduce opening ranges and stop chronology.",
    "Read complete backtest.py and README; exact associated video not established, so no creator-video count credit.",
    repo="hackingthemarkets/fullstack-trading-app",
    files=["sources/hackingthemarkets__fullstack-trading-app/backtest.py"],
    differences=["Multiple close requests can occur in same bar; source lacks complete order-pending guards."],
)
add(
    "mccullum_hqm",
    "Quantitative momentum course portfolio builder",
    "Nick McCullum / freeCodeCamp",
    ["github", "creator_article", "creator_video_reference"],
    "https://www.freecodecamp.org/news/algorithmic-trading-using-python-course/",
    "Static supplied S&P500 ticker list and IEX snapshot",
    "Average cross-sectional percentile scores of 1/3/6/12-month changes; prose top50.",
    "No historical exit/rebalance clock in notebook.",
    "Equal capital sleeves, floor shares; notebook slices51 rows.",
    "No complete stop or lifecycle rules.",
    ["historical PIT quote/stat feed", "specified rebalance/exit contract"],
    "INCOMPLETE_STRATEGY_PRIOR_FACTOR_REJECTED",
    "Only portfolio construction; cannot invent missing exit/rebalance rules and call a complete original strategy. Prior factor failure preserved.",
    "Course article and notebook reviewed; linked video https://www.youtube.com/watch?v=xfzGZB4HhEE identified, not watched.",
    repo="nickmccullum/algorithmic-trading-python",
    files=[
        old / "sources/mccullum_course.html",
        old
        / "sources/nickmccullum__algorithmic-trading-python/finished_files/002_quantitative_momentum_strategy.ipynb",
    ],
    differences=[
        "Source sort not assigned/inplace; size loop omits last row; previous local factor fixed arithmetic only and never claimed full strategy."
    ],
)
add(
    "backtrader_sma",
    "MA_CrossOver default strategy",
    "Daniel Rodriguez",
    ["github"],
    "https://github.com/mementum/backtrader/blob/master/backtrader/strategies/sma_crossover.py",
    "Generic input data, no investment universe selection",
    "Flat and SMA10 crosses above SMA30.",
    "Held and SMA10 crosses below SMA30.",
    "Default external FixedSize sizer stake1; strategy itself does not specify portfolio allocation.",
    "Long-only; no stop.",
    ["daily bars", "declared sizer and universe"],
    "DEFER_COMPONENT_TEMPLATE",
    "Framework demonstration has no self-contained investment universe/portfolio contract. Fork hackingthemarkets/backtrader is not another strategy.",
    "Read strategy and FixedSize sizing source; README/license checked.",
    repo="mementum/backtrader",
    files=[
        "sources/mementum__backtrader/backtrader/strategies/sma_crossover.py",
        "sources/mementum__backtrader/backtrader/sizers/fixedsize.py",
    ],
)
add(
    "kernc_multitimeframe",
    "Multiple Time Frames System baseline",
    "Backtesting.py maintainers",
    ["github", "creator_article"],
    "https://kernc.github.io/backtesting.py/doc/examples/Multiple%20Time%20Frames.html",
    "Example GOOG historical fixture",
    "Weekly RSI30 > daily RSI30 >70; close>MA10>MA20>MA50>MA100.",
    "Close<.98*MA10 or stop at .92 of entry signal close.",
    "Backtest default nearly-all-available-equity order.",
    "Fixed price stop, no leverage.",
    ["daily OHLCV", "Friday resampling availability", "intrabar gap/stop model"],
    "DEFER_EDUCATIONAL_COUNTEREXAMPLE",
    "Tutorial explicitly tests and rejects advertised performance; optimized retrospective settings are not a new mature source strategy. Baseline can be a diagnostic, no automatic improvement claim.",
    "Read complete published page baseline and optimization example; did not execute source optimization.",
    repo="kernc/backtesting.py",
    files=["sources/kernc_multiple.html"],
    differences=[
        "Source RSI is ewm(com=n), not Wilder alpha1/n; source stop uses signal close not fill; prose >= weekly/daily differs from code strict>."
    ],
)

licenses = {
    "QuantConnect/Tutorials": "Apache-2.0 (repository); remote embedded snapshot licensing not independently asserted",
    "ChadThackray/algotrading-for-beginners-2022": "MIT",
    "mementum/backtrader": "GPL-3.0-or-later",
    "hackingthemarkets/fullstack-trading-app": "No root license found; no code copied into executable local strategy",
    "nickmccullum/algorithmic-trading-python": "No root license found; independently implemented factor only in prior campaign",
    "kernc/backtesting.py": "AGPL-3.0 license; no external source executed",
}
for row in rows:
    row["license"] = licenses.get(row.get("repo"), "Copyright public text; no general code-reuse permission assumed")

catalog = {
    "schema": "source-strategy-screen.v1",
    "at_utc": datetime.now(timezone.utc).isoformat(),
    "stage": "SCREENED_NOT_ECONOMICALLY_TESTED_NOT_FROZEN",
    "count": len(rows),
    "github_schemes": sum("github" in r["categories"] for r in rows),
    "creator_articles_verified": sum("creator_article" in r["categories"] for r in rows),
    "video_playback_claimed": False,
    "external_performance_claims_seen": "Published source results may be visible; not local returns or unseen validation.",
    "schemes": rows,
}
assert catalog["count"] >= 12 and catalog["github_schemes"] >= 3 and catalog["creator_articles_verified"] >= 3
save(HERE / "source_catalog.json", catalog)
print(json.dumps({k: v for k, v in catalog.items() if k != "schemes"}))
