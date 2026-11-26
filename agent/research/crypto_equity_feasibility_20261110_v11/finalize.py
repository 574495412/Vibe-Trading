"""Report exposure and profitability separately from complete-campaign win rate."""

from datetime import datetime, timezone
from pathlib import Path
import ast
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def pct(value):
    return f"{value * 100:.2f}%"


def campaign(row):
    stats = row["campaign_audit"]["stats"]
    count = stats["closed_campaign_count"]
    wins = round(count * stats["net_campaign_win_rate"])
    assert abs(wins / count - stats["net_campaign_win_rate"]) < 1e-12
    return f"{wins}/{count}（{pct(stats['net_campaign_win_rate'])}）"


def main():
    p = read(HERE / "protocol.json")
    result = read(HERE / "results.json")
    decision = read(HERE / "decisions.json")["entry_feasibility"][0]
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["source_learning"], **p["protected_hashes"]}.items():
        assert sha(f) == d, f
    assert sha(HERE / "runtime/inputs_v2/prepared.json") == read(HERE / "preparation.json")["prepared_sha256"]
    assert result["actual_benches"] == 16 and result["unknown"] == result["campaign_unavailable"] == 0
    rows = result["accounts"]
    by = {(r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    controls = [r for r in rows if r["policy"] == "off"]
    assert len(controls) == 8 and all(r["financial_parity"] for r in controls)
    life = read(HERE / "lifecycle.json")
    assert len(life) == 16 and all(r["status"] != "active" for r in life)
    assert all(r["status"] == "disabled" for r in life if "_on_" in r["key"])
    validation = HERE / "runtime/validation"
    receipt = read(validation / "test_receipt.json")
    assert receipt["exit_code"] == 0 and sha(validation / "regression.log") == receipt["log_sha256"]
    assert "615 passed, 1 skipped" in (validation / "regression.log").read_text()
    out = HERE / "runtime/accounts_v1"
    with sqlite3.connect((out / "strategy_store.db").resolve().as_uri() + "?mode=ro", uri=True) as db:
        for row in rows:
            assert db.execute("SELECT count(*) FROM bench_history WHERE artifact_id=? AND run_dir=?", (row["artifact_id"], row["run_dir"])).fetchone()[0] == 1
            actual_status = db.execute("SELECT status FROM artifacts WHERE id=?", (row["artifact_id"],)).fetchone()[0]
            assert actual_status == next(r["status"] for r in life if r["artifact_id"] == row["artifact_id"])
    diagnostics = []
    for row in rows:
        run = Path(row["run_dir"])
        cfg = read(run / "config.json")
        assert read(run / "research_provenance.json")["protocol_sha256"] == sha(HERE / "protocol.json")
        target = pd.read_csv(run / "artifacts/target_positions.csv", index_col=0)
        positions = pd.read_csv(run / "artifacts/positions.csv", index_col=0)
        missing = [(day, s) for day in cfg["rebalance_mask"] if day in target.index and day != cfg["end_date"]
            for s in target.columns if target.loc[day, s] > 0 and positions.loc[day, s] == 0]
        checks = read(run / "artifacts/entry_feasibility.json") if row["policy"] == "on" else []
        diagnostics.append({"key": row["key"], "selected_zero_close_position_slots": len(missing),
            "rebalance_days_with_zero_position_slot": len({d for d, _ in missing}),
            "native_entry_checks": len(checks), "native_rejected_entries": sum(not c["allowed"] for c in checks),
            "held_exempt_checks": sum(c["held_exempt"] for c in checks), "selected_unfilled_examples": missing[:10],
            "note": "Selected target without closing position may reflect lots,cash or settlement;not all are attributed to one cause"})
    save(HERE / "execution_diagnostics.json", diagnostics)
    chart = pd.read_csv(HERE / "chart_rows.csv", index_col=0, parse_dates=True)
    for policy in ["off", "on"]:
        row = by["full", policy, "standard", "gross"]
        series = pd.read_csv(Path(row["run_dir"]) / "artifacts/equity.csv", index_col=0, parse_dates=True).equity / 100000
        assert chart.index.equals(series.index)
        np.testing.assert_allclose(chart[policy + "_nav"], series, rtol=0, atol=1e-14)
    for f in HERE.glob("*.py"):
        ast.parse(f.read_text())
    save(HERE / "validation.json", {"native_attempts": 16, "actual_benches": 16, "financial_unknown": 0,
        "campaign_unknown": 0, "off_controls_byte_identical": 8, "financial_files_each": 8,
        "regression_passed": 615, "regression_skipped": 1, "preexisting_timezone_warnings": 135,
        "equity_rows_checked": result["equity_rows_checked"], "fills_checked": result["fills_checked"],
        "target_cells_checked": result["target_cells_checked"], "native_financial_failures": 0,
        "retained_preparation_failure": "preparation_failure.json", "new_factors": 0,
        "reused_factor_evidence_not_new_IC_validation": True, "independent_oos": False})
    save(HERE / "visual_qa.json", {"normal_narrow_grayscale_visually_inspected": True,
        "date_labels_legends_and_units_readable": True, "source_NAV_and_drawdown_verified": True,
        "all_native_sessions_plotted": True, "series_redundant_line_styles": True,
        "chart_row_count": len(chart), "scope": "full standard gross native accounts only"})
    lines = ["# 港股原生入场可行性：改善资金使用，未同时提高收益和交易胜率", "",
        "借鉴 Freqtrade 最低订单校验与空闲名额处理后，原生港股账户减少了不可成交标的占用目标名额的情况。重放期收益明显提高，全期收益几乎持平；两个窗口的完整交易胜率均下降。所有 8 个候选情景未通过预先冻结的联合门槛，均已禁用。没有改变原有美股 ADX 历史发现，港美股整体目标仍未完成。", "",
        "## 原生账户证据", "",
        "起始 HKD100,000，原十股池、每月最多一个主动替换、三名额合计80%预算；费用、滑点、整手、前日成交量0.1%容量、公司行动、T+2和待买TTL5均沿用原账户。全期2021-01-04至2026-09-30，重放2024-01-02至2026-09-30。以下采用标准成本、未知应收毛额且不可花用口径，年化按实际日历计算。完整交易胜率合并加仓及部分减仓，扣除分摊费用并计入期末平仓，分红归入账户NAV。", "",
        "|窗口|年化：原组合 → 可行性筛选|累计净收益HKD：原组合 → 筛选|完整盈利周期/总周期：原组合 → 筛选|最大回撤：原组合 → 筛选|",
        "|---|---:|---:|---:|---:|"]
    for window in ["full", "replay"]:
        a, b = [by[window, policy, "standard", "gross"] for policy in ["off", "on"]]
        lines.append(f"|{window}|{pct(a['calendar_cagr'])} → {pct(b['calendar_cagr'])}|{a['absolute_profit']:.2f} → {b['absolute_profit']:.2f}|{campaign(a)} → {campaign(b)}|{pct(-a['max_drawdown'])} → {pct(-b['max_drawdown'])}|")
    lines += ["", "![港股原生净值与回撤](native_comparison.png)", "", "## 资金使用及胜率不能混为一谈", ""]
    for window in ["full", "replay"]:
        a, b = [by[window, policy, "standard", "gross"] for policy in ["off", "on"]]
        lines.append(f"- {window}：平均股票敞口 {pct(a['average_exposure'])} → {pct(b['average_exposure'])}；有正目标却完全空仓的交易日 {a['flat_sessions_with_positive_target']} → {b['flat_sessions_with_positive_target']}；模型手续费 HKD{a['fees']:.2f} → {b['fees']:.2f}；盈利月份 {a['monthly_nav_win']['winning_months']}/{a['monthly_nav_win']['all_months']} → {b['monthly_nav_win']['winning_months']}/{b['monthly_nav_win']['all_months']}。")
    lines += ["", "资金使用率和盈利月份增加，没有替代完整交易胜率主门槛。较多持仓也带来更多费用及更大回撤；不能把全部变化归因为预测能力，亦未进行风险敞口匹配。重放期原组合只有17个完整周期，94.12%的点估计不能证明稳定的未来胜率。", "",
        f"8 个成本/窗口/索赔配对中，收益和完整交易胜率同时提高 {decision['paired_improvement_cases']}/8；完整交易口径 `{decision['campaign_gate']}`，盈利月份口径 `{decision['monthly_gate']}`。盈利月份口径仍包含市场及已知候选对照，不能只挑重放毛额结果。", "",
        "标准成本全期的收益增幅仅约 HKD62；标准成本、应收零估值全期年化由6.27%降至5.93%。压力/零估值完整结果及拒绝原因保留在 [决策文件](decisions.json)。没有根据收益修改名额、预算、费用或筛选方向。", "",
        "## 来源、官方能力与本地适配", "",
        "Freqtrade 冻结源码 `Wallets.validate_stake_amount` 会拒绝最低订单不成立的交易；`FreqtradeBot.enter_positions` 只在交易成功创建后递减空闲名额，因此可以继续考虑其他白名单成员。它提供执行机制，没有为本研究提供盈利认证，也不是港股策略复现。来源版本、函数及文件散列见 [来源归属](source_audit.json) 和 [协议](protocol.json)。", "",
        "本地 `EntryFeasibilityMixin` 扩展原生 `GlobalEquityEngine` 的既有调仓钩子，默认关闭。调仓时，以当次可执行开盘、原生滑点、原生整手及账户开盘权益检查固定80%/3名额的 `_plan_open_order`；新标的不能形成原生订单则暂时不给选择名额，原排名继续考虑后续成员。已有合格持仓豁免，缺少可行成员时保持固定单名额权重、余款留现金。之后仍由原生资金拟合、费用、容量与交收决定实际成交，前次待买指令不逐日重新筛选。", "",
        "这是开盘执行时的可行性检查，不是前收盘封存的完整目标。它没有额外因子、Registry条目、特征值或阈值优化。本轮复用父账户的原生因子研究证据；既有原始因子IC/IR未通过的限制保持未通过，没有以重复调用因子分析制造新验证。全部收益证据来自 hypothesis/config/scaffold/SignalEngine/backtest/link 与实际SQLite bench，不来自独立模拟器。", "",
        "## 验证、失败与限制", "",
        f"16 个原生尝试均完整完成并有实际 bench，财务及完整交易 UNKNOWN 均为0。8个关闭对照的8份财务文件逐字节一致，共64项比对。核对 {result['equity_rows_checked']:,} 行净值、{result['fills_checked']:,} 笔成交、{result['target_cells_checked']:,} 个目标权重单元，并独立核对每次可行性检查的开盘权益、整手数量、费用、已有持仓豁免及后续目标。615项相关检查通过，1项原有跳过；135项原有时区警告保留。", "",
        "准备首批输入时，全期和重放CSV同名但窗口内容不同，平铺硬链接目录触发冲突，协议尚未写出。后续执行器也因协议不存在而在创建任何假设或原生账户之前停止。保留原准备脚本、部分目录和执行器日志，改用内容散列前缀及新的 inputs_v2 后重做；未修改源数据、区间或金融规则。测试开发中的缺交收日历/不匹配测试字段及浮点断言亦在正式冻结前修正。", "",
        "历史已被先前大量研究观察，窗口重叠，固定十股池与当前/部分历史整手、公共供应商行情/公司行动及未知应收估值限制不变。原生引擎通过测试不等于行情、券商历史规则或收益得到独立认证。未部署、未下单、未修改运行服务；所有候选 disabled，美股旧候选与旧失败保留。", "",
        "[完整结果](results.json) · [全部场景表](account_summary.csv) · [执行诊断](execution_diagnostics.json) · [研究状态](lifecycle.json) · [验证](validation.json) · [图表来源](chart_sources.json) · [准备失败](preparation_failure.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = [f for f in HERE.iterdir() if f.suffix in {".json", ".py", ".md", ".csv", ".png", ".svg"} and f.name != "completion.json"]
    files += [validation / "test_receipt.json", validation / "regression.log", out / "accounts.json", out / "completion.json", out / "lifecycle.json",
        HERE / "runtime/native_v1.log", HERE / "runtime/verification_v1.log"]
    save(HERE / "completion.json", {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "complete_research_rejected_candidate", "goal_complete": False,
        "actual_native_benches": 16, "native_financial_failures": 0, "financial_unknown": 0,
        "preparation_failures": 1, "premature_runner_precheck_failures": 1,
        "control_parity_cases": 8, "financial_files_each": 8, "rejected_candidate_cases": 8,
        "regression_passed": 615, "regression_skipped": 1, "independent_oos": False,
        "orders": 0, "services_changed": 0, "protected_hashes": p["protected_hashes"],
        "evidence_hashes": {str(f): sha(f) for f in files}})
    print("Completed16 native accounts;8 candidates rejected;goal remains open")


if __name__ == "__main__":
    main()
