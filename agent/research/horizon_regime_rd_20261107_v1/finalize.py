"""Evaluate historical minima in explicit isolated native lifecycle stores."""

import argparse
import sys

from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from src.hypotheses import HypothesisRegistry
from src.strategy_store.models import ArtifactStatus
from src.strategy_store.sqlite_store import SqliteStrategyStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", default="accounts_v3")
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    verified = read(out / "verification.json")
    store = SqliteStrategyStore(db_path=out / "strategy_store.db")
    hypotheses = HypothesisRegistry(path=out / "hypotheses.json")
    decisions = []
    evidence = [(row, store, hypotheses) for row in verified["accounts"]]
    follow = HERE / "runtime/hk_acceleration_v1"
    follow_manifest = read(follow / "manifest.json")
    for group in ("input_hashes", "score_sources", "source_hashes", "bridge_inputs"):
        for path, digest in follow_manifest[group].items():
            assert sha(path) == digest, path
    follow_store = SqliteStrategyStore(db_path=follow / "strategy_store.db")
    follow_hypotheses = HypothesisRegistry(path=follow / "hypotheses.json")
    evidence += [(row, follow_store, follow_hypotheses) for row in read(follow / "verification.json")["accounts"]]
    for row, owning_store, owning_hypotheses in evidence:
        historical_minimum = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
        reason = "Historical minima met; benched pending further evidence, not approved for deployment"
        if not historical_minimum:
            reason = ("Incomplete native run: UNKNOWN" if not row["complete"] else
                      f"Historical SDM minima failed: Sharpe={row['sharpe']:.6f}, drawdown={row['max_drawdown']:.6f}")
        status = ArtifactStatus.BENCHING if historical_minimum else ArtifactStatus.DISABLED
        art = owning_store.update_status(row["artifact_id"], status, reason=reason)
        assert art.status == status
        hyp = owning_hypotheses.update(row["hypothesis_id"], status="testing" if historical_minimum else "rejected", invalidation_notes=reason)
        history = owning_store.get_bench_history(row["artifact_id"])
        assert len(history) == (1 if row["complete"] else 0)
        if row["complete"]:
            assert any(x["backtest_run_dir"] == row["run_dir"] for x in hyp.run_cards)
        decisions.append({"key": row["key"], "artifact_id": row["artifact_id"], "status": status.value,
                          "hypothesis_status": hyp.status, "reason": reason, "bench_rows_preserved": len(history)})
    archived = []
    for batch, db_path in [
        ("accounts_v1", HERE / "runtime/accounts_v1/isolation_recovery/strategy_store.db"),
        ("accounts_v2", HERE / "runtime/accounts_v2/strategy_store.db"),
    ]:
        old_store = SqliteStrategyStore(db_path=db_path)
        items = old_store.list_artifacts()
        for artifact in items:
            old_store.update_status(artifact.id, ArtifactStatus.DISABLED, reason="Superseded research attempt; see isolation_recovery/alignment_correction evidence")
        archived.append({"batch": batch, "artifacts_disabled": len(items), "bench_history_retained": True})
    save(HERE / "lifecycle.json", {"decisions": decisions, "archived": archived,
                                   "approved_for_deployment": 0, "independent_oos": False})
    print("lifecycle_records", len(decisions), "benched", sum(x["status"] == "benching" for x in decisions))


if __name__ == "__main__":
    main()
