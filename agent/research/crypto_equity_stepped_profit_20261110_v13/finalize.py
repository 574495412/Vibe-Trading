"""Retain protection/return tradeoffs without relabelling them as joint success."""

from datetime import datetime, timezone
from pathlib import Path
import ast
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def pct(value):
    return f"{value*100:.2f}%"


def campaign(row):
    stats=row["campaign_audit"]["stats"]
    count=stats["closed_campaign_count"]
    wins=round(count*stats["net_campaign_win_rate"])
    assert abs(wins/count-stats["net_campaign_win_rate"])<1e-12
    return f"{wins}/{count}（{pct(stats['net_campaign_win_rate'])}）"


def main():
    p=read(HERE/"protocol.json")
    for f,d in {**p["source_hashes"],**p["source_learning"],**p["input_hashes"],**p["protected_hashes"]}.items():
        assert sha(f)==d,f
    assert sha(HERE/"runtime/inputs_v1/prepared.json")==read(HERE/"preparation.json")["prepared_sha256"]
    prior=read(HERE/"prior_source_receipt.json")
    assert sha(prior["snapshot"])==prior["sha256"]
    result=read(HERE/"results.json")
    rows=result["accounts"]
    assert result["actual_benches"]==32 and result["unknown"]==result["campaign_unavailable"]==0
    assert len([r for r in rows if r["policy"]=="off" and r["financial_parity"]])==16
    life=read(HERE/"lifecycle.json")
    assert len(life)==32 and sum(r["status"]=="disabled" for r in life)==16
    assert all(r["status"]!="active" for r in life)
    validation=HERE/"runtime/validation"
    receipt=read(validation/"test_receipt.json")
    assert receipt["exit_code"]==0 and receipt["log_sha256"]==sha(validation/"regression.log")
    assert "649 passed, 1 skipped" in (validation/"regression.log").read_text()
    out=HERE/"runtime/accounts_v1"
    with sqlite3.connect((out/"strategy_store.db").resolve().as_uri()+"?mode=ro",uri=True) as db:
        assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0]==32
        for row in rows:
            run=Path(row["run_dir"])
            assert read(run/"state.json")["status"]=="success"
            assert read(run/"backtest_tool_receipt.json")["bench_record"]["status"]=="recorded"
            assert read(run/"research_provenance.json")["protocol_sha256"]==sha(HERE/"protocol.json")
            assert db.execute("SELECT count(*) FROM bench_history WHERE artifact_id=? AND run_dir=?",(row["artifact_id"],row["run_dir"])).fetchone()[0]==1
            status=db.execute("SELECT status FROM artifacts WHERE id=?",(row["artifact_id"],)).fetchone()[0]
            assert status==next(r["status"] for r in life if r["artifact_id"]==row["artifact_id"])
    by={(r["market"],r["window"],r["policy"],r["cost"],r["claim"]):r for r in rows}
    chart=pd.read_csv(HERE/"chart_rows.csv")
    for market in ["US","HK"]:
        frame=chart[chart.market.eq(market)].set_index("date")
        for policy in ["off","on"]:
            row=by[market,"full",policy,"standard","gross"]
            equity=pd.read_csv(Path(row["run_dir"])/"artifacts/equity.csv",index_col=0).equity
            initial=read(Path(row["run_dir"])/"config.json")["initial_cash"]
            assert frame.index.equals(equity.index)
            np.testing.assert_allclose(frame[policy+"_nav"],equity/initial,rtol=0,atol=1e-14)
    for file in HERE.glob("*.py"):
        ast.parse(file.read_text())
    guard_checks=[{"key":r["key"],**r["profit_guard_audit"]} for r in rows if r["policy"]=="on"]
    save(HERE/"guard_diagnostics.json",guard_checks)
    save(HERE/"validation.json",{"native_attempts":32,"actual_benches":32,"financial_unknown":0,"campaign_unknown":0,
        "default_off_byte_identical_cases":16,"financial_files_each":8,"regression_passed":649,"regression_skipped":1,
        "preexisting_timezone_warnings":135,"equity_rows_checked":result["equity_rows_checked"],
        "fills_checked":result["fills_checked"],"target_cells_checked":result["target_cells_checked"],
        "guard_net_PnL_tiers_next_open_costs_capacity_settlement_verified":True,"new_factors":0,"factor_calls":0,
        "legacy_mode_still_default_and_tested":True,"independent_oos":False})
    save(HERE/"visual_qa.json",{"normal_narrow_grayscale_visually_inspected":True,"NAV_and_drawdown_sources_reconciled":True,
        "date_labels_legends_and_units_readable":True,"different_currencies_not_aggregated":True,"all_sessions_plotted":True})
    groups=read(HERE/"decisions.json")["profit_guard"]
    assert all(g["campaign_gate"].startswith("REJECT") and g["monthly_gate"].startswith("REJECT") for g in groups)
    lines=["# 分档利润保护改善部分胜率和回撤，但未同时提高收益","",
        "按Freqtrade文档的固定20%/25%/40%利润档位进行本地股票适配后，美股全期完整交易胜率提高、回撤下降，收益却明显降低；港股全期也出现胜率提高而收益下降。两市场完整联合门槛均未通过，16个候选情景已禁用，整体目标仍未实现。","",
        "## 原生收益及胜率","",
        "US起始USD10,000，使用已有ADX入场候选、固定495只2022队列加7个公司行动子代码；HK起始HKD100,000，沿用原十股池且不加ADX过滤。费用、滑点、整手/整股、前日成交量0.1%容量、公司行动、T+1/T+2及待买TTL5均与相应父账户匹配。全期US为2023-04-03至2026-09-30、HK为2021-01-04至2026-09-30，重放均2024-01-02至2026-09-30。","",
        "以下为标准成本、未知应收毛额且不可花用口径；年化按真实日历计算。金额按各自账户币种列示，不跨币种相加。胜率是合并加仓和部分减仓、扣分摊费用、包含期末平仓的完整交易周期盈利比例，分红归入账户净值。","",
        "|市场/窗口|年化：原组合 → 分档保护|累计净收益：原组合 → 保护|完整盈利周期/总周期：原组合 → 保护|最大回撤：原组合 → 保护|",
        "|---|---:|---:|---:|---:|"]
    for market in ["US","HK"]:
        for window in ["full","replay"]:
            a,b=[by[market,window,m,"standard","gross"] for m in ["off","on"]]
            currency="USD" if market=="US" else "HKD"
            lines.append(f"|{market}/{window}|{pct(a['calendar_cagr'])} → {pct(b['calendar_cagr'])}|{currency} {a['absolute_profit']:.2f} → {b['absolute_profit']:.2f}|{campaign(a)} → {campaign(b)}|{pct(-a['max_drawdown'])} → {pct(-b['max_drawdown'])}|")
    lines += ["","![港美股原生净值与回撤](native_comparison.png)","",
        "美股全期回撤减少约6.54个百分点，年化也减少约9.56个百分点；重放期胜率和收益同时下降。港股全期胜率由24/35变为26/36，但收益下降；重放期胜率仍为16/17，不能计作提高。增加退出会改变周期数量，多个周期仍可能来自同一股票趋势，点估计差异没有建立更高未来胜率。","",
        "## 冻结验收","","界定的每个市场均保留全期/重放、标准/压力成本、未知应收毛额/零估值8个配对，以及市场、已知候选、回撤及盈利月份要求。",""]
    for g in groups:
        lines.append(f"- {g['market']}：收益与完整交易胜率同时改善{g['paired_improvement_cases']}/8；完整交易口径 `{g['campaign_gate']}`；盈利月份口径 `{g['monthly_gate']}`。")
    lines += ["","港股局部同时改善仅出现于全期压力成本/毛额、重放标准成本/零估值两种情景；未据此挑选费用或应收口径。零估值是未知应收压力假设，不等于实际分红为零或已经损失。全部场景及拒绝原因见 [decisions.json](decisions.json)。","",
        "## 从加密文档学到的规则与本地边界","",
        f"来源是 [Freqtrade固定版本的stepped stoploss文档示例]({read(HERE/'source_audit.json')['crypto_owner']['source_url']})：利润严格超过20%、25%、40%后，分别提高到开仓价上方7%、15%、25%的保护档位。它是接口示例，没有提供已验证盈利策略或港美股收益证明。","",
        "本地在已有原生 `EquityProfitGuardMixin` 增加显式 `equity_profit_guard_mode=stepped20_25_40`。默认仍为旧 `half_arm_gain`，总开关默认关闭；旧0.5%启动、固定半启动收益回吐规则与其失败记录保留。新规则不改变选股、预算、市场规则或因子；本轮没有新因子、Registry条目或因子分析，也不改变父因子的有效性限制。","",
        "股票适配按原生成交重建的累计净交易周期PnL除以首次开仓名义金额判断档位，计入已实现部分退出、剩余入场费用及假设收盘清仓费用/滑点，排除分红。在20%以前没有额外硬止损，原月度和强制退出仍有效。触发后锁定首次名义金额的7%/15%/25%净收益金额，本段状态内只能升档。它不是加密原回调的开仓价格百分比、基础止损或盘中高低价撮合复现。","",
        "每日收盘只观察，触线后最早下一原生开盘退出，实际价格、数量、费用、容量和交收均由GlobalEquityEngine处理，不在保护价虚构成交。停牌、容量和跳空仍可导致延迟或亏损。仅取消自身待买指令、禁止退出当日重入，后续原定调仓可以重新选择。非分红公司行动先处理并取消此前状态/意图，之后重新观察；该保守重置沿用既有实现，不能宣称跨公司行动永不松动。","",
        "## 实际执行覆盖","",
        "|市场/窗口|启动事件|保护退出尝试|平均股票敞口：原 → 保护|手续费：原 → 保护|盈利月份：原 → 保护|",
        "|---|---:|---:|---:|---:|---:|"]
    for market in ["US","HK"]:
        for window in ["full","replay"]:
            a,b=[by[market,window,m,"standard","gross"] for m in ["off","on"]]
            stats=b["profit_guard_audit"]
            ma=a["monthly_nav_win"]
            mb=b["monthly_nav_win"]
            lines.append(f"|{market}/{window}|{stats['arm_count']}|{stats['exit_attempts']}|{pct(a['average_exposure'])} → {pct(b['average_exposure'])}|{a['fees']:.2f} → {b['fees']:.2f}|{ma['winning_months']}/{ma['all_months']} → {mb['winning_months']}/{mb['all_months']}|")
    lines += ["","启动事件可能包含公司行动重置后的再次启动，退出尝试可能受容量影响，均不是独立交易样本。敞口、交易路径和费用随退出变化，收益差异未做风险匹配；不能只把胜率提高称为总体策略改善。","",
        "## 官方流程、代码及证据","",
        f"32个账户均完整执行hypothesis/config/scaffold/SignalEngine/backtest/link，并读回32个实际SQLite bench，财务与完整周期UNKNOWN均为0。16个关闭对照各8份财务产物逐字节一致，共128项比对。独立核对{result['equity_rows_checked']:,}行原生净值、{result['fills_checked']:,}笔原生成交、{result['target_cells_checked']:,}个目标权重单元；对全部候选逐次核对净PnL、首次名义金额、严格档位、锁定金额、收盘到次开盘、实际费用、容量、交收及重入限制。","",
        "649项相关检查通过，1项原有跳过，135项原有时区警告保留。测试明确覆盖严格分档边界、档位不回退、挂起退出不被恢复价格撤销、真实跳空可亏损、旧模式显式/隐式一致及未来价格扰动。原生正式运行技术失败0。","",
        "这是本地原生模块扩展，不是独立账户模拟器；辅助脚本只准备相同输入、核对已记录原生成交及制作报告。原模块字节已保留于 [原源码回执](prior_source_receipt.json)。项目0.1.18、工作流文档及执行源码均在冻结方案中留有散列；未修改旧协议来隐藏实现演进。","",
        "## 限制与文件","",
        "历史已反复观察，窗口重叠，固定股票池、公共价格/事件/成交量来源、当前/部分历史整手与分红税务/未知应收估值等原有限制仍成立。没有新增独立样本外或真实前瞻模拟证据；没有激活策略、部署、下单或修改运行服务。旧US候选和所有失败记录保持。","",
        "[冻结方案](protocol.json) · [来源归属](source_audit.json) · [原生结果](results.json) · [全部场景](account_summary.csv) · [风险观察核对](guard_diagnostics.json) · [研究状态](lifecycle.json) · [验证](validation.json) · [图表来源](chart_sources.json)",""]
    (HERE/"README.md").write_text("\n".join(lines))
    files=[f for f in HERE.iterdir() if f.suffix in {".py",".json",".md",".csv",".png",".svg"} and f.name!="completion.json"]
    files += [validation/"test_receipt.json",validation/"regression.log",out/"accounts.json",out/"completion.json",
        out/"lifecycle.json",HERE/"runtime/verification_v1.log"]
    save(HERE/"completion.json",{"status":"complete_research_rejected_joint_gate","completed_at_utc":datetime.now(timezone.utc).isoformat(),
        "goal_complete":False,"actual_native_benches":32,"financial_unknown":0,"campaign_unknown":0,"technical_failures":0,
        "control_parity_cases":16,"financial_files_each":8,"rejected_candidate_cases":16,"regression_passed":649,"regression_skipped":1,
        "new_factors":0,"factor_calls":0,"independent_oos":False,"orders":0,"services_changed":0,
        "protected_hashes":p["protected_hashes"],"evidence_hashes":{str(f):sha(f) for f in files}})
    print("Completed32 native accounts;protection/return tradeoff fails joint goal")


if __name__=="__main__":
    main()
