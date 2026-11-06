"""Record historical decisions through native lifecycle tools; never deploy."""

import json
import os
import sys
from common import HERE, ROOT, read, save


def main():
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

    final = read(HERE / "verification.json")
    receipts = []
    rejected = 0

    def call(tool, **kwargs):
        r = json.loads(tool.execute(**kwargs))
        assert r["status"] == "ok", r
        receipts.append({"tool": tool.name, "arguments": kwargs, "result": r})

    for row in final["accounts"]:
        candidate = row["name"] in read(HERE / "protocol.json")["candidates"]
        status = "exploring"
        if row["market"] == "HK":
            reason = "SUPERSEDED_INPUT_VERSION: 2800 TRI adapter corrected in expanded_hk_pool_native_20261106_v1; original bench retained, not replacement evidence."
            call(SdmStatusTool(), action="disable", artifact_id=row["artifact_id"], reason=reason)
        elif not row["complete"]:
            reason = "UNKNOWN incomplete historical account: " + row.get(
                "failure_reason", row.get("reason", "inspect native failure")
            )
        elif candidate and final["decisions"][row["market"] + "_" + row["name"]] == "REJECTED":
            status = "rejected"
            rejected += 1
            reason = "REJECT_AS_REPLACEMENT: frozen source adaptation fails at least one matched historical CAGR excess5pp / maxDD35% requirement across standard/stress and gross/zero claims. Exact scenario metrics and controls in verification.json. No parameter rescue or IC/OOS/forwardprofit gate. Original source anomaly is not universally rejected."
            call(SdmStatusTool(), action="disable", artifact_id=row["artifact_id"], reason=reason)
        else:
            reason = (
                "Matched historical comparison retained; "
                + ("model threshold passed; data limits remain; " if candidate else "control account; ")
                + "no deployment or order authorization."
            )
        call(UpdateHypothesisTool(), hypothesis_id=row["hypothesis_id"], status=status, invalidation_notes=reason)
        call(SdmStatusTool(), action="detail", artifact_id=row["artifact_id"])
        assert len(get_store().get_bench_history(row["artifact_id"])) == row["bench_rows"]
        assert get_store().get_artifact(row["artifact_id"]).approver is None
    save(out / "final_lifecycle_receipts.json", receipts)
    save(
        HERE / "lifecycle_summary.json",
        {
            "calls": len(receipts),
            "rejected_account_hypotheses": rejected,
            "all_benches_preserved": True,
            "orders_submitted": 0,
            "decisions": final["decisions"],
            "source_adaptation": "Expanded independent native sleeves and pooled target execution; not original publisher return reproduction",
        },
    )
    print("native lifecycle calls", len(receipts), "rejected", rejected)


if __name__ == "__main__":
    main()
