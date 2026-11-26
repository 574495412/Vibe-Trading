"""Freeze inputs and a small candidate family before reading new account results."""

from datetime import datetime, timezone
from pathlib import Path
import subprocess

import pandas as pd
from common import HERE, ROOT, PARENT, read, save, sha


def main():
    if (HERE / "protocol.json").exists():
        raise FileExistsError("Preserve this frozen experiment; create a new batch for revisions")
    source = read(PARENT / "prepared.json")
    prices = {r["symbol"]: r for r in source["prices"]}
    nfi = ROOT.parent / "NostalgiaForInfinity"
    crypto = ROOT.parent / "freqtrade"
    sources = {
        "NFI_X8": {"path": str(nfi / "NostalgiaForInfinityX8.py"), "version": "v18.0.163",
                   "commit": subprocess.check_output(["git", "-C", str(nfi), "rev-parse", "HEAD"], text=True).strip(),
                   "url": "https://github.com/iterativv/NostalgiaForInfinity/blob/2884d15885a6996445861ce204068d1908761b5a/NostalgiaForInfinityX8.py",
                   "license": "GPL-3.0", "read_scope": "version/timeframes lines69-135; custom_exit1949-2022; populate_entry5861-6038; indicator references only, not full 64000-line audit",
                   "used": "multi-horizon trend context, RSI pullback and explicit exit separation; no copied entry tag or original numerical threshold"},
        "crypto_Donchian": {"path": str(crypto / "research/crypto/strategies/daily_donchian.py"),
                            "commit": subprocess.check_output(["git", "-C", str(crypto), "rev-parse", "HEAD"], text=True).strip(),
                            "url": "local Freqtrade research extension, not Freqtrade upstream strategy",
                            "read_scope": "DailyDonchian and Donchian55 full implementation",
                            "used": "55-day high entry,20-day low exit,2ATR stop concept; long-only daily cash-account adaptation, fixed core weights, signal-close stop anchor instead of actual fill anchor; no original Turtle replication"},
        "crypto_protocol": {"path": str(crypto / "research/crypto/trend_mainline_v001.json"),
                            "url": "local research protocol", "used": "fixed small family, next-observation decisions and no result-based parameter grid"},
        "lookahead_reference": {"url": "https://www.freqtrade.io/en/stable/lookahead-analysis/",
                                "used": "prefix perturbation concept; no claim that Freqtrade CLI was run on equity data"},
    }
    for item in sources.values():
        if "path" in item:
            item["sha256"] = sha(item["path"])
    markets = {
        "US": {"warmup_start": "2021-01-04", "start": "2023-04-03", "decision_start": "2023-03-31",
               "end": "2026-09-30", "initial_cash": 10000, "currency": "USD", "budget": 1.0,
               "codes": ["MTUM.US", "QUAL.US", "SPY.US"], "members": ["MTUM.US", "QUAL.US"],
               "core": "QUAL/MTUM50:50, monthly weight maintenance", "benchmark": "SPY monthly target100%", "equal": "MTUM monthly target100%"},
        "HK": {"warmup_start": "2023-12-19", "start": "2025-08-01", "decision_start": "2025-07-31",
               "end": "2026-09-30", "initial_cash": 100000, "currency": "HKD", "budget": 0.8,
               "codes": sorted(source["hk_members"] + ["2800.HK"]), "members": sorted(source["hk_members"]),
               "core": "unchanged10-name monthly risk-adjusted momentum,top3,80% budget; TRshift21/TRshift252 over trailing63day return stdev",
               "benchmark": "2800 monthly target100%", "equal": "same10names monthly target8%each"},
    }
    protocol = {
        "schema": "crypto-equity-transfer.v1", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "goal": "提高港美股同账户净收益与扣费胜率，检验加密机制能否迁移",
        "owner": {"native_project_version": "0.1.18", "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                  "documentation": ["agent/src/skills/strategy-dev-manager/SKILL.md", "agent/src/skills/factor-research/SKILL.md"],
                  "native_chain": "SDM list/register -> hypothesis -> generate config -> scaffold -> SignalEngine -> run_backtest -> link -> actual SQLite bench",
                  "local_extensions": ["cash-account,corporate-action,capacity and complete-target interfaces already in working tree", "this daily migration SignalEngine", "new additive native net trade statistics and commission/net_pnl export"],
                  "factor_scope": "No new cross-sectional factor selected or fitted; retain existing HK core unchanged. New hypotheses are stateful timing overlays, not factor IC claims."},
        "markets": markets,
        "policies": ["core", "benchmark", "equal", "pullback", "breakout"],
        "rules": {
            "pullback": "On eligible core weights only: TR>EMA200 and completed Friday weekly TR>EMA40, RSI3<20; hold until RSI3>70,TR<EMA200,TR<=0.92*signal-close anchor,21sessions elapsed,or no core eligibility. Weekly labels visible only at/afterFriday close; no same-close reentry. EWM RSI is a declared local formula, not TA-Lib parity.",
            "breakout": "On eligible core weights only: completed close crosses above prior55 adjusted daily highs; exit below prior20 adjusted lows or signal-close anchor minus2*entry simple20dayATR,or core eligibility ends. Long only, no intraday trigger or guaranteed stop fill.",
            "allocation": "Existing core weight times binary state; inactive slices remain cash without redistribution. States reset until first decision,core removal resets state. Rebalance at target changes and monthly core dates, including cash-fit maintenance; native may resize remaining positions. Signal-state clock is distinct from actual fill/holding state.",
        },
        "costs": {"standard": {"US_fee_bps": 30, "US_minimum": 1, "HK_fee_bps": 50, "HK_minimum": 15, "slippage_bps": 10},
                  "stress": {"US_fee_bps": 60, "US_minimum": 2, "HK_fee_bps": 100, "HK_minimum": 30, "slippage_bps": 20}},
        "claim_cases": ["gross", "zero"], "expected_accounts": 40,
        "execution": "Next actual session open after completed-close targets;unlevered,whole shares/explicitHKboardlots,priorvolume0.1% strict capacity,existingUS/HKcashsettlement,corporateactions,terminalchargedliquidation.Unknown dividend claims cannot be spent under either valuation.",
        "acceptance": "Each candidate must exceed same-market core and benchmark net calendar CAGR in all4cost/claim cases,maxdrawdown<=35%,and net completed-slice win rate above core with>=30slices. Also disclose strongest simple control and net PF,meanwin/meanloss,absoluteprofit,actualexposure,costs. Missing accounts=>UNKNOWN; absent losses=>undefined PF,not infinite. Historical gate only,not independent validation.",
        "metric_scope": "CAGR=(endingNAV/initialcash)^(365.25/calendarspan)-1;net win counts native completed partial/full reductions with pricepnl minus allocated both-sidecommission>0.Slippage already in execution prices.Dividends/othercashflows in NAV,not slice PnL.Slices are dependent,not independent roundtrips.",
        "limits": ["all history previously available/observed,no independent OOS", "shortHKwindow and fixed10-name pool", "selectedUSfactorETFs are not wholeUSstockmarket", "current/partialhistoricalHKlot evidence,not fully certifiedhistoricalbrokerage", "feeandcapacityassumptionsnot measuredfutureexecution", "conditional gross/zero cashclaims change later sizing,not rigorousbounds", "NFI original5m/multitimeframe callbacks not reproduced;noDCA,shorting,leverage or NFIprofitclaims", "at most4newmarketmechanisms;nohyperparametersearchorpostresulttuning"],
        "sources": sources, "authorization": "isolated research only;zero orders/deployment/service changes",
    }
    out = HERE / "runtime/inputs_v1"
    out.mkdir(parents=True, exist_ok=False)
    input_hashes = {str(PARENT / "prepared.json"): sha(PARENT / "prepared.json")}
    prepared = {"markets": {}}
    for market, rules in markets.items():
        frames = {}
        for symbol in rules["codes"]:
            p = prices[symbol]
            assert sha(p["path"]) == p["sha256"], symbol
            input_hashes[p["path"]] = p["sha256"]
            frame = pd.read_csv(p["path"], index_col=0, parse_dates=True).loc[rules["warmup_start"]:rules["end"]].copy()
            assert frame.index.is_unique and frame.index.is_monotonic_increasing
            assert frame[["open", "high", "low", "close", "total_return"]].notna().all().all()
            assert frame.volume.gt(0).all(), symbol
            frame["active"] = (frame.index >= rules["decision_start"]).astype(int)
            frame["core_member"] = int(symbol in rules["members"])
            frame["allocation_weight"] = (0.5 if symbol in rules["members"] else 0.0) if market == "US" else 0.0
            file = out / market / (symbol + ".csv")
            file.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(file)
            input_hashes[str(file)] = sha(file)
            frames[symbol] = str(file)
        dates = [pd.read_csv(file, usecols=["date"]).date.tolist() for file in frames.values()]
        assert all(d == dates[0] for d in dates), market
        prepared["markets"][market] = {"inputs": frames,
            "events": [e for e in source["events"][market] if e["symbol"] in rules["codes"]],
            "settlement_dates": source["calendars"][market]["settlement_dates"],
            "monthly_execution": [d for d in source["calendars"][market]["monthly_execution"] if rules["start"] <= d <= rules["end"]],
            "lots": {s: source["hk_lots"][s] for s in rules["codes"]} if market == "HK" else {}}
    native = ["agent/backtest/metrics.py", "agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
              "agent/backtest/engines/us_cash_account.py", "agent/backtest/runner.py", "agent/src/core/runner.py",
              "agent/src/tools/backtest_tool.py", "agent/src/tools/autopilot_tool.py", "agent/backtest/loaders/local_loader.py",
              "agent/src/skills/factor-research/SKILL.md", "agent/src/skills/strategy-dev-manager/SKILL.md"]
    native_paths = [ROOT / path for path in native] + [HERE / "signal_engine.py", HERE / "freeze.py", HERE / "run_native.py"]
    protocol["source_hashes"] = {str(path): sha(path) for path in native_paths}
    protected = [ROOT / p for p in ["agent/src/trading/longbridge_hk_paper.py", "agent/src/trading/longbridge_etf_paper.py", "agent/src/trading/longbridge_paper_runtime.py", "agent/src/trading/longbridge_paper_execution.py"]]
    for name in ["longbridge-paper-10000", "longbridge-paper-hk-100000"]:
        protected += [Path.home() / ".vibe-trading" / name / "execution_release.json",
                      Path.home() / "Library/LaunchAgents" / ("com.vibetrading." + name + ".plist")]
    protocol["protected_hashes"] = {str(p): sha(p) for p in protected if p.exists()}
    save(HERE / "protocol.json", protocol)
    prepared.update(protocol_sha256=sha(HERE / "protocol.json"), input_hashes=input_hashes)
    save(out / "prepared.json", prepared)
    save(HERE / "freeze_receipt.json", {"protocol_sha256": prepared["protocol_sha256"], "prepared_sha256": sha(out / "prepared.json"), "new_economic_results_seen": 0})
    print("FROZEN", prepared["protocol_sha256"], "accounts", protocol["expected_accounts"])


if __name__ == "__main__":
    main()
