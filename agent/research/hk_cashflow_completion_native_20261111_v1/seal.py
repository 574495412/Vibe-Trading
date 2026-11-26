"""Preserve actual native bench evidence and compare the completed source grid."""
from pathlib import Path
import subprocess
import sys

from common import HERE, read, save, sha


def main():
    data = HERE.parent / "hk_cashflow_completion_inputs_20261111_v1"
    prior = HERE.parent / "hk_cashflow_value_native_20261111_v1"
    results = read(HERE / "results.json")
    assert results["actual_benches"] == 8 and not results["gates"]["passed"]
    assert read(data / "completion.json")["admitted_issuer_years"] == 70
    assert sha(HERE / "signal_engine.py") == sha(prior / "signal_engine.py")
    subprocess.run([sys.executable, str(HERE / "finalize.py")], check=True)
    old = {(r["policy"], r["cost"], r["claim"]): r for r in read(prior / "results.json")["accounts"]}
    comparisons = []
    for row in results["accounts"]:
        before = old[row["policy"], row["cost"], row["claim"]]
        configurations = [read(Path(r["run_dir"]) / "config.json") for r in (before, row)]
        assert ({k: v for k, v in configurations[0].items() if k != "artifact_id"} ==
                {k: v for k, v in configurations[1].items() if k != "artifact_id"})
        comparisons.append(dict(policy=row["policy"], cost=row["cost"], claim=row["claim"],
            old_run=before["run_dir"], new_run=row["run_dir"], same_account_configuration=True,
            original_cagr=before["calendar_cagr"], completed_cagr=row["calendar_cagr"],
            original_max_drawdown=before["max_drawdown"], completed_max_drawdown=row["max_drawdown"]))
    save(HERE / "source_completion_comparison.json", dict(accounts=comparisons,
        same_signal_source=True, only_factor_source_grid_expanded=True,
        post_original_outcomes=True, independent_oos=False,
        previous_results_sha256=sha(prior / "results.json")))
    lines = ["# 港股现金流完整输入重跑", "",
        "首批 10 家公司、2019–2025 年共 70 个公司年度已全部进入本批次输入。"
        "原先缺少的中电 2019 年、中华煤气 2019／2020 年分别补录，旧 67 项实验保留。"
        "原始可用现金流输入增加 5 个股票月份，共同有效股票月份从 644 增至 649；"
        "受股本事件限制的早期记录仍排除。2022 年起所有评分逐项不变。", "",
        "使用原来的动量／低波动组合，以及 75% 原组合加 25% 经营现金流收益率排名。"
        "所有公式、方向、权重、筛选数量和账户配置与前批相同。"
        "2021-01-04 至 2026-09-30，港币 100,000，Top 3、80% 目标预算、月度调仓。", "",
        "| 成本 | 未知应收估值 | 基准净年化 | 现金流组合净年化 | 基准最大回撤 | 组合最大回撤 |",
        "|---|---|---:|---:|---:|---:|"]
    indexed = {(r["policy"], r["cost"], r["claim"]): r for r in results["accounts"]}
    for item in results["comparisons"]:
        a, b = (indexed[p, item["cost"], item["claim"]] for p in ("baseline", "ocfy_blend"))
        cost = "标准" if item["cost"] == "standard" else "双倍"
        claim = "毛额" if item["claim"] == "gross" else "零"
        lines.append(f"| {cost} | {claim} | {a['calendar_cagr']:.2%} | {b['calendar_cagr']:.2%} | "
                     f"{abs(a['max_drawdown']):.2%} | {abs(b['max_drawdown']):.2%} |")
    lines += ["", "完成 18 次原生 factor_analysis 和 8 次实际原生账户／SQLite bench。"
        "逐笔现金、净值、费用、持仓和目标选择均由独立核验脚本核对；相关数据加载测试 25 项通过。"
        "预测、经济和统计三项门槛均未通过。"
        "经营现金流原始次月秩 IC 全期 0.0279，2024 年起历史回放为 0.0066。", "",
        "标准零估值情景组合相对基准年化差约 −0.49 个百分点；"
        "6 个月配对区块、两项家族校正的区间约 −3.62 至 +2.85 个百分点。"
        "补录改变了早期持仓和后续资金路径，较晚评分相同不会保证账户路径相同。", "",
        "本批为已观察历史上的补数敏感性研究，未取得独立样本外证据。"
        "沿用历史扩池研究的整手表回溯、分红、T+2、报价和容量情景。"
        "未知付款的毛额和零估值会同时改变净值与后续交易，不能解释为券商实际到账的上下界。"
        "完整 70 项经营现金流不代表 70 项严格自由现金流：仍有未单列的资本支出。"
        "年度文件保留整文件摘要和财务字段页；股本月报保留原文 PDF。", "",
        "本地 Vibe-Trading 0.1.18 及既有原生扩展，研究链为 Registry → factor_analysis → "
        "hypothesis/config/SignalEngine → native backtest → 实际 bench。全部研究登记 disabled，候选 rejected。", "",
        "[完整输入](../hk_cashflow_completion_inputs_20261111_v1/completion.json) · "
        "[账户结果](results.json) · [与原批次比较](source_completion_comparison.json) · "
        "[五方向研究范围](FIVE_DIRECTIONS.md) · [封存](completion.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = set(HERE.glob("*.py")) | set(HERE.glob("*.json")) | set(HERE.glob("*.md")) | set(HERE.glob("*.log"))
    files.discard(HERE / "completion.json")
    files.add(HERE / "monthly_native_returns.csv")
    folder = HERE / "runtime/hk_complete_v1"
    files.update(folder / name for name in ("verified.json", "batch_manifest.json", "strategy_store.db",
        "accounts.json", "lifecycle_receipts.json", "tool_receipts.json", "completion.json", "per_account_audits.json"))
    files.update((HERE / "runtime/inputs_HK_v1").glob("*"))
    for row in results["accounts"]:
        run = Path(row["run_dir"])
        files.update(run / name for name in ("config.json", "state.json", "research_provenance.json",
            "backtest_tool_receipt.json", "bench_readback.json", "independent_selection_audit.json",
            "artifacts/equity.csv", "artifacts/fills.jsonl", "artifacts/positions.csv",
            "artifacts/cash_account_journal.json", "artifacts/corporate_action_journal.json"))
    digests = {str(f.relative_to(HERE)): sha(f) for f in sorted(files) if f.is_file()}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        actual_benches=8, admitted_issuer_years=70, native_factor_analysis_calls=18,
        source_stage_sha256=sha(data / "completion.json"), gates=results["gates"],
        independent_oos=False, production_eligible=False, orders_submitted=0, services_changed=0, sha256=digests))
    assert all(sha(HERE / name) == digest for name, digest in digests.items())
    print("SEALED_COMPLETED_NATIVE_ACCOUNTS", len(digests), flush=True)


if __name__ == "__main__":
    main()
