"""Classify every frozen candidate and retain native lifecycle/bench evidence."""

import json
import os
import sys
from datetime import datetime, timezone
from capture_sources import HERE, ROOT, save


def main():
    out = HERE / "runtime/main_v1"
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.hypothesis_tool import UpdateHypothesisTool
    from src.tools.sdm_status_tool import SdmStatusTool
    from src.strategy_store._shared import get_store

    prepared = json.loads((HERE / "prepared.json").read_text())
    protocol = json.loads(open(prepared["protocol_path"]).read())
    verified = json.loads((HERE / "verification_main_v1.json").read_text())
    assert not verified["verification_in_progress"]
    rows = verified["accounts"]
    lookup = {(r["name"], r["cost"], r["claim"]): r for r in rows}
    candidate_ids = {c["id"] for c in protocol["candidates"]}
    decisions = []
    for candidate in protocol["candidates"]:
        name = candidate["id"]
        cases = []
        for row in [r for r in rows if r["name"] == name]:
            market = row["market"]
            benchmark_name = "SPY_US" if market == "US" else "2800_FULL_HK"
            incumbent_name = "QUALITY_MOMENTUM_US" if market == "US" else "INCUMBENT_RISK_MOMENTUM_80_HK"
            benchmark = lookup[benchmark_name, row["cost"], row["claim"]]
            incumbent = lookup[incumbent_name, row["cost"], row["claim"]]
            if not row["complete"] or not benchmark["complete"]:
                cases.append(
                    {"key": row["key"], "status": "UNKNOWN", "reason": row.get("reason", "benchmark unavailable")}
                )
                continue
            controls = [
                r
                for r in rows
                if r["complete"]
                and r["name"] not in candidate_ids
                and (r["market"], r["cost"], r["claim"]) == (market, row["cost"], row["claim"])
            ]
            best = max(controls, key=lambda r: r["net_cagr"])
            above_benchmark = row["net_cagr"] > benchmark["net_cagr"]
            above_incumbent = row["net_cagr"] > incumbent["net_cagr"] if incumbent["complete"] else None
            risk_ok = abs(row["max_drawdown"]) <= 0.35
            sharpe_ok = row["sharpe"] > 0.5
            # A known failed necessary gate rejects a candidate even if a
            # different comparison is unavailable; unknown is never filled.
            reject = not above_benchmark or above_incumbent is False or not risk_ok or not sharpe_ok
            status = (
                "REJECTED"
                if reject
                else "UNKNOWN_EVIDENCE"
                if above_incumbent is None or market == "HK"
                else "HISTORICAL_PASS_PENDING_FORWARD"
            )
            cases.append(
                {
                    "key": row["key"],
                    "status": status,
                    "net_cagr": row["net_cagr"],
                    "benchmark_cagr": benchmark["net_cagr"],
                    "cagr_minus_benchmark": row["net_cagr"] - benchmark["net_cagr"],
                    "incumbent_cagr": incumbent.get("net_cagr"),
                    "cagr_minus_incumbent": row["net_cagr"] - incumbent["net_cagr"] if incumbent["complete"] else None,
                    "incumbent_comparison_status": "COMPLETE" if incumbent["complete"] else incumbent["reason"],
                    "strongest_complete_control": best["name"],
                    "cagr_minus_strongest_complete_control": row["net_cagr"] - best["net_cagr"],
                    "all_controls_complete": all(
                        r["complete"]
                        for r in rows
                        if r["name"] not in candidate_ids
                        and (r["market"], r["cost"], r["claim"]) == (market, row["cost"], row["claim"])
                    ),
                    "max_drawdown": row["max_drawdown"],
                    "sharpe": row["sharpe"],
                    "gates": {
                        "return_above_benchmark": above_benchmark,
                        "return_above_incumbent": above_incumbent,
                        "drawdown_35": risk_ok,
                        "native_drawdown_30_diagnostic": abs(row["max_drawdown"]) < 0.30,
                        "sharpe_above_half": sharpe_ok,
                    },
                }
            )
        status = (
            "REJECTED"
            if any(c["status"] == "REJECTED" for c in cases)
            else "UNKNOWN"
            if any(c["status"].startswith("UNKNOWN") for c in cases)
            else "HISTORICAL_PASS_PENDING_FORWARD"
        )
        decisions.append({**candidate, "status": status, "cases": cases, "deployment_eligible": False})
    assert len(decisions) == 5
    receipts = []

    def call(tool, **arguments):
        result = json.loads(tool.execute(**arguments))
        if result.get("status") != "ok":
            raise ValueError(result)
        receipts.append({"tool": tool.name, "arguments": arguments, "result": result})
        save(out / "final_lifecycle_receipts.json", receipts)
        return result

    for row in rows:
        if row["name"] in candidate_ids:
            decision = next(d for d in decisions if d["id"] == row["name"])
            if decision["status"] == "REJECTED":
                reason = "REJECTED: frozen required market-benchmark return gate fails; no retuning. Account/source adaptations and limitations retained."
                call(SdmStatusTool(), action="disable", artifact_id=row["artifact_id"], reason=reason)
                status = "rejected"
            else:
                reason = decision["status"] + ": research only; no deployment"
                status = "exploring"
        elif not row["complete"]:
            reason = (
                "UNKNOWN_CAPACITY: " + row["reason"] + "; no economic result or replacement with a different contract."
            )
            call(SdmStatusTool(), action="disable", artifact_id=row["artifact_id"], reason=reason)
            status = "exploring"
        else:
            reason = "Reconciled historical matched control, not new strategy or independent OOS."
            status = "exploring"
        call(UpdateHypothesisTool(), hypothesis_id=row["hypothesis_id"], status=status, invalidation_notes=reason)
        call(SdmStatusTool(), action="detail", artifact_id=row["artifact_id"])
        assert len(get_store().get_bench_history(row["artifact_id"])) == row["bench_rows"]
        assert get_store().get_artifact(row["artifact_id"]).approver is None
    result = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "candidates": decisions,
        "passed": sum(d["status"] == "HISTORICAL_PASS_PENDING_FORWARD" for d in decisions),
        "rejected": sum(d["status"] == "REJECTED" for d in decisions),
        "unknown": sum(d["status"] == "UNKNOWN" for d in decisions),
        "native_accounts": len(rows),
        "complete_native_accounts": sum(r["complete"] for r in rows),
        "failed_controls": [r for r in rows if not r["complete"]],
        "independent_oos": False,
        "new_strategy_deployed": False,
        "research_batch_finished": True,
        "better_strategy_found": False,
    }
    save(HERE / "decisions.json", result)
    build_readme(result, rows, lookup)
    print(
        json.dumps(
            {
                k: result[k]
                for k in [
                    "passed",
                    "rejected",
                    "unknown",
                    "native_accounts",
                    "complete_native_accounts",
                    "better_strategy_found",
                ]
            }
        )
    )


