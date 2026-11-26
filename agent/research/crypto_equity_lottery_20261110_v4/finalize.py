"""Evaluate frozen factor/economic gates; never optimize from native outcomes."""

import argparse
from collections import Counter
from dataclasses import asdict, replace
import json
import os
import sys
from common import HERE, ROOT, V3, read, save, sha


def evaluate(protocol, rows):
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    factors = read(HERE / "factor_summary.json")["diagnostics"]
    dedup = read(HERE / "dedup.json")["comparisons"]
    decisions = []
    for market in protocol["markets"]:
        for policy in protocol["research_candidates"]:
            raw = "max7_score" if policy == "maxblend" else "salience_score"
            checks = []
            for window in protocol["windows"]:
                for name in [raw, policy]:
                    diag = next(
                        d
                        for d in factors
                        if (d["market"], d["window"], d["factor"], d["horizon"]) == (market, window, name, 7)
                    )
                    ic = diag["ic_summary"]
                    gates = {
                        "native_complete": diag["status"] == "ok",
                        "ic_mean_gt003": ic.get("ic_mean", -1) > 0.03,
                        "ir_gt05": ic.get("ir", -1) > 0.5,
                        "positive_ratio_gt55pct": ic.get("ic_positive_ratio", 0) > 0.55,
                        "at_least24observations": ic.get("ic_count", 0) >= 24,
                    }
                    checks.append(
                        {"window": window, "factor": name, "gates": gates, "pass": all(gates.values()), "ic": ic}
                    )
            comparisons = [d for d in dedup if d["market"] == market and d["factor"] == raw]
            unique = all(d["classification"] not in ["DUPLICATE", "UNKNOWN"] for d in comparisons)
            factor_pass = all(d["pass"] for d in checks) and unique
            cases = []
            for window in protocol["windows"]:
                for cost in protocol["costs"]:
                    for claim in protocol["claim_cases"]:
                        c = by[market, window, policy, cost, claim]
                        controls = [
                            by[market, window, p, cost, claim]
                            for p in protocol["policies"][market]
                            if p not in protocol["research_candidates"]
                        ]
                        core = by[market, window, "core", cost, claim]
                        momentum = by[market, window, "momentum" if market == "US" else "core", cost, claim]
                        benchmark = by[market, window, "benchmark", cost, claim]
                        case = {"window": window, "cost": cost, "claim": claim}
                        if not all(r["complete"] for r in [c] + controls):
                            cases.append(
                                case
                                | {
                                    "status": "UNKNOWN",
                                    "missing": [r["key"] for r in [c] + controls if not r["complete"]],
                                }
                            )
                            continue
                        strongest = max(controls, key=lambda r: r["calendar_cagr"])
                        win = c["monthly_nav_win"]
                        cw = core["monthly_nav_win"]
                        assert [x["month"] for x in win["months"]] == [x["month"] for x in cw["months"]]
                        gates = {
                            "positive_profit": c["absolute_profit"] > 0,
                            "cagr_above_core": c["calendar_cagr"] > core["calendar_cagr"],
                            "cagr_above_market": c["calendar_cagr"] > benchmark["calendar_cagr"],
                            "cagr_above_samepool_momentum": c["calendar_cagr"] > momentum["calendar_cagr"],
                            "cagr_above_strongest_simple": c["calendar_cagr"] > strongest["calendar_cagr"],
                            "drawdown_at_most35pct": c["max_drawdown"] >= -0.35,
                            "winning_months_above_core": win["winning_months"] > cw["winning_months"],
                            "months_at_least24": win["all_months"] >= 24,
                        }
                        cases.append(
                            case
                            | {
                                "status": "PASS" if all(gates.values()) else "REJECT",
                                "gates": gates,
                                "candidate_cagr": c["calendar_cagr"],
                                "core_cagr": core["calendar_cagr"],
                                "strongest_control_key": strongest["key"],
                                "strongest_control_cagr": strongest["calendar_cagr"],
                                "candidate_winning_months": win["winning_months"],
                                "core_winning_months": cw["winning_months"],
                                "months": win["all_months"],
                            }
                        )
            economic = (
                "REJECT"
                if any(c["status"] == "REJECT" for c in cases)
                else "UNKNOWN"
                if any(c["status"] == "UNKNOWN" for c in cases)
                else "PASS"
            )
            decision = (
                "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING"
                if factor_pass and economic == "PASS"
                else "UNKNOWN"
                if economic == "UNKNOWN" and factor_pass
                else "REJECT_KNOWN_NECESSARY_GATE"
            )
            decisions.append(
                {
                    "market": market,
                    "policy": policy,
                    "decision": decision,
                    "economic_status": economic,
                    "factor_pass": factor_pass,
                    "factor_checks": checks,
                    "dedup_pass": unique,
                    "dedup": comparisons,
                    "cases": cases,
                    "independent_oos": False,
                    "deployment_qualified": False,
                }
            )
    return decisions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    out = HERE / "runtime" / args.batch
    p = read(HERE / "protocol_v4.json")
    results = read(HERE / "results.json")
    rows = results["accounts"]
    for file, digest in {**p["source_hashes"], **p["protected_hashes"]}.items():
        assert sha(file) == digest, file
    prep = HERE / "runtime/inputs_v4/prepared.json"
    assert sha(prep) == read(HERE / "preparation.json")["prepared_sha256"]
    decisions = evaluate(p, rows)
    save(
        HERE / "decisions.json",
        {
            "candidates": decisions,
            "goal_achieved": False,
            "independent_oos": False,
            "outcomes": dict(Counter(d["decision"] for d in decisions)),
        },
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
    # Repair inherited registration prose through the owning artifact API.
    # Native configs, targets, fills and benches remain byte-for-byte unchanged.
    metadata_corrections = []
    for row in rows:
        artifact = store.get_artifact(row["artifact_id"])
        if row["policy"] == "core" and row["market"] == "US":
            sizing = "QUAL/MTUM50:50 monthly target weights"
        elif row["policy"] == "benchmark":
            sizing = ("SPY100%" if row["market"] == "US" else "2800100%") + " monthly target weight"
        elif row["policy"] == "aggressive":
            sizing = "QQQ100% monthly target weight"
        elif row["policy"] == "equal":
            sizing = "same5ETF20%each" if row["market"] == "US" else "same10stocks8%each"
        else:
            sizing = "top2 same-pool names50%each" if row["market"] == "US" else "top3 same-pool names80%/3each"
        sizing += "; native whole-share/boardlot,cash,fees,capacity guards may reduce actual fills; no leverage"
        benches_before = [asdict(x) for x in store.get_bench_history(artifact.id)]
        if artifact.position_sizing != sizing:
            stored = store.update_artifact(replace(artifact, position_sizing=sizing))
            assert stored.position_sizing == sizing and stored.status == artifact.status
        assert benches_before == [asdict(x) for x in store.get_bench_history(artifact.id)]
        metadata_corrections.append(
            {
                "key": row["key"],
                "artifact_id": artifact.id,
                "before": artifact.position_sizing,
                "after": sizing,
                "benches_unchanged": True,
                "account_artifacts_unchanged": True,
            }
        )
    if not (HERE / "metadata_corrections.json").exists():
        save(HERE / "metadata_corrections.json", metadata_corrections)
    lifecycle = []
    for row in rows:
        if row["policy"] in p["research_candidates"]:
            d = next(d for d in decisions if (d["market"], d["policy"]) == (row["market"], row["policy"]))
            keep = d["decision"].startswith("HISTORICAL_PASS")
            reason = d["decision"] + "; independent validation and deployment approval missing"
        else:
            keep = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
            reason = "Historical comparison control only; no deployment"
        if keep:
            store.update_status(row["artifact_id"], ArtifactStatus.BENCHING, reason=reason)
        else:
            receipt = json.loads(
                SdmStatusTool().execute(action="disable", artifact_id=row["artifact_id"], reason=reason)
            )
            assert receipt["status"] == "ok"
        detail = json.loads(SdmStatusTool().execute(action="detail", artifact_id=row["artifact_id"]))
        assert detail["status"] == "ok" and len(detail["bench_history"]) == int(row["complete"])
        status = store.get_artifact(row["artifact_id"]).status.value
        assert status.lower() != "active"
        lifecycle.append(
            {
                "key": row["key"],
                "artifact_id": row["artifact_id"],
                "status": status,
                "bench_rows": len(detail["bench_history"]),
                "reason": reason,
            }
        )
    save(HERE / "lifecycle.json", lifecycle)
    # Same core/market controls against the previous retry batch, on actual native NAV.
    old = read(V3 / "results.json")["accounts"]
    parity = []
    import numpy as np
    import pandas as pd

    for r in rows:
        if r["policy"] not in ["core", "benchmark"] or not r["complete"]:
            continue
        parent = next(
            x
            for x in old
            if (x["market"], x["window"], x["policy"], x["cost"], x["claim"], x["retry_mode"])
            == (r["market"], r["window"], r["policy"], r["cost"], r["claim"], "settlement")
        )
        a = pd.read_csv(r["run_dir"] + "/artifacts/equity.csv", index_col=0)
        b = pd.read_csv(parent["run_dir"] + "/artifacts/equity.csv", index_col=0)
        assert a.index.equals(b.index)
        error = float(np.abs(a.equity - b.equity).max())
        parity.append(
            {
                "key": r["key"],
                "parent_key": parent["key"],
                "max_native_nav_difference": error,
                "cagr_delta": r["calendar_cagr"] - parent["calendar_cagr"],
                "same_control_with_expanded_unused_names": True,
            }
        )
    save(
        HERE / "control_reconciliation.json",
        {"comparisons": parity, "all_nav_equal_within1e-7": all(r["max_native_nav_difference"] < 1e-7 for r in parity)},
    )
    lines = [
        "# 加密彩票偏好/显著性因子迁移：第四批原生研究",
        "",
        f"{results['attempts']}次原生账户，{results['actual_benches']}个实际SQLite bench，{results['unknown']}个UNKNOWN。最终40组唯一factor_analysis诊断；先前输入准备中另生成20组重复US诊断，均保留。没有独立OOS、模拟盘或实盘绩效证明。",
        "",
        "候选结论：" + "；".join(d["market"] + "/" + d["policy"] + "=" + d["decision"] for d in decisions) + "。",
        "",
        "## 学到并迁移了什么",
        "",
        "NFI高胜率可能伴随少数巨额亏损和多次加仓；因此采用全部月份净值为主胜率，完整平仓切片为次指标，保留亏损和期末强平。这里没有复制其加仓摊平或把加密收益外推到股票。",
        "",
        "回避短期极端上涨：移植本项目crypto_neg_max_return_7的负7日最大对数收益。显著性反转：移植crypto_neg_salience_30的30日收益显著性加权偏差（delta=0.7、theta=0.1，平均并列排名），BTC基准换成SPY/2800。加密UTC完整日历改为真实交易所交易日，属于本地扩展。",
        "",
        "新增Registry因子仍为research，未继承crypto元数据的validated状态。原始论文DOI/PDF访问失败，未宣称完整读过论文或严格原论文复现。两组合均为新因子与12-1风险调整动量等权百分位排名，US选2只100%预算，HK选3只80%预算，月末决策、下个开盘成交；无方向、窗口、权重或参数救活。",
        "",
        "## 冻结比较",
        "",
        "US固定池QUAL/MTUM/QQQ/USMV/VLUE，以SPY为市场对照；原组合QUAL/MTUM50:50、同池动量top2、五ETF等权和QQQ100%均独立跑同一原生账户。HK为原10股固定池、原top3动量和十股等权，2800市场对照。不是全市场无偏股票池；5只ETF高度相关，达到工具最少5个标的并不意味着5份独立风险。",
        "",
        "US初始USD10,000，HK初始HKD100,000。full为2021-01-04至2026-09-30，replay为2024-01-02至2026-09-30，两窗重叠且都已观察。标准/压力费用、未知应收毛额/零值共4情景；所有对照和候选统一启用5交易日原始未完成股数结算重试，禁止借用未结算现金。",
        "",
        "历史经济门槛：每个窗口/情景净CAGR高于原组合、市场、同池动量和最强简单对照，正绝对利润、回撤≤35%、盈利月份严格多于原组合、至少24个月。因子另要求7交易日原因子及固定组合在两窗IC>0.03、IR>0.5、正IC比例>55%、样本≥24，且非重复；21日仅诊断，不替代弱7日结果。",
        "",
        "## 原生账户结果",
        "",
        "下表为标准费用/毛额应收；胜率是盈利月份/全部月份（包含零收益月），CAGR按日历，收益和费用均为本币，不跨市场相加。其他压力/零值和逐年切片见results.json/decisions.json。",
        "",
    ]
    by = {(r["market"], r["window"], r["policy"], r["cost"], r["claim"]): r for r in rows}
    for market in p["markets"]:
        for window in p["windows"]:
            lines += [
                f"### {market}/{window}",
                "",
                "|策略|净CAGR|绝对利润|最大回撤|盈利月/全部月|净平仓切片胜率|净利润因子|",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
            for policy in p["policies"][market]:
                r = by[market, window, policy, "standard", "gross"]
                if not r["complete"]:
                    lines += [f"|{policy}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|"]
                    continue
                win = r["monthly_nav_win"]
                pf = "无亏损分母" if r["net_profit_factor"] is None else f"{r['net_profit_factor']:.2f}"
                lines += [
                    f"|{policy}|{r['calendar_cagr']:.2%}|{r['absolute_profit']:,.2f}|{abs(r['max_drawdown']):.2%}|{win['winning_months']}/{win['all_months']}|{r['net_win_rate']:.2%}|{pf}|"
                ]
            lines += [""]
    lines += [
        "## 原生因子证据",
        "",
        "7日非重叠标签为源因子主要周期；21日为月度组合的补充。标签通过原生forward_labels要求完整区间且屏蔽未支持公司行动，不把跨缺失价格收益填成0。分组净值是未付费统计诊断，不是资金账户或可部署收益。",
        "",
        "|市场|窗口|因子|IC|IR|正IC比例|有效样本|",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for d in read(HERE / "factor_summary.json")["diagnostics"]:
        if d["horizon"] != 7:
            continue
        ic = d["ic_summary"]
        lines += [
            f"|{d['market']}|{d['window']}|{d['factor']}|{ic.get('ic_mean', 'UNKNOWN')}|{ic.get('ir', 'UNKNOWN')}|{ic.get('ic_positive_ratio', 'UNKNOWN')}|{ic.get('ic_count', 'UNKNOWN')}|"
        ]
    lines += [
        "",
        "与现有月度MAX和63日低波动的月末横截面排名相关已检查；见dedup.json。新股票代码和加密来源不代表新颖性、独立发现或有效因子。",
        "",
        "## 核验、失败与局限",
        "",
        f"已核对{results['equity_rows_checked']:,}行净值、{results['fills_checked']:,}笔真实原生成交、{results['target_cells_checked']:,}个目标单元；重建费用、滑点、整股/整手、容量、可用现金、公司行动、终点清仓与真实bench。因子前缀/缺失传播及月度目标前缀/未来扰动测试用于代码因果性，不证明盈利。",
        "",
        "冻结v1保留：输入对账把从2018起点归一的新TRI与更早起点旧TRI直接比较，导致断言失败。v2改为同起点比例对账，并修正浮点等权排名并列的12位舍入（合成测试发现）。v2又在HK日历检查停止：通用库漏记2023-09-01/09-08全日停市；原输入已正确排除。v3依据港交所官方公告沿用原有异常停市日，不变更价格、金融参数或评分。v3另因版本替换误改父输入路径而在导入时失败，v4只修正路径。此前20组US诊断保留，未用于选参数。",
        "",
        "[HKEX 2023-07-17停市](https://www.hkex.com.hk/News/Market-Communications/2023/2307172news?sc_lang=en) · [HKEX 2023-09-01停市](https://www.hkex.com.hk/News/Market-Communications/2023/2309012news?sc_lang=en) · [HKEX 2023-09-08停市](https://www.hkex.com.hk/News/Market-Communications/2023/2309083news?sc_lang=en)",
        "",
        "US使用冻结发行人准确分红及原始未调整报价；信号TRI含毛额分红，账户现金分红扣30%预设税率，未声称适用所有投资者。此前已报告的供应商修订、基金存续选择、港股旧NaN/整手历史和未支持腾讯实物分派仍保留，持有未支持行动仍应原生失败。没有补造周末、停市行情或未见现金。",
        "",
        "注册时沿用了原组合的仓位说明，收尾时通过原生store.update_artifact改为各策略实际目标配置；原说明、改后说明和bench不变核对留在metadata_corrections.json。配置、目标和成交未改动。原生0.1.18工具链、actual run state和SQLite为收益主证据；输入/诊断/核验脚本不产生替代账户。此前280个本目标原生账户及全项目历史搜索均为已知试验；也未证明超过此前不同股票池的高收益候选；full/replay和费用情景不是独立重复验证。失败候选禁用；对照仅BENCHING/DISABLED，没有ACTIVE、部署或下单。",
        "",
        "## 复现",
        "",
        "```sh",
        ".venv/bin/python agent/research/crypto_equity_lottery_20261110_v4/run_native.py --batch 新批次",
        ".venv/bin/python agent/research/crypto_equity_lottery_20261110_v4/verify.py --batch 新批次",
        ".venv/bin/python agent/research/crypto_equity_lottery_20261110_v4/finalize.py --batch 新批次",
        "```",
        "",
        "[有效冻结协议](protocol_v4.json) · [完整结果](results.json) · [因子诊断](factor_summary.json) · [候选决策](decisions.json) · [状态](lifecycle.json) · [对照复核](control_reconciliation.json) · [核验](validation.json)",
        "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    evidence = [
        "protocol.json",
        "protocol_v2.json",
        "protocol_v3.json",
        "protocol_v4.json",
        "active_freeze_receipt.json",
        "preparation.json",
        "factor_summary.json",
        "dedup.json",
        "causality.json",
        "results.json",
        "decisions.json",
        "lifecycle.json",
        "metadata_corrections.json",
        "control_reconciliation.json",
        "README.md",
        "account_summary.csv",
        "verify.py",
        "finalize.py",
        "validation.json",
    ]
    save(
        HERE / "completion.json",
        {
            "research_batch_complete": True,
            "goal_achieved": False,
            "attempts": results["attempts"],
            "actual_benches": results["actual_benches"],
            "unknown": results["unknown"],
            "unique_factor_calls": 40,
            "preserved_partial_factor_calls": 20,
            "candidate_outcomes": dict(Counter(d["decision"] for d in decisions)),
            "independent_oos": False,
            "orders": 0,
            "services_changed": 0,
            "evidence_hashes": {str(HERE / name): sha(HERE / name) for name in evidence},
        },
    )
    print("FINALIZED", results["attempts"], results["actual_benches"], "native benches")


if __name__ == "__main__":
    main()
