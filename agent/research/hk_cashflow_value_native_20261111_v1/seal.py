"""Close native research records and seal the cash-account evidence."""
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys

from common import HERE,read,save,sha

DATA=HERE.parent/"hk_cashflow_inputs_native_20261111_v1"


def finalize(folder):
    verified=read(folder/"verified.json")
    os.environ.update(VIBE_TRADING_HOME=str(folder),VIBE_TRADING_HYPOTHESES_PATH=str(folder/"hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(folder/"strategy_store.db"))
    from src.config.accessor import reset_env_config
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    reset_env_config()
    assert get_store().db_path.resolve()==folder/"strategy_store.db"
    with sqlite3.connect((folder/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        artifacts=db.execute("select id from artifacts").fetchall()
    db.close()
    updated=[]
    for row in verified["accounts"]:
        status="exploring" if row["policy"]=="baseline" else "rejected"
        receipt=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row["hypothesis_id"],status=status,
            invalidation_notes="Fixed historical HK cash-flow yield comparison on the admitted pilot cohort."))
        assert receipt["status"]=="ok"
        updated.append(receipt)
    disabled=[json.loads(SdmStatusTool().execute(action="disable",artifact_id=artifact,reason="Historical research only"))
              for (artifact,) in artifacts]
    assert all(r["status"]=="ok" for r in disabled)
    save(folder/"lifecycle_receipts.json",dict(hypotheses=updated,artifacts=disabled))
    with sqlite3.connect(folder/"strategy_store.db") as db:
        assert db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]==0
    db.close()
    with sqlite3.connect((folder/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("select distinct status from artifacts").fetchall()==[("disabled",)]
        assert db.execute("select count(*) from bench_history").fetchone()[0]==verified["actual_benches"]
    db.close()


def report(results):
    lines=["# 港股经营现金流估值组合","",
           "港交所 2019 年末历史 50 股中的 10 家试点公司，2021–2026 年 9 月。"
           "原组合为 252–21 日动量和 63 日低波动等权排名。候选沿用 75% 原排名并加入 25% 经营现金流收益率排名。"
           "每月同池选股，月末收盘评分，下一实际开盘成交。", "",
           "| 成本 | 未知应收估值 | 原净年化 | 新净年化 | 原最大回撤 | 新最大回撤 |",
           "|---|---|---:|---:|---:|---:|"]
    indexed={(r["policy"],r["cost"],r["claim"]):r for r in results["accounts"]}
    for row in results["comparisons"]:
        cost="标准" if row["cost"]=="standard" else "双倍"
        claim="零" if row["claim"]=="zero" else "毛额"
        a,b=(indexed[p,row["cost"],row["claim"]] for p in ("baseline","ocfy_blend"))
        lines.append(f"| {cost} | {claim} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | "
                     f"{abs(a['max_drawdown']):.2%} | {abs(b['max_drawdown']):.2%} |")
    lines+=["",
            "同条件 Vibe-Trading 原生流程完成 8 个现金账户。港币 100,000、Top 3、80%目标预算，"
            "采用整手、T+2、前日成交量容量及期末清仓。"
            "沿用港股历史扩池研究合同中的整手表回溯及股息情景，券商实付与历史整手认证仍缺。"
            "未知应收以毛额和零估值两种情景运行，差异同时影响净值和实际交易路径。", "",
            "标准成本毛额情景的年化差为 +0.15 个百分点，最大回撤加深 0.28 个百分点。"
            "标准成本零估值情景的年化差为 −2.32 个百分点，6 个月配对区块的家族校正区间约为 "
            "−6.53 至 +1.49 个百分点。"
            "双倍成本的两种应收情景均出现年化下降和回撤加深。因子预测、账户经济性与统计门槛均未通过。", "",
            "首个账户已写入原生 bench 后，外层审计因缺少回放切分字段中止。"
            "按已冻结的切分日期补做独立审计，保留原 bench 和中止日志。", "",
            "[财报及因子来源](../hk_cashflow_inputs_native_20261111_v1/README.md) · "
            "[原生账户和统计](results.json) · [封存](completion.json)",""]
    (HERE/"README.md").write_text("\n".join(lines))


def main():
    results=read(HERE/"results.json")
    assert results["actual_benches"]==8 and not results["gates"]["passed"]
    inputs=read(DATA/"completion.json")
    assert inputs["admitted_issuer_years"]==67 and inputs["native_factor_analysis_calls"]==18
    files={HERE/name for name in ("protocol.json","results.json","prepare.py","verify.py","recover.py",
                                  "run_native.py","evaluate.py","seal.py","monthly_native_returns.csv","hk_v1.log","hk_remaining_v1.log")}
    for name in ("hk_v1","hk_remaining_v1"):
        folder=HERE/"runtime"/name
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--finalize-batch", name],check=True)
        files.update(folder/f for f in ("verified.json","batch_manifest.json","strategy_store.db","accounts.json",
                                         "lifecycle_receipts.json","tool_receipts.json"))
        if name=="hk_v1":
            files.update(folder/f for f in ("recovered_completion.json","recovered_account_audits.json"))
        else:
            files.add(folder/"completion.json")
    files.add(HERE/"runtime/inputs_HK_v1/prepared.json")
    for row in results["accounts"]:
        run=Path(row["run_dir"])
        files.update(run/f for f in ("config.json","state.json","research_provenance.json","backtest_tool_receipt.json",
               "bench_readback.json","independent_selection_audit.json","artifacts/equity.csv","artifacts/fills.jsonl",
               "artifacts/positions.csv","artifacts/cash_account_journal.json","artifacts/corporate_action_journal.json"))
    report(results)
    files.add(HERE/"README.md")
    digests={str(f.relative_to(HERE)):sha(f) for f in sorted(files)}
    save(HERE/"completion.json",dict(stage_complete=True,broader_goal_complete=False,actual_benches=8,
          source_stage_sha256=sha(DATA/"completion.json"),prediction_gate=False,economic_gate=False,
          orders_submitted=0,services_changed=0,sha256=digests))
    assert all(sha(HERE/f)==digest for f,digest in read(HERE/"completion.json")["sha256"].items())
    print("SEALED_ACCOUNTS",len(digests),flush=True)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--finalize-batch":
        assert sys.argv[2] in ("hk_v1","hk_remaining_v1")
        finalize(HERE/"runtime"/sys.argv[2])
    else:
        main()
