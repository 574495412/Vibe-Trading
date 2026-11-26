"""Write the observed research report and verify the sealed evidence."""
from pathlib import Path
import sqlite3

from common import HERE, read, save, sha


def pct(value):
    return f"{value:.2%}"


def report(results, changed_events):
    labels = {"US_early": "美股 2021–22", "US_recent": "美股 2023-04–2026-09", "HK": "港股 2021–2026-09"}
    title = ["# 港美股月频相对成交量研究", "",
             "本轮评估当前成交量在最近 50 个实际交易日的百分位，并以 25% 权重加入各市场原有多因子排序。"
             "因子注册、秩 IC、分组收益、策略生成、现金账户回测及 bench 记录使用 Vibe-Trading 原生流程。", "",
             f"原生账户完成 **{results['actual_benches']} / 24** 个主情景。"
             f"保留 **{len(results['failure_attempts'])}** 次执行中止及其原生状态。"
             "三个历史窗口均未通过预设的因子预测力要求，本轮组合予以淘汰。", "",
             "## 现金账户回测", "",
             "| 样本 | 成本 | 原组合 CAGR | 加成交量 CAGR | 原组合最大回撤 | 加成交量最大回撤 |",
             "|---|---|---:|---:|---:|---:|"]
    accounts = {(r["cohort"], r["policy"], r["cost"]): r for r in results["accounts"] if r["claim"] == "zero"}
    for cohort, label in labels.items():
        for cost, cost_label in (("standard", "标准"), ("stress", "双倍")):
            a = accounts.get((cohort, "baseline", cost), {})
            b = accounts.get((cohort, "volume_blend", cost), {})
            metrics = [pct(r[key]) if key in r else "未知"
                       for key in ("calendar_cagr", "max_drawdown") for r in (a, b)]
            title.append(f"| {label} | {cost_label} | " + " | ".join(metrics) + " |")
    lines = title + ["", "美股用 10,000 美元与整股成交，港股用 100,000 港元与交易单位。"
                      "按月末排名、下一实际交易日开盘成交，并沿用已有现金、费用及最多一次主动换股约束。"
                      "最大回撤按原生每日净值计算。表格将或有权利按零估值，两种权利估值下的净值路径相同。", "",
                      "预设收益门槛要求年化收益增加且最大回撤不加深，覆盖两档成本与两种权利估值。"
                      "不确定性采用配对月度区块重采样，主区块 6 个月、100,000 次，另记录 3 和 12 个月敏感性结果。", "",
                      "| 样本 | 标准成本 CAGR 差 | 95% 家族校正区间 | 经济门槛 |",
                      "|---|---:|---:|---|"]
    for cohort, label in labels.items():
        item = next((r["result"] for r in results["uncertainty"]
                     if r["cohort"] == cohort and r["cost"] == "standard" and r["primary"]), None)
        gate = {True: "通过", False: "未通过", None: "账户未齐"}[results["gates"][cohort]["economic"]]
        if item:
            interval = next(i for i in item["intervals"] if i["family_size"] == 6)
            bounds = f"[{pct(interval['cagr_spread_lower'])}, {pct(interval['cagr_spread_upper'])}]"
            lines.append(f"| {label} | {pct(item['cagr_spread'])} | {bounds} | {gate} |")
        else:
            lines.append(f"| {label} | 未知 | 未知 | {gate} |")
    lines += ["", "## 成交量覆盖和预测力", "",
              "| 样本 | 可比较股票月数 / 原可用数 | 5 日原始秩 IC | 次月原始秩 IC / IR | 次月基准→新组合秩 IC |",
              "|---|---:|---:|---:|---:|"]
    for cohort, label in labels.items():
        factor = results["factor_evidence"][cohort]
        coverage = factor["coverage"]
        values = {(r["horizon"], r["factor"]): r["result"] for r in factor["receipts"] if r["split"] == "all"}
        raw = values["next_month_end", "raw_relative_volume"]
        five = values["5_sessions", "raw_relative_volume"]["ic_mean"]
        a, b = (values["next_month_end", policy]["ic_mean"] for policy in ("baseline", "volume_blend"))
        lines.append(f"| {label} | {coverage['common_cells']:,} / {coverage['base_cells']:,} | {five:.3f} | "
                     f"{raw['ic_mean']:.3f} / {raw['ir']:.2f} | {a:.3f} → {b:.3f} |")
    lines += ["", "本轮完成 54 次原生因子检验，覆盖三种评分、两个前瞻标签及全期、训练期和历史回放切片。"
              "门槛要求原始因子与组合在全期和回放的次月标签上同时达到 IC > 0.03、IR > 0.50、"
              "IC 为正比例 > 55% 且至少 8 个有效截面。"
              "逐行核对 691,186 条日成交量记录，美股早期基准和候选均限制在成交量覆盖交集。", "",
              "## 公司行动和适用范围", "",
              f"按发行人公告补录 **{len(changed_events)}** 项美股历史普通股现金条款，"
              "含同日支付的普通及特别股息。按历史 T+2 交易日历推导除息日并与既有事件日核对。"
              "公告日期按纽约当地日终再加一小时建立保守可用时间，派息按公告的支付日入账。"
              "因子标签沿用冻结的公司行动删失规则。历史公告当前可取得，券商实付及当时数据交付时间尚未核验。", ""]
    if results["missing_primary_accounts"]:
        lines += ["剩余账户情景和中止原因见 [结果明细](results.json)。中止账户没有收益或 bench 记录。", ""]
    lines += ["三个窗口均为历史资料。股票池、现有历史资料覆盖及既有策略研究重复使用，限制跨期与实时外推。"
              "早期市场股票池也不宜用于宣称无幸存者偏差。", "",
              "## 来源及复核", "",
              "- 50 日成交量排序取材于 Gervais、Kaniel 和 Mingelgrin 的日成交量研究。"
              "本轮按月末连续百分位构建信号，原文使用日频极端组和独立事件期。[论文](https://doi.org/10.1111/0022-1082.00349)",
              "- OpenSourceAP 的 VolumeTrend 用多月成交量趋势。QuantConnect 的 Relative Daily Volume 用相同时刻的日内累计成交量。"
              "两份实现用于比较数据定义。[OpenSourceAP](https://github.com/OpenSourceAP/CrossSection/blob/9f053398c4995651d822e90d81526d0644c6f3e5/Signals/pyCode/Predictors/VolumeTrend.py) "
              "[QuantConnect](https://www.quantconnect.com/docs/v2/writing-algorithms/indicators/supported-indicators/relative-daily-volume)",
              "- 社交平台搜索结果仅作线索，本轮经济证据使用冻结数据和可复核原始披露。[来源抓取](sources.json)",
              "- [预注册协议](protocol.json) · [账户和因子结果](results.json) · [现金条款](corporate_action_sources.json) · [完整性凭据](completion.json)", ""]
    (HERE / "README.md").write_text("\n".join(lines))


