"""Write a source-backed research rejection/acceptance record without deployment."""

from datetime import datetime, timezone
from pathlib import Path
import ast

from common import HERE, ROOT, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    results = read(HERE / "results.json")
    decisions = read(HERE / "decisions.json")
    life = read(HERE / "lifecycle.json")
    for f, d in {**p["source_hashes"], **p["input_hashes"], **p["protected_hashes"],
                 **p["source_learning"], **read(HERE / "source_evidence.json")["files"]}.items():
        assert sha(f) == d, f
    rows = results["accounts"]
    assert len(rows) == 32 and len(life) == 32 and all(x["status"] != "active" for x in life)
    controls = [r for r in rows if r["policy"] == "off"]
    assert len(controls) == 16 and all(r["financial_parity"] for r in controls)
    tests = (HERE / "runtime/validation/final_regression.log").read_text()
    assert "495 passed, 1 skipped" in tests
    for f in [HERE / "us_signal.py", HERE / "hk_signal.py", ROOT / "agent/backtest/engines/equity_profit_guard.py"]:
        ast.parse(f.read_text())
    validation = {
        "native_runs": len(rows), "actual_benches": results["actual_benches"],
        "financial_unknown": results["unknown"], "campaign_unknown": results["campaign_unavailable"],
        "default_off_financial_parity": {r["key"]: read(Path(r["run_dir"]) / "parent_parity.json") for r in controls},
        "regression": "495 passed,1 skipped", "test_receipt": str(HERE / "runtime/validation/final_test_receipt.json"),
        "equity_rows_reconciled": results["equity_rows_checked"], "fills_reconciled": results["fills_checked"],
        "target_cells_reconciled": results["target_cells_checked"],
        "guard_observations_reconciled": sum(r.get("profit_guard_audit", {}).get("observations", 0) for r in rows),
        "no_native_source_changed_after_freeze": True, "protected_services_and_execution_sources_unchanged": True,
        "prior_v6_evidence_preserved": True, "independent_oos": False, "orders": 0, "services_changed": 0,
    }
    save(HERE / "validation.json", validation)
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}

    def pct(x):
        return f"{100*x:.2f}%"

    def wins(row):
        m = row["campaign_audit"]["stats"]
        count = m["closed_campaign_count"]
        win = m["net_campaign_win_rate"]
        return f"{round(count * win)}/{count}（{pct(win)}）"

    lines = ["# 加密货币浮盈回吐纪律移植到港美股：固定规则检验", "",
        "本批次检验已完成，整体目标仍未实现。所有收益来自项目原生引擎、实际流水和实际 SQLite bench；没有真实订单、模拟盘部署或运行服务变更。", "",
        "候选规则在新结果出现前冻结：当完整持仓周期的扣费清算浮盈达到首次实际入场金额的0.5%时启动，允许回吐启动浮盈的一半；之后峰值随收盘观察值上移。触发后在下一实际交易日开盘按原生价格、费用和容量退出。月度选股、相同股票池、交收和待买重试保持原约束。", "",
        "该规则是本地原生扩展，默认关闭。它借鉴本地加密货币 ProfitTail 的回吐纪律，但改变了启动条件和观察频率、去掉24小时期限，不能称为NFI原策略复现。加密货币原实验自己的长窗联合验收也未通过。参考 [源码与原生结果证据](source_evidence.json)。", "",
        "## 标准成本、正常索赔估值", "",
        "年化收益按真实日历计算。收益金额分别为美股USD、港股HKD，不跨币种相加。胜率为包含部分退出合并及期末强平的完整持仓周期扣费交易盈利比例，分红保留在账户净值、未纳入交易胜率。", "",
        "|市场/窗口|年化收益：原组合 → 保护组|累计净收益金额：原组合 → 保护组|完整交易盈利周期/总周期：原组合 → 保护组|最大回撤：原组合 → 保护组|",
        "|---|---:|---:|---:|---:|"]
    for market in p["windows"]:
        for window in p["windows"][market]:
            a, b = [by[market, window, method, "standard", "gross"] for method in ["off", "on"]]
            assert a["complete"] and b["complete"], "UNKNOWN must be reported explicitly before a comparison"
            lines.append(f"|{market}/{window}|{pct(a['calendar_cagr'])} → {pct(b['calendar_cagr'])}|"
                f"{a['absolute_profit']:.2f} → {b['absolute_profit']:.2f}|{wins(a)} → {wins(b)}|"
                f"{pct(-a['max_drawdown'])} → {pct(-b['max_drawdown'])}|")
    lines += ["", "## 全部预登记验收", ""]
    for g in decisions["profit_guard"]:
        lines += [f"- {g['market']}：收益与完整交易胜率同时改善 {g['paired_improvement_cases']}/8 个配对；"
            f"全套完整交易标准 `{g['campaign_gate']}`；盈利月份标准 `{g['monthly_gate']}`。"]
    lines += ["", "两段窗口重叠且都曾被研究，结果不构成独立样本外验证。未依据新结果改变阈值、删去压力情景或将获利月份当成交易胜率。严格配对及市场、历史候选、回撤门槛均保留在 [decisions.json](decisions.json)。", "",
        "## 执行与证据", "",
        f"32个原生账户均保留假设、生成配置、脚手架、SignalEngine、backtest、link及实际bench读回。实际bench数 {results['actual_benches']}；财务UNKNOWN {results['unknown']}；完整交易口径缺失 {results['campaign_unavailable']}。16个默认关闭对照的7份财务文件逐字节一致，共112项比对。495项相关引擎与新增规则测试通过，1项原有跳过。", "",
        "辅助核对只对实际已成交流水进行重算：逐次收盘风险观察、上一收盘至下一开盘时序、费用、成交量容量、真实持仓选股、交收锁定资金、完整交易归属及账户NAV均核对；没有用独立模拟账户替代官方运行。诊断及核对器的修正记录见 [verification_development.json](verification_development.json)。", "",
        "- [预登记方案](protocol.json) / [冻结回执](freeze_receipt.json)",
        "- [完整账户结果](results.json) / [全部账户表](account_summary.csv)",
        "- [验证记录](validation.json) / [生命周期状态](lifecycle.json)",
        "", "本轮默认关闭的对照保留了上一轮研究组合的结果；浮盈回吐候选的任何失败均保留。上一轮港股提高收益和完整交易胜率的历史发现仍见 [v6研究报告](../crypto_equity_campaign_20261110_v6/README.md)。本批结果不能被解释成提高未来收益或胜率的保证，也未授权部署。", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    evidence = ["protocol.json", "freeze_receipt.json", "results.json", "decisions.json", "lifecycle.json",
        "validation.json", "README.md", "source_evidence.json", "verification_development.json",
        "verify.py", "guard_audit.py", "target_audit.py", "decide.py", "set_lifecycle.py", "finalize.py"]
    save(HERE / "completion.json", {"research_batch_complete": True, "goal_achieved": False,
        "native_accounts": 32, "actual_benches": results["actual_benches"], "unknown": results["unknown"],
        "campaign_unavailable": results["campaign_unavailable"], "financially_identical_controls": 16,
        "old_failures_preserved": True, "parameters_changed_after_outcomes": False,
        "independent_oos": False, "orders": 0, "services_changed": 0,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "evidence_hashes": {str(HERE / f): sha(HERE / f) for f in evidence}})
    print("Completed research batch;goal remains unmet")


if __name__ == "__main__":
    main()
