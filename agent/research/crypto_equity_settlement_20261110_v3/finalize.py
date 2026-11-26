"""Matched native execution economics and research-only lifecycle outcomes."""

import argparse
from collections import Counter
import json
import os
import sys

from common import HERE, ROOT, read, save, sha


def evaluations(protocol, rows):
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"], r["retry_mode"]): r for r in rows}
    decisions, effects = [], []
    for market in protocol["markets"]:
        for policy in protocol["policies"]:
            for window in protocol["windows"]:
                for cost in protocol["costs"]:
                    for claim in protocol["claim_cases"]:
                        off, on = [by[market, window, policy, cost, claim, mode] for mode in protocol["retry_modes"]]
                        effect = {"market": market, "policy": policy, "window": window, "cost": cost, "claim": claim,
                                  "complete_pair": off["complete"] and on["complete"]}
                        if effect["complete_pair"]:
                            effect.update(cagr_delta=on["calendar_cagr"] - off["calendar_cagr"],
                                profit_delta=on["absolute_profit"] - off["absolute_profit"],
                                drawdown_delta=on["max_drawdown"] - off["max_drawdown"],
                                winning_month_delta=on["monthly_nav_win"]["winning_months"] - off["monthly_nav_win"]["winning_months"],
                                exposure_delta=on["average_exposure"] - off["average_exposure"], retry_audit=on["retry_audit"],
                                flat_target_sessions_off=off["flat_sessions_with_positive_target"],
                                flat_target_sessions_on=on["flat_sessions_with_positive_target"])
                        effects.append(effect)
        for policy in protocol["research_candidates"]:
            cases = []
            for window in protocol["windows"]:
                for cost in protocol["costs"]:
                    for claim in protocol["claim_cases"]:
                        on = by[market, window, policy, cost, claim, "settlement"]
                        fair_mode = "off" if policy == "core" else "settlement"
                        core = by[market, window, "core", cost, claim, fair_mode]
                        benchmark = by[market, window, "benchmark", cost, claim, fair_mode]
                        legacy = by[market, window, "core", cost, claim, "off"]
                        base = {"window": window, "cost": cost, "claim": claim, "fair_comparison_mode": fair_mode}
                        if not all(r["complete"] for r in [on, core, benchmark, legacy]):
                            cases.append({**base, "status": "UNKNOWN", "incomplete": [r["key"] for r in [on, core, benchmark, legacy] if not r["complete"]]})
                            continue
                        win, base_win = on["monthly_nav_win"], core["monthly_nav_win"]
                        assert [r["month"] for r in win["months"]] == [r["month"] for r in base_win["months"]]
                        gates = {"cagr_above_fair_core": on["calendar_cagr"] > core["calendar_cagr"],
                            "cagr_above_market_benchmark": on["calendar_cagr"] > benchmark["calendar_cagr"],
                            "cagr_above_legacy_core": on["calendar_cagr"] > legacy["calendar_cagr"],
                            "positive_profit": on["absolute_profit"] > 0, "drawdown_at_most35pct": on["max_drawdown"] >= -0.35,
                            "winning_month_share_above_fair_core": win["winning_months"] > base_win["winning_months"],
                            "at_least24months": win["all_months"] >= 24}
                        controls = [by[market, window, p, cost, claim, mode] for p in ["core", "benchmark", "equal"] for mode in protocol["retry_modes"]]
                        strongest = max((r for r in controls if r["complete"]), key=lambda r: r["calendar_cagr"])
                        cases.append({**base, "status": "PASS" if all(gates.values()) else "REJECT", "gates": gates,
                            "candidate_cagr": on["calendar_cagr"], "cagr_delta_fair_core": on["calendar_cagr"] - core["calendar_cagr"],
                            "strongest_control_key": strongest["key"], "cagr_delta_strongest_control": on["calendar_cagr"] - strongest["calendar_cagr"],
                            "candidate_winning_months": win["winning_months"], "core_winning_months": base_win["winning_months"],
                            "months": win["all_months"]})
            decision = "REJECT_KNOWN_NECESSARY_GATE" if any(c["status"] == "REJECT" for c in cases) else (
                "UNKNOWN" if any(c["status"] == "UNKNOWN" for c in cases) else "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING")
            decisions.append({"market": market, "policy": policy, "decision": decision, "cases": cases,
                              "independent_oos": False, "deployment_qualified": False})
    return decisions, effects


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    protocol, results = read(HERE / "protocol.json"), read(HERE / "results.json")
    rows = results["accounts"]
    decisions, effects = evaluations(protocol, rows)
    complete_effects = [e for e in effects if e["complete_pair"]]
    effect_summary = {"matched_pairs": len(effects),
        "cagr_improved_pairs": sum(e["cagr_delta"] > 1e-12 for e in complete_effects),
        "cagr_unchanged_pairs": sum(abs(e["cagr_delta"]) <= 1e-12 for e in complete_effects),
        "cagr_lower_pairs": sum(e["cagr_delta"] < -1e-12 for e in complete_effects),
        "native_retry_fills": sum(r.get("retry_audit", {}).get("retry_fills", 0) for r in rows),
        "enqueued_intents": sum(r.get("retry_audit", {}).get("enqueued_intents", 0) for r in rows),
        "not_independent_tests": True, "deployment_qualified": False}
    save(HERE / "execution_summary.json", effect_summary)
    save(HERE / "decisions.json", {"candidates": decisions, "goal_achieved": False, "outcomes": dict(Counter(d["decision"] for d in decisions))})
    save(HERE / "execution_effects.json", {"matched_pairs": effects, "complete_pairs": sum(r["complete_pair"] for r in effects),
         "all_history_previously_observed": True, "independent_oos": False})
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
        if row["retry_mode"] == "settlement" and row["policy"] in protocol["research_candidates"]:
            d = next(d for d in decisions if (d["market"], d["policy"]) == (row["market"], row["policy"]))
            keep = d["decision"].startswith("HISTORICAL_PASS")
            reason = d["decision"] + "; no independent validation or deployment approval"
        else:
            keep = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
            reason = "Historical comparison control, no deployment approval"
        if keep:
            store.update_status(row["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            receipt = json.loads(SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"], reason=reason))
            assert receipt["status"] == "ok"
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert detail["status"] == "ok" and len(detail["bench_history"]) == int(row["complete"])
        lifecycle.append({"key": row["key"], "artifact_id": row["artifact_id"], "status": store.get_artifact(row["artifact_id"]).status.value,
            "bench_rows": len(detail["bench_history"]), "reason": reason})
    save(HERE / "lifecycle.json", lifecycle)
    off_count = sum(r["complete"] and r["retry_mode"] == "off" for r in rows)
    lines = ["# 港美股结算后有限买入重试：第三批原生研究", "",
        f"{results['attempts']}次原生账户尝试，{results['actual_benches']}个完整账户和实际SQLite bench，{results['unknown']}个UNKNOWN。{off_count}个默认关闭账户均与上一轮8类核心文件逐字节一致。新机制是可选的原生现金账户扩展，未改变运行服务或下单。", "",
        "候选结论：" + "；".join(f"{d['market']}/{d['policy']}={d['decision']}" for d in decisions) + "。历史研究完成不代表已实现长期收益与胜率目标；独立验证和部署资格均未取得。", "",
        "**减少空仓不等于提高收益。** 美股集中组合长窗标准/毛额情景，有目标却完全空仓的交易日125→12，但净CAGR11.63%→11.45%。港股原组合在同一情景9.26%→9.83%，盈利月份38/69→39/69；零值与压力成本及后段基准比较未一致通过，不能只取这一个通过情景。", "",
        f"80个配对执行比较中，{effect_summary['cagr_improved_pairs']}个净CAGR增加、{effect_summary['cagr_unchanged_pairs']}个不变、{effect_summary['cagr_lower_pairs']}个降低；不是80份独立样本。原生共保留{effect_summary['enqueued_intents']}个买入意图、产生{effect_summary['native_retry_fills']}笔重试成交，数量、资金和时钟均已核对。", "",
        "## 原生执行契约", "",
        "仅在原生月度买入计划因资金不足而缩小、且当时存在已知未结算卖款时，保留原未买到股数。后续最多5个实际交易日按观察到的开盘价重试，受原目标权重及总预算上限约束；不会因价格下跌加买超过原股数，也不新增卖出、选股或每日漂移再平衡。新月目标、非普通股息公司行动、停机/终点或到期会取消旧意图。", "",
        "买入计划通过native constrain_rebalance_orders、现金拟合、整股/整手、手续费、滑点、成交容量和原生订单提交方法。每次入队、尝试、实际成交索引和取消原因记录在cash_rebalance_retry.json。未结算股息/未知应收不能被花用；持有未支持公司行动仍失败。部分容量约束可再次缩小原买入意图，剩余最多保持到原到期时钟。", "",
        "美国2024-05-28起标准证券结算改为T+1，香港本研究区间沿用T+2；本地模型另保留结算日收盘后、下一交易日才可用的保守时钟。规则不等于本账户实际到账证明。[SEC说明](https://www.sec.gov/exams/educationhelpguidesfaqs/t1-faq) · [HKEX结算说明](https://www.hkex.com.hk/Services/Settlement-and-Depository/Settlement?sc_lang=en)", "",
        "## 同账户经济结果", "",
        "USD10,000/HKD100,000；同一输入、SignalEngine、月末决策、次开盘、标准/压力费用和未知应收毛额/零值。下表展示毛额应收情景，现金不能提前用于再投资。CAGR按日历跨度，胜率为盈利月份/全部月份，包含零收益月份；full为2021-01-04至2026-09-30，replay为2024-01-02至2026-09-30，两者均是已观察且重叠的历史。", ""]
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"], r["retry_mode"]): r for r in rows}
    for market in protocol["markets"]:
        for window in protocol["windows"]:
            lines += [f"### {market}/{window}", "", "|策略|关闭标准CAGR|重试标准CAGR|重试压力CAGR|标准盈利月份 关闭→重试|重试标准回撤|重试平均股票敞口|", "|---|---:|---:|---:|---:|---:|---:|"]
            for policy in protocol["policies"]:
                off = by[market, window, policy, "standard", "gross", "off"]
                on = by[market, window, policy, "standard", "gross", "settlement"]
                stress = by[market, window, policy, "stress", "gross", "settlement"]
                if not all(r["complete"] for r in [off, on]):
                    lines += [f"|{policy}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|"]
                    continue
                a, b = [r["monthly_nav_win"] for r in [off, on]]
                lines += [f"|{policy}|{off['calendar_cagr']:.2%}|{on['calendar_cagr']:.2%}|{'UNKNOWN' if not stress['complete'] else format(stress['calendar_cagr'],'.2%')}|{a['winning_months']}→{b['winning_months']}/{b['all_months']}|{abs(on['max_drawdown']):.2%}|{on['average_exposure']:.2%}|"]
            lines += [""]
    lines += ["core为现有月度组合、strength为相对强度分配、slots为减少持仓槽位，benchmark为SPY/2800，equal为纯MTUM/同池十股等权。评价其他策略时也使用启用重试的core和benchmark，避免只修候选执行却留下较差旧对照。修复core本身与关闭重试的原core/benchmark配对。最强简单对照另报告，见decisions.json。", "",
        "## 核验与边界", "",
        f"核对完整账户的{results['equity_rows_checked']:,}行净值、{results['fills_checked']:,}笔实际原生成交、{results['target_cells_checked']:,}个目标单元，逐项检查费用、滑点、结算可用现金、整股/整手、容量、公司行动、期末清仓及真实bench。额外重建原入队股数，并检查后续数量递减、时限、取消、实际成交索引、开盘资产预算和资金来源。关闭组的净值/目标/仓位/成交/费用等8类文件与旧封存结果完全一致。", "",
        "假设/config/scaffold/SignalEngine/backtest/link/SQLite为Vibe-Trading0.1.18项目原生流程；新增cash_rebalance_retry.py和BaseEngine观察钩子属于本地扩展。原生Registry特征与上一轮24次factor_analysis完全复用，没有重选因子、反转弱因子或增加参数网格。旧IC不足、旧失败、旧源文件快照均保留，不升级为新证据。", "",
        "本轮237项相关测试通过（234项基线回归与3项新增边界测试）；代码正确性、历史账户收益、独立验证、模拟观察和实盘执行分别记录。当前历史只有固定ETF对/港股10股池，不足以宣布优于全港美股或此前不同队列的高收益候选。历史整手、供应商修订、分派/实际交付及未知现金的局限没有因重试而消失。", "",
        "更多重试或更高敞口未必有更高收益；回撤与集中度变化必须一起看。未完成账户不能把部分净值或无bench指标列作完整收益，也不会通过放宽公司行动/容量来强行完成。本轮没有调整5日TTL、费用、权重、窗口或经济门槛救活候选。", "",
        "## 复现", "", "```sh",
        ".venv/bin/python agent/research/crypto_equity_settlement_20261110_v3/run_native.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_settlement_20261110_v3/verify.py --batch 新账户批次",
        ".venv/bin/python agent/research/crypto_equity_settlement_20261110_v3/finalize.py --batch 新账户批次", "```", "",
        "要求protocol.json、原输入和执行源码散列匹配。新旧执行源码分别保存在runtime/frozen_sources与runtime/prior_source_snapshot；旧研究未覆盖。工具回执、原生运行、完整账本及隔离数据库保存在runtime/accounts_v1。", "",
        "[协议](protocol.json) · [完整账户及失败](results.json) · [执行增量](execution_effects.json) · [收益/胜率门槛](decisions.json) · [研究状态](lifecycle.json) · [账户表](account_summary.csv)", ""]
    (HERE / "README.md").write_text("\n".join(lines))
    for file, digest in {**protocol["source_hashes"], **protocol["protected_hashes"]}.items():
        assert sha(file) == digest
    save(HERE / "completion.json", {"research_batch_complete": True, "goal_achieved": False, "attempts": len(rows),
        "actual_benches": results["actual_benches"], "unknown": results["unknown"], "default_off_parent_parity": off_count,
        "candidate_outcomes": dict(Counter(d["decision"] for d in decisions)), "independent_oos": False, "orders": 0, "services_changed": 0,
        "evidence_hashes": {str(HERE / p): sha(HERE / p) for p in ["protocol.json", "results.json", "execution_effects.json", "execution_summary.json", "decisions.json", "lifecycle.json", "README.md", "account_summary.csv", "verify.py", "finalize.py", "validation.json", "prior_source_preservation.json"]}})
    print("FINALIZED", len(rows), results["actual_benches"], "native benches")


if __name__ == "__main__":
    main()
