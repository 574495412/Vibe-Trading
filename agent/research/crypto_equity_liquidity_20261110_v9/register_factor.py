"""Record failed HK proxy-factor validity without altering the existing factor zoo."""

import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / "runtime/factor_store"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    factor = read(HERE / "factor_summary.json")
    assert len(factor["diagnostics"]) == 4 and not any(r["HK_predictive_power_gate"] for r in factor["diagnostics"])
    result = json.loads(SdmRegisterTool().execute(artifact_type="factor", name="HK_proxy_turnover20_v9",
        universe="equity_hk", formula_latex=r"mean_{20}((H+L+C)V/3)", theme=["liquidity"],
        columns_required=["high", "low", "close", "volume"],
        source_paper="Local proxy-input application of repository-ported gtja191_132, inspired by quote-turnover pairlist selection",
        developer="Local research adaptation;nativeRegistry computes existing factor",
        model_version=HERE.name, artifact_version=sha(ROOT / "agent/src/factors/zoo/gtja191/alpha_132.py"),
        intended_use="Historical HK proxy-factor diagnostics only",
        limitations="No newfactorzoo entry or originalreportedAMOUNT reproduction. HKD typicalprice-volume proxy;all4 native predictivepower gatesfail;conditionalentry accounttest separate;no independentOOS/deployment."))
    assert result["status"] == "ok", result
    aid = result["artifact"]["id"]
    status = json.loads(SdmStatusTool().execute(action="disable", artifact_id=aid,
        reason="All4 native HK factor_analysis IC/IR/positive-ratio gatesfailed;ICnegative,no signflip or parametersearch. Doesnot alter original CNfactor module."))
    detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=aid))
    assert status["status"] == "ok" and detail["status"] == "ok" and not detail["bench_history"]
    assert get_store().get_artifact(aid).status.value == "disabled"
    save(HERE / "factor_lifecycle.json", {"artifact_id": aid, "register": result, "disable": status, "detail": detail,
        "factor_valid_in_HK": False, "original_factor_zoo_unchanged": True, "registration_is_not_a_backtest": True})
    print("Recorded1disabled localHK factor application;0financialbenches")


if __name__ == "__main__":
    main()
