"""Keep campaign, monthly and full research criteria separate and inspectable."""

import argparse
import json
import os
import sys
from common import HERE, ROOT, read, save, sha


def compare(candidate, base, known):
    tag = {k: candidate[k] for k in ["market", "window", "cost", "claim"]}
    if not candidate["complete"] or not base["complete"]:
        return tag | {"status": "UNKNOWN", "campaign_status": "UNKNOWN", "monthly_status": "UNKNOWN"}
    a = candidate["campaign_audit"]["stats"]
    b = base["campaign_audit"]["stats"]
    evidence = all(
        x["campaign_evidence_complete"] == 1
        and x["open_campaign_count"] == 0
        and x["campaign_unclassified_trade_count"] == 0
        and x["closed_campaign_count"] > 0
        for x in [a, b]
    )
    matching = [
        x for x in known if x["complete"] and all(x[k] == candidate[k] for k in ["market", "window", "cost", "claim"])
    ]
    market = [x for x in matching if x["policy"] == "benchmark"]
    other = [x for x in matching if x["key"] != candidate.get("parent_key")]
    economic = {
        "positive_profit": candidate["absolute_profit"] > 0,
        "cagr_above_matched": candidate["calendar_cagr"] > base["calendar_cagr"],
        "profit_above_matched": candidate["absolute_profit"] > base["absolute_profit"],
        "drawdown_at_most35pct": candidate["max_drawdown"] >= -0.35,
        "cagr_above_market": candidate["calendar_cagr"] > max(x["calendar_cagr"] for x in market),
        "cagr_above_other_known_candidates": candidate["calendar_cagr"] > max(x["calendar_cagr"] for x in other),
        "at_least24months": candidate["monthly_nav_win"]["all_months"] >= 24,
    }
    campaign_up = evidence and a["net_campaign_win_rate"] > b["net_campaign_win_rate"]
    month_up = candidate["monthly_nav_win"]["winning_months"] > base["monthly_nav_win"]["winning_months"]
    paired = (
        candidate["calendar_cagr"] > base["calendar_cagr"]
        and candidate["absolute_profit"] > base["absolute_profit"]
        and campaign_up
    )
    return tag | {
        "status": "COMPLETE",
        "economic_gates": economic,
        "campaign_evidence_complete": evidence,
        "campaign_status": "PASS" if all(economic.values()) and campaign_up else "REJECT" if evidence else "UNKNOWN",
        "monthly_status": "PASS" if all(economic.values()) and month_up else "REJECT",
        "pairwise_return_and_campaign_win": "PASS" if paired else "REJECT" if evidence else "UNKNOWN",
        "candidate_cagr": candidate["calendar_cagr"],
        "base_cagr": base["calendar_cagr"],
        "profit_delta": candidate["absolute_profit"] - base["absolute_profit"],
        "candidate_campaign_win": a["net_campaign_win_rate"],
        "base_campaign_win": b["net_campaign_win_rate"],
        "candidate_campaign_count": a["closed_campaign_count"],
        "base_campaign_count": b["closed_campaign_count"],
        "candidate_winning_months": candidate["monthly_nav_win"]["winning_months"],
        "base_winning_months": base["monthly_nav_win"]["winning_months"],
        "months": candidate["monthly_nav_win"]["all_months"],
    }


def summarize(cases):
    def all_cases(field):
        return (
            "HISTORICAL_PASS_INDEPENDENT_VALIDATION_MISSING"
            if all(x[field] == "PASS" for x in cases)
            else "REJECT_KNOWN_NECESSARY_GATE"
            if any(x[field] == "REJECT" for x in cases)
            else "UNKNOWN"
        )

    return {
        "campaign_gate": all_cases("campaign_status"),
        "monthly_gate": all_cases("monthly_status"),
        "paired_improvement_cases": sum(x.get("pairwise_return_and_campaign_win") == "PASS" for x in cases),
        "cases": cases,
        "independent_oos": False,
        "deployment_qualified": False,
    }


