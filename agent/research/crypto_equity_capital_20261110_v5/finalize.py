"""Report frozen account comparisons; no parameter rescue or deployment."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha


def decisions(protocol, results):
    rows = results["accounts"]
    reused = results["reused_HK_controls"]
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    parent = {(r["window"], r["policy"], r["cost"], r["claim"], r["retry_mode"]): r for r in reused}
    output = []
    for market, policies in {"US": ["retry"], "HK": ["drop1", "drop1retry"]}.items():
        for policy in policies:
            cases = []
            for window in protocol["windows"][market]:
                for cost in protocol["costs"]:
                    for claim in protocol["claim_cases"]:
                        candidate = by[market, window, policy, cost, claim]
                        if market == "US":
                            cores = [by[market, window, "core", cost, claim]]
                            benchmark = by[market, window, "benchmark", cost, claim]
                            strongest = by[market, window, "aggressive", cost, claim]
                        else:
                            cores = [parent[window, "core", cost, claim, mode] for mode in ["off", "settlement"]]
                            mode = "settlement" if "retry" in policy else "off"
                            benchmark = parent[window, "benchmark", cost, claim, mode]
                            strongest = max(cores, key=lambda r: r["calendar_cagr"])
                        case = {"window": window, "cost": cost, "claim": claim}
                        if not all(r["complete"] for r in [candidate, benchmark, strongest] + cores):
                            cases.append(
                                case
                                | {
                                    "status": "UNKNOWN",
                                    "missing": [
                                        r["key"] for r in [candidate, benchmark, strongest] + cores if not r["complete"]
                                    ],
                                }
                            )
                            continue
                        win = candidate["monthly_nav_win"]
                        basewin = max(r["monthly_nav_win"]["winning_months"] for r in cores)
                        for core in cores:
                            assert [m["month"] for m in win["months"]] == [
                                m["month"] for m in core["monthly_nav_win"]["months"]
                            ]
                        gates = {
                            "positive_profit": candidate["absolute_profit"] > 0,
                            "cagr_above_all_existing_cores": all(
                                candidate["calendar_cagr"] > r["calendar_cagr"] for r in cores
                            ),
                            "cagr_above_market": candidate["calendar_cagr"] > benchmark["calendar_cagr"],
                            "cagr_above_qqq_or_strongest_core": candidate["calendar_cagr"] > strongest["calendar_cagr"],
                            "drawdown_at_most35pct": candidate["max_drawdown"] >= -0.35,
                            "winning_months_above_all_cores": win["winning_months"] > basewin,
                            "at_least24months": win["all_months"] >= 24,
                        }
                        cases.append(
                            case
                            | {
                                "status": "PASS" if all(gates.values()) else "REJECT",
                                "gates": gates,
                                "candidate_cagr": candidate["calendar_cagr"],
                                "best_core_cagr": max(r["calendar_cagr"] for r in cores),
                                "candidate_winning_months": win["winning_months"],
                                "best_core_winning_months": basewin,
                                "months": win["all_months"],
                            }
                        )
            outcome = (
                "REJECT_KNOWN_NECESSARY_GATE"
                if any(c["status"] == "REJECT" for c in cases)
                else "UNKNOWN"
                if any(c["status"] == "UNKNOWN" for c in cases)
                else "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING"
            )
            output.append(
                {
                    "market": market,
                    "policy": policy,
                    "decision": outcome,
                    "cases": cases,
                    "independent_oos": False,
                    "deployment_qualified": False,
                }
            )
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    p = read(HERE / "protocol.json")
    r = read(HERE / "results.json")
    rows = r["accounts"]
    for file, d in {**p["source_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == d, file
    ds = decisions(p, r)
    save(
        HERE / "decisions.json",
        {"candidates": ds, "goal_achieved": False, "outcomes": dict(Counter(d["decision"] for d in ds))},
    )
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    from src.strategy_store._shared import get_store
    from src.strategy_store.models import ArtifactStatus
    from src.tools.sdm_status_tool import SdmStatusTool

    store = get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    effects = []
    by_case = {(x["market"], x["window"], x["policy"], x["cost"], x["claim"]): x for x in rows}
    for candidate in rows:
        if candidate["policy"] not in {"retry", "drop1", "drop1retry"}:
            continue
        if candidate["market"] == "US":
            core = by_case["US", candidate["window"], "core", candidate["cost"], candidate["claim"]]
        else:
            core = next(
                x
                for x in r["reused_HK_controls"]
                if (x["window"], x["policy"], x["cost"], x["claim"], x["retry_mode"])
                == (candidate["window"], "core", candidate["cost"], candidate["claim"], candidate["retry_mode"])
            )
        effect = {
            "candidate_key": candidate["key"],
            "market": candidate["market"],
            "policy": candidate["policy"],
            "core_key": core["key"],
            "complete": candidate["complete"] and core["complete"],
        }
        if effect["complete"]:
            effect.update(
                cagr_delta=candidate["calendar_cagr"] - core["calendar_cagr"],
                profit_delta=candidate["absolute_profit"] - core["absolute_profit"],
                winning_month_delta=candidate["monthly_nav_win"]["winning_months"]
                - core["monthly_nav_win"]["winning_months"],
                drawdown_delta=candidate["max_drawdown"] - core["max_drawdown"],
                average_exposure_delta=candidate["average_exposure"] - core["average_exposure"],
                fee_delta=candidate["fees"] - core["fees"],
            )
        effects.append(effect)
    save(HERE / "paired_effects.json", {"cases": effects, "not_independent_trials": True, "goal_achieved": False})
    lifecycle = []
    for row in rows:
        d = next((d for d in ds if (d["market"], d["policy"]) == (row["market"], row["policy"])), None)
        keep = (
            d["decision"].startswith("HISTORICAL_PASS")
            if d
            else row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
        )
        reason = d["decision"] if d else "Historical comparison control only"
        reason += "; no independent validation or deployment approval"
        if keep:
            store.update_status(row["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            assert (
                json.loads(SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"], reason=reason))[
                    "status"
                ]
                == "ok"
            )
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert len(detail["bench_history"]) == int(row["complete"])
        status = store.get_artifact(row["artifact_id"]).status.value
        assert status.lower() != "active"
        lifecycle.append(
            {
                "key": row["key"],
                "artifact_id": row["artifact_id"],
                "status": status,
                "reason": reason,
                "benches": len(detail["bench_history"]),
            }
        )
    save(HERE / "lifecycle.json", lifecycle)
    parity = []
    for row in rows:
        if row["market"] != "US" or row["window"] != "full" or row["policy"] != "core" or not row["complete"]:
            continue
        old = next(x for x in p["strong_accounts"] if x["cost"] == row["cost"] and x["claim"] == row["claim"])
        new_run = Path(row["run_dir"])
        old_run = Path(old["run_dir"])
        a = pd.read_csv(new_run / "artifacts/equity.csv", index_col=0)
        b = pd.read_csv(old_run / "artifacts/equity.csv", index_col=0)
        assert a.index.equals(b.index)
        error = float(np.abs(a.equity - b.equity).max())
        assert error < 1e-7
        byte = read(new_run / "parent_parity.json")
        assert all(v for k, v in byte.items() if k != "corporate_action_journal.json")
        new_actions = read(new_run / "artifacts/corporate_action_journal.json")
        old_actions = read(old_run / "artifacts/corporate_action_journal.json")
        assert len(new_actions) == len(old_actions)
        for a, b in zip(new_actions, old_actions, strict=True):
            assert all(a[k] == v for k, v in b.items())
            assert set(a) - set(b) <= {"bonus_claim_size", "dividend_entitled_size"}
            assert a.get("bonus_claim_size", 0) == 0
            assert a.get("dividend_entitled_size", a["held_size"]) == a["held_size"]
        parity.append(
            {
                "key": row["key"],
                "max_nav_difference": error,
                "byte_parity": byte,
                "corporate_journal_only_adds_zero_bonus_metadata": True,
            }
        )
    save(HERE / "parent_reconciliation.json", parity)
    by = {(x["market"], x["window"], x["policy"], x["cost"], x["claim"]): x for x in rows}
    reused = {(x["window"], x["policy"], x["cost"], x["claim"], x["retry_mode"]): x for x in r["reused_HK_controls"]}
    us_full = by["US", "full", "retry", "standard", "gross"]
    us_core = by["US", "full", "core", "standard", "gross"]
    us_effects = [x for x in effects if x["market"] == "US" and x["complete"]]
    headline = (
        f"美股全窗标准情景净CAGR {us_core['calendar_cagr']:.2%}→{us_full['calendar_cagr']:.2%}，"
        f"净利润{us_core['absolute_profit']:,.2f}→{us_full['absolute_profit']:,.2f}美元，盈利月份{us_core['monthly_nav_win']['winning_months']}→{us_full['monthly_nav_win']['winning_months']}/42，"
        f"最大回撤{abs(us_core['max_drawdown']):.2%}→{abs(us_full['max_drawdown']):.2%}。"
        f"8个美股配对情景中{sum(x['cagr_delta'] > 0 for x in us_effects)}个收益提高，"
        f"{sum(x['winning_month_delta'] > 0 for x in us_effects)}个盈利月份增加，其余不变；不是独立样本。"
    )
    lines = [
        "# 强组合资金周转与港股持仓保留：加密策略迁移第五批",
        "",
        f"新增{r['attempts']}个原生账户尝试，{r['actual_benches']}个实际SQLite bench，{r['unknown']}个UNKNOWN；另只读复核32个已有港股对照bench，不作为新增独立试验。目标未宣告完成，未部署或下单。",
        "",
        headline,
        "",
        "## 本轮改进与边界",
        "",
        "美股直接比较此前最强三因子历史组合（12–1、涨势加速、SEC申报反应；495股固定2022队列、top10、最多主动换1只），不以较弱ETF组合代替。只新增原始未完成买入股数的5交易日结算重试；保留原信号、预算、现金与公司行动。",
        "",
        "港股保持原10股池、风险调整12–1排序、top3和80%预算，使用真实已成交持仓，每月最多主动淘汰1个仍合格持仓。资格丧失、公司行动导致的强制退出另外计数；若只剩2个合格旧持仓，可强制腾空加主动换1只，最终保留其中1只并补2个空位。不是“只卖盈利股”，未加入盈利门槛、杠杆或加仓摊平。分别测试关闭/开启同一5日结算重试。",
        "",
        "加密研究启发是资金与持仓生命周期、完整亏损和可执行约束；持仓限制来自已有Qlib式本地接口，结算重试是港美股现金账户本地扩展。不是全新加密alpha，也不是NFI原信号、资金费或持仓加倍的照搬。此前弱因子和失败仍保留。",
        "",
        "## 先修复容量输入",
        "",
        "此前美股名义价格桥的普通股volume=0是占位值，旧40.08%账户未启用容量约束。本轮从同一冻结发布包按历史代码→包内标签→日期补回原始报告成交量，逐行核对供应商OHLC及恢复名义OHLC；原价、资格、收益指数和因子分数不变，没有按收益删证券或填造成交量。",
        "",
        "502个证券输入中补回/保留428,888个正成交量观测，11,868个缺失观测保持NaN，零值保持零。四个旧账户原生成交的最大前日成交量比例约0.00476%，均小于新启用的0.1%模型上限；后续新成交仍逐笔由原生容量守卫判定，不能从旧成交覆盖推断所有新单都合格。",
        "",
        "成交量使用发布者报告的单位，不从价格拆股系数推断成交量调整，也没有独立交易所逐笔及完整历史单位认证。由此得到的是明确来源代理下的研究容量情景，不能升级为真实成交容量证明。",
        "",
        "四个长窗原组合的净值、真实成交、目标、持仓及现金账本与旧封存文件字节一致。公司行动账本新增其他研究已引入的零红股权益/实际分红份额字段，旧字段逐项一致；并非全部6类文件字节相同。旧记录未覆盖。",
        "",
        "## 同口径经济结果",
        "",
        "US初始USD10,000，全窗2023-04-03至2026-09-30（42月），后段重放2024-01-02至2026-09-30（33月）；HK初始HKD100,000，全窗2021-01-04至2026-09-30（69月）、同一后段33月。两窗重叠、已观察历史，重放重新注资、不继承旧持仓。",
        "",
        "下表为标准费用、毛额现金应收情景，利润为各市场本币，CAGR按日历；盈利月/全部月含零收益月。US沿用强组合的毛额税前股息，SPY/QQQ用发行人原始分红统一为税前，不与上批30%扣税ETF账户混比。压力费用、未知支付日应收零值情景全部保留。",
        "",
    ]
    for market in ["US", "HK"]:
        for window in p["windows"][market]:
            lines += [
                f"### {market}/{window}",
                "",
                "|策略|净CAGR|本币净利润|日收盘最大回撤|盈利月/全部月|费用后平仓切片胜率|",
                "|---|---:|---:|---:|---:|---:|",
            ]
            candidates = [(policy, by[market, window, policy, "standard", "gross"]) for policy in p["policies"][market]]
            if market == "HK":
                candidates = [
                    ("core_off", reused[window, "core", "standard", "gross", "off"]),
                    ("core_retry", reused[window, "core", "standard", "gross", "settlement"]),
                ] + candidates
            for label, x in candidates:
                if not x["complete"]:
                    lines += [f"|{label}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|"]
                    continue
                win = x["monthly_nav_win"]
                lines += [
                    f"|{label}|{x['calendar_cagr']:.2%}|{x['absolute_profit']:,.2f}|{abs(x['max_drawdown']):.2%}|{win['winning_months']}/{win['all_months']}|{x['net_win_rate']:.2%}|"
                ]
            lines += [""]
    lines += [
        "## 冻结验收与状态",
        "",
        "各候选必须在两窗、两费用、两应收情景都提高净CAGR和绝对利润、盈利月份严格增加且回撤≤35%、至少24月，并超过市场。US还须超过QQQ；HK须超过已知关闭/开启重试原组合。任何完成失败仍为UNKNOWN；局部获利或注册成功不算通过。",
        "",
        "；".join(d["market"] + "/" + d["policy"] + "=" + d["decision"] for d in ds) + "。",
        "",
        "因子未重新选择或反向调参；沿用原生Registry/factor_analysis的真实旧回执。三因子整体预测IC/IR未达到技能稳定性标准，港股旧诊断和所有历史失败同样保留。执行改善不等于新因子有效或独立发现，历史账户通过也不等于模拟观察、部署批准或实盘收益。",
        "",
        f"逐日核对{r['equity_rows_checked']:,}行净值、{r['fills_checked']:,}笔实际原生成交、{r['target_cells_checked']:,}个目标单元；从真实成交重建调仓前持仓、强制/主动退出、下一开盘目标，检查整股/整手、费用、结算可用现金、容量、原重试股数和预算、公司行动、终点清仓、运行状态和SQLite bench。",
        "",
        "30项相关测试通过，涵盖未成交持仓不能充当旧持仓、强制退出与主动限额分离、未来扰动/前缀、资金结算重试边界。早期1项合成测试把强制退出后的主动替换也禁止了，修正的是测试预期，策略代码/参数没有改变；初始失败日志保留。",
        "",
        "此前本目标376个原生账户及全项目搜索都已知，48个账户不是48份独立样本。固定队列、供应商修订、发布包身份/单位及港股整手和未支持行动的限制仍在。所有新账户隔离；没有改动运行交易服务、已有模拟盘或源引擎。",
        "",
        "[协议](protocol.json) · [成交量来源/缺口](volume_admission.json) · [完整新账户](results.json) · [收益和胜率门槛](decisions.json) · [原强组合复核](parent_reconciliation.json) · [生命周期](lifecycle.json) · [代码与账本验证](validation.json)",
        "",
        "复现：依次运行本目录run_native.py --batch 新批次、verify.py --batch 新批次、finalize.py --batch 新批次。冻结源码、输入、原生回执、真实运行工件和隔离数据库位于runtime。",
        "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    evidence = [
        "protocol.json",
        "freeze_receipt.json",
        "volume_admission.json",
        "results.json",
        "account_summary.csv",
        "decisions.json",
        "paired_effects.json",
        "lifecycle.json",
        "parent_reconciliation.json",
        "README.md",
        "validation.json",
        "verify.py",
        "target_audit.py",
        "finalize.py",
    ]
    save(
        HERE / "completion.json",
        {
            "research_batch_complete": True,
            "goal_achieved": False,
            "new_attempts": r["attempts"],
            "actual_new_benches": r["actual_benches"],
            "unknown": r["unknown"],
            "reused_controls": 32,
            "candidate_outcomes": dict(Counter(d["decision"] for d in ds)),
            "independent_oos": False,
            "orders": 0,
            "services_changed": 0,
            "evidence_hashes": {str(HERE / name): sha(HERE / name) for name in evidence},
        },
    )
    print("FINALIZED", len(rows), r["actual_benches"], "new native benches")


if __name__ == "__main__":
    main()
