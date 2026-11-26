"""Read matched native evidence, apply unchanged gates and retain all outcomes."""

import argparse
from collections import Counter
import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def evaluate(protocol, rows):
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    decisions = []
    for market in protocol["markets"]:
        for policy in ["strength", "slots"]:
            cases = []
            for window in protocol["windows"]:
                for cost in protocol["costs"]:
                    for claim in protocol["claim_cases"]:
                        candidate, core, benchmark, simple = [by[market, window, p, cost, claim] for p in [policy, "core", "benchmark", "equal"]]
                        base = {"window": window, "cost": cost, "claim": claim}
                        if not all(r["complete"] for r in [candidate, core, benchmark]):
                            cases.append({**base, "status": "UNKNOWN", "incomplete": [r["key"] for r in [candidate, core, benchmark] if not r["complete"]]})
                            continue
                        cwin, bwin = [r["monthly_nav_win"] for r in [candidate, core]]
                        assert [m["month"] for m in cwin["months"]] == [m["month"] for m in bwin["months"]]
                        gates = {"cagr_above_core": candidate["calendar_cagr"] > core["calendar_cagr"],
                                 "cagr_above_benchmark": candidate["calendar_cagr"] > benchmark["calendar_cagr"],
                                 "positive_absolute_profit": candidate["absolute_profit"] > 0,
                                 "drawdown_at_most_35pct": candidate["max_drawdown"] >= -0.35,
                                 "profitable_month_share_above_core": cwin["winning_months"] > bwin["winning_months"],
                                 "at_least_24_complete_months": cwin["all_months"] >= 24}
                        strongest = max([r for r in [core, benchmark, simple] if r["complete"]], key=lambda r: r["calendar_cagr"])
                        cases.append({**base, "status": "PASS" if all(gates.values()) else "REJECT", "gates": gates,
                            "cagr_delta_core": candidate["calendar_cagr"] - core["calendar_cagr"],
                            "cagr_delta_benchmark": candidate["calendar_cagr"] - benchmark["calendar_cagr"],
                            "strongest_complete_control": strongest["policy"], "strongest_control_cagr_delta": candidate["calendar_cagr"] - strongest["calendar_cagr"],
                            "core_winning_months": bwin["winning_months"], "candidate_winning_months": cwin["winning_months"], "months": cwin["all_months"],
                            "candidate_average_exposure": candidate["average_exposure"], "core_average_exposure": core["average_exposure"]})
            if any(c["status"] == "REJECT" for c in cases):
                outcome = "REJECT_KNOWN_NECESSARY_GATE"
            elif any(c["status"] == "UNKNOWN" for c in cases):
                outcome = "UNKNOWN"
            else:
                outcome = "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING"
            decisions.append({"market": market, "policy": policy, "decision": outcome, "cases": cases,
                              "independent_oos": False, "deployment_qualified": False})
    return decisions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    protocol, results = read(HERE / "protocol_v2.json"), read(HERE / "results.json")
    rows = results["accounts"]
    decisions = evaluate(protocol, rows)
    save(HERE / "decisions.json", {"candidates": decisions, "goal_achieved": False,
        "outcomes": dict(Counter(d["decision"] for d in decisions)), "parameter_retuning": False,
        "primary_win_measure": "monthly NAV profitable share, including zero-return months"})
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
    for r in rows:
        if r["policy"] in {"strength", "slots"}:
            d = next(d for d in decisions if (d["market"], d["policy"]) == (r["market"], r["policy"]))
            keep = d["decision"].startswith("HISTORICAL_PASS")
            reason = d["decision"] + "; historical research only, no deployment approval"
        else:
            keep = r["complete"] and r["sharpe"] > 0.5 and r["max_drawdown"] > -0.30
            reason = "Comparison control; retain native evidence, not a new deployable strategy"
        if keep:
            store.update_status(r["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            receipt = json.loads(SdmStatusTool().execute(action="disable", artifact_id=r["artifact_id"], reason=reason))
            assert receipt["status"] == "ok"
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=r["artifact_id"]))
        assert detail["status"] == "ok" and len(detail["bench_history"]) == int(r["complete"])
        lifecycle.append({"key": r["key"], "artifact_id": r["artifact_id"], "status": store.get_artifact(r["artifact_id"]).status.value,
                          "bench_rows": len(detail["bench_history"]), "reason": reason})
    save(HERE / "lifecycle.json", lifecycle)
    for path, digest in {**protocol["source_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(path) == digest
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    lines = ["# 加密资金分配机制迁移港美股：第二批", "",
        "本轮比较相对强度分配与减少持仓槽位，两项本地适配都保持原组合目标总预算。既有40项择时回测的失败不撤销；本轮全部历史同样已可观察，不是独立样本外。长期收益和胜率目标是否实现须看完整证据，研究批次完成不代表目标完成。", "",
        "本轮四个市场候选均未通过完整门槛。标准成本/毛额应收的2021—2026长窗，美股现有组合净CAGR12.82%，相对强度11.41%、减少槽位11.63%；港股现有组合9.26%，两种适配7.13%/7.08%。港股减少槽位仅在长窗标准成本/零应收估值这1个情景通过，另外7个情景仍有必要门槛失败，不能择优宣布达标。", "",
        f"完成{results['attempts']}次原生账户尝试，{results['actual_benches']}次完整账户与实际SQLite bench，{results['unknown']}次保持UNKNOWN。当前四个市场候选的结论：" + "、".join(f"{d['market']}/{d['policy']}={d['decision']}" for d in decisions) + "。", "",
        "## 同账户结果", "",
        "标准/压力成本分别为US30/60bp（最低1/2）、HK50/100bp（最低15/30），滑点10/20bp。US初始USD10,000，HK初始HKD100,000；US目标100%、HK80%，市场基准100%。下表采用未付现金应收毛额估值且不可花用；零估值另见结果文件，不能视为真实到账后再投资收益的严格边界。净年化按365.25/实际日历跨度计算。", ""]
    for market in protocol["markets"]:
        for window in protocol["windows"]:
            period = protocol["windows"][window]
            lines += [f"### {market}/{window}：{period['start']}至{period['end']}", "",
                "|方法|标准净CAGR|压力净CAGR|标准绝对盈亏|标准回撤|盈利月份/全部月份|标准平均股票敞口|", "|---|---:|---:|---:|---:|---:|---:|"]
            for policy in protocol["policies"]:
                a, b = [by[market, window, policy, cost, "gross"] for cost in ["standard", "stress"]]
                if not a["complete"]:
                    lines += [f"|{policy}|UNKNOWN|{'UNKNOWN' if not b['complete'] else format(b['calendar_cagr'],'.2%')}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|"]
                else:
                    win = a["monthly_nav_win"]
                    lines += [f"|{policy}|{a['calendar_cagr']:.2%}|{'UNKNOWN' if not b['complete'] else format(b['calendar_cagr'],'.2%')}|{a['absolute_profit']:+,.2f}|{abs(a['max_drawdown']):.2%}|{win['winning_months']}/{win['all_months']}|{a['average_exposure']:.2%}|"]
            lines += [""]
    lines += ["core为现有月度组合；benchmark为SPY/2800；equal为US纯MTUM或HK十股各8%；strength为相对强度分配；slots为US一仓/HK两仓。减少仓位数量提高单名集中度，改变原生成交和实际敞口，不等于提高预测能力。固定1.25倍再归一到同总预算会与core完全相同，因此作为代数重复排除，没有为它虚增回测数量。", "",
        "## 来源、原生因子与适配", "",
        "读取Freqtrade本地StrengthAllocation/FlatTopBoost完整源码和已完成研究。原相对强度组在加密研究中没有通过增收筛选；固定放大首仓的增收也伴随更高敞口/回撤。因此本轮检验配置机制，不承接其收益数字或宣称预测能力已验证。", "",
        "原始相对BTC30自然日回报、1.75/0.65/1首仓倍率，适配为相对SPY/2800的30交易日总回报、月度核心袖套权重，并归一保持原总预算；NFI原始5分钟信号、DCA和退出回调没有移植。减少槽位的US2→1/HK3→2属于固定集中度实验，不是原作者股市策略。", "",
        "[Freqtrade首仓接口](https://www.freqtrade.io/en/stable/strategy-callbacks/#stake-size-management)是原生接口；StrengthAllocation和本轮股市规则是本地扩展，非上游官方策略。源码、版本和研究来源散列见protocol_v2.json。", "",
        "新增core_benchmark_relative_strength_30进入原生Registry，stage=research；明确公共基准不会改变30日动量的横截面顺序，不将其称为独立新因子。使用Registry计算既有风险调整动量和相对强度，再完成24次factor_analysis（21交易日非重叠标签；未知公司行动窗口保持未知）。US只有2只成员，原生诊断报样本不足并保留失败。HK相对强度全窗IC0.00839/IR0.0209，2024后IC-0.030303/IR-0.0746；没有达到原生因子有效性门槛。没有按IC挑因子、反转符号或重调倍率。", "",
        "## 验证与未知", "",
        f"对完整账户核对{results['equity_rows_checked']:,}行原生净值、{results['fills_checked']:,}笔成交、{results['target_cells_checked']:,}个目标单元；检查配置/信号/输入散列、次日目标对齐、实际手续费与滑点、整手/整股、前日0.1%容量、结算可用现金、公司行动和期末收费清仓。指标由原生账户文件复算并与实际SQLite bench核对，不是把独立模拟收益注册为原生结果。", "",
        "主胜率为同一月份、扣费后账户净值是否盈利，包含零收益月份；完整账户分别69个月和33个月。该指标在本轮收益前冻结，结果记录在monthly_nav_win并标记selection_metric=true。交易切片胜率、盈亏比和费用也保留，切片不能当独立完整往返样本。相邻月份仍有相关性，未进行统计显著性确认。", "",
        "原生失败的完整收益和胜率保持UNKNOWN，不拼接失败后的账户或把缺失写成0。腾讯2022/2023实物分派的交付/碎股证据不足时沿用原生拒绝；不能为回测完成而删股或伪造交付。当前整手及部分历史资料不能认证连续历史券商规则。两个窗口重叠，不能当两份独立复验；已观察项目大规模搜索风险仍在。", "",
        "第一次准备因3988.HK在2019-04-30/05-02两处既有未知经济回报而停止。保留原协议、部分准备文件、错误日志和完整源快照；技术修订只保留缺失值并按共同覆盖核对重复秩，没有填价、改策略、费用、区间或经济门槛，且修订前新账户收益观察数为0。生效冻结为protocol_v2.json，原protocol.json保留。", "",
        "43项相关测试与Ruff检查通过，登记在validation.json。新增研究阶段因子不构成激活或盈利认证。", "",
        "## 下一步已定位到执行时钟", "",
        "原生成交和现金日志确认一个具体空仓机制：US全窗slots在2021-03-01卖出MTUM，当日卖款尚不可用；03-04可用现金已恢复至USD10,140.29，但月度调仓掩码使QUAL直到04-01才买入。全窗共有125个有正目标却完全空仓的交易日，原core为0；该计数排除了期末强制清仓日。其他空仓的整手/现金原因不能一概归因于结算，完整诊断见cash_drag_diagnostic.json和settlement_gap_case.json。", "",
        "下一轮应在原生现金账户中单独检验结算后对未完成目标的有限重试，并保留新月目标覆盖、容量、费用及公司行动约束。这里已确认时钟与空仓事实，没有把尚未运行的反事实收益说成改善。当前80个账户仍严格按原月度合同保留，不修改失败结果。", "",
        "运行中的服务发布、源码和LaunchAgent散列未变；没有订单、部署或服务配置变化。候选仅研究状态，达到历史门槛仍不等于独立验证、模拟观察或实盘资格。", ""]
    failures = Counter(r.get("failure_reason", "unknown") for r in rows if not r["complete"])
    if failures:
        lines += ["原生阻断：", ""] + [f"- {n}例：`{reason}`" for reason, n in failures.items()] + [""]
    lines += ["## 复现与文件", "", "```sh",
        ".venv/bin/python agent/research/crypto_equity_allocation_20261110_v2/run_native.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_allocation_20261110_v2/verify.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_allocation_20261110_v2/finalize.py --batch 新账户批次", "```", "",
        "准备文件已封存于runtime/inputs_v2，prepare.py拒绝覆盖。复现要求当前源码和原输入散列完全匹配；实际工具回执、run目录、账本和隔离SQLite保留在runtime/accounts_v1。", "",
        "[生效协议](protocol_v2.json) · [因子诊断](factor_summary.json) · [完整结果及失败](results.json) · [逐项门槛](decisions.json) · [账户表](account_summary.csv) · [研究状态](lifecycle.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    save(HERE / "completion.json", {"research_batch_complete": True, "goal_achieved": False, "attempts": len(rows), "actual_benches": results["actual_benches"],
         "unknown": results["unknown"], "candidate_outcomes": dict(Counter(d["decision"] for d in decisions)), "independent_oos": False,
         "orders": 0, "services_changed": 0, "protected_hashes_unchanged": True,
         "evidence_hashes": {str(HERE / p): sha(HERE / p) for p in ["protocol.json", "protocol_v2.json", "results.json", "decisions.json", "lifecycle.json", "README.md", "factor_summary.json", "account_summary.csv", "verify.py", "finalize.py", "validation.json", "cash_drag_diagnostic.json", "settlement_gap_case.json"]}})
    print("FINALIZED", len(rows), "native attempts", results["actual_benches"], "actual benches")


if __name__ == "__main__":
    main()