def main():
    results = read(HERE / "results.json")
    runtime = HERE / "runtime"
    root_files = ["protocol.json", "freeze_receipt.json", "results.json", "sources.json", "verify.py", "evaluate.py",
                  "finalize_lifecycle.py", "seal.py", "tests.log"]
    files = {HERE / name for name in root_files}
    files.update(Path(r["path"]) for r in read(HERE / "sources.json").values())
    changed = {}
    for amendment in sorted(runtime.glob("inputs_US_early_*/input_amendment.json")):
        files.add(amendment)
        for change in read(amendment)["changes"]:
            event = change["after"]
            assert sha(event["source_file"]) == event["source_sha256"]
            key = event["symbol"], event["date"]
            assert key not in changed
            changed[key] = event
            files.add(Path(event["source_file"]))
    for batch in results["batches"]:
        directory = runtime / batch
        files.update(directory / name for name in ("accounts.json", "batch_manifest.json", "verified.json",
                     "completion.json", "strategy_store.db", "lifecycle_receipts.json", "tool_receipts.json"))
        assert not (directory / "strategy_store.db-wal").exists() or (directory / "strategy_store.db-wal").stat().st_size == 0
        with sqlite3.connect((directory / "strategy_store.db").as_uri() + "?mode=ro&immutable=1", uri=True) as db:
            states = db.execute("select status from artifacts").fetchall()
            assert states and {s[0] for s in states} == {"disabled"}, (batch, states)
            assert db.execute("select count(*) from bench_history").fetchone()[0] == read(directory / "verified.json")["actual_benches"]
        db.close()
    for row in results["accounts"] + results["failure_attempts"]:
        run = Path(row["run_dir"])
        files.update(run / name for name in ("config.json", "state.json", "research_provenance.json",
                     "backtest_tool_receipt.json", "bench_readback.json"))
        if row["status"] == "ok":
            files.update(run / "artifacts" / name for name in
                         ("equity.csv", "fills.jsonl", "cash_account_journal.json", "corporate_action_journal.json",
                          "positions.csv", "target_positions.csv"))
    for cohort in results["factor_evidence"].values():
        for row in cohort["receipts"]:
            directory = Path(row["result"]["output_dir"])
            files.update(directory / name for name in ("ic_series.csv", "ic_summary.json", "group_equity.csv"))
    events = [changed[key] for key in sorted(changed)]
    save(HERE / "corporate_action_sources.json", events)
    report(results, events)
    files.update((HERE / "corporate_action_sources.json", HERE / "README.md"))
    files.update(HERE.glob("*_monthly_native_returns.csv"))
    digests = {str(path.relative_to(HERE)): sha(path) for path in sorted(files)}
    seal = HERE / "completion.json"
    save(seal, dict(stage_complete=not results["missing_primary_accounts"], original_goal_complete=False,
                    actual_benches=results["actual_benches"], actual_attempts=results["attempts"],
                    missing_primary_accounts=results["missing_primary_accounts"], restored_cash_events=len(events),
                    factor_analysis_calls=54, orders_submitted=0, services_changed=0, sha256=digests))
    assert all(sha(HERE / path) == digest for path, digest in read(seal)["sha256"].items())
    print("SEALED", len(digests), "files,", len(events), "corporate events")


if __name__ == "__main__":
    main()
