"""Complete native research metadata only; never activate a strategy."""

import json
import os
import sys

from common import HERE, ROOT, read, save


def main():
    out = HERE / "runtime/accounts_v1"
    assert read(out / "completion.json")["successes"] == 16
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.strategy_store.models import ArtifactStatus
    from src.tools.sdm_status_tool import SdmStatusTool

    store = get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    receipts = []
    for row in read(out / "accounts.json"):
        assert row["status"] == "ok" and row["financial_parity"]
        assert len(store.get_bench_history(row["artifact_id"])) == 1
        updated = store.update_status(row["artifact_id"], ArtifactStatus.BENCHING)
        assert updated.status == ArtifactStatus.BENCHING
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert detail["status"] == "ok"
        receipts.append({"key": row["key"], "artifact_id": row["artifact_id"], "status": updated.status.value,
            "role": "compatibility duplicate of already observed historical candidate;not new alpha", "detail": detail})
    save(HERE / "lifecycle.json", receipts)
    print("16 isolated compatibility artifacts marked benching;0active")


if __name__ == "__main__":
    main()
