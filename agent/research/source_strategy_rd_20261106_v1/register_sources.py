"""Read prior native registries; register source screening in an isolated store."""

import json
import os
import sqlite3
import sys
from capture_sources import HERE, ROOT, save, sha

runtime = HERE / "runtime/screening"
runtime.mkdir(parents=True, exist_ok=True)
os.environ.update(
    VIBE_TRADING_HOME=str(runtime), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(runtime / "strategy_store.db")
)
sys.path.insert(0, str(ROOT / "agent"))
from src.tools.sdm_status_tool import SdmStatusTool  # noqa: E402 - isolate runtime before importing native tools
from src.tools.sdm_register_tool import SdmRegisterTool  # noqa: E402

prior = []
for base in [
    "native_factor_migration_20261106_v1",
    "paper_factor_rd_20261106_v1",
    "multisource_factor_rd_20261106_v1",
    "return_risk_rd_20261106_v1",
]:
    for path in sorted((HERE.parent / base).rglob("strategy_store.db")):
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        records = [
            dict(row)
            for row in db.execute(
                "SELECT id,type,name,status,source_paper,source_url,signal_definition,formula_latex FROM artifacts"
            )
        ]
        db.close()
        prior.append({"path": str(path), "read_only": True, "records": records})
save(HERE / "prior_registry_inventory.json", prior)

receipts = []


def call(tool, **args):
    result = json.loads(tool.execute(**args))
    receipts.append({"tool": tool.name, "args": args, "result": result})
    save(runtime / "tool_receipts.json", receipts)
    if result.get("status") != "ok":
        raise ValueError(result)
    return result


existing = call(SdmStatusTool(), action="list")
if existing["count"]:
    raise RuntimeError("Screening registration already exists; inspect rather than duplicate")
catalog = json.loads((HERE / "source_catalog.json").read_text())
registered = []
for row in catalog["schemes"]:
    reason = row["screen_status"] + ": " + row["reason"]
    artifact = call(
        SdmRegisterTool(),
        artifact_type="strategy",
        name="source_screen_" + row["id"],
        universe=row["universe"],
        source_paper=row["title"],
        source_url=row["url"],
        signal_definition=row["entry_rules"],
        entry_rules=row["entry_rules"],
        exit_rules=row["exit_rules"],
        position_sizing=row["position_sizing"],
        developer="Local source audit on native Vibe workflow",
        model_version="source_strategy_rd_20261106_v1",
        artifact_version=sha(HERE / "source_catalog.json"),
        intended_use="Source screening only; not a backtest, profitable strategy, or trading permission",
        limitations=reason + "; risk: " + row["risk_management"],
    )["artifact"]
    if row["screen_status"] != "SOURCE_READY_ACCOUNT_ADAPTATION_REQUIRED":
        call(SdmStatusTool(), action="disable", artifact_id=artifact["id"], reason=reason)
    detail = call(SdmStatusTool(), action="detail", artifact_id=artifact["id"])
    registered.append(
        {"source_id": row["id"], "artifact_id": artifact["id"], "screen_status": row["screen_status"], "detail": detail}
    )
save(
    HERE / "screening_registration.json",
    {
        "prior_registries": len(prior),
        "prior_artifacts": sum(len(x["records"]) for x in prior),
        "registered": registered,
        "duplicate_notes": [
            "Prior HQM economic rejection retained.",
            "Prior CLENOW90 factor duplicate retained; complete Koker strategy blocked, not reactivated.",
            "hackingthemarkets/backtrader fork not counted as another scheme.",
        ],
        "native_bench_runs": 0,
        "source_screen_is_not_economic_evidence": True,
    },
)
print(
    json.dumps(
        {
            "sources_registered": len(registered),
            "prior_registries": len(prior),
            "prior_artifacts": sum(len(x["records"]) for x in prior),
            "native_backtests": 0,
        }
    )
)
