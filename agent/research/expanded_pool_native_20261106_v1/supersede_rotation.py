"""Archive the input version of the four US rotation accounts."""
import json
import os
import sys

from common import HERE, ROOT, R, read, save, sha


def main():
    replacement = R / "expanded_us_acm_native_20261106_v1"
    replacement_result = read(replacement / "verification.json")
    assert replacement_result["native_runs"] == replacement_result["complete"] == 4
    out = HERE / "runtime/main_v1"
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool

    rows = [x for x in read(HERE / "verification.json")["accounts"] if x["key"].startswith("US_ACM_")]
    assert len(rows) == 4
    reason = (
        "SUPERSEDED_INPUT_VERSION: complete 12-month feature history admitted in "
        "expanded_us_acm_native_20261106_v1. Original bench retained."
    )
    receipts = []
    for row in rows:
        for tool, arguments in [
            (SdmStatusTool(), {"action": "disable", "artifact_id": row["artifact_id"], "reason": reason}),
            (UpdateHypothesisTool(), {
                "hypothesis_id": row["hypothesis_id"],
                "status": "exploring",
                "invalidation_notes": reason,
            }),
        ]:
            result = json.loads(tool.execute(**arguments))
            assert result["status"] == "ok", result
            receipts.append({"tool": tool.name, "arguments": arguments, "result": result})
        assert len(get_store().get_bench_history(row["artifact_id"])) == 1

    save(HERE / "rotation_supersession.json", {
        "superseded_keys": [x["key"] for x in rows],
        "replacement_protocol": str(replacement / "protocol.json"),
        "replacement_protocol_sha256": sha(replacement / "protocol.json"),
        "reason": reason,
        "receipts": receipts,
    })


if __name__ == "__main__":
    main()
