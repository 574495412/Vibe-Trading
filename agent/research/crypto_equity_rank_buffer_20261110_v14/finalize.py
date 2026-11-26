"""Keep partial historical improvements separate from the unfulfilled joint goal."""

from datetime import datetime,timezone
from pathlib import Path
import ast
import sqlite3

import numpy as np
import pandas as pd

from common import HERE,read,save,sha


def pct(value):
    return f"{value*100:.2f}%"


def campaign(row):
    s=row["campaign_audit"]["stats"]
    count=s["closed_campaign_count"]
    wins=round(s["net_campaign_win_rate"]*count)
    assert abs(wins/count-s["net_campaign_win_rate"])<1e-12
    return f"{wins}/{count}（{pct(s['net_campaign_win_rate'])}）"


def main():
    p=read(HERE/"protocol.json")
    for f,d in {**p["source_hashes"],**p["source_learning"],**p["input_hashes"],**p["protected_hashes"]}.items():
        assert sha(f)==d,f
    assert sha(HERE/"runtime/inputs_v1/prepared.json")==read(HERE/"preparation.json")["prepared_sha256"]
    results=read(HERE/"results.json")
    rows=results["accounts"]
    assert results["actual_benches"]==32 and results["unknown"]==results["campaign_unavailable"]==0
    assert len([r for r in rows if r["policy"]=="off" and r["financial_parity"]])==8
    assert len([r for r in rows if r["policy"]=="feasible" and r["replication_parity"]])==8
    life=read(HERE/"lifecycle.json")
    assert len(life)==32 and all(r["status"]!="active" for r in life)
    for row in rows:
        if row["policy"] in {"buffer","combined"}:
            assert next(r for r in life if r["artifact_id"]==row["artifact_id"])["status"]=="disabled"
    receipt=read(HERE/"runtime/validation/test_receipt.json")
    assert receipt["exit_code"]==0 and receipt["log_sha256"]==sha(HERE/"runtime/validation/targeted.log")
    assert "31 passed" in (HERE/"runtime/validation/targeted.log").read_text()
    trace=read(HERE/"us_trace_audit.json")
    assert trace["all8cases_unchanged"] and trace["financial_backtests_executed"]==0 and len(trace["cases"])==8
    count=sum(r["decision_count"] for r in trace["cases"])
    assert count==p["US_scope"]["observed_decisions"]
    out=HERE/"runtime/accounts_v1"
    with sqlite3.connect((out/"strategy_store.db").resolve().as_uri()+"?mode=ro",uri=True) as db:
        assert db.execute("SELECT count(*) FROM bench_history").fetchone()[0]==32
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
    for method in p["methods"]:
        row=by["full",method,"standard","gross"]
        native=pd.read_csv(Path(row["run_dir"])/"artifacts/equity.csv",index_col=0,parse_dates=True).equity/100000
        assert chart.index.equals(native.index)
        np.testing.assert_allclose(chart[method+"_nav"],native,rtol=0,atol=1e-14)
    diagnostics=[]
    for row in rows:
        campaigns=read(Path(row["run_dir"])/"artifacts/campaigns.json")["campaigns"]
        diagnostics.append({"key":row["key"],"role":p["roles"][row["policy"]],
            "losing_campaigns":[c for c in campaigns if c["complete"] and c["net_realized_trading_pnl"]<0],
            "selection_audit":str(Path(row["run_dir"])/"verified_target_selections.json")})
    save(HERE/"campaign_diagnostics.json",diagnostics)
    for f in HERE.glob("*.py"):
        ast.parse(f.read_text())
    save(HERE/"validation.json",{"native_attempts":32,"actual_benches":32,"financial_unknown":0,"campaign_unknown":0,
        "original_control_parity":8,"v11_feasibility_replication_parity":8,"financial_files_each":8,
        "new_policy_candidate_cases":16,"targeted_tests_passed":31,"native_engine_changed":False,
        "equity_rows_checked":results["equity_rows_checked"],"fills_checked":results["fills_checked"],
        "target_cells_checked":results["target_cells_checked"],"US_observed_trace_cases":8,
        "US_observed_decisions":count,"US_changed_targets":0,"US_new_backtests":0,"new_factors":0,
        "factor_calls":0,"independent_oos":False})
    save(HERE/"visual_qa.json",{"normal_narrow_grayscale_visually_inspected":True,"source_NAV_and_drawdown_verified":True,
        "date_labels_and_legends_readable":True,"all_sessions_plotted":True,"redundant_line_styles":True})
    decisions=read(HERE/"decisions.json")
    groups=decisions["rank_buffer"]
    assert len(groups)==2 and all(g["campaign_gate"].startswith("REJECT") for g in groups)
    names={"off":"原组合","buffer":"排名缓冲","feasible":"整手可行性对照","combined":"缓冲+可行性"}
    lines=["# 排名缓冲在港股全期改善，但未通过重放及联合门槛","",
        "固定前K名入场、跌出前2K名才允许主动替换的缓冲规则，在港股全期标准成本下同时提高收益与完整交易胜率，重放期两项却下降。与整手可行性组合后，低费用没有带来稳定的胜率和收益优势。两种新候选均未通过完整验收，16个候选情景已禁用，整体目标仍未完成。","",
        "## 原生港股账户","",
        "起始HKD100,000，原十股池、三名额80%目标预算、每月最多一个主动替换；费用、滑点、整手、前日0.1%成交量容量、公司行动、T+2及待买TTL5沿用原账户。全期2021-01-04至2026-09-30，重放2024-01-02至2026-09-30。下表为标准成本/未知应收毛额且不可花用口径；完整交易胜率合并加仓和部分退出，扣分摊费用并计入期末平仓，分红仍计入账户NAV。","",
        "|窗口|方法|净年化|累计净收益HKD|完整盈利周期/总周期|最大回撤|","|---|---|---:|---:|---:|---:|"]
    for window in ["full","replay"]:
        for method in p["methods"]:
            row=by[window,method,"standard","gross"]
            lines.append(f"|{window}|{names[method]}|{pct(row['calendar_cagr'])}|{row['absolute_profit']:.2f}|{campaign(row)}|{pct(-row['max_drawdown'])}|")
    lines += ["","![港股原生排名缓冲2×2对照](native_comparison.png)","",
        "重放是从现金重新初始化的账户，不是把全期后半段直接截出；窗口差异同时含初始资金/持仓、交易路径及市场时间变化，不能只归因为行情阶段。两个窗口都已被观察，均不是独立样本外。","",
        "## 冻结验收与组合归因",""]
    for group in groups:
        lines.append(f"- {names[group['method']]}：对原组合的收益与完整交易胜率同时改善{group['paired_improvement_cases']}/8；完整交易口径 `{group['campaign_gate']}`；盈利月份口径 `{group['monthly_gate']}`。")
    component=decisions["combined_vs_feasible"]
    lines += ["",f"组合相对同规则可行性对照的组件比较为{component['paired_improvement_cases']}/8局部同时改善，完整门槛仍为 `{component['campaign_gate']}`。主要验收始终还要求超过原组合、市场和全部已知收益前沿，没有用较弱对照替换原目标。全部成本/应收条件及必要门槛保留在 [决策文件](decisions.json)。","",
        "## 费用、敞口与亏损周期","",
        "|窗口|方法|平均股票敞口|模型手续费HKD|盈利月份/全部月份|","|---|---|---:|---:|---:|"]
    for window in ["full","replay"]:
        for method in p["methods"]:
            row=by[window,method,"standard","gross"]
            m=row["monthly_nav_win"]
            lines.append(f"|{window}|{names[method]}|{pct(row['average_exposure'])}|{row['fees']:.2f}|{m['winning_months']}/{m['all_months']}|")
    lines += ["","原重放账户的唯一亏损为建行2026-06-01至07-02持仓，净交易损失HKD2,910.49；缓冲组唯一亏损改为友邦2026-03-02至09-01持仓，损失HKD4,648.70。它没有保留原亏损周期，但产生了另一段更大的亏损，不能把少交易等同于提高胜率。组合重放组另有友邦2026-05-04至期末的HKD6,666.55亏损，完整原生周期保留在 [诊断文件](campaign_diagnostics.json)。","",
        "全期组合仅7个完整周期、3个盈利，且实际敞口由原组合51.94%升至72.44%，最大回撤由11.99%升至19.55%。费用下降不能单独证明投资效率改善。周期更少、同股和月份相关，不能把全期10/14的胜率当作稳定未来概率；盈利月份单列，没有替换完整交易主门槛。","",
        "## 美股为何没有重复计入新回测","",
        f"美股现有ADX候选的8个窗口/费用/应收场景，共{count}个已记录原生调仓输入，逐次比较实际生成的原选择器与缓冲选择器。两者信号序列相同，新选择器输出也全部等于已记录原生目标；因此该固定缓冲机制在这些美股轨迹上没有新目标变化。没有生成替代账户、计算新美股收益或把8次轨迹检查计成新回测。该核对依赖已观察原生持仓，不构成独立验证；美股整体目标和原候选限制保持。见 [美股原生输入轨迹核对](us_trace_audit.json)。","",
        "## 加密概念与本地实现","",
        "读取固定Freqtrade源码中的sample strategy：默认RSI入场与退出阈值及enter_long/exit_long分离，说明失去入场条件不等于立即退出。它只是机制来源，没有提供已验证盈利策略。本轮没有复制RSI30/70或其其他组合条件；股票前K/前2K是单独的本地固定假设，不是加密原参数映射，也未经收益调参。","",
        "本地规则通过项目既有时间戳、实际持仓选择器实现：先沿用原正分数和合格掩码，入场只取前K，真实合格持仓在前2K内保留；只有持仓排名低于2K且有未持有前K候选时，才最多主动替换一个。资格失效按原规则强制退出，空名额按固定80%/3留现金。美股轨迹检查保留原ADX25新入场门槛。","",
        "港股2×2的整手可行性使用已有原生EntryFeasibilityMixin：按执行开盘、账户开盘权益、滑点及原生整手规划新买入；已有合格持仓豁免。它在执行时可知价格上筛选，不是前收盘封存的完整目标。组合在同一原生过滤后排名，资金、费用、容量和交收仍决定实际成交。没有增加方向过滤、利润保护、杠杆或新因子。","",
        "## 官方工作流与复核","",
        f"32个港股原生账户均完成hypothesis/config/scaffold/SignalEngine/backtest/link及实际SQLite bench读回，财务和完整周期UNKNOWN均为0。8个原组合对照各8份财务文件逐字节一致；8个仅可行性对照又各8份逐字节复现v11，共128项。后者是历史规则复现，不是新的策略发现。独立核对{results['equity_rows_checked']:,}行净值、{results['fills_checked']:,}笔成交、{results['target_cells_checked']:,}个目标权重单元，以及可行性计划、开盘权益、2K保留、前K入场和最多一次替换。","",
        "31项针对新规则与既有持仓/时间戳/可行性接口的检查通过，另有8个实际生成源/原生数据加载预检；没有因只改研究策略而重复声称跑过所有旧测试。没有新引擎、新特征数据、Registry条目或factor_analysis，父因子的原有有效性限制保持。旧策略与失败记录不修改，本轮没有原生财务失败。","",
        "本地研究代码的首次轨迹脚本启动曾因日志目录尚未建立而在shell阶段停止，未进入程序或创建账户；建立隔离runtime目录后完成。实际美股父源没有通用BUDGET常量，生成器在正式冻结前改为显式绑定市场预算，实际生成代码随后通过预检；没有根据新账户收益修复或改变规则。","",
        "历史已被大量研究观察，固定十股队列、公共价格/事件/成交量来源、当前/部分历史整手、未知应收及税务限制不变。现有数据未提供独立前瞻盈利证明。全部16个新候选仅因完整门槛失败而disabled；对照条目按既有最低历史标准保留benching或disabled，没有active、部署、订单或运行服务修改。","",
        "[冻结方案](protocol.json) · [来源归属](source_audit.json) · [旧换仓诊断](prior_churn_diagnostic.json) · [完整原生结果](results.json) · [全部场景](account_summary.csv) · [研究状态](lifecycle.json) · [验证](validation.json) · [图表来源](chart_sources.json)",""]
    (HERE/"README.md").write_text("\n".join(lines))
    files=[f for f in HERE.iterdir() if f.suffix in {".py",".json",".md",".csv",".png",".svg"} and f.name!="completion.json"]
    files += [HERE/"runtime/validation/test_receipt.json",HERE/"runtime/validation/targeted.log",
        out/"accounts.json",out/"completion.json",out/"lifecycle.json",HERE/"runtime/verification_v1.log",HERE/"runtime/us_trace_v1.log"]
    save(HERE/"completion.json",{"status":"complete_research_partial_improvement_rejected_joint_gate",
        "completed_at_utc":datetime.now(timezone.utc).isoformat(),"goal_complete":False,"actual_native_benches":32,
        "financial_unknown":0,"campaign_unknown":0,"native_technical_failures":0,"pre_script_launch_failures":1,
        "original_control_parity":8,"known_feasibility_replication_parity":8,"financial_files_each":8,
        "new_candidate_cases":16,"rejected_candidate_cases":16,"targeted_tests_passed":31,
        "US_observed_selector_cases":8,"US_new_backtests":0,"new_factors":0,"factor_calls":0,
        "independent_oos":False,"orders":0,"services_changed":0,"protected_hashes":p["protected_hashes"],
        "evidence_hashes":{str(f):sha(f) for f in files}})
    print("Completed32native factorial accounts;partial gains fail joint goal;US traces unchanged")


if __name__=="__main__":
    main()
