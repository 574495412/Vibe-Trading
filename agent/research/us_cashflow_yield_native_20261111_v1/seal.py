"""Seal native economic results and the independent source pilot."""
from pathlib import Path
import json
import os
import sqlite3

from common import HERE,read,save,sha

LABELS={"baseline":"原多因子组合","ocfy_blend":"加入经营现金流收益率","fcfy_blend":"加入自由现金流收益率"}


def report(results):
    cover=results["input_review"]
    rows=[
        "# 美股现金流估值多因子研究","",
        "完成 30 次 Vibe-Trading 原生因子检验和 12 个原生现金账户。"
        "经营现金流收益率和自由现金流收益率的两种固定组合均未通过联合门槛。","",
        "## 原生账户","",
        "| 方案 | 标准成本净年化 | 最大回撤 | 双倍成本净年化 | 最大回撤 |",
        "|---|---:|---:|---:|---:|"]
    accounts={(r["policy"],r["cost"]):r for r in results["accounts"] if r["claim"]=="zero"}
    for policy,label in LABELS.items():
        values=[]
        for cost in ("standard","stress"):
            account=accounts[policy,cost]
            values.extend((f"{account['calendar_cagr']:.2%}",f"{abs(account['max_drawdown']):.2%}"))
        rows.append(f"| {label} | "+" | ".join(values)+" |")
    rows += [
        "",
        "2023-04 至 2026-09，美元 10,000，固定历史股票池，按月末评分、下一实际开盘执行。"
        "保留整股、结算现金、已知公司行动、最多一次主动换股及期末清仓。"
        "候选以 75% 原评分排名加 25% 单一现金流收益率排名组成。两种权利估值下净值路径相同。",
        "",
        "## 信号与数据","",
        f"共同股票池每月 {cover['monthly_pool_min']}–{cover['monthly_pool_max']} 只股票，"
        f"覆盖原可用的 {cover['eligible_cells']:,} 个股票月中的 {cover['common_cells']:,} 个。"
        f"经营现金流收益率单独可用 {cover['operating_yield_cells']:,} 个。"
        f"复核了 {results['annual_issuer_input_parity_count']} 份历史发行人输入与原封存摘要一致。"
        "共同池排除金融和房地产，要求两种收益率均可计算。基准使用同一共同池。",
        "",
        "同年度、同申报版本的经营现金流与已报现金资本开支采用美元。分母是信号日名义收盘价乘以按已知拆股调整的已披露股数。"
        "股数观测日至信号日最多 183 天，财报按受理时间再加一小时入模。缺失的资本开支保留为空。"
        "当前资料是可观察历史的当前抓取版本，后续回购、增发及最新股本无法从旧申报完整恢复。",
        "",
        "| 信号 | 次月收益秩 IC，全期 | 次月收益秩 IC，历史回放 |",
        "|---|---:|---:|"]
    signal_names={"baseline":"原评分","raw_ocfy":"经营现金流收益率","raw_fcfy":"自由现金流收益率",
                  "ocfy_blend":"经营现金流组合","fcfy_blend":"自由现金流组合"}
    for id_, label in signal_names.items():
        d={r["split"]:r["result"]["ic_mean"] for r in results["factors"]
           if r["factor"]==id_ and r["horizon"]=="next_month_end"}
        rows.append(f"| {label} | {d['all']:.4f} | {d['replay']:.4f} |")
    rows += ["", "标准成本下，经营现金流组合相对同池基准的家族校正区间为 "
             "−62.45 至 −8.40 个百分点，自由现金流组合为 −55.09 至 6.78 个百分点。"
             "使用 6 个月配对区块及 100,000 次抽样，另做 3 和 12 个月区块。研究仍缺独立未来样本。",
             "", "## 港股来源试点","",
             "用长和和腾讯的 2022 年原始财报核对经营现金流和年末股数，按 2023 年 4 月末历史报价计算市值代理。"
             "腾讯人民币分子使用当时已公开的汇率。腾讯现金流表将物业、厂房及设备、在建工程与投资物业放在同一支出行，"
             "严格对应美股 PP&E 现金支出的自由现金流收益率保持未知。长和的独立固定资产现金支出用于港股口径示例。"
             "港股已核验的 2019 年末历史 50 股池可用于后续补数，目前只完成两家公司年度样本。",
             "",
             "## 方法来源","",
             "- French 的现金流对价格组合使用利润、折旧及可得递延税款。OpenSourceAP 的 cfp 实现更接近经营现金流除以市值。"
             "S&P 指数定义采用经营现金流减固定资产现金开支，再与股息收益率组合。"
             "[French](https://mba.tuck.dartmouth.edu/pages/Faculty/ken.french/Data_Library/det_port_form_cfp.html) "
             "[固定 GitHub 实现](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/cfp.py) "
             "[S&P 指数方法](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-dividend-and-free-cash-flow-yield-index.pdf)",
             "- [港股原始披露与字段核对](hk_cashflow_source_pilot.json) · [公共来源核对](source_review.json) · [账户与因子明细](results.json) · [封存清单](completion.json)",""]
    (HERE/"README.md").write_text("\n".join(rows))


