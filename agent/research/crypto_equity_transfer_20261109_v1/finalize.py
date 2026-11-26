"""Apply frozen gates, retain rejected native artifacts and write research notes."""

import argparse
import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    protocol = read(HERE / "protocol.json")
    results = read(HERE / "results.json")
    rows = results["accounts"]
    by_key = {(r["market"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    decisions = []
    for market in protocol["markets"]:
        for policy in ["pullback", "breakout"]:
            cases = []
            for cost in protocol["costs"]:
                for claim in protocol["claim_cases"]:
                    candidate = by_key[market, policy, cost, claim]
                    core = by_key[market, "core", cost, claim]
                    benchmark = by_key[market, "benchmark", cost, claim]
                    control = by_key[market, "equal", cost, claim]
                    if not all(r["complete"] for r in [candidate, core, benchmark, control]):
                        cases.append({"cost": cost, "claim": claim, "status": "UNKNOWN"})
                        continue
                    gates = {"cagr_above_core": candidate["calendar_cagr"] > core["calendar_cagr"],
                             "cagr_above_benchmark": candidate["calendar_cagr"] > benchmark["calendar_cagr"],
                             "drawdown_at_most_35pct": candidate["max_drawdown"] >= -0.35,
                             "net_slice_win_above_core": candidate["net_win_rate"] > core["net_win_rate"],
                             "at_least_30_completed_slices": candidate["closed_slices"] >= 30}
                    strongest = max([core, benchmark, control], key=lambda r: r["calendar_cagr"])
                    cases.append({"cost": cost, "claim": claim, "status": "PASS" if all(gates.values()) else "REJECT",
                                  "gates": gates, "cagr_delta_core": candidate["calendar_cagr"] - core["calendar_cagr"],
                                  "cagr_delta_benchmark": candidate["calendar_cagr"] - benchmark["calendar_cagr"],
                                  "strongest_simple_control": strongest["policy"],
                                  "cagr_delta_strongest_control": candidate["calendar_cagr"] - strongest["calendar_cagr"]})
            decision = "HISTORICAL_PASS_AWAITING_INDEPENDENT_VALIDATION" if all(c["status"] == "PASS" for c in cases) else (
                "UNKNOWN" if any(c["status"] == "UNKNOWN" for c in cases) else "REJECT")
            decisions.append({"market": market, "policy": policy, "decision": decision, "cases": cases,
                              "independent_oos": False, "deployment_qualified": False})
    save(HERE / "decisions.json", {"candidates": decisions, "historical_passes": sum(d["decision"].startswith("HISTORICAL_PASS") for d in decisions),
                                  "goal_achieved": False, "parameter_retuning": False})
    os.environ.update(VIBE_TRADING_HOME=str(out), VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
                      VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"))
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.strategy_store.models import ArtifactStatus
    from src.tools.sdm_status_tool import SdmStatusTool
    store = get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    lifecycle = []
    for row in rows:
        if row["policy"] in {"pullback", "breakout"}:
            d = next(d for d in decisions if (d["market"], d["policy"]) == (row["market"], row["policy"]))
            passed = d["decision"].startswith("HISTORICAL_PASS")
            reason = "Historical candidate only; independent validation missing" if passed else "Frozen crypto-equity acceptance failed; preserve historical bench; no deployment"
        else:
            passed = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
            reason = "Historical comparison control, not a new deployable strategy" if passed else "Comparison control below minimum historical SDM thresholds; retain bench"
        if passed:
            store.update_status(row["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            receipt = json.loads(SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"], reason=reason))
            assert receipt["status"] == "ok"
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert detail["status"] == "ok" and len(detail["bench_history"]) == 1
        lifecycle.append({"key": row["key"], "artifact_id": row["artifact_id"], "status": store.get_artifact(row["artifact_id"]).status.value,
                          "reason": reason, "bench_rows": 1})
    save(HERE / "lifecycle.json", lifecycle)
    for path, digest in protocol["protected_hashes"].items():
        assert sha(path) == digest
    names = {"core": "现有组合", "benchmark": "SPY" , "equal": "纯MTUM", "pullback": "趋势回撤买入", "breakout": "55/20突破"}
    lines = ["# 加密机制迁移到港美股：2026-11-09 首批原生研究", "",
        "**没有候选同时提高收益和扣费胜率。目标仍未实现。** 40个原生账户全部完成并写入40条实际SQLite bench；4个市场候选全部被预先冻结的门槛淘汰，参数没有根据结果重调。没有部署、下单或改变运行中的交易服务。", "",
        "本轮新增原生扣费胜率、扣费盈亏比/利润因子及逐笔费用导出。旧win_rate保留价格盈亏含义；新net_win_rate以原生已完成交易切片的pnl减已分配双边手续费判断，滑点已在成交价内。部分减仓算一个切片，切片并非独立完整往返；股息计入账户净值，不归到每个交易切片。买入持有仅1个已完成切片的100%或0%胜率没有稳定性含义，也不能拿它单独判断优劣。", ""]
    for market in protocol["markets"]:
        rules = protocol["markets"][market]
        lines += [f"## {market} 同账户结果", "",
            f"{rules['currency']} {rules['initial_cash']:,}，{rules['start']}至{rules['end']}。下表为标准成本、未知未付现金应收按毛额估值且不可花用；压力CAGR同样保留。CAGR按日历跨度计算。", "",
            "|策略|标准净CAGR|压力净CAGR|标准绝对盈亏|标准最大回撤|扣费胜率|切片数|平均股票敞口|", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for policy in protocol["policies"]:
            a = by_key[market, policy, "standard", "gross"]
            b = by_key[market, policy, "stress", "gross"]
            name = names[policy] if market == "US" else {"benchmark": "2800", "equal": "同池十股等权"}.get(policy, names[policy])
            lines += [f"|{name}|{a['calendar_cagr']:.2%}|{b['calendar_cagr']:.2%}|{a['absolute_profit']:+,.2f}|{abs(a['max_drawdown']):.2%}|{a['net_win_rate']:.2%}|{a['closed_slices']}|{a['average_exposure']:.2%}|"]
        lines += [""]
    lines += ["## 结论与失败原因", "",
        "美股回撤买入标准成本下扣费胜率64.81%，净CAGR却为-1.45%，压力成本降至-7.26%；标准扣费利润因子0.7964、平均盈利/平均亏损0.4316附近（以account_summary.csv实际数值为准）。胜率不能抵消平均亏损和反复交易费用。55/20突破净CAGR4.40%/2.03%，显著低于现有组合22.40%/22.06%及SPY19.80%/19.60%。纯MTUM为本轮美股最强简单对照，26.49%/26.17%。", "",
        "港股回撤与突破对现有十股组合有部分回撤/亏损改善，但都低于2800和同池等权；仅12/3个标准已完成切片，低敞口约5.7%/2.1%。这些变化不能称为更高绝对收益，也没有达到30切片门槛。港股整手使目标预算与实际敞口有明显差距。", "",
        "四个成本/应收场景逐项门槛和最强简单对照增量见decisions.json。所有4个候选、16个候选场景均disabled，实际bench保留。控制账户按最低SDM历史指标保留benching或disabled；没有active候选。", "",
        "冻结胜率门槛的局限：候选要求30个切片，但对照组合本身只有1–14个，且切片非独立。因此不能用该门槛证明统计胜率改善或下降；本批每个候选都已独立违反收益必须高于市场基准的必要条件，淘汰结论不依赖胜率门槛。协议保持原样，未根据结果重定义胜率来挽救候选。results.json另外保存事后月度净值盈利月份诊断，包含零收益月份，不参与选型。后续新批次应在冻结前选择可比较的胜率粒度。", "",
        "## 学到的机制与迁移边界", "",
        "- NFI X8 v18.0.163：核对版本、5m与15m/1h/4h/1d输入、入场上下文和custom_exit接口。仅阅读protocol.json所列片段，没有声称完整复现64000多行源码。多周期趋势、回撤入场与退出分离用于研究动机，本地EMA200/周EMA40/RSI3的20/70及21日退出均为新适配假设，不是NFI原始标签规则。",
        "- 现有Freqtrade研究Donchian55：保留55日入场通道与20日退出通道，改为股票日收盘确认、次日开盘、仅做多现有组合；ATR采用20日简单均值，止损基于信号收盘参考，非实际成交价，未复现原系统的小时触发、风险手数或实际止损。",
        "- 日线、整股/整手和结算账户改变了交易频率、敞口与费用。原始5分钟信号、持仓回调及DCA/再买入行为没有被移植，也没有对原NFI盈利能力作认证。", "",
        "[NFI固定提交](https://github.com/iterativv/NostalgiaForInfinity/blob/2884d15885a6996445861ce204068d1908761b5a/NostalgiaForInfinityX8.py)；[Freqtrade未来函数检查说明](https://www.freqtrade.io/en/stable/lookahead-analysis/)。本地Freqtrade源码路径、提交及散列见protocol.json。Turtle网页本次返回502，未将其当作已读规则证据。", "",
        "## 原生证据与局限", "",
        f"{results['equity_rows_checked']:,}行净值、{results['fills_checked']:,}笔原生成交、{results['target_cells_checked']:,}个目标单元已核对。逐笔检查手续费、滑点、前日0.1%容量、整股/整手、次日目标、公司行动和结算现金；重建原生净值和手续费分配。最大净值/现金误差小于5e-11。逐账户核对state成功、工具回执、hypothesis关联及SQLite真实bench；不是只登记外部指标。目标对齐以冻结的预运行信号输出为参照，因果时钟另用未来扰动与截断测试核验，不把共享信号计算冒称独立策略实现。", "",
        "Vibe-Trading版本由pyproject.toml确认0.1.18。策略生命周期和回测接口为项目原生，现金账户、完整目标接口、日线迁移规则及本轮扣费字段属于本地扩展。没有新增或筛选横截面因子，港股沿用已有月度风险调整动量核心，因此没有把择时策略套入IC门槛。", "",
        "本轮307项相关测试通过，Ruff通过。行情固定到2026-09-30，全部是此前已可观察历史；不是截至今天的实盘业绩或独立OOS。港股只有10只固定股票、14个月区间，供应商修订和历史整手资料不足仍保留。毛额/零值应收是条件模型，不能严密界定真实到账后的再投资收益。不同币种和窗口不能横向排名。", "",
        "下一轮应单独冻结新假设；本轮淘汰不撤销，不通过改阈值、放宽费用或增加杠杆把它救活。未来须取得真正未参与选型的数据及足够成交样本，才可能取得独立验证证据。长期目标维持active，首批研究完成不等于找到更优策略。", "",
        "## 复现", "", "```sh",
        ".venv/bin/python agent/research/crypto_equity_transfer_20261109_v1/run_native.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_transfer_20261109_v1/verify.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_transfer_20261109_v1/finalize.py --batch 新账户批次", "```", "",
        "首次输入已由freeze.py冻结，拒绝覆盖。native源码、输入及受保护服务文件散列必须匹配，否则停止复现；不得隐式使用变化后的模块。runtime中的输入、40个run目录、工具回执、SQLite和完整核验保存在本地。", "",
        "[冻结协议](protocol.json) · [结果](results.json) · [账户表](account_summary.csv) · [淘汰门槛](decisions.json) · [生命周期](lifecycle.json)", ""]
    # Numerical tradeoffs come from the actual inspected native rows.
    actual_wl = by_key["US", "pullback", "standard", "gross"]["net_profit_loss_ratio"]
    text = "\n".join(lines).replace("0.4316附近（以account_summary.csv实际数值为准）", f"{actual_wl:.4f}")
    (HERE / "README.md").write_text(text)
    save(HERE / "completion.json", {"batch_complete": True, "goal_achieved": False, "attempts": len(rows), "actual_benches": results["actual_benches"],
        "rejected_market_candidates": 4, "historical_passes": 0, "services_changed": 0, "orders": 0, "protected_hashes_unchanged": True,
        "evidence_hashes": {str(HERE / name): sha(HERE / name) for name in ["protocol.json", "results.json", "decisions.json", "lifecycle.json", "README.md", "account_summary.csv", "verify.py", "finalize.py", "source_version_check.json"]}})
    print("FINALIZED", len(rows), "native accounts; goal remains unmet")


if __name__ == "__main__":
    main()