def build_readme(result, rows, lookup):
    lines = [
        "# 外部来源完整策略研究：2026-11-06 冻结批次",
        "",
        "本轮未找到符合冻结收益门槛的更优策略。14项来源方案完成筛查，5个市场候选来自3类规则；港美迁移不算独立发现。5项均因至少一项已知必要门槛失败而淘汰，参数和成本未为结果调整。研究批次完成，不代表更优策略研发成功。",
        "",
        "主目标见 `RESEARCH_GOAL.json`；冻结规则见 `protocol.json`，生效版本为 `protocol_v2.json`。v2仅在查看新经济结果前，把港股预热起点从2024-01-01修正为2023-12-19，以覆盖首个决策所需253个交易收盘；评价窗口和策略参数未改。",
        "",
        "## 同账户比较",
        "",
        "美股USD10,000，2015-01-02至2026-09-30。表中为扣费用、滑点、统一30%分红预扣假设后的年化净收益；基准也以相同账户重算。标准30bp/min1+10bp滑点，压力60bp/min2+20bp滑点。不是发行人报告收益，亦不是已验证原论文数值复现。",
        "",
        "| 美股方案 | 标准净CAGR | 压力净CAGR | 标准最大回撤 | 结论 |",
        "|---|---:|---:|---:|---|",
    ]
    us_names = [
        ("FABER_US", "Faber月末10月均线"),
        ("TURN_US", "月末效应"),
        ("PAIRED_US", "季度SPY/AGG切换"),
        ("SPY_US", "SPY对照"),
        ("SPY_AGG_EQ_US", "SPY/AGG各50%对照"),
    ]
    for name, label in us_names:
        a, b = lookup[name, "standard", "gross"], lookup[name, "stress", "gross"]
        lines.append(
            f"| {label} | {a['net_cagr']:.2%} | {b['net_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {'低于SPY，淘汰' if name in ['FABER_US', 'TURN_US', 'PAIRED_US'] else '简单对照'} |"
        )
    lines += [
        "",
        "QUAL/MTUM现有组合与纯MTUM的两档成本共4个对照，在2015-01-02首笔订单触发冻结容量上限：前一交易日MTUM成交量25,900股，0.1%上限25.9股，而计划成交72–145股。原生流程中止，bench标记skipped，无成功收益可比较。这里保留UNKNOWN_CAPACITY，没有使用旧100,000美元账户结果替代。三项新美股方案都已低于完整SPY对照，因此已足以否定“同时超过现有策略和SPY”这一必要条件；不声称已证实它们低于现有组合。",
        "",
        "季度切换标准成本下略高于SPY/AGG等权，但压力成本下低于等权；不构成稳定增量。现金结算后没有非计划日期重试，切换未成交部分可能空仓到下一季度；这是冻结现金账户适配的成本，不能归因于原作者原始模型。",
        "",
        "港股HKD100,000，2025-01-02至2026-09-30。标准50bp/min15+10bp滑点，压力100bp/min30+20bp滑点；费用为统一全包研究假设。下表先展示未支付股息按毛额估值且不可用于再投资的情景。历史整手只有当前表和部分有日期快照，不能称连续历史整手已认证。",
        "",
        "| 港股方案 | 标准净CAGR | 压力净CAGR | 标准最大回撤 | 结论 |",
        "|---|---:|---:|---:|---|",
    ]
    hk_names = [
        ("FABER_HK", "Faber规则迁移到2800"),
        ("TURN_HK", "月末效应迁移到2800"),
        ("INCUMBENT_RISK_MOMENTUM_80_HK", "现有十股风险动量"),
        ("2800_FULL_HK", "2800全仓对照"),
        ("2800_80_HK", "2800八成目标对照"),
        ("FIXED_TEN_EQUAL_80_HK", "同池十股等权八成目标"),
    ]
    for name, label in hk_names:
        a, b = lookup[name, "standard", "gross"], lookup[name, "stress", "gross"]
        lines.append(
            f"| {label} | {a['net_cagr']:.2%} | {b['net_cagr']:.2%} | {abs(a['max_drawdown']):.2%} | {'低于2800，淘汰' if name in ['FABER_HK', 'TURN_HK'] else '对照'} |"
        )
    lines += [
        "",
        "Faber港股适配虽超过现有风险动量收益，但最大回撤更大，而且低于2800；不能因此宣布更优。未知分红应收款零估值下，Faber标准/压力净CAGR为6.81%/4.68%，2800为11.84%/11.19%，结论仍失败。完整四种成本/应收款情景、年收益、分段收益、暴露、换手及现金占用均在 `verification_main_v1.json`。十股组合的整手门槛造成显著现金剩余，实际平均暴露约17%–29%，不能把目标80%当作实际80%。",
        "",
        "## 来源与适配边界",
        "",
        "- [Faber原作者说明](https://mebfaber.com/timing-model/)与70页论文：保留月末10月均线逻辑；本地用可交易ETF、次日开盘和零利息现金，原文使用指数、同收盘成交及短债现金收益。港股2800是明确市场迁移。",
        "- [QuantConnect季度切换](https://github.com/QuantConnect/Tutorials/tree/4a341890296f7e79e095508f06170c72ccaa629c/04%20Strategy%20Library/33%20Paired%20Switching)：SPY/AGG，90自然日、March起始季度周期；分钟价格改为完成日线总收益信号及次开盘。",
        "- [QuantConnect月末效应](https://github.com/QuantConnect/Tutorials/tree/4a341890296f7e79e095508f06170c72ccaa629c/04%20Strategy%20Library/35%20Turn%20of%20the%20Month%20in%20Equity%20Indexes)：月末交易日开仓，持有到下月前三个交易日结束；09:31报价改为日开盘。",
        "",
        "`source_catalog.json`记录全部14项方案的规则、来源提交、许可、读取范围及不采用原因。原文网页与GitHub源码可能冲突：行业轮动12个月文字对应63日代码；资产轮动的新增资产权重可能违背等权；Nick McCullum例子缺少完整退出时钟；分钟突破缺少数据；GEM公开页面不足以恢复完整书中规则。教程、仓库和发行人身份均不是盈利背书。视频关联代码已阅读，未声称观看视频或读取完整字幕。",
        "",
        "Faber文档读取记录更正见 `source_reading_correction.json`：原生读取尝试70页，68页文字成功；45/52页为业绩表，冻结后做了视觉核对，未用其改选规则。原始失败回执和冻结来源清单保留。",
        "",
        "## 原生执行与验证",
        "",
        "38次原生hypothesis/config/scaffold/SignalEngine/backtest/link/bench流程：34次完成且各有真实bench，4次容量阻断无bench收益。独立重算核对39,850行净值、1,327笔成交、82,622个目标单元；费用、滑点、整手、逐日可用现金、应收款、容量、年化及回撤均核对。核验器与执行器分开实现，但不冒称外部独立机构审计。",
        "",
        "本地原生扩展：HK现金T+2、严格指定整手、可选全包费用、US2017年前T+3、按标的/日累计成交量限制。容量采用失败即阻断的可执行性检验，未实现部分成交模型；失败对照的完整同契约收益未知。这一限制不会被包装为策略亏损。现有默认市场行为由回归测试覆盖。",
        "",
        "现有长桥港/美模拟服务源码、发布文件和LaunchAgent散列均未改动；本研究没有下单或部署。所有历史均已见过，没有独立OOS证明。原作者1901年以来的指数回测也没有在本地重现。",
        "",
        "验证结果：110项测试通过，Ruff检查通过；最终要求核对见 `requirement_audit.json`，稳定证据文件及散列见 `completion.json`。",
        "",
        "## 复现与后续证据",
        "",
        "在仓库根目录，保留当前冻结输入与依赖，可运行：",
        "",
        "```sh",
        ".venv/bin/python agent/research/source_strategy_rd_20261106_v1/run_native.py --batch replication_v1",
        ".venv/bin/python agent/research/source_strategy_rd_20261106_v1/verify_native.py --batch replication_v1",
        "```",
        "",
        "原始输入/运行产物留在本地并由散列绑定，公共来源重下载可能已修订；不得用重新下载的数据覆盖已冻结版本。生成脚本对已有冻结路径拒绝覆盖。结果报告引用main_v1，不因重跑自动替换。",
        "",
        "本批候选不进入模拟盘。若未来启动新批次，应先补真实受容量约束的部分成交模型与连续港股行动/整手历史，再在新协议冻结后评价；本批失败不撤销。前向观察规则见 `FORWARD_PROTOCOL.md`，当前未启动。",
    ]
    (HERE / "README.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