def main():
    results=read(HERE/"results.json")
    pilot=read(HERE/"hk_cashflow_source_pilot.json")
    batch=HERE/"runtime/us_recent_v1"
    assert results["actual_benches"]==12 and all(not r["passed"] for r in results["gates"].values())
    os.environ.update(VIBE_TRADING_HOME=str(batch),VIBE_TRADING_HYPOTHESES_PATH=str(batch/"hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(batch/"strategy_store.db"))
    from src.config.accessor import reset_env_config
    from src.strategy_store._shared import get_store
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    reset_env_config()
    assert get_store().db_path.resolve()==batch/"strategy_store.db"
    with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro",uri=True) as db:
        artifacts=db.execute("select id from artifacts").fetchall()
    db.close()
    updates=[]
    for row in results["accounts"]:
        status="exploring" if row["policy"]=="baseline" else "rejected"
        receipt=json.loads(UpdateHypothesisTool().execute(hypothesis_id=row["hypothesis_id"],status=status,
                           invalidation_notes="Observed historical cash flow yield comparison under frozen rules."))
        assert receipt["status"]=="ok"
        updates.append(receipt)
    retired=[json.loads(SdmStatusTool().execute(action="disable",artifact_id=artifact,reason="Historical research only"))
             for (artifact,) in artifacts]
    assert all(row["status"]=="ok" for row in retired)
    save(batch/"lifecycle_receipts.json",dict(hypotheses=updates,artifacts=retired))
    with sqlite3.connect(batch/"strategy_store.db") as db:
        assert db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]==0
    db.close()
    with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        assert db.execute("select distinct status from artifacts").fetchall()==[("disabled",)]
        assert db.execute("select count(*) from bench_history").fetchone()[0]==12
    db.close()
    assert len(pilot["rows"])==2
    report(results)
    filenames=("README.md","results.json","hk_cashflow_source_pilot.json","source_review.json","sources.json","tests.log",
               "protocol.json","freeze_receipt.json","prepare.py","evaluate.py","seal.py","verify.py",
               "hk_source_pilot.py","monthly_native_returns.csv")
    files={HERE/name for name in filenames}
    files.update(batch/name for name in ("completion.json","verified.json","strategy_store.db",
                                         "lifecycle_receipts.json","tool_receipts.json"))
    prep=HERE/"runtime/inputs_US_recent_v2"
    files.update(prep/name for name in ("prepared.json","factor_receipts.json","input_review.json","admitted_issuer_months.json"))
    stage=HERE/"runtime/source_material"
    files.add(stage/"hk_pilot_downloads.json")
    for row in list(read(HERE/"sources.json").values())+read(stage/"hk_pilot_downloads.json"):
        if "path" in row:
            assert sha(row["path"])==row["sha256"]
            files.add(Path(row["path"]))
    for row in pilot["rows"]:
        assert sha(row["original_pdf"])==row["source_sha256"]
        for page in row["native_pages"]:
            assert sha(page["path"])==page["sha256"]
            files.add(Path(page["path"]))
    for row in results["accounts"]:
        run=Path(row["run_dir"])
        files.update(run/name for name in ("state.json","research_provenance.json","config.json",
                    "bench_readback.json","backtest_tool_receipt.json","independent_selection_audit.json",
                    "artifacts/equity.csv","artifacts/fills.jsonl","artifacts/positions.csv","artifacts/cash_account_journal.json"))
    for row in results["factors"]:
        out=Path(row["result"]["output_dir"])
        files.update(out/name for name in ("ic_series.csv","ic_summary.json","group_equity.csv"))
    digests={str(path.relative_to(HERE)):sha(path) for path in sorted(files)}
    save(HERE/"completion.json",dict(us_stage_complete=True,broader_goal_complete=False,us_native_benches=12,
         us_factor_analysis_calls=30,hk_pilot_issuer_years=2,hk_strategy_benches=0,sha256=digests))
    assert all(sha(HERE/file)==digest for file,digest in read(HERE/"completion.json")["sha256"].items())
    print("SEALED",len(digests),flush=True)


if __name__=="__main__":
    main()
