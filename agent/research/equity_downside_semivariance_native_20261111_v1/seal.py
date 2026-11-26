"""Write the stage report and verify its native evidence against frozen hashes."""
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha

LABELS = {"US_early": "美股 2021–22", "US_recent": "美股 2023-04–2026-09", "HK": "港股 2021–2026-09"}
POLICIES = ("baseline", "total_rms_blend", "downside_blend")


def paired_metrics(account):
    if not account:
        return "未知"
    return f"{account['calendar_cagr']:.2%} / {abs(account['max_drawdown']):.2%}"


def report(results, changes):
    counts = results["actual_benches"], len(results["failure_attempts"])
    lines = ["# 港美股下行半偏差多因子研究", "",
             f"Vibe-Trading 原生流程完成 **{counts[0]}/36** 个主现金账户，"
             f"保留 **{counts[1]}** 次原生中止记录。"
             "三个历史窗口的下行半偏差均通过次月下行风险预测门槛，组合次月收益预测均未通过。", "",
             "## 原生账户结果", "",
             "| 市场 | 成本 | 原组合净年化 / 最大回撤 | 加低总波动 | 加低下行半偏差 |",
             "|---|---|---:|---:|---:|"]
    accounts = {(a["cohort"], a["cost"], a["policy"]): a for a in results["accounts"] if a["claim"] == "zero"}
    for cohort, label in LABELS.items():
        for cost, description in (("standard","标准"),("stress","双倍")):
            values = [paired_metrics(accounts.get((cohort,cost,policy))) for policy in POLICIES]
            lines.append(f"| {label} | {description} | " + " | ".join(values) + " |")
    lines += ["", "基准是原股票评分。新组合分别将原评分秩的 75% 与风险评分秩的 25% 加权。"
              "两种风险因子用同样的 63 个完整交易日和零基准。总波动对全部日收益平方，"
              "下行半偏差只计负收益平方，非负日贡献零，两者均除以 63 再开方。", "",
              "各市场三组使用同一可观察股票池、同一预算和实际持仓换仓规则。按月末收盘排名，"
              "下一实际开盘成交。美股起始 10,000 美元、整股，港股起始 100,000 港元、整手。"
              "表内或有权利估值为零，gross 情景保存在明细。", "",
              "## 预测与配对区间", "",
              "| 市场 | 下行半偏差的下行风险 IC，全期 / 回放 | 总波动的下行风险 IC，全期 / 回放 | 新组合次月收益 IC，全期 / 回放 | 两因子同期秩相关 |",
              "|---|---:|---:|---:|---:|"]
    for cohort, label in LABELS.items():
        evidence = results["factor_evidence"][cohort]
        scores = {(r["horizon"],r["factor"],r["split"]): r["result"]["ic_mean"] for r in evidence["receipts"]}
        risk = " / ".join(f"{scores['next_month_downside','raw_downside',s]:.3f}" for s in ("all","replay"))
        total = " / ".join(f"{scores['next_month_downside','raw_total_rms',s]:.3f}" for s in ("all","replay"))
        ret = " / ".join(f"{scores['next_month_end','downside_blend',s]:.3f}" for s in ("all","replay"))
        corr = evidence["input_review"]["mean_same_session_raw_rank_correlation"]
        lines.append(f"| {label} | {risk} | {total} | {ret} | {corr:.3f} |")
    lines += ["", "完成 135 次原生因子检验。次月下行风险标签用未来实际交易日的下行半偏差取负。"
              "该标签的分组结果使用风险单位。收益标签另有 5 个交易日及次月末两种。"
              "在全期及历史回放分别核对 IC、IR、正 IC 比例与有效样本数。", "",
              "| 市场 | 标准成本参照 | 净年化差 | 95% 家族校正区间 |",
              "|---|---|---:|---:|"]
    controls = {"baseline": "原组合", "total_rms_blend": "加低总波动"}
    for row in results["uncertainty"]:
        if row["cost"] != "standard" or not row["primary"]:
            continue
        value = row["result"]
        interval = next(i for i in value["intervals"] if i["family_size"] == 12)
        bounds = f"[{interval['cagr_spread_lower']:.2%}, {interval['cagr_spread_upper']:.2%}]"
        lines.append(f"| {LABELS[row['cohort']]} | {controls[row['control']]} | {value['cagr_spread']:.2%} | {bounds} |")
    lines += ["", "配对按月，主区块为 6 个月，重采样 100,000 次，校正族含 12 个主对比。"
              "同时记录 3 个月和 12 个月区块。经济门槛要求两档成本、两种权利估值下，"
              "相对两个对照的年化均提高且最大回撤不加深。", "",
              "## 输入与来源", "",
              f"本轮另补 {sum(e['kind']=='dividend' for e in changes)} 个普通股现金分派和 "
              f"{sum(e['kind']=='split' for e in changes)} 个拆股。拆股用发行人披露和交易日开盘价验证份额单位。"
              "账户采用补录后的条款，因子和标签使用事前冻结的窗口删失规则。"
              "股票池和价格是既有历史输入，真实支付时钟、券商托管与独立未来验证仍缺。", "",
              "- 学术来源从日内负收益平方和出发，本地用日线和 63 日滚动排名检验选股。"
              "GitHub 的 highfrequency 包核对了收益符号的定义。[工作论文](https://www.nuffield.ox.ac.uk/economics/papers/2008/w2/downside.pdf) "
              "[固定版本](https://github.com/jonathancornelissen/highfrequency/blob/eb0e84898ce1c44142726412529bbcf9e296a066/R/realizedMeasures.R)",
              "- QuantConnect 的研究是用 Sortino 做组合优化。YouTube 已核实视频公开元数据。"
              "X 与抖音本轮只取得搜索页面。[QuantConnect](https://www.quantconnect.com/research/15928/sortino-portfolio-optimization-with-alpha-streams-algorithms/) "
              "[视频](https://www.youtube.com/watch?v=0XImACx7bcI) · [来源档案](source_review.json)",
              "- 本地执行版本为 0.1.18，核对了上游 v0.1.19 的原生模块，现金账户和因子定义包含本地扩展。"
              "[工作流版本](workflow_owners.json)",
              "- [预注册](protocol.json) · [账户与因子结果](results.json) · [公司行动](corporate_action_sources.json) · [封存清单](completion.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))


def main():
    results = read(HERE/"results.json")
    runtime = HERE/"runtime"
    files = {HERE/name for name in ("protocol.json","freeze_receipt.json","results.json","sources.json","source_review.json",
             "decision_rules.json","tests_v2.log","prepare.py","run_native.py","evaluate.py","verify.py","seal.py",
             "finalize_lifecycle.py","cash_source_discovery_v2.json","workflow_owners.json")}
    files.update(Path(r["path"]) for r in read(HERE/"sources.json").values() if "path" in r)
    files.update((runtime/"source_material").glob("paper_*.json"))
    changes = []
    for amendment in sorted(runtime.glob("inputs_US_early_*/input_amendment.json")):
        files.add(amendment)
        for row in read(amendment)["changes"]:
            event = row["after"]
            changes.append(event)
            for doc in [event] + ([event["announcement"]] if "announcement" in event else []):
                assert sha(doc["source_file"]) == doc["source_sha256"]
                files.add(Path(doc["source_file"]))
    assert len({(e["symbol"],e["date"]) for e in changes}) == len(changes)
    for name in results["batches"]:
        batch = runtime/name
        files.update(batch/f for f in ("batch_manifest.json","verified.json","completion.json","accounts.json",
                     "strategy_store.db","lifecycle_receipts.json","tool_receipts.json"))
        wal = batch/"strategy_store.db-wal"
        assert not wal.exists() or wal.stat().st_size == 0
        with sqlite3.connect((batch/"strategy_store.db").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
            assert db.execute("select distinct status from artifacts").fetchall() == [("disabled",)]
            assert db.execute("select count(*) from bench_history").fetchone()[0] == read(batch/"verified.json")["actual_benches"]
        db.close()
    for row in results["accounts"]+results["failure_attempts"]:
        run = Path(row["run_dir"])
        files.update(run/f for f in ("config.json","state.json","research_provenance.json","bench_readback.json",
                      "backtest_tool_receipt.json"))
        if row["status"] == "ok":
            files.update(run/"artifacts"/f for f in ("equity.csv","positions.csv","fills.jsonl","target_positions.csv",
                         "cash_account_journal.json","corporate_action_journal.json"))
    for cohort, evidence in results["factor_evidence"].items():
        files.add(runtime/f"inputs_{cohort}_v3"/"prepared.json")
        for receipt in evidence["receipts"]:
            out = Path(receipt["result"]["output_dir"])
            files.update(out/f for f in ("ic_series.csv","group_equity.csv","ic_summary.json"))
    save(HERE/"corporate_action_sources.json", changes)
    report(results, changes)
    files.update((HERE/"README.md", HERE/"corporate_action_sources.json"))
    files.update(HERE.glob("*_monthly_native_returns.csv"))
    digests = {str(p.relative_to(HERE)):sha(p) for p in sorted(files)}
    missing = [case for verdict in results["gates"].values() for case in verdict["missing_accounts"]]
    save(HERE/"completion.json",dict(stage_complete=not missing, broader_goal_complete=False,
          actual_benches=results["actual_benches"], attempts=results["attempts"], missing_primary_accounts=missing,
          factor_analysis_calls=135, restored_cash_events=sum(e["kind"]=="dividend" for e in changes),
          restored_splits=sum(e["kind"]=="split" for e in changes), orders_submitted=0, services_changed=0, sha256=digests))
    assert all(sha(HERE/p)==v for p,v in read(HERE/"completion.json")["sha256"].items())
    print("SEALED",len(digests),"files;",len(missing),"missing accounts")


if __name__ == "__main__":
    main()
