"""Report existing native evidence; no signals, fills or accounts are calculated here."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,STUDIES,PRIOR,read,save,sha

LABELS={'combined':'三因子组合','momentum':'纯动量','acceleration':'动量＋加速度','benchmark':'独立 SPY 账户'}
EN={'combined':'Three-factor blend','momentum':'Momentum','acceleration':'Momentum + acceleration','benchmark':'SPY account'}


def main():
    evidence=read(HERE/'verification.json')
    screen=read(HERE/'runtime/inputs_account_v2/screen_summary.json')
    accounts=evidence['final_accounts']
    members=read(STUDIES/'us_pre2021_universe_inputs_20261111_v1/members.json')['rows']
    sectors={x['symbol']+'.US':x['sector'] for x in members}
    attribution=[]
    for a in accounts:
        if a['cost']!='standard':continue
        p=Path(a['run_dir'])/'artifacts/trades.csv'
        trades=pd.read_csv(p)
        exits=trades.loc[trades.side.eq('sell')].copy()
        assert np.isfinite(exits.net_pnl).all()
        total=float(exits.net_pnl.sum())
        profit=a['final_value']-10000
        assert abs(total-profit)<1e-7,(a['key'],total,profit)
        exits['sector']=exits.code.map(sectors).fillna('Benchmark ETF' if a['policy']=='benchmark' else 'UNKNOWN')
        by_symbol=exits.groupby('code').net_pnl.sum().sort_values(ascending=False)
        by_sector=exits.groupby('sector').net_pnl.sum().sort_values(ascending=False)
        attribution.append(dict(key=a['key'],source=str(p),source_sha256=sha(p),
            native_exit_rows=len(exits),native_profit=profit,sum_native_exit_net_pnl=total,
            reconciliation_error=total-profit,
            top3_share_of_net_profit=float(by_symbol.head(3).sum()/profit),
            by_symbol=[dict(code=k,net_pnl=float(v)) for k,v in by_symbol.items()],
            by_sector=[dict(sector=k,net_pnl=float(v)) for k,v in by_sector.items()],
            qualification='Native exit net_pnl only; rebalance exits can reopen the same security. This is not independent trade win rate or a new account simulator.'))
    save(HERE/'attribution.json',attribution)

    predictive=[]
    for r in screen['results']:
        if r['split']!='all':continue
        v=r['result']
        predictive.append(dict(factor=r['factor'],ic=v['ic_mean'],ir=v['ir'],positive_ratio=v['ic_positive_ratio'],months=v['ic_count'],
            passed=v['ic_mean']>.03 and v['ir']>.5 and v['ic_positive_ratio']>.55))
    summary=dict(period=['2023-01-03','2026-09-30'],head=read(HERE/'protocol.json')['head'],
        account_return_basis='Transaction-cost-included native cash account; all cash dividends excluded for stocks and SPY',
        original_members=505,eligible_range=[screen['eligible_min'],screen['eligible_max']],
        monthly_decisions=45,actual_native_accounts=8,actual_bench_records=8,
        final_factor_analysis_calls=30,total_factor_calls_including_input_repair=60,
        initial_account_attempts=dict(success=4,failed=4,reason='Actual held GPS quote ended at ticker rename'),
        final_accounts=accounts,predictive=predictive,
        attribution_file='attribution.json',HTTP_requests=0,all_local_clones_disabled=22,
        predictive_gate_passed=False,lower_drawdown_than_SPY=False,
        independent_oos=False,production_eligible=False,broader_goal_complete=False,
        limitations=['Conditional publisher price/quote-unit evidence, not certified PIT raw data',
            'Candidate and later histories were previously observed in other cohorts',
            'Fixed December2020 original505 membership; no current-universe replenishment',
            'Separate early and late accounts each start10000; cannot concatenate their CAGRs',
            'Use independent SPY account; native implicit proxy benchmark depends on quote panel'])
    save(HERE/'summary.json',summary)
    save(HERE/'protocol_interpretation.json',dict(
        purpose='Correct inherited descriptive boilerplate without rewriting the frozen protocol or thresholds',
        authoritative_actual_universe='Original December2020 505 members, not inherited2022 495 cohort text',
        authoritative_label_count=45,authoritative_splits=['all','2023','2024','2025','2026'],
        authoritative_return_basis=summary['account_return_basis'],
        inherited_claim_scenario_name_zero='Legacy key retained; no cash dividends in either stock or SPY account',
        inherited_2021_2022_deferred_text='Historical note superseded by completed prior study; not a current blocker',
        economic_gate_unchanged='Inherited absolute35% drawdown gate is not proof of low drawdown; current DD is worse than SPY',
        source='protocol.json',source_sha256=sha(HERE/'protocol.json')))
    save(HERE/'next_research.json',dict(
        status='planned_not_executed',objective='Improve drawdown using an existing causal native risk budget, preserving current return and predictive failures',
        candidate='Unchanged original three-factor blend; do not select later highest-return price arm as a new winner',
        reference= str(STUDIES/'equity_variance_budget_native_20261111_v1/protocol.json'),
        method='Inspect and reuse the existing frozen market-variance budget and its fixed-budget control, without choosing parameters from these returns',
        required_workflow='Existing native SignalEngine, hypothesis/config/backtest and actual bench records in separate early/later accounts',
        required_controls=['Unchanged full-budget baseline','Fixed risk-budget control','Causal dynamic risk budget','Independent same-contract SPY'],
        data_priority='Reuse existing prices and calendars. No full-universe dividend/action backfill. Resolve actual held material failures only.',
        parameter_search_authorized=False,orders_authorized=False))

    fig,(ax,dd)=plt.subplots(2,1,figsize=(11,7),sharex=True,gridspec_kw={'height_ratios':[2,1]})
    colors={'combined':'#176B87','momentum':'#B56A28','acceleration':'#458B59','benchmark':'#606776'}
    for a in accounts:
        if a['cost']!='standard':continue
        e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv')
        dates=pd.to_datetime(e.timestamp)
        ax.plot(dates,e.equity/10000,label=EN[a['policy']],color=colors[a['policy']],lw=1.6)
        dd.plot(dates,100*e.drawdown,color=colors[a['policy']],lw=1.1)
    ax.set_title('Frozen three-factor candidate and controls | Jan 2023 - Sep 2026',loc='left')
    ax.set_ylabel('Native NAV / initial USD 10,000')
    dd.set_ylabel('Drawdown (%)');dd.set_xlabel('Date')
    for a in (ax,dd):
        a.grid(alpha=.2);a.spines[['top','right']].set_visible(False)
    ax.legend(loc='upper left',ncol=2,frameon=False)
    fig.text(.09,.015,'Standard costs included; cash dividends excluded in all accounts. Conditional historical evidence; not independent OOS.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,1));fig.savefig(HERE/'native_results.png',dpi=160);plt.close(fig)

    lines=['# 原三因子组合：后续区间原生复核', '',
        '2023-01-03 至 2026-09-30，8 个最终原生账户及 8 条实际 bench 记录全部完成。三因子组合标准成本年化 27.55%，最大回撤 27.26%；独立 SPY 账户为 19.29% 和 18.57%。收益高于 SPY，回撤也明显更大，尚未满足稳定较低回撤的研究目标。', '',
        '遵照本轮要求，停止全股票池分红和公司行动补全。所有股票及 SPY 账户统一排除现金分红、计入交易成本；保留真正影响股数和本金的事件。实际持仓事件只有拆股，不产生分红或分拆收益。本轮新 HTTP 请求为 0。', '',
        '| 策略 | 成本 | 年化收益 | 最大回撤 | 总收益 | 期末美元 |',
        '|---|---|---:|---:|---:|---:|']
    for a in accounts:
        lines.append(f"| {LABELS[a['policy']]} | {'标准' if a['cost']=='standard' else '压力'} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {a['total_return']:.2%} | {a['final_value']:,.2f} |")
    lines+=['','![原生净值与回撤](native_results.png)','',
        '沿用 2020 年 12 月原始 505 成员，未补入今天的幸存股票；每期可用 461–486 个，45 次月末决策、下一 XNYS 开盘执行。初始 10,000 美元、现金账户、整股、Top10、每月最多主动替换 1 只。纯动量 M 与加速度 A 形成价量臂 (2M+A)/3，再与公告反应 F 等权组合，缺失 F 时沿用既定价量回退。所有权重、信号及成本保持不变。', '',
        '前一独立起资窗口 2021–2022 的三因子组合年化 18.77%、最大回撤 20.14%，SPY 为 0.53% 和 24.95%。本窗口不能与前期账户拼接或平均成年化连续业绩。后期价量臂收益最高，但三因子组合并不持续优于所有对照。', '',
        '| 原生全窗口诊断 | 平均 Rank IC | IC IR | 正 IC 比例 | 既定门槛 |',
        '|---|---:|---:|---:|---|']
    for r in predictive:
        lines.append(f"| {r['factor']} | {r['ic']:.6f} | {r['ir']:.4f} | {r['positive_ratio']:.2%} | {'通过' if r['passed'] else '未通过'} |")
    lines+=['',
        '最终 30 次 factor_analysis（6 面板 × 全期及 4 个年度），逐月 Spearman 复算通过；加上输入修复前的 30 次，共 60 次调用。平均 IC > 0.03、IR > 0.5、正 IC 比例 > 0.55 的原门槛不变。原始加速度后期 IC 为负，保留失败，不事后反转符号。分组收益是预测诊断，不替代原生现金账户。', '',
        '标准成本三因子账户的原生已退出 net_pnl 合计与期末净利润精确对账。MU、STX、TER 分别贡献约 2,488.51、1,799.87、1,724.56 美元，前三者约占净利润 40.51%；详见 [逐股票/行业归因](attribution.json)。再平衡退出可能随后买回同一股票，不能把退出行数当独立交易样本或胜率。', '',
        '首批 8 次实际运行中 4 次因实际持仓 GPS 在 2024-08-22 改名 GAP 后缺报价而失败，失败记录保留。只用已经冻结的发行人公告和 GAP 同单位行情修复这一个持仓，原生 compose_ticker_lineage 保持同发行人、1:1 股数。修复前的历史评分保持一致；随后 8 个账户全部重新运行并审计。独立 SPY 账户自身收益、净值、回撤及 5 项资金/成交文件一致；隐含代理基准列会受行情面板变动影响，因此比较统一使用独立 SPY 实际账户。', '',
        '使用本项目原生 Registry → factor_analysis → hypothesis/config → SignalEngine → backtest → bench 链，逐日现金、股数、目标、净值及 SQLite bench 读回均通过。组合、数据口径及现金账户扩展属于本地实现，不能称为上游 Qlib 论文收益复现。22 个本地研究克隆均已停用，未改动交易服务。', '',
        '本结果依赖既存发布商条件化行情与名义单位还原，尚非经独立认证的时点数据；后期结果曾在其他研究股票池中观察过，不算独立样本外。本轮冻结 protocol 保留了早期模板的部分旧说明，实际口径以 [澄清记录](protocol_interpretation.json)、输入与账户审计为准，未改写冻结规则或门槛。', '',
        '下一阶段转向原有组合的仓位预算与回撤控制，先复用已经存在的因果风险预算及固定仓位对照，不再扩大分红数据工程，也不根据本轮赢家反调因子。详见 [下一阶段计划](next_research.json)。', '',
        '证据：[汇总](summary.json) · [完整审计](verification.json) · [最终诊断](runtime/inputs_account_v2/screen_summary.json) · [最终账户](runtime/accounts_v2/accounts.json) · [前期研究](../us_pre2021_multifactor_native_20261111_v1/README.md)', '',
        '重放报告：`PYTHONPATH=agent .venv/bin/python agent/research/us_pre2021_later_validation_20261111_v1/report.py`；封存校验：同目录 `verify.py`。总体研究目标仍未完成，未提交订单或部署。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    print('REPORTED 8 actual native accounts,30 final diagnostics; exit net_pnl reconciled for4 standard accounts; goal incomplete')


if __name__=='__main__':main()
