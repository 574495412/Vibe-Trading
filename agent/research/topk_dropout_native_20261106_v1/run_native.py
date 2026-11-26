"""Run a paired Top-K and holdings-aware dropout study through Vibe's native tools."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
from factor_round import CANDIDATES, prepare_candidates
from holx_repair import repair_holx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = HERE.parent / "high52_momentum_native_20261106_v1"
QLIB = ROOT.parent / "qlib"
QLIB_REVISION = "54355232463878d2eebb91fe0ee5fa7fa1f5976c"
SOURCE_URL = f"https://github.com/microsoft/qlib/blob/{QLIB_REVISION}/qlib/contrib/strategy/signal_strategy.py#L74"
FACTOR_ID = "core_momentum_252_21"
REPLACEMENT_LIMITS = {"top10": 10, "drop1": 1, "drop2": 2, "drop3": 3, **dict.fromkeys(CANDIDATES, 1)}


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare_inputs(out, baselines):
    from src.factors.registry import Registry
    from src.tools.factor_analysis_tool import FactorAnalysisTool

    prepared = read(PRIOR / "prepared.json")
    price_folder = PRIOR / "inputs/US"
    baseline = Path(baselines[0]["run_dir"])
    original = read(baseline / "research_provenance.json")
    bridge = baseline / "data_bridge.yaml"
    assert sha(bridge) == original["bridge_sha256"]
    for row in baselines:
        prior_run = Path(row["run_dir"])
        provenance = read(prior_run / "research_provenance.json")
        assert sha(prior_run / "config.json") == provenance["config_sha256"]
        assert sha(prior_run / "data_bridge.yaml") == provenance["bridge_sha256"]
        # Different original run directories can only have identical input bytes.
        assert {Path(p).name: h for p, h in provenance["inputs"].items()} == {
            Path(p).name: h for p, h in original["inputs"].items()
        }
    for path, digest in original["inputs"].items():
        assert sha(Path(path)) == digest, path

    factor_file = price_folder / "factors/MOM.csv"
    return_file = price_folder / "factors/returns.csv"
    factor_inputs = [factor_file, return_file, price_folder / "total_return.csv", price_folder / "eligible.csv"]
    for path in factor_inputs:
        assert sha(path) == prepared["input_hashes"][str(path)], path
    close = pd.read_csv(factor_inputs[2], index_col=0, parse_dates=True)
    eligible = pd.read_csv(factor_inputs[3], index_col=0, parse_dates=True)
    frozen = pd.read_csv(factor_file, index_col=0, parse_dates=True)
    rebuilt = (
        Registry()
        .compute(
            FACTOR_ID,
            {
                "close": close,
                "cash_dividend": close * 0,
                "split_ratio": close * 0 + 1,
            },
        )
        .reindex(index=frozen.index, columns=frozen.columns)
    )
    rebuilt = rebuilt.where(eligible.reindex_like(frozen))
    np.testing.assert_allclose(rebuilt, frozen, atol=1e-10, rtol=0, equal_nan=True)
    factor_result = read_factor_result(FactorAnalysisTool(), factor_file, return_file, out / "factor" / FACTOR_ID)
    save(out / "factor_result.json", factor_result)
    save(
        out / "prepared.json",
        {
            "prior_protocol_sha256": sha(PRIOR / "protocol.json"),
            "prior_prepared_sha256": sha(PRIOR / "prepared.json"),
            "bridge_source": str(bridge),
            "bridge_inputs": original["inputs"],
            "factor_id": FACTOR_ID,
            "factor_inputs": {str(path): sha(path) for path in factor_inputs},
            "factor_values_reconciled": int(frozen.notna().sum().sum()),
            "monthly_signal_dates": [str(d.date()) for d in frozen.index],
            "eligibility_counts": eligible.reindex_like(frozen).sum(axis=1).astype(int).tolist(),
        },
    )
    return bridge


def read_factor_result(tool, factor_file, return_file, output):
    result = json.loads(
        tool.execute(
            factor_csv=str(factor_file),
            return_csv=str(return_file),
            output_dir=str(output),
            n_groups=5,
        )
    )
    assert result["status"] == "ok", result
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    experiments = parser.add_mutually_exclusive_group()
    experiments.add_argument("--follow-up", action="store_true", help="Run the frozen limit-2 and limit-3 comparison")
    experiments.add_argument("--factor-round", action="store_true", help="Run the frozen candidate-factor comparison")
    experiments.add_argument("--holx-repair", action="store_true", help="Run the frozen HOLX event-only correction")
    experiments.add_argument(
        "--holx-ea-repair", action="store_true", help="Run the frozen HOLX and EA event correction"
    )
    experiments.add_argument("--residual-round", action="store_true", help="Run the frozen residual-momentum blend")
    experiments.add_argument(
        "--horizon-round", action="store_true", help="Run the frozen intermediate and high52 trial"
    )
    experiments.add_argument("--earnings-round", action="store_true", help="Run the frozen quarterly earnings overlay")
    experiments.add_argument("--horizon-blend", action="store_true", help="Run the frozen equal-rank horizon blend")
    experiments.add_argument("--seasonal-round", action="store_true", help="Run the frozen same-month seasonal overlay")
    experiments.add_argument("--filing-round", action="store_true", help="Run the frozen filing response overlay")
    experiments.add_argument("--filing-lineage", action="store_true", help="Recheck both arms after SEC filer succession")
    experiments.add_argument("--aggressive-round", action="store_true", help="Run the two frozen recent-trend overlays")
    experiments.add_argument("--combined-round", action="store_true", help="Run the frozen acceleration and filing blend")
    experiments.add_argument("--intermediate-combined", action="store_true", help="Add intermediate momentum to the blend")
    experiments.add_argument("--regime-components", action="store_true", help="Rebench the regime candidate components")
    experiments.add_argument("--regime-round", action="store_true", help="Run fixed and expanding regime selectors")
    args = parser.parse_args()
    include_ea = (
        args.holx_ea_repair
        or args.residual_round
        or args.horizon_round
        or args.earnings_round
        or args.horizon_blend
        or args.seasonal_round
        or args.filing_round
        or args.filing_lineage
        or args.aggressive_round
        or args.combined_round
        or args.intermediate_combined
        or args.regime_components
        or args.regime_round
    )
    repair = args.holx_repair or include_ea
    modes = ("drop2", "drop3") if args.follow_up else ("top10", "drop1")
    protocol_path = HERE / ("protocol_follow_up.md" if args.follow_up else "protocol.md")
    if args.factor_round:
        modes = ("riskadj", "momrev")
        protocol_path = HERE / "protocol_factor_round_1.md"
    if repair:
        modes = ("drop1", "riskadj")
        protocol_path = HERE / (
            "protocol_factor_round_1_holx_ea.md" if args.holx_ea_repair else "protocol_factor_round_1_holx.md"
        )
    if args.residual_round:
        modes = ("residualblend",)
        protocol_path = HERE / "protocol_factor_round_2.md"
    if args.horizon_round:
        modes = ("intermediate", "high52")
        protocol_path = HERE / "protocol_factor_round_3.md"
    if args.earnings_round:
        modes = ("earnings_overlay",)
        protocol_path = HERE / "protocol_factor_round_4.md"
    if args.horizon_blend:
        modes = ("horizon_blend",)
        protocol_path = HERE / "protocol_factor_round_5.md"
    if args.seasonal_round:
        modes = ("seasonal_overlay",)
        protocol_path = HERE / "protocol_factor_round_6.md"
    if args.filing_round:
        modes = ("filing_overlay",)
        protocol_path = HERE / "protocol_factor_round_7.md"
    if args.filing_lineage:
        modes = ("drop1", "filing_overlay")
        protocol_path = HERE / "protocol_factor_round_7_lineage.md"
    if args.aggressive_round:
        modes = ("recent_overlay", "acceleration_overlay")
        protocol_path = HERE / "protocol_aggressive_round.md"
    if args.combined_round:
        modes = ("acceleration_filing",)
        protocol_path = HERE / "protocol_acceleration_filing.md"
    if args.intermediate_combined:
        modes = ("intermediate_acceleration_filing",)
        protocol_path = HERE / "protocol_intermediate_combined.md"
    if args.regime_components:
        modes = ("riskadj", "intermediate")
        protocol_path = HERE / "protocol_regime.md"
    if args.regime_round:
        modes = ("regime_fixed", "regime_learned")
        protocol_path = HERE / "protocol_regime.md"
    out = HERE / "runtime" / args.batch
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_ALLOWED_RUN_ROOTS=str(out),
        VIBE_TRADING_ALLOWED_FILE_ROOTS=os.pathsep.join([str(HERE), str(PRIOR)]),
        VIBE_TRADING_DATA_CACHE="false",
        PYTHONDONTWRITEBYTECODE="1",
        MPLCONFIGDIR=str(out / "matplotlib"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.strategy_store._shared import get_store
    from src.tools.autopilot_tool import (
        GenerateBacktestConfigTool,
        LinkAutopilotBacktestTool,
        ScaffoldSignalEngineTool,
    )
    from src.tools.backtest_tool import run_backtest
    from src.tools.hypothesis_tool import CreateHypothesisTool
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool

    assert subprocess.check_output(["git", "-C", str(QLIB), "rev-parse", "HEAD"], text=True).strip() == QLIB_REVISION
    save(
        out / "protocol.json",
        {
            "frozen_protocol": protocol_path.read_text(),
            "protocol_sha256": sha(protocol_path),
            "replacement_limits": {mode: REPLACEMENT_LIMITS[mode] for mode in modes},
            "holx_event_repair": repair,
            "ea_event_repair": include_ea,
            "qlib_commit": QLIB_REVISION,
            "qlib_source_url": SOURCE_URL,
            "qlib_source_sha256": sha(QLIB / "qlib/contrib/strategy/signal_strategy.py"),
            "qlib_example_sha256": sha(QLIB / "examples/benchmarks/LightGBM/workflow_config_lightgbm_Alpha158.yaml"),
            "vibe_head": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        },
    )
    baselines = [
        row for row in read(PRIOR / "runtime/main_v2/accounts.json") if row["market"] == "US" and row["name"] == "MOM"
    ]
    assert {(r["cost"], r["claim"]) for r in baselines} == {
        ("standard", "gross"),
        ("standard", "zero"),
        ("stress", "gross"),
        ("stress", "zero"),
    }
    bridge = prepare_inputs(out, baselines)
    bridges = dict.fromkeys(modes, bridge)
    if args.factor_round or repair:
        bridges.update(prepare_candidates(
            out, bridge, PRIOR / "inputs/US", read_factor_result, save, sha, modes,
            filing_lineage=args.filing_lineage or args.combined_round or args.intermediate_combined
        ))
    sources = [
        ROOT / rel
        for rel in [
            "agent/backtest/engines/base.py",
            "agent/backtest/engines/global_equity.py",
            "agent/backtest/engines/us_cash_account.py",
            "agent/backtest/engines/corporate_action_inputs.py",
            "agent/backtest/loaders/local_loader.py",
            "agent/backtest/runner.py",
            "agent/src/core/runner.py",
            "agent/src/tools/backtest_tool.py",
            "agent/src/factors/zoo/core/momentum_252_21.py",
        ]
    ]
    source_sha = {str(path): sha(path) for path in sources}
    if (args.factor_round or repair) and not args.filing_lineage:
        current_contract = (
            args.aggressive_round or args.combined_round or args.intermediate_combined
            or args.regime_components or args.regime_round
        )
        control = HERE / "runtime/factor_round_7_lineage" if current_contract else HERE
        archived = read(control / "results.json")["accounts"]
        for row in archived:
            if row["mode"] == "drop1":
                original = read(Path(row["run_dir"]) / "research_provenance.json")
                assert source_sha == original["source_sha256"], "execution or factor source drift"
    template = (HERE / "signal_engine.py").read_text()
    receipts = []
    accounts = []

    def call(tool, **kwargs):
        result = json.loads(tool.execute(**kwargs))
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": result})
        save(out / "tool_receipts.json", receipts)
        assert result["status"] == "ok", result
        return result

    for baseline in baselines:
        cfg = read(Path(baseline["run_dir"]) / "config.json")
        if repair:
            cfg = repair_holx(cfg, include_ea=include_ea)
        for mode in modes:
            max_replacements = REPLACEMENT_LIMITS[mode]
            key = f"{mode}_{baseline['cost']}_{baseline['claim']}"
            factor_id, source_url = CANDIDATES.get(mode, (FACTOR_ID, SOURCE_URL))
            rule = f"Monthly {factor_id}, equal-weight top 10, maximum elective replacements {max_replacements}."
            hypothesis = call(
                CreateHypothesisTool(),
                title=key,
                thesis="Compare monthly momentum replacement policies on the same frozen cash account.",
                status="testing",
                universe="US fixed 2022 issuer cohort",
                signal_definition=rule,
                data_sources=["local"],
                skills=["factor-research", "strategy-dev-manager"],
            )["hypothesis"]
            hid = hypothesis["hypothesis_id"]
            generated = call(
                GenerateBacktestConfigTool(),
                hypothesis_id=hid,
                start_date=cfg["start_date"],
                end_date=cfg["end_date"],
            )
            run = Path(generated["run_dir"])
            call(ScaffoldSignalEngineTool(), hypothesis_id=hid, run_dir=str(run))
            signal = run / "code/signal_engine.py"
            signal.write_text(template.replace("N_DROP = 1\n", f"N_DROP = {max_replacements}\n"))
            artifact = call(
                SdmRegisterTool(),
                artifact_type="strategy",
                name=f"native_topk_momentum_{key}",
                hypothesis_id=hid,
                universe="equity_us",
                source_url=source_url,
                signal_definition=rule,
                entry_rules="Monthly close score, next session open",
                exit_rules="Membership changes, company actions and terminal liquidation",
                position_sizing="Ten equal weights, whole shares, 1x",
                signal_engine_path=str(signal),
                developer="Qlib-inspired local Vibe adaptation",
                model_version=HERE.name,
                artifact_version=sha(signal),
                intended_use="historical comparison",
                limitations="Fixed US cohort and modeled cash executions on previously observed history.",
            )["artifact"]
            config_path = run / "config.json"
            save(config_path, {**cfg, "artifact_id": artifact["id"], "bench_type": "initial"})
            run_bridge = run / "data_bridge.yaml"
            run_bridge.write_bytes(bridges[mode].read_bytes())
            os.environ["VIBE_TRADING_LOCAL_DATA_CONFIG"] = str(run_bridge)
            save(
                run / "research_provenance.json",
                {
                    "protocol_sha256": sha(out / "protocol.json"),
                    "prepared_sha256": sha(out / "prepared.json"),
                    "config_sha256": sha(config_path),
                    "signal_sha256": sha(signal),
                    "bridge_sha256": sha(run_bridge),
                    "source_sha256": source_sha,
                    "baseline_config": str(Path(baseline["run_dir"]) / "config.json"),
                    "mode": mode,
                    "max_elective_replacements": max_replacements,
                },
            )
            print("START", key, flush=True)
            result = json.loads(run_backtest(str(run)))
            save(run / "backtest_tool_receipt.json", result)
            if result["status"] == "ok":
                call(LinkAutopilotBacktestTool(), hypothesis_id=hid, run_dir=str(run), notes=rule)
            benches = [asdict(row) for row in get_store().get_bench_history(artifact["id"])]
            save(run / "bench_readback.json", benches)
            call(SdmStatusTool(), action="detail", artifact_id=artifact["id"])
            accounts.append(
                {
                    "key": key,
                    "name": key,
                    "mode": mode,
                    "cost": baseline["cost"],
                    "claim": baseline["claim"],
                    "run_dir": str(run),
                    "status": result["status"],
                    "bench": result.get("bench_record"),
                    "artifact_id": artifact["id"],
                    "hypothesis_id": hid,
                    "prior_run_dir": baseline["run_dir"],
                }
            )
            save(out / "accounts.json", accounts)
            print("DONE", key, result["status"], result.get("bench_record"), flush=True)


if __name__ == "__main__":
    main()
