"""Execute matched cash accounts using the owning native tool lifecycle."""

import argparse
from copy import deepcopy
import importlib.util
import sqlite3
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path
import pandas as pd
import re
import sys
import time

from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--markets", nargs="+", choices=["US","HK"], required=True)
    parser.add_argument("--policies", nargs="+")
    parser.add_argument("--costs", nargs="+")
    parser.add_argument("--claims", nargs="+")
    parser.add_argument("--only-case", nargs="+")
    args = parser.parse_args()
    frozen = read(HERE / 'implementation_freeze.json')
    for group in ('owner_hashes', 'input_hashes'):
        for path, digest in frozen[group].items():
            assert sha(path) == digest, path
    if len(args.markets) != 1:
        parser.error('Run each market in its own database and artifact directory')
    market = args.markets[0]
    prep_dir = HERE / "runtime" / args.prepared
    prep = read(prep_dir / "prepared.json")
    protocol = read(prep_dir / "protocol.json")
    cohort = prep['cohort']
    cohort_rules = protocol['cohorts'][cohort]
    assert market == cohort_rules['market']
    protocol['markets'] = {market:cohort_rules}
    assert sha(HERE / "protocol.json") == prep["protocol_sha256"]
    for path, digest in prep["source_and_input_hashes"].items():
        assert sha(path) == digest, path
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out), VIBE_TRADING_ALLOWED_FILE_ROOTS=str(HERE),
        VIBE_TRADING_DATA_CACHE="false", MPLCONFIGDIR=str(out / "matplotlib"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import get_env_config, reset_env_config
    reset_env_config()
    assert Path(get_env_config().paths.vibe_trading_strategy_store_db_path) == out / "strategy_store.db"
    assert Path(get_env_config().paths.vibe_trading_hypotheses_path) == out / "hypotheses.json"
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.tools.autopilot_tool import GenerateBacktestConfigTool, ScaffoldSignalEngineTool, LinkAutopilotBacktestTool
    from src.tools.backtest_tool import run_backtest
    from src.strategy_store._shared import get_store

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve(), "Research database isolation failed"
    save(out / "isolation_preflight.json", {"store": str(get_store().db_path), "hypotheses": str(out / "hypotheses.json"),
                                            "passed": True, "config_reset_before_tools": True})

    source_paths = [ROOT / path for path in (
        'agent/backtest/engines/stock_successor.py', 'agent/tests/test_cash_day_successor.py', 'agent/backtest/engines/cash_day_orders.py', 'agent/backtest/engines/stock_distribution_cil.py', 'agent/backtest/loaders/bensdorp_mrl_inputs.py', 'agent/src/tools/factor_analysis_tool.py', 'agent/src/quantlib/combination.py', 'agent/backtest/metrics.py', 'agent/backtest/engines/entry_feasibility.py', 'agent/backtest/engines/hk_lot_reductions.py', 'agent/backtest/engines/base.py', 'agent/backtest/engines/global_equity.py',
        'agent/backtest/engines/us_cash_account.py', 'agent/backtest/engines/known_cash_merger.py',
        'agent/backtest/engines/known_mixed_merger_cash.py', 'agent/backtest/engines/contingent_merger.py',
        'agent/backtest/engines/stock_merger_cil.py', 'agent/backtest/engines/corporate_action_inputs.py',
        'agent/backtest/loaders/local_loader.py', 'agent/backtest/loaders/monthly_volatility_inputs.py',
        'agent/backtest/runner.py', 'agent/src/core/runner.py', 'agent/src/tools/backtest_tool.py',
        'agent/src/tools/autopilot_tool.py', 'agent/src/factors/registry.py', 'agent/src/quantlib/volatility_budget.py',
    )] + [HERE / name for name in ('signal_engine.py','audit_cash.py','target_audit.py','calendar_score_audit.py','run_native.py','mrl_signal_engine.py','audit_day_policy.py','prepare.py')]
    source_hashes = {str(p): sha(p) for p in source_paths}
    for path in source_paths:
        archive = out / 'owner_sources' / path.relative_to(ROOT)
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(path.read_bytes())
    save(out / "protocol.json", protocol)
    save(out / "batch_manifest.json", {"prepared": str(prep_dir), "prepared_sha256": sha(prep_dir / "prepared.json"),
                                      "source_hashes": source_hashes, "cohort":cohort, "markets": args.markets, "selected_policies": args.policies or protocol["markets"][market]["policies"], "selected_costs": args.costs or protocol["costs"], "selected_claims": args.claims or protocol["claim_scenarios"], "only_case":args.only_case})
    receipts, accounts = [], []
    immutable_prices, storage_links = {}, []
    # Seed the content cache from an already sealed account with exactly the
    # same native quote inputs. A new artifact is linked only after SHA equality.
    for path in (Path(prep['markets'][market]['prior_run'])/'artifacts').glob('ohlcv_*.csv'):
        immutable_prices[sha(path)] = path

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        if result.get("status") != "ok":
            raise RuntimeError(result)
        return result

    from src.factors.registry import Registry
    factors = []
    factor_ids = list(protocol['factor_ids'])

    for alpha_id in factor_ids:
        meta = Registry().get(alpha_id).meta
        artifact = call(SdmRegisterTool(), artifact_type='factor', name=alpha_id + '_' + HERE.name,
                        universe=f'equity_{market.lower()}', source_paper='Pinned TuringTrader Bensdorp daily MRL;strategy,not a new factor',
                        source_url=protocol['references'][0], formula_latex=meta['formula_latex'],
                        theme=meta['theme'], columns_required=meta['columns_required'] + meta.get('extras_required', []),
                        developer='Local Vibe research', model_version=HERE.name,
                        intended_use='Historical diagnostic research only', limitations='; '.join(protocol['limitations']))['artifact']
        factors.append({'artifact_id': artifact['id'], 'registry_id': alpha_id, 'registry_meta': meta,
                        'factor_diagnostics': str(prep_dir / 'factor_receipts.json')})
    save(out / 'factor_registration.json', {'factors': factors, 'note': 'Native factor diagnostics are not strategy account benches'})

    audit_owner = HERE / 'audit_cash.py'
    audit_spec = importlib.util.spec_from_file_location('per_account_audit', audit_owner)
    audit_module = importlib.util.module_from_spec(audit_spec)
    audit_spec.loader.exec_module(audit_module)
    immediate_audits = []
    template = (HERE / "signal_engine.py").read_text()
    for market in args.markets:
        rules = protocol["markets"][market]
        prepared = prep["markets"][market]
        assert sha(prepared["bridge"]) == prepared["bridge_sha256"]
        assert sha(prepared["base_config"]) == prepared["base_config_sha256"]
        for path, digest in prepared["input_hashes"].items():
            assert sha(path) == digest, path
        base = read(prepared["base_config"])
        assert sha(prepared['budget_path'])==prepared['budget_sha256']
        budget_schedule=pd.read_csv(prepared['budget_path'],float_precision='round_trip')
        assert list(budget_schedule.execution)==prepared['calendars']['monthly']['executions']
        assert list(budget_schedule.decision)==prepared['calendars']['monthly']['decisions']
        for horizon in protocol["native_account_horizons"]:
            for policy in args.policies or rules["policies"]:
                assert policy in protocol["policies"]
                prepared = dict(prep['markets'][market], score_policy='baseline')
                if policy != 'baseline':
                    prepared = {**prepared, **prep['expanded']}
                effective_policy = 'baseline' if policy == 'expanded_baseline' else policy
                policy_rules = {**rules, **protocol.get("policy_overrides", {}).get(policy, {})}
                for cost in args.costs or protocol["costs"]:
                    assert cost in protocol["costs"]
                    for claim in args.claims or protocol["claim_scenarios"]:
                        assert claim in protocol["claim_scenarios"]
                        case_horizon = "daily" if policy == "mrl_source" else horizon
                        key = f"{cohort}_{case_horizon}_{policy}_{cost}_{claim}"
                        if args.only_case and key not in args.only_case:
                            continue
                        began = time.monotonic()
                        row = {"key": key, "market": market, "cohort":cohort, "horizon": case_horizon, "policy": policy, "cost": cost, "claim": claim}
                        assert __import__('shutil').disk_usage(HERE).free > 300*1024**2
                        print("START", key, flush=True)
                        try:
                            h = call(CreateHypothesisTool(), title=key, status="testing", universe=f"equity_{market.lower()}",
                                     thesis="Execution-only completion of unchanged pinned daily MRL through sourced close succession;original503 and expanded504 adaptive controls;no after-result tuning.",
                                     signal_definition=protocol["policies"][policy], data_sources=["local"],
                                     skills=["factor-research", "strategy-dev-manager"],
                                     invalidation_notes="Previously observed fixed cohort; no independent OOS or deployment qualification.")["hypothesis"]
                            hid = h["hypothesis_id"]
                            row["hypothesis_id"] = hid
                            g = call(GenerateBacktestConfigTool(), hypothesis_id=hid, start_date=base["start_date"], end_date=base["end_date"])
                            run = Path(g["run_dir"])
                            row["run_dir"] = str(run)
                            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
                            signal = (HERE / "mrl_signal_engine.py").read_text() if policy == "mrl_source" else template
                            exposures={row.execution:(row.decision,1. if policy=='full' else float(getattr(row,effective_policy)))
                                       for row in budget_schedule.itertuples(index=False)}
                            for name,value in {"SCORE_FIELD":f"score_{horizon}_{prepared['score_policy'] if policy!='benchmark' else 'benchmark'}",
                                               "DECISION_FIELD":f"decision_{horizon}", "TOP_K":policy_rules["top_k"],
                                               "BUDGET":policy_rules["budget"], "EXPOSURE_BY_EXECUTION":exposures}.items():
                                signal = re.sub(rf"(?m)^{name} = .+$", f"{name} = {value!r}", signal)
                            ast.parse(signal)
                            signal_file = run / "code/signal_engine.py"
                            signal_file.write_text(signal)
                            artifact = call(SdmRegisterTool(), artifact_type="strategy", name=key, hypothesis_id=hid,
                                            universe=f"equity_{market.lower()}", source_url=protocol["references"][0],
                                            signal_definition=protocol["policies"][policy],
                                            entry_rules=protocol["policies"][policy],
                                            exit_rules="MRL source nextdaystop/profitopen/fourthsessionclose;controls monthly rebalance;native actions/terminal",
                                            position_sizing=f"Top {policy_rules['top_k']}, budget {policy_rules['budget']}, native cash and lot constraints",
                                            signal_engine_path=str(signal_file), developer="Local Vibe social-source multifactor research",
                                            model_version=HERE.name, artifact_version=sha(signal_file),
                                            intended_use="Historical research only", limitations="; ".join(protocol["limitations"]))["artifact"]
                            row["artifact_id"] = artifact["id"]
                            cfg = deepcopy(read(prepared["base_config"]))
                            cfg.update(artifact_id=artifact["id"], bench_type="initial",
                                       rebalance_mask=prepared["calendars"][str(horizon)]["executions"])
                            prefix = market.lower()
                            cfg[prefix + "_unknown_cash_claim_value"] = claim
                            for event in cfg.get("us_corporate_actions", []):
                                if event.get("us_contingent_merger_contract"):
                                    event["right_scenario_mark"] = 0
                            scale = 1 if cost == "standard" else 2
                            cfg["slippage_" + prefix] = base["slippage_" + prefix] * scale
                            if market == "US":
                                cfg.update(us_commission=base["us_commission"] * scale, us_minimum_fee=base["us_minimum_fee"] * scale)
                            else:
                                cfg.update(hk_all_in_fee_bps=base["hk_all_in_fee_bps"] * scale, hk_minimum_fee=base["hk_minimum_fee"] * scale)
                            if policy == "mrl_source":
                                cfg.update(position_adjustment="hold", us_cash_day_orders=True, us_cash_day_successor_retirement=True)
                                cfg.pop("rebalance_mask", None)
                            save(run / "config.json", cfg)
                            bridge = run / "data_bridge.yaml"
                            bridge.write_bytes(Path(prepared["bridge"]).read_bytes())
                            os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(bridge)
                            save(run / "research_provenance.json", {
                                "protocol_sha256": prep["protocol_sha256"], "prepared_sha256": sha(prep_dir / "prepared.json"),
                                "config_sha256": sha(run / "config.json"), "signal_sha256": sha(signal_file),
                                "bridge_sha256": sha(bridge), "source_hashes": source_hashes, "case": dict(row),
                            })
                            result = json.loads(run_backtest(str(run)))
                            save(run / "backtest_tool_receipt.json", result)
                            row.update(status=result.get("status"), bench=result.get("bench_record"), error=result.get("error"))
                            if result.get("status") == "ok":
                                call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes="Pinned daily MRL and unchanged controls through native order/cash accounts")
                            benches = [asdict(b) for b in get_store().get_bench_history(artifact["id"])]
                            save(run / "bench_readback.json", benches)
                            row["bench_rows"] = len(benches)
                            call(SdmStatusTool(), action="detail", artifact_id=artifact["id"])
                            if result.get("status") != "ok":
                                call(SdmStatusTool(), action="disable", artifact_id=artifact["id"], reason="Incomplete native run; return evidence UNKNOWN")
                            else:
                                call(SdmStatusTool(), action="disable", artifact_id=artifact["id"], reason="Frozen Bensdorp MRL research study;observed history,not deployment")
                        except Exception as exc:
                            row.update(status="error", error=str(exc))
                        row["elapsed_seconds"] = round(time.monotonic() - began, 3)
                        accounts.append(row)
                        save(out / "accounts.json", accounts)
                        if row["status"] == "ok":
                            audit_protocol = deepcopy(protocol)
                            audit_protocol['markets'][market].update(protocol.get('policy_overrides', {}).get(policy, {}))
                            with sqlite3.connect((out / 'strategy_store.db').as_uri() + '?mode=ro', uri=True) as db:
                                db.row_factory = sqlite3.Row
                                audited = audit_module.audit_account(row, prepared, audit_protocol, db)
                            immediate_audits.append(audited)
                            save(out / 'per_account_audits.json', immediate_audits)
                            print('ACCOUNT_AUDIT_PASSED', key, flush=True)
                            for path in sorted((Path(row["run_dir"]) / "artifacts").glob("ohlcv_*.csv")):
                                digest = sha(path)
                                if digest in immutable_prices:
                                    canonical = immutable_prices[digest]
                                    temp = path.with_suffix(".dedup-tmp")
                                    assert not temp.exists()
                                    os.link(canonical, temp)
                                    assert sha(temp) == digest
                                    os.replace(temp, path)
                                    storage_links.append({"file": str(path), "canonical": str(canonical), "sha256": digest})
                                else:
                                    immutable_prices[digest] = path
                            save(out / "storage_deduplication.json", {"links": storage_links, "byte_content_unchanged": True})
                        print("DONE", key, row["status"], row.get("bench"), "seconds", row["elapsed_seconds"], flush=True)
    assert not args.only_case or {row["key"] for row in accounts}==set(args.only_case)
    assert source_hashes == {str(p): sha(p) for p in source_paths}, "Source drift during batch"
    save(out / "completion.json", {"attempts": len(accounts), "tool_success": sum(x["status"] == "ok" for x in accounts),
                                    "orders_submitted": 0, "services_changed": 0, "source_drift": False})


if __name__ == "__main__":
    main()
