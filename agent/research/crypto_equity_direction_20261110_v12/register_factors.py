"""Record raw predictive validity separately;registration is not an account backtest."""

import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / "runtime/factor_store"
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"))
    sys.path.insert(0,str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.factors.registry import Registry
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    from src.strategy_store.models import ArtifactStatus
    results = read(HERE / "factor_summary.json")["diagnostics"]
    valid = all(r["predictive_power_gate"] for r in results)
    meta = Registry().get("core_equity_directional_balance_14").meta
    result = json.loads(SdmRegisterTool().execute(artifact_type="factor", name="HK_directional_balance14_v12",
        universe="equity_hk",formula_latex=meta["formula_latex"],theme=meta["theme"],columns_required=meta["columns_required"],
        developer="Local independent Python Wilder directional difference",model_version=HERE.name,
        artifact_version=sha(ROOT / "agent/src/factors/zoo/core/equity_directional_balance_14.py"),
        intended_use="unconditional historical factor diagnostic,not execution or independent alpha approval",limitations=meta["notes"]))
    assert result["status"] == "ok"
    aid = result["artifact"]["id"]
    reason = "All4 raw diagnostic gates pass" if valid else "Raw direction factor does not pass all4 window/horizon IC/IR/positive-ratio gates"
    reason += ";conditional account rules separately predeclared;no independentOOS/deployment"
    store = get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    if valid:
        store.update_status(aid,ArtifactStatus.BENCHING,reason=reason)
    else:
        assert json.loads(SdmStatusTool().execute(action="disable",artifact_id=aid,reason=reason))["status"] == "ok"
    detail=json.loads(SdmStatusTool().execute(action="detail",artifact_id=aid))
    assert detail["status"] == "ok" and not detail["bench_history"]
    save(HERE / "factor_lifecycle.json", {"artifact_id":aid,"factor_valid_all4":valid,
        "status":store.get_artifact(aid).status.value,"register":result,"detail":detail,"reason":reason,
        "factor_receipts_sha256":sha(HERE / "runtime/inputs_v1/factor_tool_receipts.json"),"financial_bench_rows":0})
    print("Recorded1factor diagnostic container;0financialbenches;not active")


if __name__ == "__main__":
    main()
