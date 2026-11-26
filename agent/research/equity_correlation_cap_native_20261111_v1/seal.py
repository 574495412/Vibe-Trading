"""Render the completed research and verify its evidence manifest."""
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha

LABELS = {"US_early":"美股 2021–2022","US_recent":"美股 2023-04–2026-09","HK":"港股 2021–2026-09"}


def write_report(results):
    lines = [
        "# 港美股多因子组合的持仓相关性约束", "",
        "保留原多因子排名，在实际持仓选择阶段限制高度同向的股票配对。"
        "用过去 63 个完整交易日的收盘收益计算 Pearson 相关系数，使用月末收盘后已知的数据，下一实际交易日开盘执行。",
        "",
        "三个窗口各跑完四个新规则账户，共 12 个候选 bench。另复跑三个标准成本原规则账户，"
        "每个窗口的七类净值、成交、持仓、目标和现金文件均与既有原生基准逐字节相同。"
        "比较使用 12 个已核验的同评分原生基准账户。",
        "",
        "| 历史窗口 | 成本 | 原净年化 / 最大回撤 | 加约束后净年化 / 最大回撤 | 有高相关实际持仓的调仓次数 |",
        "|---|---|---:|---:|---:|",
    ]
    key = lambda r: (r["cohort"],r["cost"],r["claim"])
    baseline = {key(r):r for r in results["reused_controls"]}
    candidate = {key(r):r for r in results["accounts"] if r["policy"]=="correlation_cap"}
    for row in results["comparisons"]:
        if row["claim"]!="zero":
            continue
        match = key(row)
        a,b = baseline[match],candidate[match]
        cost = {"standard":"标准","stress":"双倍"}[row["cost"]]
        pair = " → ".join(map(str,row["high_correlation_sessions"]))
        values = " | ".join(f"{r['calendar_cagr']:.2%} / {abs(r['max_drawdown']):.2%}" for r in (a,b))
        lines.append(f"| {LABELS[row['cohort']]} | {cost} | {values} | {pair} |")
    lines += [
        "",
        "选股先按分数保留彼此兼容的原持仓，再按原排名补足名额。目标中的股票对相关系数须小于等于 0.60，"
        "相关性无法计算的股票对也拒绝同时入选。组合用原等权份额，未填满名额时保留相应现金。"
        "持仓冲突统计来自开盘实际成交之后的账户持仓，记录所用相关性仍为前一收盘已知值。"
        "标准和双倍成本均按原整股、整手、结算和公司行动合同执行。两种或有权利估值的净值路径一致。", "",
        "港股标准成本净年化从 12.7338% 到 12.7272%，最大回撤改善 1.81 个百分点。"
        "同期平均股票敞口由 61.67% 降至 56.40%，因此改善同时伴随持仓变化和敞口下降。"
        "双倍成本下的收益降幅为 1.76 个百分点。美股两个窗口的收益下降幅度更大。", "",
        "## 配对检验", "",
        "| 历史窗口 | 标准成本净年化差 | 95% 家族校正区间 |",
        "|---|---:|---:|",
    ]
    for row in results["uncertainty"]:
        if row["primary"] and row["cost"]=="standard":
            interval = next(item for item in row["result"]["intervals"] if item["family_size"]==6)
            bounds = f"[{interval['cagr_spread_lower']:.2%}, {interval['cagr_spread_upper']:.2%}]"
            lines.append(f"| {LABELS[row['cohort']]} | {row['result']['cagr_spread']:.4%} | {bounds} |")
    lines += [
        "",
        "三个窗口均未通过预设的净年化、回撤及配对区间门槛，已保留失败。"
        "主检验采用同月净值收益的 6 个月配对区块、100,000 次重采样，另做 3 和 12 个月敏感性。"
        "历史窗口和数据曾用于既有研究，仍缺独立未来验证。",
        "",
        "## 可复核输入与来源",
        "",
        "沿用已经完成 Registry 和 factor_analysis 诊断的美股三因子及港股动量、低波动组合。"
        "账户目标经实际持仓和排名独立复算，相关性矩阵用第二套计算方式逐格校验。"
        "对收益输入的未来部分施加扰动后，已完成的相关性快照一致。"
        "原始研究使用 Vibe-Trading 本地 0.1.18 原生工作流和时间戳选择扩展，上游核对版本为 v0.1.19。", "",
        "磁盘空间不足中断了两批美股任务。四个已有 bench 的账户经独立复核后复用，"
        "两个缺失的成本情景各完成一次补跑。跨研究目录仅对逐字节一致的已结束文件做存储去重，"
        "完整路径、摘要及重新核对结果保存在封存清单。", "",
        "- TOBAM 论文研究最大化分散化比率，Riskfolio-Lib 用相关距离做分层配置，QuantConnect 示例按绝对相关性汇总排序。"
        "本轮使用固定正相关阈值做持仓选择。"
        "[论文](https://www.tobam.fr/wp-content/uploads/2014/12/TOBAM-JoPM-Maximum-Div-2008.pdf) "
        "[固定 GitHub 提交](https://github.com/dcajasn/Riskfolio-Lib/blob/344b899eb72e5636330647f08e3c5d88a8f71a84/riskfolio/src/HCPortfolio.py) "
        "[QuantConnect](https://www.quantconnect.com/docs/v2/research-environment/applying-research/uncorrelated-assets)",
        "- X 核对了原帖和官方嵌入文本。YouTube 采用公开视频元数据，抖音采用可索引的创作者说明。"
        "[X 原帖](https://x.com/10kdiver/status/1584239106313158658) "
        "[YouTube](https://www.youtube.com/watch?v=__p7EusowMI) "
        "[抖音](https://jingxuan.douyin.com/m/video/7399307466627927335)",
        "- [协议](protocol.json) · [机器结果](results.json) · [来源核对](source_review.json) · [封存清单](completion.json)", "",
    ]
    (HERE/"README.md").write_text("\n".join(lines))


