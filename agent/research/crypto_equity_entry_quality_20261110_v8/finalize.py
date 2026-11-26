"""Report factor validity, conditional account evidence and technical failures separately."""

from datetime import datetime, timezone
from pathlib import Path
import ast

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol_v3.json")
    prep = read(HERE / "runtime/inputs_v1/prepared.json")
    result = read(HERE / "results.json")
    decisions = read(HERE / "decisions.json")
    rows = result["accounts"]
    for f, digest in {**p["source_hashes"], **p["raw_input_hashes"], **p["protected_hashes"],
                      **p["source_learning"], **prep["input_hashes"]}.items():
        assert sha(f) == digest, f
    assert sha(HERE / "runtime/inputs_v1/prepared.json") == read(HERE / "preparation.json")["prepared_sha256"]
    for f in HERE.glob("*.py"):
        ast.parse(f.read_text())
    controls = [r for r in rows if r["policy"] == "off"]
    assert len(rows) == 32 and len(controls) == 16 and all(r["financial_parity"] for r in controls)
    for row in rows:
        provenance = read(Path(row["run_dir"]) / "research_provenance.json")
        assert provenance["protocol_sha256"] == sha(HERE / "protocol_v3.json")
    life = read(HERE / "lifecycle.json")
    factor_life = read(HERE / "factor_lifecycle.json")
    failures = [read(HERE / f) for f in ["technical_failures.json", "technical_failures_v2.json"]]
    failed_attempts = sum(len(f["accounts"]) for f in failures)
    configured = sum(len(f["unstarted"]) for f in failures)
    assert len(life) == 32 and all(r["status"] != "active" for r in life)
    assert len(factor_life) == 2 and all(not r["factor_valid"] for r in factor_life)
    testlog = (HERE / "runtime/validation/active_regression.log").read_text()
    assert "526 passed, 1 skipped" in testlog
    factor = read(HERE / "factor_summary.json")
    assert len(factor["diagnostics"]) == 8
    native_receipts = read(HERE / "runtime/inputs_v1/factor_tool_receipts.json")
    assert len(native_receipts) == 8 and all(r["result"]["status"] == "ok" for r in native_receipts)
    factor_checks = []
    for receipt in native_receipts:
        folder = Path(receipt["result"]["output_dir"]).parents[2]
        assert sha(folder / "adx14.csv") == receipt["factor_sha256"]
        assert sha(folder / "returns.csv") == receipt["return_sha256"]
        ic = read(Path(receipt["result"]["output_dir"]) / "ic_summary.json")
        assert all(ic[k] == receipt["result"][k] for k in ["ic_mean", "ic_std", "ir", "ic_positive_ratio", "ic_count"])
        factor_checks.append({k: receipt[k] for k in ["market", "window", "horizon"]} | {"files_verified": True})
    validation = {"final_native_matrix": {"accounts": 32, "actual_benches": result["actual_benches"],
        "financial_unknown": result["unknown"], "campaign_unknown": result["campaign_unavailable"]},
        "retained_failed_native_attempts_without_NAV": failed_attempts,
        "retained_configured_not_executed": configured,
        "total_native_executions_including_failures": 32 + failed_attempts,
        "default_off_controls_byte_identical": 16, "financial_files_each": 7,
        "native_factor_analysis": factor_checks, "factor_registry_stage": "research",
        "raw_factor_validity_passes": sum(r["predictive_power_gate"] for r in factor["diagnostics"]),
        "regression": "526 passed,1 skipped;135 pre-existing timezone warnings",
        "test_receipt": str(HERE / "runtime/validation/active_test_receipt.json"),
        "equity_rows_reconciled": result["equity_rows_checked"], "fills_reconciled": result["fills_checked"],
        "target_cells_reconciled": result["target_cells_checked"],
        "no_rule_threshold_or_cost_changed_after_financial_outcomes": True,
        "prior_v7_evidence_preserved": True, "independent_oos": False, "orders": 0, "services_changed": 0}
    save(HERE / "validation.json", validation)
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}

    def pct(x):
        return f"{100*x:.2f}%"

    def wins(r):
        m = r["campaign_audit"]["stats"]
        n = m["closed_campaign_count"]
        v = m["net_campaign_win_rate"]
        return f"{round(n*v)}/{n}（{pct(v)}）"

    lines = ["# ADX新入场质量过滤：原生港美股研究", "",
        "本批次已完成。整体目标是否达成不能由单个较好的历史账户决定；完整验收和未完成项如下。没有真实订单、模拟盘部署或运行服务变更。", "",
        "固定假设：在原月度实际持仓选股和最多替换一个标的的规则中，仅新加入标的需要上一完整交易日ADX14≥25。已有合格持仓不因ADX降低而被卖出；原有退出不变。不足的名额保留现金，每个名额仍为固定预算。US10名/100%、HK3名/80%，原生交收、费用、容量与TTL5待买意图不变。过滤发生在月度目标产生时；待交收买单仍可最多延续5个交易日，未逐日重新判断ADX。", "",
        "该假设来自本地加密货币Donchian20ADX25实验，其后续连续窗口收益为负、原验收失败，不能称为成熟加密策略。股票ADX是新的本地研究实现，数值参考 [TA-Lib0.8.1 ADX源码](https://github.com/TA-Lib/ta-lib/blob/v0.8.1/src/ta_func/ta_ADX.c)，与已安装参考库进行固定样本核对；并非上游已有股票组合功能。", "",
        "## 因子有效性与账户结果分开判断", "",
        "通过Registry生成ADX并完成8次原生factor_analysis。全部未通过原生IC/IR/正IC比例联合门槛，两个市场的独立因子研究记录均已禁用；不把它标为有效选股因子。因子数值相同不等于交易策略相同，预登记的条件入场账户检验独立保留，无阈值、符号或窗口拟合。", "",
        "|市场/窗口|5日IC / IR|21日IC / IR|", "|---|---:|---:|"]
    for market in p["windows"]:
        for window in p["windows"][market]:
            entries = {r["horizon"]: r["result"] for r in factor["diagnostics"]
                       if r["market"] == market and r["window"] == window}
            a, b = entries[5], entries[21]
            lines.append(f"|{market}/{window}|{a['ic_mean']:.4f} / {a['ir']:.4f}|{b['ic_mean']:.4f} / {b['ir']:.4f}|")
    lines += ["", "## 标准成本、正常索赔估值", "",
        "收益已扣模型手续费和滑点，沿用原分红及交收假设；美股分红为税前口径。年化按真实日历计算；美股全期2023-04-03至2026-09-30，港股全期2021-01-04至2026-09-30；重放均2024-01-02至2026-09-30。净收益金额分别为USD/HKD，不跨币种相加。完整交易胜率合并加仓和部分退出，计入分摊手续费及期末强平；分红保留在NAV、未归入交易胜率。", "",
        "|市场/窗口|年化：原组合 → 入场过滤|累计净收益金额：原组合 → 入场过滤|完整盈利周期/总周期：原组合 → 入场过滤|最大回撤：原组合 → 入场过滤|",
        "|---|---:|---:|---:|---:|"]
    for market in p["windows"]:
        for window in p["windows"][market]:
            a, b = [by[market, window, method, "standard", "gross"] for method in ["off", "on"]]
            assert a["complete"] and b["complete"], "An incomplete account requires an explicit UNKNOWN report"
            lines.append(f"|{market}/{window}|{pct(a['calendar_cagr'])} → {pct(b['calendar_cagr'])}|"
                f"{a['absolute_profit']:.2f} → {b['absolute_profit']:.2f}|{wins(a)} → {wins(b)}|"
                f"{pct(-a['max_drawdown'])} → {pct(-b['max_drawdown'])}|")
    lines += ["", "## 冻结验收", ""]
    for g in decisions["entry_quality"]:
        lines.append(f"- {g['market']}：收益和完整交易胜率同时改善 {g['paired_improvement_cases']}/8 个配对；"
            f"完整交易口径 `{g['campaign_gate']}`；盈利月份口径 `{g['monthly_gate']}`。")
    lines += ["", "[全部成本、窗口及索赔压力决策](decisions.json) 保留市场、历史候选和回撤门槛。两种胜率分别报告；重叠历史不构成独立样本外验证。旧失败及旧否决结论未被覆盖。", "",
        "## 技术失败与实际证据", "",
        f"最终32个账户均完成假设/配置/脚手架/SignalEngine/backtest/link/实际SQLite bench链；bench {result['actual_benches']}，最终矩阵财务UNKNOWN {result['unknown']}，完整交易证据缺失 {result['campaign_unavailable']}。16个默认关闭对照的7份财务文件逐字节一致。526项相关检查通过，1项原有跳过。", "",
        f"此前保留 {failed_attempts} 次技术失败及 {configured} 个已配置未执行目录，均没有NAV或财务bench，不能计作成功回测：第一批缺少新特征的显式数据桥映射；第二批漏写生成代码默认开关，手动设置开关的测试遮蔽了问题。修正后使用实际原生数据加载器与生成后的开关两版源码做预检，未改变ADX参数、原有价格成本或交易假设。详见 [首次失败](technical_failures.json)、[第二次失败](technical_failures_v2.json) 和 [有效版本预检](native_loader_preflight_v3.json)。", "",
        "辅助核对仅重算实际已成交流水和已记录账户，不创建替代账户引擎。逐笔费用、前一收盘入场条件、实际持仓选股、交收、容量、NAV、完整交易及bench均核对。", "",
        "- [原始预登记](protocol.json) / [映射修正版](protocol_v2.json) / [有效冻结版本](protocol_v3.json)",
        "- [因子分析](factor_summary.json) / [因子生命周期](factor_lifecycle.json)",
        "- [完整账户结果](results.json) / [账户表](account_summary.csv)",
        "- [验证记录](validation.json) / [策略生命周期](lifecycle.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = ["protocol.json", "protocol_v2.json", "protocol_v3.json", "freeze_receipt.json", "freeze_receipt_v2.json",
        "freeze_receipt_v3.json", "factor_summary.json", "factor_lifecycle.json", "preparation.json",
        "technical_failures.json", "technical_failures_v2.json", "failure_lifecycle.json", "failure_lifecycle_v2.json",
        "results.json", "decisions.json", "lifecycle.json", "validation.json", "README.md", "verify.py",
        "target_audit.py", "decide.py", "set_lifecycle.py", "finalize.py"]
    save(HERE / "completion.json", {"research_batch_complete": True, "goal_achieved": False,
        "final_native_accounts": 32, "actual_benches": result["actual_benches"],
        "retained_technical_failures_without_NAV": failed_attempts, "configured_not_executed": configured,
        "total_native_executions": 32 + failed_attempts, "factor_analysis_calls": 8,
        "final_matrix_unknown": result["unknown"], "campaign_unavailable": result["campaign_unavailable"],
        "independent_oos": False, "orders": 0, "services_changed": 0,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_hashes": {str(HERE / f): sha(HERE / f) for f in files}})
    print("Completed native batch;whole goal remains unproven")


if __name__ == "__main__":
    main()
