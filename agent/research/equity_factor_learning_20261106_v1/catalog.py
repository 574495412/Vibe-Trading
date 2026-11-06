"""Source-defined research queue, prior-work deduplication, and native registration."""
from collections import Counter
import csv
import hashlib
import json
import os
import sqlite3
import sys

from capture import HERE, save

profiles = [
    dict(id="SUE_QC", title="Standardized unexpected earnings / 月度盈利意外", priority="A", universe="US liquid top1000, price > USD5",
         url="https://www.quantconnect.com/research/15369/standardized-unexpected-earnings/",
         entry="Monthly dollar-volume top1000 with fundamentals and price>5. Store 36 monthly observations of quarterly basic EPS. Rank (EPS_now-EPS_12months_ago)/std of eight 3-month-spaced annual EPS changes. Buy top5% of valid ranks.",
         exit="Monthly ranking replacement; liquidate removed stocks.", sizing="Equal weight selected stocks; no source-level 35% portfolio drawdown cap.",
         learning="Earnings surprise is different from local EQ=(current-prior quarterly net income)/assets. QC seasonal-difference SUE also differs from OpenSourceAP drift-adjusted EarningsSurprise.",
         gaps=["Zero-variance guard and publication/split-consistent EPS history required", "Monthly snapshot sampling is not eight distinct earnings events", "QC page reports incompatible Sharpe comparisons in introduction and conclusion", "Local EPS pair coverage does not certify multi-quarter history or dynamic top1000"],
         readiness="RULES_EXTRACTED_INPUT_HISTORY_REQUIRED", next_action="Build and audit as-known quarterly EPS history; preserve QC formula as its own variant. Then native single-factor diagnostic and long-only account with contemporaneous controls.", register=True),
    dict(id="CONSERVATIVE", title="Conservative Formula / 低波动＋净股东回报＋动量", priority="A", universe="Largest1000 US stocks; international variants separate",
         url="https://www.robeco.com/files/docm/docu-20230222-guide-to-conservative-investing-us.pdf",
         entry="Largest1000 -> lowest three-year volatility500 -> best100 by net payout yield and price momentum. Source guide page6 supplies the selection skeleton.",
         exit="Quarterly reconstitution; replace stocks that leave the selected portfolio.", sizing="100 equal-weight positions. Low-volatility screen does not guarantee drawdown<=35%.",
         learning="Combine defensive selection with shareholder distribution and trend; avoid expensive falling low-volatility stocks. Public formula differs from Robeco proprietary Conservative Equities fund.",
         gaps=["Primary guide does not fully specify payout measurement, ranking/ties or momentum lookback; original2018 fulltext requests blocked", "OpenSourceAP NetPayoutYield is a separately defined accounting factor, not an automatic substitute", "100-name portfolio at USD10k may be constrained by whole shares/minimum fees", "Historical largest1000 membership, 36month volatility and payout/issuance history absent from current frozen500 contract"],
         readiness="RULE_SKELETON_EXTRACTED_EXACT_SPEC_REQUIRED", next_action="Complete original recipe before implementation; audit net payout input definitions and historical universe. Keep concentrated adaptations separately named.", register=True),
    dict(id="PIOTROSKI_VALUE", title="High book-to-market＋Piotroski F-score", priority="B", universe="US equities with annual financial history and high book-to-market",
         url="https://www.quantconnect.com/research/15728/piotroski-f-score-investing/",
         entry="Use corrected source direction: annual nine-component F-score; scores available five months after fiscal year end; retain top20% book-to-market and F-score8/9. Exact corrected attached implementation not captured.",
         exit="Reassess annual financial information and replace ineligible holdings; exact corrected trading schedule must be retrieved before freezing implementation.", sizing="Corrected author comment specifies equal-weight holdings; old tutorial instead equal-weights sectors.",
         learning="Quality within cheap stocks is a different strategy from pure quality. Published old43.224%CAGR is a lead to audit, not a transferable result.",
         gaps=["Old page compares three_months and twelve_months fields instead of adjacent fiscal years", "Old headline193.795% total/43.224%CAGR/29.9%DD relates2020-07to2023-07, not corrected2025 version", "Old code lacks highBM filter; missing values scored0; liquidity criticism retained", "All9 metrics, timing, trading schedule and source version require reconciliation"],
         readiness="CORRECTED_RULES_PARTIAL_OLD_HEADLINE_NOT_ADMITTED", next_action="Acquire complete corrected version or original annual rules; construct complete annual financial panel before native evaluation.", register=True),
    dict(id="HSQGLV", title="恒生港股通质量增长低波动指数规则", priority="A_HK", universe="Historical StockConnect-eligible Hang Seng Composite large/mid caps",
         url="https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/methodologies/IM_hsqglve.pdf",
         entry="June2026 v1.2: liquidity eligibility; winsorize5/95 then z-score ROE, negative accrual ratio, CFO/debt, and three-year income growth scaled by average assets and P/B. Financials use ROE/growth only. Quality-growth shortlist75 with50/100 buffer -> lowest trailing12month daily-log-return volatility50.",
         exit="Half-yearly selection review; deletions and suspension events per index rules. Quarterly weight review; sourceeffective-date exceptions retained.", sizing="Free-float market-cap weights,10% individual cap. This is an index definition; an HKD100k whole-lot account needs a separate execution contract.",
         learning="HK-specific multi-factor selection, buffer and liquidity rules; stronger research foundation than fixed10stock retuning. Methodological completeness is not an outperformance finding.",
         gaps=["Historical universe, float, financial statements, sector and rule versions needed", "Latestv1.2 cannot silently be backdated; review schedule changedJune2026", "Partial missing factor receives neutral z=0 by source; allmissing ineligible; negative equity/zerodebt special cases", "Price index and total-return index separate; account dividends and boardlots must be modeled"],
         readiness="VERSIONED_RULES_EXTRACTED_HK_HISTORY_REQUIRED", next_action="Create historicalHK universe/financial/float/lot input contract; use2800, originaltenstock and same-universe controls in native account.", register=True),
    dict(id="QR_QMOM", title="QuantRocket complete smooth-momentum portfolio", priority="C", universe="NYSE stocks excluding financials, ADRs and REITs",
         url="https://github.com/quantrocket-codeload/qmom/blob/4f822994040a4cde56aa828facddea033b7a472e/qmom/qmom.py",
         entry="90day average dollar-volume top60%; 252-to22day return top10%; among those highest count of positive daily returns over252days top50%.",
         exit="Reconstitute at February/May/August/November calendar monthend; source executes nextday MOC and earns subsequentclose return.", sizing="Equal weights; no leverage. Source commissionUSD0.005/share, not our account costs.",
         learning="Full universe/liquidity/selection/rebalance pipeline differs from local FIP factor, but author-reported result is weak. It models QMOM; it is not current ETF exact replication.",
         gaps=["Author notebook2010-01-04to2017-12-29 reports7.7%CAGR,39.0%maxDD,Sharpe0.43", "Notebook explicitly substitutes dollar volume for whitepaper market-cap screen", "Universe preparation delegated to qval tutorial/Sharadar; historical eligibility not verified", "Same-name ETF/book/current rules cannot be interchanged"],
         readiness="PINNED_COMPLETE_CODE_LOW_PRIORITY_AUTHOR_DRAWDOWN_EXCEEDS35", next_action="Retain as implementation reference/control, not priority high-return candidate; do not parameter-scan to rescue weak source result.", register=True),
    dict(id="AQR_INTEGRATE", title="Stock-level value/momentum integration versus sleeve mixing", priority="B_METHOD", universe="Original developed largecaps roughlyMSCIWorld,1993-2015",
         url="https://www.aqr.com/insights/research/white-papers/long-only-style-investing",
         entry="Compare stock-level combined value/momentum exposure against separate single-style portfolios combined50/50; same signals, universe, style budget, risk target and costs. Original real-data study uses book/price and12-1momentum.",
         exit="Monthly source rebalance with constraints/tradingcost model.", sizing="Original study targets similar4% trackingerror; industry/stock/risk optimizer details must not be replaced without adaptation label.",
         learning="Portfolio construction can matter even when signals are unchanged. Source reports3.6% versus2.5% annualized average excess return; these are not total-account CAGRs.",
         gaps=["Paper is portfolio-construction evidence, not a fully released exact optimizer", "Previous local Q/I,OCFY/M combinations already failed; integration principle does not erase failures", "Ranking/weighting factors at stocklevel differs from QUAL/MTUM ETF50/50"],
         readiness="METHOD_REFERENCE_NOT_FROZEN_STRATEGY", next_action="Use as controlled comparison only after source signals exist; no automatic re-run of failed combinations.", register=False),
    dict(id="FUNDAMENTAL_MOM", title="SUE＋earnings-announcement return; control price momentum", priority="B_RESEARCH", universe="Original US Compustat/CRSP research universe",
         url="https://www.nber.org/papers/w20984",
         entry="Read2015 working paper: SUE uses EPSPXQ annualchange divided by innovationstd over8announcements(min6); CAR3 is market-adjustedreturn from daybefore through dayafter earnings announcement. Research compares controlling pastprice performance, not blindly adding momentum.",
         exit="Original monthly research portfolios; long-only conversion and trade timing are not yet a complete source strategy here.", sizing="Original regressions/longshort portfolios cannot become unlevered account returns without an explicit adaptation.",
         learning="Investigate earnings news independent of priorprice run-up. This challenges simple EQ+M12 add-up; it is not permission to claim earnings signal always dominates price momentum.",
         gaps=["RDQ announcement dates are not SEC10Q filing dates", "CAR3 only known after eventday+1 close; cannot trade it at announcementopen", "EPSPXQ and event-time data absent;2015workingpaper is a specific version"],
         readiness="FACTOR_HYPOTHESIS_DATA_AND_LONGONLY_CONTRACT_REQUIRED", next_action="Keep SUE-alone as firstimplementable control; obtain eventtimestamps before CAR3/price-controlled extension.", register=False),
]

