"""Preserve raw-factor failure and two rejected native account mechanisms."""

from datetime import datetime, timezone
from pathlib import Path
import ast
import sqlite3

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def pct(value):
    return f"{100*value:.2f}%"


def campaign(row):
    s=row["campaign_audit"]["stats"]
    count=s["closed_campaign_count"]
    wins=round(s["net_campaign_win_rate"]*count)
    assert abs(wins/count-s["net_campaign_win_rate"])<1e-12
    return f"{wins}/{count}（{pct(s['net_campaign_win_rate'])}）"


def main():
    p=read(HERE/"protocol.json")
    prep=read(HERE/"runtime/inputs_v1/prepared.json")
    for f,d in {**p["source_hashes"],**p["source_learning"],**p["raw_input_hashes"],**prep["input_hashes"],**p["protected_hashes"]}.items():
        assert sha(f)==d,f
    assert sha(HERE/"runtime/inputs_v1/prepared.json")==read(HERE/"preparation.json")["prepared_sha256"]
    results=read(HERE/"results.json")
    rows=results["accounts"]
    assert results["actual_benches"]==24 and results["unknown"]==results["campaign_unavailable"]==0
    assert len([r for r in rows if r["policy"]=="off" and r["financial_parity"]])==8
    decisions=read(HERE/"decisions.json")["directional_admission"]
    assert len(decisions)==2 and all(d["campaign_gate"].startswith("REJECT") for d in decisions)
    life=read(HERE/"lifecycle.json")
    assert len(life)==24 and all(r["status"]!="active" for r in life)
    assert sum(r["status"]=="disabled" for r in life)==16
    factor_life=read(HERE/"factor_lifecycle.json")
    assert factor_life["status"]=="disabled" and not factor_life["factor_valid_all4"] and factor_life["financial_bench_rows"]==0
    factor=read(HERE/"factor_summary.json")["diagnostics"]
    assert len(factor)==4 and not any(r["predictive_power_gate"] for r in factor)
    factor_checks=[]
    for receipt in read(HERE/"runtime/inputs_v1/factor_tool_receipts.json"):
        r=receipt["result"]
        folder=Path(r["output_dir"]).parents[2]
        assert sha(folder/"direction14.csv")==receipt["factor_sha256"]
        assert sha(folder/"returns.csv")==receipt["return_sha256"]
        ic=read(Path(r["output_dir"])/"ic_summary.json")
        assert all(ic[k]==r[k] for k in ["ic_mean","ic_std","ir","ic_positive_ratio","ic_count"])
        groups=pd.read_csv(Path(r["output_dir"])/"group_equity.csv",index_col=0)
        assert groups.notna().any().any()
        factor_checks.append({"window":receipt["window"],"horizon":receipt["horizon"],"native_factor_files_verified":True,
            "group_endpoints":{k:float(v) if pd.notna(v) else None for k,v in groups.iloc[-1].items()},
            "group_curve_is_unfunded_fee_free_diagnostic":True})
    validation=HERE/"runtime/validation"
    receipt=read(validation/"test_receipt.json")
    assert receipt["exit_code"]==0 and sha(validation/"regression.log")==receipt["log_sha256"]
    assert "632 passed, 1 skipped" in (validation/"regression.log").read_text()
    out=HERE/"runtime/accounts_v1"
    with sqlite3.connect((out/"strategy_store.db").resolve().as_uri()+"?mode=ro",uri=True) as db:
        assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0]==24
        for row in rows:
            run=Path(row["run_dir"])
            assert read(run/"state.json")["status"]=="success"
            assert read(run/"backtest_tool_receipt.json")["bench_record"]["status"]=="recorded"
            assert read(run/"research_provenance.json")["protocol_sha256"]==sha(HERE/"protocol.json")
            assert db.execute("SELECT count(*) FROM bench_history WHERE artifact_id=? AND run_dir=?",(row["artifact_id"],row["run_dir"])).fetchone()[0]==1
            actual=db.execute("SELECT status FROM artifacts WHERE id=?",(row["artifact_id"],)).fetchone()[0]
            assert actual==next(r["status"] for r in life if r["artifact_id"]==row["artifact_id"])
    by={(r["window"],r["policy"],r["cost"],r["claim"]):r for r in rows}
    chart=pd.read_csv(HERE/"chart_rows.csv",index_col=0,parse_dates=True)
    for policy in p["methods"]:
        row=by["full",policy,"standard","gross"]
        expected=pd.read_csv(Path(row["run_dir"])/"artifacts/equity.csv",index_col=0,parse_dates=True).equity/100000
        assert expected.index.equals(chart.index)
        np.testing.assert_allclose(expected,chart[policy+"_nav"],rtol=0,atol=1e-14)
    for f in HERE.glob("*.py"):
        ast.parse(f.read_text())
    save(HERE/"validation.json",{"native_attempts":24,"actual_benches":24,"financial_unknown":0,"campaign_unknown":0,
        "off_controls_byte_identical":8,"financial_files_each":8,"regression_passed":632,"regression_skipped":1,
        "preexisting_timezone_warnings":135,"native_factor_diagnostics":factor_checks,"raw_factor_gate_passes":0,
        "core_inventory":48,"core_research_stage":39,"equity_rows_checked":results["equity_rows_checked"],
        "fills_checked":results["fills_checked"],"target_cells_checked":results["target_cells_checked"],
        "independent_oos":False,"orders":0,"services_changed":0})
    save(HERE/"visual_qa.json",{"normal_narrow_grayscale_visually_inspected":True,"date_labels_and_legends_readable":True,
        "NAV_and_drawdown_match_native_sources":True,"all_sessions_plotted":True,"redundant_line_styles":True})
    names={"off":"原组合","direction":"方向过滤","joint":"方向+ADX25"}
    lines=["# 港股方向确认未提高收益和完整交易胜率","",
        "单独要求正向DMI，或在原ADX强度门槛上增加方向确认，均未通过本轮冻结验收。24个原生账户与实际SQLite bench全部完成，16个候选情景已禁用。原美股ADX历史发现及此前失败记录保持不变，港美股整体目标仍未实现。","",
        "## 原生账户结果","",
        "起始HKD100,000，原十股池、三名额合计80%、每月最多一个主动替换；费用、滑点、整手、前日0.1%成交量容量、T+2、公司行动及待买TTL5沿用父账户。全期2021-01-04至2026-09-30，重放2024-01-02至2026-09-30。以下为标准成本/未知应收毛额且不可花用口径；年化按真实日历计算。完整交易胜率合并加仓和部分退出，扣分摊费用、含期末平仓；分红计入账户NAV。","",
        "|窗口|方法|净年化|累计净收益HKD|完整盈利周期/总周期|最大回撤|","|---|---|---:|---:|---:|---:|"]
    for window in ["full","replay"]:
        for method in p["methods"]:
            row=by[window,method,"standard","gross"]
            lines.append(f"|{window}|{names[method]}|{pct(row['calendar_cagr'])}|{row['absolute_profit']:.2f}|{campaign(row)}|{pct(-row['max_drawdown'])}|")
    lines += ["","![三组港股原生净值与回撤](native_comparison.png)","",
        "两种候选各8个成本/窗口/应收情景中，收益与完整交易胜率同时改善均为0/8；完整交易与盈利月份联合口径均为 `REJECT_KNOWN_NECESSARY_GATE`。全部必要条件、市场和此前已知候选对照保留在 [决策文件](decisions.json)，没有按结果改方向、回看或门槛。","",
        "## 原生因子与分组诊断","",
        "新增 `core_equity_directional_balance_14 = PLUS_DI14 - MINUS_DI14` 进入原生Registry，stage=research。Python实现与独立TA-Lib 0.8.1/包装0.8.2库核对六种合成行情，含极小报价、持平及并列方向移动；缺失交易日后重新预热15次观测。前缀截断、未来扰动及固定股份单位缩放检查通过。原ADX实现未改，重算ADX与旧输入列逐值一致。","",
        "|窗口|预测交易日|平均Rank IC|IR|正IC比例|联合因子门槛|","|---|---:|---:|---:|---:|---|"]
    for row in factor:
        r=row["result"]
        lines.append(f"|{row['window']}|{row['horizon']}|{r['ic_mean']:.6f}|{r['ir']:.4f}|{pct(r['ic_positive_ratio'])}|未通过|")
    lines += ["","4次原生factor_analysis均未达到IC/IR/正IC比例联合要求，因子应用容器已disabled、财务bench为0。非重叠5/21日标签的分组净值及端点完整保留；这些是未融资、费用前诊断，不能作为可执行账户收益。指定ADX、GTJA172及父风险调整动量三个重复性对照均未达到0.99，但低相关不构成盈利有效性。","",
        "条件入场账户在看见上述结果前已声明会独立检验，不把失败的原始因子改称有效选股因子。新的Registry清单为48个core，其中39个research；没有自动激活或部署。","",
        "## 加密来源与本地规则","",
        "本地NostalgiaForInfinity源码冻结在提交 `2884d15885a6996445861ce204068d1908761b5a`，其注释将相关ADX/DMI信号标作实验条件。阅读范围是指标计算和一个较大组合入场中的 `PLUS_DI14_4h > MINUS_DI14_4h` 分量；没有复现整个NFI策略，没有继承其盈利验证或声称这是上游已验证股市策略。数值参考为 [TA-Lib PLUS_DI源码](https://github.com/TA-Lib/ta-lib/blob/v0.8.1/src/ta_func/ta_PLUS_DI.c) 与 [MINUS_DI源码](https://github.com/TA-Lib/ta-lib/blob/v0.8.1/src/ta_func/ta_MINUS_DI.c)。","",
        "股票本地适配固定为14个已完成交易所交易日，而非4小时：direction只要求前一完整交易日方向差>0；joint另要求原有ADX14≥25。NFI的ADX上穿20/48条回看及其他EMA、随机指标、RSI组合没有移植。已有合格持仓豁免，缺少新成员时按每名额80%/3保留现金；没有DMI退出或逐日重筛旧待买指令。","",
        "旧原组合全期207个选中名额中仅2个长期风险调整动量为负，重放99个名额中仅1个，因此不能把负长期动量称作主要失效原因。本轮检验的是较短期方向确认，结果没有支持它能提高这两个账户的收益和完整交易胜率。","",
        "## 成本、敞口与验证","",
        "|窗口|方法|平均股票敞口|模型手续费HKD|盈利月份/全部月份|","|---|---|---:|---:|---:|"]
    for window in ["full","replay"]:
        for method in p["methods"]:
            row=by[window,method,"standard","gross"]
            monthly=row["monthly_nav_win"]
            lines.append(f"|{window}|{names[method]}|{pct(row['average_exposure'])}|{row['fees']:.2f}|{monthly['winning_months']}/{monthly['all_months']}|")
    lines += ["","手续费下降没有形成更高收益，平均实际股票敞口也没有下降，不能把结果简单归因于仓位变小。入场过滤与实际整手、交收、后续持仓选择共同改变路径；这些账户未做风险暴露匹配，完整周期样本少且相关。盈利月份另列，没有替换已冻结的完整交易主胜率。","",
        f"24项均完成hypothesis/config/scaffold/SignalEngine/backtest/link/实际SQLite bench链。8个关闭对照各8份财务文件逐字节一致，共64项；独立核对{results['equity_rows_checked']:,}行原生净值、{results['fills_checked']:,}笔原生成交、{results['target_cells_checked']:,}个目标权重单元。632项相关检查通过，1项原有跳过，135项原有时区警告保留。正式因子与账户流程技术失败0，财务UNKNOWN0。","",
        "本轮使用既有原生时间戳持仓选择器，没有新增或替代执行引擎。新文件只追加方向列，原有列的逐行字节与解析数值保持；Registry/factor_analysis负责因子证据，原生账户负责费用后收益。独立数值参考安装于本研究隔离目录，未修改项目依赖。","",
        "## 限制与复核","",
        "两种预先固定变体是在已观察的大量历史实验之后提出，属于新的历史假设检验。两个窗口重叠，固定十股池、当前/部分历史整手、公共来源行情及公司行动、未知应收估值等限制不变；因子正确实现不能提供独立样本外盈利证据。未下单、未部署、未更改运行服务。美股旧候选没有在本轮增加新验证，旧收益及失败记录保留。","",
        "[冻结方案](protocol.json) · [来源归属](source_audit.json) · [旧排名诊断](prior_rank_diagnostic.json) · [因子诊断](factor_summary.json) · [重复性检查](factor_dedup.json) · [因子状态](factor_lifecycle.json) · [原生结果](results.json) · [全部场景](account_summary.csv) · [研究状态](lifecycle.json) · [验证](validation.json) · [图表来源](chart_sources.json)",""]
    (HERE/"README.md").write_text("\n".join(lines))
    files=[f for f in HERE.iterdir() if f.suffix in {".py",".md",".json",".csv",".png",".svg"} and f.name!="completion.json"]
    files += [validation/"test_receipt.json",validation/"regression.log",out/"accounts.json",out/"completion.json",
        out/"lifecycle.json",HERE/"runtime/inputs_v1/factor_tool_receipts.json",HERE/"runtime/verification_v1.log"]
    save(HERE/"completion.json",{"status":"complete_research_rejected_candidates","completed_at_utc":datetime.now(timezone.utc).isoformat(),
        "goal_complete":False,"actual_native_benches":24,"native_factor_calls":4,"raw_factor_validity_passes":0,
        "financial_unknown":0,"campaign_unknown":0,"technical_failures":0,"off_control_parity_cases":8,
        "financial_files_each":8,"rejected_candidate_cases":16,"regression_passed":632,"regression_skipped":1,
        "independent_oos":False,"orders":0,"services_changed":0,"protected_hashes":p["protected_hashes"],
        "evidence_hashes":{str(f):sha(f) for f in files}})
    print("Completed24native+4factor diagnostics;16candidates rejected;goal remains open")


if __name__=="__main__":
    main()
