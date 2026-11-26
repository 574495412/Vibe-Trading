"""Keep isolated rejected strategies disabled; no running service writes."""
import json
import os
import sys
from common import HERE, ROOT, read, save

def lifecycle(out, rows):
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    import src.strategy_store._shared as shared

    # The factory follows reset config and creates a distinct isolated store per batch.
    store = shared.get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    from src.strategy_store.models import ArtifactStatus
    from src.tools.sdm_status_tool import SdmStatusTool

    updates = []
    for row in rows:
        is_candidate = row["policy"] in {"direction", "joint"}
        if is_candidate:
            decision = next(x for x in read(HERE / "decisions.json")["directional_admission"] if x["market"] == row["market"] and x["method"] == row["policy"])
            keep = all(decision[k].startswith("HISTORICAL_PASS") for k in ["campaign_gate", "monthly_gate"])
            reason = "campaign=" + decision["campaign_gate"] + "; monthly=" + decision["monthly_gate"]
        else:
            keep = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
            reason = "Historical comparison control only"
        reason += "; no independent validation or deployment approval"
        if keep:
            store.update_status(row["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            assert (
                json.loads(SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"], reason=reason))[
                    "status"
                ]
                == "ok"
            )
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert len(detail["bench_history"]) == int(row["complete"])
        status = store.get_artifact(row["artifact_id"]).status.value
        assert status != "active"
        updates.append(
            {
                "key": row["key"],
                "artifact_id": row["artifact_id"],
                "status": status,
                "reason": reason,
                "bench_rows": len(detail["bench_history"]),
            }
        )
    save(out / "lifecycle.json", updates)
    return updates


if __name__ == "__main__":
    updates = lifecycle(HERE / "runtime/accounts_v1", read(HERE / "results.json")["accounts"])
    save(HERE / "lifecycle.json", updates)
    print({s: sum(r["status"] == s for r in updates) for s in {r["status"] for r in updates}})