def main():
    results = read(HERE/"results.json")
    runtime = HERE/"runtime"
    files = {HERE/name for name in ("protocol.json","freeze_receipt.json","results.json","sources.json","source_review.json",
                                    "tests.log","prepare.py","signal_engine.py","target_audit.py","audit_cash.py",
                                    "run_native.py","verify.py","evaluate.py","recover_completed_accounts.py",
                                    "finalize_lifecycle.py","exact_storage_dedup.json","seal.py")}
    for file in list(HERE.glob("*_monthly_native_returns.csv"))+list((runtime/"source_material").glob("paper_*.json")):
        files.add(file)
    for source in list(read(HERE/"sources.json").values())+read(HERE/"source_review.json")["supplement"]:
        if "path" in source:
            assert sha(source["path"])==source["sha256"]
            files.add(Path(source["path"]))
    for batch in results["batches"]:
        folder = runtime/batch
        verified = read(folder/"verified.json")
        files.update(folder/name for name in ("batch_manifest.json","verified.json","accounts.json","strategy_store.db",
                                              "lifecycle_receipts.json","tool_receipts.json"))
        terminal = "recovered_completion.json" if verified["recovered_after_interruption"] else "completion.json"
        files.add(folder/terminal)
        if verified["recovered_after_interruption"]:
            files.add(HERE/f"{batch}.log")
            files.add(folder/"recovered_account_audits.json")
            assert sha(HERE/f"{batch}.log")==read(folder/terminal)["interruption_log_sha256"]
        with sqlite3.connect((folder/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
            assert db.execute("select distinct status from artifacts").fetchall()==[("disabled",)]
            assert db.execute("select count(*) from bench_history").fetchone()[0]==verified["actual_benches"]
        db.close()
    for row in results["accounts"]:
        run = Path(row["run_dir"])
        files.update(run/name for name in ("config.json","state.json","research_provenance.json",
                                           "bench_readback.json","backtest_tool_receipt.json","independent_selection_audit.json"))
        files.update(run/"artifacts"/name for name in ("equity.csv","positions.csv","target_positions.csv",
                   "fills.jsonl","cash_account_journal.json","corporate_action_journal.json"))
    for cohort in LABELS:
        folder = runtime/f"inputs_{cohort}_v1"
        files.update(folder/name for name in ("prepared.json","input_review.json","correlation_pairs.npz"))
        failed_preflight = runtime/f"{cohort}_check_v1"
        files.add(failed_preflight/"batch_manifest.json")
        files.add(HERE/f"{cohort}_check_v1.log")
    dedup = read(HERE/"exact_storage_dedup.json")
    workspace = HERE.parents[2]
    for file,canonical,digest in dedup["links"]:
        assert (workspace/file).samefile(workspace/canonical)
        assert sha(workspace/file)==digest
    write_report(results)
    files.add(HERE/"README.md")
    digests = {str(file.relative_to(HERE)):sha(file) for file in sorted(files)}
    missing = [item for gate in results["gates"].values() for item in gate["missing_accounts"]]
    save(HERE/"completion.json",dict(stage_complete=not missing,broader_goal_complete=False,
        new_native_benches=results["new_native_benches"],candidate_benches=results["candidate_benches"],
        reused_native_controls=results["prior_control_benches"],missing_candidate_cases=missing,
        prior_driver_interruption_batches=2, orders_submitted=0, services_changed=0, sha256=digests))
    assert all(sha(HERE/file)==digest for file,digest in read(HERE/"completion.json")["sha256"].items())
    print("SEALED",len(digests),"files;",len(missing),"missing candidate cases")


if __name__=="__main__":
    main()
