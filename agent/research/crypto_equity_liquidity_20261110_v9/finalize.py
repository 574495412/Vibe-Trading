"""Write the complete fixed-hypothesis record; preserve US findings and missing evidence."""

from datetime import datetime, timezone
from pathlib import Path

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    result = read(HERE / "results.json")
    prep = read(HERE / "runtime/inputs_v1/prepared.json")
    for f, digest in {**p["source_hashes"], **p["raw_input_hashes"], **p["protected_hashes"],
                     **p["source_learning"], **prep["input_hashes"]}.items():
        assert sha(f) == digest, f
    prior = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
    assert sha(prior / "completion.json") == p["parent_completion_sha256"]
    for f, digest in {**read(prior / "completion.json")["evidence_hashes"],
                      **read(prior / "protocol_v3.json")["source_hashes"]}.items():
        assert sha(f) == digest, f
    assert sha(HERE / "runtime/inputs_v1/prepared.json") == read(HERE / "preparation.json")["prepared_sha256"]
    rows = result["accounts"]
    assert len(rows) == 16 and result["actual_benches"] == 16
    assert result["unknown"] == result["campaign_unavailable"] == 0
    controls = [r for r in rows if r["policy"] == "off"]
    assert len(controls) == 8 and all(r["financial_parity"] for r in controls)
    for row in rows:
        assert read(Path(row["run_dir"]) / "research_provenance.json")["protocol_sha256"] == sha(HERE / "protocol.json")
    life = read(HERE / "lifecycle.json")
    assert len(life) == 16 and all(r["status"] != "active" for r in life)
    assert not read(HERE / "factor_lifecycle.json")["factor_valid_in_HK"]
    assert "14 passed" in (HERE / "runtime/validation/tests.log").read_text()
    factor = read(HERE / "factor_summary.json")
    assert len(factor["diagnostics"]) == 4 and not any(r["HK_predictive_power_gate"] for r in factor["diagnostics"])
    receipts = read(HERE / "runtime/inputs_v1/factor_tool_receipts.json")
    assert len(receipts) == 4 and all(r["result"]["status"] == "ok" for r in receipts)
    for r in receipts:
        folder = Path(r["result"]["output_dir"]).parents[2]
        assert sha(folder / "turnover20.csv") == r["factor_sha256"] and sha(folder / "returns.csv") == r["return_sha256"]
        summary = read(Path(r["result"]["output_dir"]) / "ic_summary.json")
        assert all(summary[k] == r["result"][k] for k in ["ic_mean", "ic_std", "ir", "ic_positive_ratio", "ic_count"])
    charts = read(HERE / "chart_sources.json")
    assert charts["source_results_sha256"] == sha(HERE / "results.json")
    assert charts["chart_rows_sha256"] == sha(HERE / "chart_rows.csv")
    visual = read(HERE / "visual_qa.json")
    assert visual["normal_inspected"] and visual["narrow_inspected"] and visual["grayscale_inspected"]
    validation = {"native_accounts": 16, "actual_benches": 16, "financial_unknown": 0, "campaign_unknown": 0,
        "factor_analysis_calls": 4, "off_controls_financially_identical": 8, "financial_files_each": 7,
        "tests": "14 passed", "native_engine_and_previous_US_code_unchanged": True,
        "previous_US_evidence_current_hashes_verified": True,
        "equity_rows_reconciled": result["equity_rows_checked"], "fills_reconciled": result["fills_checked"],
        "target_cells_reconciled": result["target_cells_checked"], "visual_checks": visual,
        "no_threshold_or_sign_changes_after_outcomes": True, "independent_oos": False, "orders": 0, "services_changed": 0}
    save(HERE / "validation.json", validation)
    by = {(r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}

    def pct(x):
        return f"{100*x:.2f}%"

    def wins(r):
        m = r["campaign_audit"]["stats"]
        n, win = m["closed_campaign_count"], m["net_campaign_win_rate"]
        return f"{round(n*win)}/{n}（{pct(win)}）"

    lines = ["# 港股流动性入场过滤未提高收益和完整交易胜率", "",
        "固定的前半池流动性门槛未通过本轮验收，候选已禁用。标准成本全期年化收益从10.54%降至4.28%，完整交易胜率从68.57%降至54.17%，最大回撤也扩大。上一轮美股ADX入场过滤的历史发现保持原样，整体目标仍未完成。", "",
        "## 原生账户结果", "",
        "起始100,000港元；费用、滑点、整手、交收、公司行动和容量均沿用原账户模型。完整交易胜率合并加仓与部分退出，包含期末强平和分摊费用；分红保留在NAV、未归入交易胜率。全期为2021-01-04至2026-09-30，重放为2024-01-02至2026-09-30。", "",
        "|窗口|年化：原组合 → 流动性过滤|累计净收益HKD：原组合 → 流动性过滤|完整盈利周期/总周期：原组合 → 流动性过滤|最大回撤：原组合 → 流动性过滤|",
        "|---|---:|---:|---:|---:|"]
    for window in ["full", "replay"]:
        a, b = [by[window, method, "standard", "gross"] for method in ["off", "on"]]
        lines.append(f"|{window}|{pct(a['calendar_cagr'])} → {pct(b['calendar_cagr'])}|"
            f"{a['absolute_profit']:.2f} → {b['absolute_profit']:.2f}|{wins(a)} → {wins(b)}|"
            f"{pct(-a['max_drawdown'])} → {pct(-b['max_drawdown'])}|")
    a, b = [by["full", method, "standard", "gross"] for method in ["off", "on"]]
    lines += ["", "![港股原生账户净值与回撤对照](native_comparison.png)", "",
        f"标准成本全期平均实际持仓占NAV比例由{pct(a['average_exposure'])}降至{pct(b['average_exposure'])}，"
        f"有正目标却全空仓的交易日由{a['flat_sessions_with_positive_target']}增至{b['flat_sessions_with_positive_target']}。"
        "筛选后的资金使用率与盈利交易数都下降。上述是已核验账户的描述，不是另建模拟器的假设收益。", ""]
    decision = read(HERE / "decisions.json")["liquidity"][0]
    lines += [f"全部8个窗口/成本/索赔压力配对中，收益与完整交易胜率同时改善{decision['paired_improvement_cases']}/8；"
        f"完整交易口径 `{decision['campaign_gate']}`；盈利月份口径 `{decision['monthly_gate']}`。"
        "[全部验收条件](decisions.json) 保留市场与历史候选对照，不据结果改阈值或反转因子方向。", "",
        "## 学到的机制与本地适配", "",
        "Freqtrade VolumePairList提供按成交额排序的选币机制，其固定源码版本为c051e9065c5b677f03817dd1f83cb980af1ed684，对应模块明确不支持历史回测。它没有为港股提供收益证明。本轮借鉴的是基于已知成交额筛选新标的的做法，不是复现加密货币的80币/24小时参数。", "",
        "港股固定使用10只原有成员的典型价格×成交量HKD代理值，通过项目Registry中的既有gtja191_132计算20个交易日均值。该因子原用途为A股，代理输入及港股前5名新入场规则都是本地研究适配，不能冒充交易所实际成交额或原始论文复现。已有合格持仓豁免，仍每月最多替换一个标的；未用名额保留现金，不强行加大其他名额。待交收买入意图沿用原有TTL5，不逐日重新筛选。", "",
        "4次原生factor_analysis的IC均为负，IC/IR/正IC比例联合门槛均未通过。港股代理因子应用记录已禁用，原gtja191_132模块未改动。没有新建重复因子，也没有根据已知结果改用倒数排名。", "",
        "## 独立验证及旧机制诊断", "",
        "只读核对的旧申报反应组合隔离账户共有两个，均空仓、revision=0、账本推进记录=0。它们不能证明本轮美股ADX候选的前向收益。10月、11月行情已被项目用于事后技术预检，未改称独立样本外证据；没有推进这些账户或更改运行服务。[独立证据核对](independence_audit.json)", "",
        "原港股基准全期35个完整周期均不超过3次实际买入；直接加上加密策略的三次买入上限不会改变这个账户。该无效改动未被当作新策略提升，实际买入次数诊断单独保留。[旧流水诊断](addition_diagnostic.json)", "",
        "## 证据与验证", "",
        "16个原生账户均完成假设、配置、脚手架、SignalEngine、backtest、link及实际SQLite bench读回。8个关闭对照的7份财务文件逐字节一致，共56项比对；14项针对新增逻辑和持仓选择接口的检查通过。全部账户财务和完整交易口径均可核对，没有把注册或因子分组曲线称为账户回测。", "",
        "- [冻结方案](protocol.json) / [冻结回执](freeze_receipt.json) / [来源归属](source_audit.json)",
        "- [数据质量与单位限制](data_quality.json) / [因子分析](factor_summary.json) / [因子状态](factor_lifecycle.json)",
        "- [完整账户结果](results.json) / [账户表](account_summary.csv) / [策略状态](lifecycle.json)",
        "- [验证记录](validation.json) / [图表原始行](chart_rows.csv) / [图表来源](chart_sources.json)",
        "- [上一轮美股ADX研究](../crypto_equity_entry_quality_20261110_v8/README.md)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    files = ["protocol.json", "freeze_receipt.json", "source_audit.json", "independence_audit.json",
        "addition_diagnostic.json", "data_quality.json", "factor_summary.json", "factor_lifecycle.json",
        "results.json", "decisions.json", "lifecycle.json", "validation.json", "README.md",
        "chart_sources.json", "chart_rows.csv", "native_comparison.png", "native_comparison.svg",
        "visual_qa.json", "verify.py", "target_audit.py", "decide.py", "set_lifecycle.py", "plot.py", "finalize.py"]
    save(HERE / "completion.json", {"research_batch_complete": True, "goal_achieved": False,
        "native_accounts": 16, "actual_benches": 16, "factor_analysis_calls": 4,
        "financial_unknown": 0, "campaign_unknown": 0, "new_native_technical_failures": 0,
        "independent_forward_evidence_found": False, "prior_US_ADX_candidate_preserved": True,
        "orders": 0, "services_changed": 0, "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_hashes": {str(HERE / f): sha(HERE / f) for f in files}})
    print("Completed fixed HK mechanism rejection and independent-evidence audit;goal remains incomplete")


if __name__ == "__main__":
    main()
