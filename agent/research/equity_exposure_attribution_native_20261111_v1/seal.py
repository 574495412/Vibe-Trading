"""Summarize the completed Hong Kong exposure attribution."""
from pathlib import Path
import json
import os
import sqlite3

from common import HERE, ROOT, read, save, sha


def main():
    protocol = read(HERE/"protocol.json")
    batch = HERE/"runtime/hk_v1"
    verified = read(batch/"verified.json")
    assert verified["actual_benches"]==4 and not verified["failures"]
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_HYPOTHESES_PATH=str(batch/"hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/"strategy_store.db"))
    from src.config.accessor import reset_env_config
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    reset_env_config()
    assert get_store().db_path.resolve()==batch/"strategy_store.db"
    policy = "Historical exposure attribution uses already observed candidate paths and budgets."
    with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        artifacts = db.execute("select id from artifacts").fetchall()
    db.close()
    updated = [json.loads(UpdateHypothesisTool().execute(hypothesis_id=row["hypothesis_id"],status="exploring",
                                                        invalidation_notes=policy)) for row in verified["accounts"]]
    retired = [json.loads(SdmStatusTool().execute(action="disable",artifact_id=artifact,reason=policy)) for (artifact,) in artifacts]
    assert all(r["status"]=="ok" for r in updated+retired)
    save(batch/"lifecycle_receipts.json",dict(hypotheses=updated,artifacts=retired))
    with sqlite3.connect(batch/"strategy_store.db") as checkpoint:
        assert checkpoint.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]==0
    checkpoint.close()
    with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("select distinct status from artifacts").fetchall()==[("disabled",)]
        assert db.execute("select count(*) from bench_history").fetchone()[0]==4
    db.close()

    checks = []
    lines = ["# 港股持仓相关性研究的敞口归因", "",
             "沿用相同多因子选股排序和原生港股现金账户。两个归因对照分别使用已观察到的逐月目标预算，"
             "及按标准成本实际敞口比率估算的固定目标预算。固定预算为 "
             f"{protocol['fixed_budget']:.4%}。已完成 4 个原生现金账户。", "",
             "| 成本 | 方案 | 净年化 | 最大回撤 | 平均实际股票敞口 |",
             "|---|---|---:|---:|---:|"]
    labels = {"baseline":"原组合","candidate":"相关性约束","matched_schedule":"逐月匹配目标预算","scaled_budget":"固定降仓"}
    for cost,pair in protocol["accounts"].items():
        candidate = pair["candidate"]
        current = dict(pair)
        current.update({r["policy"]:r for r in verified["accounts"] if r["cost"]==cost})
        for name, row in current.items():
            cost_name = "标准" if cost=="standard" else "双倍"
            lines.append(f"| {cost_name} | {labels[name]} | {row['calendar_cagr']:.2%} | "
                         f"{abs(row['max_drawdown']):.2%} | {row['average_gross_exposure']:.2%} |")
            if name in pair:
                continue
            deviation = 100*(row["average_gross_exposure"]-candidate["average_gross_exposure"])
            checks.append(dict(policy=name,cost=cost,realized_exposure_difference_pp=deviation,
                               exposure_match=abs(deviation)<=protocol["close_enough_exposure_pp"],
                               cagr_difference=row["calendar_cagr"]-candidate["calendar_cagr"],
                               drawdown_improvement=row["max_drawdown"]-candidate["max_drawdown"]))
    assert len(checks)==4 and not any(c["exposure_match"] for c in checks)
    lines += ["", "标准成本下，逐月匹配目标仓位使实际股票敞口由原组合的 61.67% 降至 60.39%，"
              "最大回撤仍为 13.56%。相关性组合实际股票敞口为 56.40%，最大回撤 11.76%。"
              "固定降仓组的实际敞口为 48.12%，最大回撤 13.33%。", "",
              "两个成本档下，四个对照与相关性组合的平均实际股票敞口差均超过预设的 1 个百分点。"
              "整数交易单位、现金和换仓路径影响了目标预算向实际敞口的传导。"
              "当前证据仍无法单独量化分散持仓的回撤贡献。使用已观察结果设定的预算仅用于历史归因。", "",
              "[协议](protocol.json) · [账户与敞口明细](results.json) · [封存](completion.json)", ""]
    (HERE/"README.md").write_text("\n".join(lines))
    save(HERE/"results.json",dict(native_benches=4,accounts=verified["accounts"],
        reference_accounts=protocol["accounts"],comparisons=checks,descriptive=True,production_eligible=False))
    files=[HERE/name for name in ("README.md","results.json","protocol.json","prepare.py","run_native.py","verify.py","seal.py","signal_engine.py")]
    files.extend(batch/name for name in ("verified.json","strategy_store.db","lifecycle_receipts.json","tool_receipts.json","completion.json"))
    files.extend(HERE/"runtime/inputs_HK_v1"/name for name in ("prepared.json","budget_schedules.json"))
    for row in verified["accounts"]:
        run = Path(row["run_dir"])
        files.extend(run/name for name in ("state.json","backtest_tool_receipt.json","independent_selection_audit.json",
                                           "artifacts/equity.csv","artifacts/positions.csv","artifacts/target_positions.csv"))
    save(HERE/"completion.json",dict(stage_complete=True,native_benches=4,actual_exposure_matched=any(c["exposure_match"] for c in checks),
                                    sha256={str(path.relative_to(HERE)):sha(path) for path in files}))
    assert all(sha(HERE/path)==digest for path,digest in read(HERE/"completion.json")["sha256"].items())
    print("SEALED_HK",len(files),flush=True)


if __name__=="__main__":
    main()
