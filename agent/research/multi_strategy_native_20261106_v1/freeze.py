"""Freeze allocation algorithms and account contract before new results."""

import os
import sys
from datetime import datetime, timezone
from common import HERE, ROOT, PRIOR, read, save, sha


def main():
    assert not (HERE / "protocol.json").exists()
    os.environ["VIBE_TRADING_ALLOWED_FILE_ROOTS"] = str(HERE)
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.doc_reader_tool import DocReaderTool

    receipts = []
    for i in range(1, 17):
        x = __import__("json").loads(
            DocReaderTool().execute(file_path=str(HERE / "sources/resolve_primer.pdf"), pages=str(i))
        )
        assert x["status"] == "ok" and not x["truncated"]
        receipts.append(x)
    for file in ["faa_author.txt"]:
        x = __import__("json").loads(DocReaderTool().execute(file_path=str(HERE / "sources" / file)))
        assert x["status"] == "ok" and not x["truncated"]
        receipts.append(x)
    save(HERE / "sources/native_read_receipts.json", receipts)
    catalog = [
        {
            "id": "resolve",
            "url": "https://investresolve.com/inc/uploads/pdf/ReSolve-Adaptive-Asset-Allocation-A-Primer.pdf",
            "read": "16native page extractions; methodtextpp8-10 inspected",
            "source_rules": "Exhibit2 inverse trailing60dailyreturn standard deviation, monthly; Exhibit3 top5/10 by trailing6month return then same vol weighting. Exhibit4 covariance optimization is distinct and NOT claimed here.",
            "adoption": "Native three-strategy adaptation: top ceil(3/2)=2, 6completedcalendar-month NAV momentum,60session stdev, inversevol. Equity-only shadow strategy NAV replaces multiasset index. No author performance claim transplanted.",
        },
        {
            "id": "faa",
            "url": "https://quantstrattrader.wordpress.com/2014/11/25/an-update-on-flexible-asset-allocation/",
            "author": "Ilya Kipnis, implementation with reported author correction; underlying Keller/vanPutten paper2193735",
            "read": "Entire extracted article incl R function read; rawHTML pinned bySHA",
            "source_rules": "4month endpoint momentum, dailyreturn stdev and negative correlation rowsum ranks, rank weights1/.5/.5. Rank all BEFORE removing negative momentum; tied cutoff retained; positive-selected equalweight capped1/bestN; residual defensive. defaultbestN3.",
            "adoption": "bestN2 chosen as top-half-rounded-up of3 sleeves before new returns. Cash residual0interest, no bond fallback, deterministic exactsource average rank/cutoff tie handling. Nullcash sourcezero-price NaNs replaced explicitcash. Dailyreturn window includes anchor-date return per postedR. Math reimplemented, sourceR not executed/copied.",
        },
        {
            "id": "qc_hmm",
            "url": "https://www.quantconnect.com/docs/v2/research-environment/applying-research/hidden-markov-models",
            "read": "Research and algorithm examples inspected",
            "decision": "DEFERRED: fullsample smoothed regime plots cannot label prior decisions. Exported example uses datetime.now and assumes fixed numericstate risk labels. Needs causal rolling fit,variance-orderedstate mapping andadequatewarmup; no such return claimed.",
        },
        {
            "id": "kda",
            "url": "https://www.quantconnect.com/forum/discussion/7330/strategy-defensive-adaptive-asset-allocation-using-the-algorithm-framework-research-notebook",
            "decision": "DEFERRED: separatecanary and multiasset investable distributions absent fromthisfrozenstock-sleeve dataset; no silent use of differentuniverse asoriginalreproduction.",
        },
        {
            "id": "gem",
            "url": "https://www.optimalmomentum.com/global-equities-momentum/",
            "decision": "DEFERRED: original publicpage refers fullrules tobook; prior fullsourcegap retained. No thirdpartyheadlineadopted.",
        },
    ]
    save(HERE / "source_catalog.json", catalog)
    prev = read(PRIOR / "protocol.json")
    verified = read(PRIOR / "verification.json")
    refs = {}
    markets = {}
    for market, names, start in [
        ("US", ["MOM", "QQQ", "INCUMBENT"], "2023-11-01"),
        ("HK", ["HIGH", "2800", "INCUMBENT"], "2025-08-01"),
    ]:
        rows = [
            next(
                x
                for x in verified["accounts"]
                if x["market"] == market
                and x["name"] == name
                and x["cost"] == "standard"
                and x["claim"] == "gross"
                and x["complete"]
            )
            for name in names
        ]
        refs[market] = rows
        c = prev["markets"][market]
        markets[market] = {
            **c,
            "start": start,
            "warmup_start": "2023-04-03" if market == "US" else "2025-01-02",
            "sleeves": names,
            "names": ["EQ", "IV60", "MOM6", "AAA", "FAA"] + names,
        }
    scope = "Source-defined allocator adapters, not originalmultiassetperformance reproduction. Earlierhistory alreadyseen; no independentOOS. Frozen495USissuer/10HKstock restrictions andprice/actiondata limits inherited. ReferenceNAVs arecosted native shadowaccounts atstandardgross contract forALLscenario allocation signals; allocated capitalhasdifferent wholelot/cash economics. Actualprofit onlyfromnew poolednative account, notweightedoldNAVs. Noorders/deployment."
    p = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "economic_results_seen": 0,
        "source_url": catalog[0]["url"],
        "scope": scope,
        "markets": markets,
        "references": refs,
        "rules": {
            "EQ": "3sleeves equal1/3 monthly",
            "IV60": "All3 inverse60-session daily NAV-return stdev ddof1; normalize1",
            "MOM6": "Top2 by sixcompletedcalendar-month referenceNAV return, equal1/2; symbolname ties ascending",
            "AAA": "Same MOM6 top2, inverse60-session stdev normalized1; no absolute gate",
            "FAA": "Fourcalendar-month momentum ranks +.5 rank(-dailyvol) +.5 rank(-sumcorrrows includingdiag). Use all3 before top2cut; include cutoffties. Remove negative momentum after ranking. Remainingweights min(1/positive_count,1/2), residualcash. Allnonpositivevol/NaN inputs failclosed.",
        },
        "execution": "Monthend signals after completedclose, nextsessionopen. Native underlyingstocktargets=sum(allocatorweights*sleeveunshiftedtargets). Net overlapsbefore whole-share/lot rounding. Rebalance alltargets monthly withnativecashconstraints, samefees/slip/corpactionsasprior. No leverage, no fixedaccountNAVsplicing, no extra fill retries. HK sleeves HIGH/INCUMBENT keeporiginal80% budgets;2800fullbudget. US alloriginalbudgets1.",
        "window_reason": "Six completed monthly NAV intervals require7monthends: US Apr-Oct2023,HKJan-Jul2025. Allcontrols restarted identicaldate/capital. Warmupnotcountedasprofit; do notcompare CAGR with earlier fullwindows.",
        "gate": {
            "material_excess_cagr": 0.05,
            "max_drawdown": 0.35,
            "rule": "Each ofstandard/stress andgross/zero: calendarCAGR exceeds incumbent andQQQ(US)/2800(HK) byatleast5pp; dailycloseDD<=35%. Also reportagainstEQ. NoIC/OOS/forwardprofitgate.",
        },
        "gates": {"subperiods": {"HK": [["2025-08-01", "2025-12-31"], ["2026-01-01", "2026-09-30"]]}},
        "source_hashes": {},
        "orders_enabled": False,
    }
    paths = [
        PRIOR / "protocol.json",
        PRIOR / "prepared.json",
        PRIOR / "verification.json",
        PRIOR / "input_verification.json",
        HERE / "source_catalog.json",
    ] + list((HERE / "sources").iterdir())
    for rows in refs.values():
        for row in rows:
            from pathlib import Path

            run = Path(row["run_dir"])
            paths += [
                run / f
                for f in [
                    "config.json",
                    "research_provenance.json",
                    "code/signal_engine.py",
                    "artifacts/equity.csv",
                    "artifacts/target_positions.csv",
                    "bench_readback.json",
                ]
            ]
    p["source_hashes"] = {str(f): sha(f) for f in paths if f.is_file()}
    save(HERE / "protocol.json", p)
    print("FROZEN", sha(HERE / "protocol.json"), "64accountscenarios;zero new allocationreturns")


if __name__ == "__main__":
    main()