repos = json.loads((HERE / "repo_manifest.json").read_text())
metadata_path = HERE / "sources/OpenSourceAP__CrossSection/SignalDoc.csv"
metadata = list(csv.DictReader(metadata_path.open()))
focus = {"Accruals", "AnalystRevision", "BM", "CustomerMomentum", "EarningsStreak", "EarningsSurprise", "FirmAgeMom", "GP", "IndMom", "Mom12m", "NetPayoutYield", "PayoutYield", "ShareIss1Y", "High52"}
factor_rows = [{k: r[k] for k in ("Acronym", "LongDescription", "Authors", "Year", "Cat.Data", "Cat.Economic", "Detailed Definition", "Notes", "Signal Rep Quality")} for r in metadata if r["Acronym"] in focus]
save(HERE / "source_catalog.json", {"scope": "Source learning and candidate extraction, not evidence of local superiority", "profiles": profiles, "factor_library": {"repo": repos[1]["repo"], "commit": repos[1]["commit"], "metadata_rows": len(metadata), "categories": dict(Counter(r["Cat.Signal"] for r in metadata)), "metadata_sha256": hashlib.sha256(metadata_path.read_bytes()).hexdigest(), "reviewed_metadata": factor_rows, "note": "331metadata rows are not331read papers or profitable strategies. Nine predictor files inspected at varying depth; notall331 source programs."}, "economic_status": "NO_NEW_BACKTEST_OR_LOCAL_RETURN_CLAIM"})

