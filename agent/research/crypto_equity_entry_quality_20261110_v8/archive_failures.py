"""Disable only artifacts in the stopped isolated technical-failure batch."""

import json
import argparse
import os
import sys

from common import HERE, ROOT, read, save

parser = argparse.ArgumentParser()
parser.add_argument("--batch", default="accounts_v1")
parser.add_argument("--manifest", default="technical_failures.json")
args = parser.parse_args()

def main():
    out = HERE / "runtime" / args.batch
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store
    assert get_store().db_path.resolve() == (out / "strategy_store.db").resolve()
    failed = read(HERE / args.manifest)
    receipts = []
    for row in failed["accounts"] + failed["unstarted"]:
        aid = row["artifact_id"]
        if not aid:
            continue
        status = json.loads(SdmStatusTool().execute(action="disable", artifact_id=aid,
            reason="Retained technical failure/configurednotexecuted: missing explicit ADX bridge mapping;no NAV or financialbench evidence. Replaced by frozenv2,not retuned."))
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=aid))
        assert status["status"] == "ok" and detail["status"] == "ok" and not detail["bench_history"]
        receipts.append({"artifact_id": aid, "status": get_store().get_artifact(aid).status.value, "detail": detail})
    assert all(x["status"] == "disabled" for x in receipts)
    save(HERE / ("failure_lifecycle.json" if args.batch == "accounts_v1" else "failure_lifecycle_v2.json"), receipts)
    print("Disabled retained failure-batch artifacts", len(receipts))


if __name__ == "__main__":
    main()
