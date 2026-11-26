"""Finalize isolated research lifecycles and seal inspected native evidence."""
from pathlib import Path
import subprocess
import sys

from common import HERE, ROOT, read, save, sha


def report(results, protocol):
    lines = ["# 港美股偏度与多因子组合", "",
        "固定版本 OpenSourceAP 的 ReturnSkew3F 是日度超额收益对 FF3 加截距回归后，"
        "残差的 Fisher–Pearson 偏度；SignalDoc 的方向为 −1。"
        "本轮加入残差偏度与总偏度两个原生 Registry 研究因子，"
        "冻结 75% 既有组合排名加 25% 低偏度排名。全部候选未通过联合门槛。", "",
        "| 市场／组合 | 标准净年化 | 标准最大回撤 | 双倍成本净年化 | 双倍最大回撤 |",
        "|---|---:|---:|---:|---:|"]
    indexed = {(r["cohort"], r["policy"], r["cost"], r["claim"]): r for r in results["accounts"]}
    names = {"baseline": "既有基准", "total_skew_blend": "基准＋低总偏度",
             "residual_skew_blend": "基准＋低残差偏度"}
    for cohort in protocol["cohorts"]:
        for policy in protocol["policies"]:
            a, b = (indexed[cohort, policy, cost, "zero"] for cost in ("standard", "stress"))
            market = "美股" if cohort == "US_recent" else "港股"
            lines.append(f"| {market}／{names[policy]} | {a['calendar_cagr']:.2%} | "
                         f"{abs(a['max_drawdown']):.2%} | {b['calendar_cagr']:.2%} | {abs(b['max_drawdown']):.2%} |")
    lines += ["", "表中为未知应收零估值情景，毛额情景的实际账户也全部保留于 results.json。"
        "美股 2023-04-03～2026-09-30、USD10,000；港股 2021-01-04～2026-09-30、HKD100,000。"
        "US 沿用动量、加速度和 SEC 申报反应的既有基准，HK 沿用既有动量／低总波动排序。"
        "两市场固定池、币种和窗口不同，不做跨市场收益排名。", "",
        "US 为 Top10／100% 目标预算，HK 为 Top3／80%。每月原日历调仓，最多替换一个仍具资格的实际持仓。"
        "标准成本 US 单边佣金30bp／最低USD1，HK 综合50bp／最低HKD15，另有10bp滑点；"
        "压力费用、最低费与滑点翻倍。延续原生整股／整手、现金结算、容量、行动和末日清仓契约。", "",
        "美股两种偏度组合均以较低回撤换取显著较低收益。港股低总偏度标准年化比基准高约1.19个百分点，"
        "最大回撤加深约0.19个百分点；双倍成本同时改善年化与回撤。"
        "各成本／应收情景必须共同通过的冻结经济门槛仍失败。没有为这项结果调整权重或回撤容差。", "",
        "原始残差偏度次月秩 IC：US 全期 −0.0150，2025 年起历史回放 −0.0129；"
        "HK 全期 −0.0037，2024 年起历史回放 0.0140。"
        "总偏度为 US −0.0009／0.0016，HK 0.0197／−0.0451。"
        "两种原始因子与组合均未通过冻结预测门槛。6个月配对区块、100,000次重采样、"
        "8项局部家族调整的年化差区间均跨零；未校正全部历史搜索。", "",
        "完成 60 次原生 factor_analysis、24 个原生账户／实际 SQLite bench。"
        "所有账户均独立核对现金、净值、成交和目标选择。8 个基准账户的七项财务文件"
        "分别与旧批次逐字节相同。20,458 个 US 股票月及688个 HK 股票月的独立最小二乘／SciPy "
        "误差最大约2.3e-14。共同有效样本为 US20,287、HK666 股票月。"
        "未来收益和回归变量扰动后，较早特征逐项不变。19项相关测试通过。", "",
        "本地扩展使用上一个完整月，并要求每个交易日完整、至少15日及可估计回归；"
        "额外一个月的信息滞后比原版更保守。US总偏度使用扣RF的股票收益，原版 ReturnSkew 用原始收益；"
        "HK残差用盈富基金单市场回归，未声称是原文区域FF3。使用总体矩分母N，"
        "对应 Polars skew 的默认 bias=True；常数和数值退化残差保持未知。", "",
        "使用本地 Vibe-Trading0.1.18及既有现金账户扩展。新矩计算为原生数据模块的默认关闭选项，"
        "原方差输出与覆盖记录逐项不变。两项 Registry 因子均为 research。"
        "原生路径为 Registry → factor_analysis → hypothesis/config/SignalEngine → backtest → 实际 bench。"
        "固定队列、当前行情／French数据版本和港股历史整手、分红、FX、托管模型限制仍保留，"
        "属于已观察历史研究。未取得独立未来样本或券商执行证据。", "",
        "初次工程测试因模块名超过 Registry 的32字符上限未加载；缩短模块名后19项通过。"
        "首次港股外层核验沿用了旧批次的 prior_results 键，已将双市场基准对照集中到 evaluate.py；"
        "没有重跑或修改任一原生成交。原测试失败日志保留。", "",
        f"[固定 GitHub 源码]({protocol['references'][0]}) · "
        f"[方向与定义]({protocol['references'][1]}) · "
        "[Polars矩定义](https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.skew.html) · "
        "[冻结协议](protocol.json) · [账户、IC与统计](results.json) · [封存](completion.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))


def main():
    results, protocol = read(HERE / "results.json"), read(HERE / "protocol.json")
    assert results["actual_benches"] == 24 and len(results["full_financial_parity"]) == 8
    assert all(not row["different"] for row in results["full_financial_parity"])
    assert all(not gate["passed"] for cohort in results["gates"].values() for gate in cohort.values())
    for cohort in protocol["cohorts"]:
        subprocess.run([sys.executable, str(HERE / "finalize.py"), cohort], check=True)
    report(results, protocol)
    files = set(HERE.glob("*.py")) | set(HERE.glob("*.md")) | set(HERE.glob("*.json")) | set(HERE.glob("*.log"))
    files.discard(HERE / "completion.json")
    files.update(HERE.glob("*monthly_native_returns.csv"))
    files.update((HERE / "runtime/sources").glob("*"))
    for cohort in protocol["cohorts"]:
        folder = HERE / "runtime" / f"inputs_{cohort}_v1"
        files.update(folder.glob("*.json"))
        files.update(folder.glob("*.csv"))
        for row in read(folder / "factor_receipts.json"):
            path = Path(row["result"]["output_dir"])
            assert sha(path / "group_equity.csv") == row["group_sha256"]
            files.update(path / name for name in ("ic_series.csv", "ic_summary.json", "group_equity.csv"))
        batch = HERE / "runtime" / f"accounts_{cohort}_v1"
        files.update(batch / name for name in ("verified.json", "batch_manifest.json", "strategy_store.db",
            "accounts.json", "lifecycle_receipts.json", "tool_receipts.json", "completion.json", "per_account_audits.json"))
    for row in results["accounts"]:
        run = Path(row["run_dir"])
        files.update(run / name for name in ("config.json", "state.json", "research_provenance.json",
            "backtest_tool_receipt.json", "bench_readback.json", "independent_selection_audit.json",
            "artifacts/equity.csv", "artifacts/fills.jsonl", "artifacts/positions.csv",
            "artifacts/cash_account_journal.json", "artifacts/corporate_action_journal.json"))
    digests = {str(f.relative_to(HERE)): sha(f) for f in sorted(files) if f.is_file()}
    save(HERE / "completion.json", dict(stage_complete=True, broader_goal_complete=False,
        native_factor_analysis_calls=60, actual_benches=24, default_off_financial_parity_cases=8,
        independent_oos=False, production_eligible=False, orders_submitted=0, services_changed=0,
        source_commit=protocol["source_commit"], tests="19 passed", sha256=digests))
    assert all(sha(HERE / name) == digest for name, digest in digests.items())
    print("SEALED_SKEWNESS", len(digests), flush=True)


if __name__ == "__main__":
    main()