def lifecycle(out, rows):
    os.environ.update(
        VIBE_TRADING_HOME=str(out),
        VIBE_TRADING_HYPOTHESES_PATH=str(out / "hypotheses.json"),
        VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out / "strategy_store.db"),
    )
    sys.path.insert(0, str(ROOT / "agent"))
    from src.config.accessor import reset_env_config

    reset_env_config()
    import src.strategy_store._shared as shared

    # The factory follows reset config and creates a distinct isolated store per batch.
    store = shared.get_store()
    assert store.db_path.resolve() == (out / "strategy_store.db").resolve()
    from src.strategy_store.models import ArtifactStatus
    from src.tools.sdm_status_tool import SdmStatusTool

    updates = []
    for row in rows:
        is_candidate = row["policy"] == "linear"
        if is_candidate:
            decision = next(x for x in read(HERE / "decisions.json")["new_allocation"] if x["market"] == row["market"])
            keep = all(decision[k].startswith("HISTORICAL_PASS") for k in ["campaign_gate", "monthly_gate"])
            reason = "campaign=" + decision["campaign_gate"] + "; monthly=" + decision["monthly_gate"]
        else:
            keep = row["complete"] and row["sharpe"] > 0.5 and row["max_drawdown"] > -0.30
            reason = "Historical comparison control only"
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
        assert status != "active"
        updates.append(
            {
                "key": row["key"],
                "artifact_id": row["artifact_id"],
                "status": status,
                "reason": reason,
                "bench_rows": len(detail["bench_history"]),
            }
        )
    save(out / "lifecycle.json", updates)
    return updates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True)
    parser.add_argument("--original-batch", required=True)
    args = parser.parse_args()
    p = read(HERE / "protocol.json")
    r = read(HERE / "results.json")
    original = read(HERE / "reassessment_results.json")
    rows = r["accounts"]
    orig = original["accounts"]
    by = {(x["market"], x["window"], x["policy"], x["cost"], x["claim"]): x for x in rows}
    ob = {(x["market"], x["window"], x["cost"], x["claim"]): x for x in orig}
    for file, d in {
        **p["source_hashes"],
        **p["protected_hashes"],
        **read(HERE / "reassessment_protocol.json")["source_hashes"],
    }.items():
        assert sha(file) == d, file
    new = []
    reassessment = []
    for market in p["windows"]:
        cases = []
        paired = []
        for window in p["windows"][market]:
            for cost in p["costs"]:
                for claim in p["claim_cases"]:
                    equal = by[market, window, "equal", cost, claim]
                    cases.append(compare(by[market, window, "linear", cost, claim], equal, p["known_candidates"]))
                    paired.append(compare(equal, ob[market, window, cost, claim], p["known_candidates"]))
        new.append({"market": market, "policy": "linear", **summarize(cases)})
        reassessment.append({"market": market, "policy": "prior_capital_improvement", **summarize(paired)})
    save(
        HERE / "decisions.json",
        {
            "new_allocation": new,
            "original_strategy_reassessment": reassessment,
            "goal_achieved": False,
            "old_monthly_rejections_unchanged": True,
            "metric_preference": "user clarification not received; both definitions independently reported",
        },
    )
    # Each database is evaluated in an independent process by the CLI subcommand below.
    all_lifecycle = []
    for batch in [args.batch, args.original_batch]:
        import subprocess

        subprocess.run([sys.executable, str(HERE / "set_lifecycle.py"), "--batch", batch], check=True)
        all_lifecycle += read(HERE / "runtime" / batch / "lifecycle.json")
    save(HERE / "lifecycle.json", all_lifecycle)
    tables = []
    for market in p["windows"]:
        for window in p["windows"][market]:
            tables += [
                f"### {market}/{window}",
                "",
                "|策略|净CAGR|净利润(本币)|完整周期盈利数/总数|完整周期胜率|盈利月份/全部月|日收盘最大回撤|",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
            for label, x in [
                ("original", ob[market, window, "standard", "gross"]),
                ("prior_gain/equal", by[market, window, "equal", "standard", "gross"]),
                ("rank_weighted", by[market, window, "linear", "standard", "gross"]),
            ]:
                if not x["complete"]:
                    tables += [f"|{label}|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|UNKNOWN|"]
                    continue
                c = x["campaign_audit"]["stats"]
                n = c["closed_campaign_count"]
                win = round(c["net_campaign_win_rate"] * n)
                assert abs(win - c["net_campaign_win_rate"] * n) < 1e-9
                monthly = x["monthly_nav_win"]
                tables += [
                    f"|{label}|{x['calendar_cagr']:.2%}|{x['absolute_profit']:,.2f}|{win}/{n}|{c['net_campaign_win_rate']:.2%}|{monthly['winning_months']}/{monthly['all_months']}|{abs(x['max_drawdown']):.2%}|"
                ]
            tables += [""]
    total_rows = r["equity_rows_checked"] + original["equity_rows_checked"]
    fills = r["fills_checked"] + original["fills_checked"]
    targets = r["target_cells_checked"] + original["target_cells_checked"]
    lines = [
        "# 完整持仓周期胜率与资金分配：第六批原生研究",
        "",
        "本轮纠正“胜率”的统计层级，新增原生完整周期报表，并在两个独立冻结协议下完成32个分配比较账户、16个原始对照复核账户，合计48个实际原生backtest及SQLite bench。交易规则未因新指标而改变，原月度指标与旧拒绝记录没有覆盖。",
        "",
        "港股上一轮持仓保留＋结算补买，相对原月度重选组合，在8个窗口/费用/应收情景都同时提高净收益及完整周期净交易胜率。标准毛额长窗净CAGR9.83%→10.54%，胜率25/40(62.50%)→24/35(68.57%)；后段15.02%→17.46%，17/21(80.95%)→16/17(94.12%)。比例提高来自完整周期结构变化，盈利交易绝对笔数并未增加；17个周期且阶段重叠不能证明未来真实概率。部分市场基准/既有替代组合门槛仍失败，未取得部署资格。",
        "",
        "美股上一轮结算补买在8个情景都提高净收益，完整周期胜率8个情景均不变。长窗标准毛额CAGR40.08%→41.26%，完整周期35/52均为67.31%；此前27/42是盈利月份比例，不能将其当作完整交易胜率。港美股共同提高收益和胜率的目标尚未全面实现。",
        "",
        "新的按排名分配资金假设未改善美股长窗：标准毛额CAGR41.26%→39.66%，完整周期胜率35/52→32/52。港股长窗标准毛额CAGR10.54%→10.65%，但完整周期胜率24/35→23/36下降；后段收益和胜率也更弱。完整8情景门槛分开记录，未挑选局部好结果救活方案。",
        "",
        "## 四种统计保持独立",
        "",
        "- `win_rate`：原生价格盈亏的已实现退出切片胜率，保留兼容。",
        "- `net_win_rate`：退出切片扣分摊买卖手续费后的胜率，保留兼容；一次部分减仓仍是切片。",
        "- `net_campaign_win_rate`：真实open成交至真实close成交只算1个完整持仓周期；包括加仓、所有部分减仓以及期末强平。费用必须与周期全部实际成交核对，零盈亏计入分母。",
        "- 盈利月份比例：含股息/应收等现金流的成本后净值，盈利月份/所有月份，包括零收益月。",
        "",
        "新周期盈亏是价格交易盈亏扣已分配手续费，滑点已在实际模型成交价内；不把股息、资金费、融资或其他非交易现金流伪装成已归属交易利润。它们仍计入账户净值和总收益，并单列NAV与交易盈亏差额。未结束周期包括没有任何减仓的持仓，另行展示，不能排除未实现亏损只报自然平仓赢家。",
        "",
        "缺原始成交、同代码/方向/首次开仓时钟歧义、没有对应开仓的交割证券、未知归属、费用不匹配或非有限数据时，周期胜率返回不可用。禁止从最后一次部分减仓推断已清仓。资格要求0未结束、0未归属和完整证据，本轮48个账户均满足。",
        "",
        "## 学习来源与固定方法",
        "",
        "NFI真实性复核显示同一仓位可有47次入场，自然平仓极高胜率仍伴随少数巨额亏损及未平仓损失。迁移的是生命周期核算要求，不是其收益或加仓摊平；`backtest/campaigns.py`由本地原生引擎的不可变FillRecord和TradeRecord生成新报表。原NFI退出延后的长窗复核也未全部通过，本轮没有照搬该退出算法。",
        "",
        "资金分配研究受NFI首仓按信号强弱调整的机制启发。这里是明确的本地假设：US原三因子top10/最多主动换1只/100%预算，HK原风险调整动量top3/最多主动换1只/80%预算；同一已选集合按已存在的正排名强度线性分配，单股上限2倍等权，封顶后向未封顶者按比例分配。不复刻NFI30日相对BTC阈值，没有新因子、指数/阈值/权重搜索、杠杆或加仓摊平。",
        "",
        "全部方法统一启用5交易日原始未完成股数结算重试，保留实际持仓、整股/整手、已结算现金、0.1%前日成交量上限、费用/滑点、公司行动和期末清仓。动态权重经整股/现金拟合可能改变之后真实持仓与选择路径，不能把差异仅归为“资金比例”。",
        "",
        "## 原生历史账户",
        "",
        "下表标准成本/毛额应收。USD10,000与HKD100,000分开计价，不跨币相加；US股息为原强组合税前口径，HK原合同不变。US全窗2023-04-03至2026-09-30(42月)，HK全窗2021-01-04至2026-09-30(69月)，后段均2024-01-02至2026-09-30(33月)，重新注资。全部为已观察且重叠的历史。",
        "",
        *tables,
        "## 门槛与证据",
        "",
        "新权重方案按收益/利润、回撤≤35%、市场和全部已知同合同组合比较，完整周期胜率与原盈利月份两套门槛分别计算。原始对照复核也区分“配对同时改善”和“通过全部研究门槛”。它没有改写第五批按月度口径拒绝的旧结论，也没有因指标澄清自动认定独立验证成功。",
        "",
        "原生0.1.18 Registry/factor_analysis旧证据继续保留；无新因子选择或验证状态升级，原预测稳定性不足仍在。假设/config/scaffold/SignalEngine/backtest/link/真实SQLite链完整执行。新增campaign reporter、既有持仓选择/结算及本地分配规则明确是扩展，不能称上游已有功能。",
        "",
        f"独立核对48个实际bench、{total_rows:,}行净值、{fills:,}笔成交、{targets:,}个目标单元；从真实成交重建持仓，再逐次核对选股/权重、费用、现金结算、容量、公司行动与期末清仓。完整周期另以CSV退出盈亏独立聚合，逐个匹配开/清仓成交、所有实际fill索引只归属一次、手续费与净盈亏相同。",
        "",
        "32个新鲜对照(16个最新组合、16个原始组合)的7类金融文件与前批逐字节一致：净值、真实成交、目标、持仓、现金账本、公司行动账本和trades.csv。改动仅新增指标与campaigns.json，没有通过修改交易制造新胜率。原生metrics.csv新字段属于这48次真实运行，不是外部账户算完再登记。",
        "",
        "233项共享引擎/指标回归和7项权重测试通过；另有等权行为/选股集合/前缀校验。生成的两个SignalEngine把参数放在既有模块导入前，AST与运行正确，Ruff仅明确豁免这两份冻结模板的E402导入顺序；核心代码及其他新文件严格检查。复核启动前的一次模板定位错误未产生账户，setup_failure.json留存。",
        "",
        "原生新指标源码修改前的三个受影响旧源文件已单独封存，metric_protocol.json在新周期结果出现前固定定义，主分配方案及原始对照复核分别事前冻结。原研究源散列保护未移除；复现旧版本应使用对应封存源码，当前扩展通过32个金融文件完全相同的新鲜对照验证。",
        "",
        "全部历史因子/策略搜索、此前424个本目标账户和本轮48个账户均为已知研究；情景及重叠窗口不是独立样本。固定证券队列、供应商历史修订、成交量单位代理、港股历史整手和未支持行动、支付/交付不确定性仍保留。无真实券商成交或独立向前收益证明；未部署、下单或改变运行服务。",
        "",
        "[主协议](protocol.json) · [指标事前定义](metric_protocol.json) · [复核协议](reassessment_protocol.json) · [32个账户](results.json) · [16个原始对照](reassessment_results.json) · [分口径结论](decisions.json) · [验证](validation.json) · [状态](lifecycle.json)",
        "",
    ]
    (HERE / "README.md").write_text("\n".join(lines))
    evidence = [
        "protocol.json",
        "metric_protocol.json",
        "reassessment_protocol.json",
        "freeze_receipt.json",
        "reassessment_freeze_receipt.json",
        "results.json",
        "reassessment_results.json",
        "decisions.json",
        "lifecycle.json",
        "README.md",
        "validation.json",
        "signal_validation.json",
        "setup_failure.json",
        "verify.py",
        "verify_reassessment.py",
        "target_audit.py",
        "finalize.py",
        "set_lifecycle.py",
    ]
    save(
        HERE / "completion.json",
        {
            "research_batch_complete": True,
            "goal_achieved": False,
            "native_accounts": 48,
            "actual_benches": r["actual_benches"] + original["actual_benches"],
            "unknown": r["unknown"] + original["unknown"],
            "campaign_unavailable": r["campaign_unavailable"] + original["campaign_unavailable"],
            "financially_identical_controls": 32,
            "old_monthly_rejections_preserved": True,
            "independent_oos": False,
            "orders": 0,
            "services_changed": 0,
            "evidence_hashes": {str(HERE / n): sha(HERE / n) for n in evidence},
        },
    )
    print("FINALIZED48nativeaccounts;campaign/monthly criteria keptseparate")


if __name__ == "__main__":
    main()
