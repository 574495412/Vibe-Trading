"""Record failed unconditional factor validity separately from account returns."""

import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def main():
    out = HERE / "runtime/factor_store"
    assert not out.exists()
    out.mkdir(parents=True)
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.factors.registry import Registry
    from src.tools.sdm_register_tool import SdmRegisterTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store

    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    meta = Registry().get("core_equity_adx_14").meta
    summaries = read(HERE / "factor_summary.json")["diagnostics"]
    receipts = []
    for market in ["US", "HK"]:
        results = [x for x in summaries if x["market"] == market]
        assert len(results) == 4 and not any(x["predictive_power_gate"] for x in results)
        result = json.loads(SdmRegisterTool().execute(artifact_type="factor", name="core_equity_adx_14_" + market + "_v8",
            universe="equity_" + market.lower(), formula_latex=meta["formula_latex"], theme=meta["theme"],
            columns_required=meta["columns_required"], source_url=read(HERE / "protocol_v2.json")["indicator"]["upstream_source_url"],
            developer="Local independent Python Wilder ADX implementation", model_version=HERE.name,
            artifact_version=sha(ROOT / "agent/src/factors/zoo/core/equity_adx_14.py"),
            intended_use="unconditional historical factor diagnostic,not execution or validalpha approval",
            limitations=meta["notes"]))
        assert result["status"] == "ok", result
        aid = result["artifact"]["id"]
        reason = "All4 native raw-ADX factor_analysis windows/horizons fail predictivepower gate;IR<0.5. Conditionalentry account test is separate predeclared hypothesis. No independentOOS or deployment."
        status = json.loads(SdmStatusTool().execute(action="disable", artifact_id=aid, reason=reason))
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=aid))
        assert status["status"] == "ok" and detail["status"] == "ok" and not detail["bench_history"]
        assert get_store().get_artifact(aid).status.value == "disabled"
        receipts.append({"market": market, "artifact_id": aid, "register": result, "disable": status, "detail": detail,
            "factor_analysis_receipts_sha256": sha(HERE / "runtime/inputs_v1/factor_tool_receipts.json"),
            "factor_valid": False, "registration_is_not_a_backtest": True})
    save(HERE / "factor_lifecycle.json", receipts)
    print("Recorded2disabled factorvalidity records;0financialbenches")


if __name__ == "__main__":
    main()