# Read prior stores without changing them. Native list/detail APIs are then used
# for this batch's isolated registry; registration cannot create a bench result.
prior_inventory = json.loads((HERE.parent / "all_project_historical_audit_20261106_v1/native_registry_readback.json").read_text())
paths = {r["path"] for r in prior_inventory}
paths.update(str(p.resolve()) for p in (HERE.parent / "source_strategy_rd_20261106_v1/runtime").rglob("strategy_store.db"))
prior = []
for p in sorted(paths):
    db = sqlite3.connect("file:" + p + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    prior.append({"path": p, "records": [dict(r) for r in db.execute("SELECT id,name,status,source_url,signal_definition FROM artifacts")]})
    db.close()
save(HERE / "prior_registry_readback.json", prior)
save(HERE / "deduplication.json", {
    "prior_store_count": len(prior), "prior_registration_rows": sum(len(p["records"]) for p in prior),
    "notes": ["SUE differs from EQ and EQ_M12; original sourceEarningsSurprise was already read in quarterlyinputs and is notnew discovery", "QR_QMOM completepipeline differs from FIP_CONT/FIP_PRET; retain alltheir failures", "Conservative andHKofficial fullpipeline differ from standalone lowvol/downbeta", "AQRintegration is methodreference; failedlocalcashyield/quality blends stayfailed", "BM/GP/Mom12m/ShareIss and other rawfactor definitions are library learning/reuse, not automaticallynewcandidates"],
    "numerical_duplicate_test": "Notperformed: no newfactor exposurepanel computed; semanticcomparison only",
})
runtime = HERE / "runtime"
runtime.mkdir(exist_ok=True)
os.environ.update(VIBE_TRADING_HOME=str(runtime), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(runtime / "strategy_store.db"))
sys.path.insert(0, str(HERE.parents[2] / "agent"))
from src.tools.sdm_register_tool import SdmRegisterTool  # noqa: E402
from src.tools.sdm_status_tool import SdmStatusTool  # noqa: E402

receipts = []


def call(tool, **kwargs):
    r = json.loads(tool.execute(**kwargs))
    receipts.append({"tool": tool.name, "args": kwargs, "result": r})
    save(HERE / "registration_receipts.json", receipts)
    if r.get("status") != "ok":
        raise RuntimeError(r)
    return r


existing = call(SdmStatusTool(), action="list")
if existing["count"]:
    raise SystemExit("Registry already populated; preserve original records")
registered = []
for p in profiles:
    if not p["register"]:
        continue
    r = call(SdmRegisterTool(), artifact_type="strategy", name="source_learning_" + p["id"], universe=p["universe"], source_paper=p["title"], source_url=p["url"], signal_definition=p["entry"], entry_rules=p["entry"], exit_rules=p["exit"], position_sizing=p["sizing"], developer="Local source learning using native Vibe SDM", model_version=HERE.name, artifact_version=hashlib.sha256((HERE / "source_catalog.json").read_bytes()).hexdigest(), intended_use="Research definition only; source completeness differs by profile; not a backtest or executable release", limitations=p["readiness"] + "; " + "; ".join(p["gaps"]))
    detail = call(SdmStatusTool(), action="detail", artifact_id=r["artifact"]["id"])
    registered.append({"source_id": p["id"], "artifact_id": r["artifact"]["id"], "detail": detail})
save(HERE / "registration_summary.json", {"registered": registered, "backtest_count": 0, "note": "Native implementation creates status=created; skill prose says extracted. Actual returned status retained; no active promotion or bench invented."})
print(json.dumps({"profiles": len(profiles), "factor_metadata_reviewed": len(factor_rows), "native_definitions": len(registered), "prior_stores": len(prior), "new_backtests": 0}))
