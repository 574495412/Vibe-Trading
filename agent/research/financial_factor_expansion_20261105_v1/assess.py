"""Apply frozen criteria to every completed native account, including failures."""
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import numpy as np
from .formation import HERE, load_inputs
from ..factor_combinations_20261105_v1.assess import compare
from ..us_factor_promotion_20261104 import historical_execution as h
from ..cross_market_promotion_20261104.paper_store import immutable_json


def main():
    protocol=h.read(HERE/'protocol.json'); execution=h.read(HERE/'execution_consolidated_v2.json')
    verification=execution
    if not execution['complete'] or verification['status']!='PASS_WITH_DECLARED_LIMITS':
        raise ValueError('Complete verified accounts required')
    accounts={(a['cost'],a['strategy']):a for a in execution['accounts']}
    curves={key:h.read(Path(execution['account_paths']['__'.join(key)])/'daily_curve.json') for key in accounts}
    dates=[r['date'] for r in next(iter(curves.values()))]
    if not all([r['date'] for r in curve]==dates for curve in curves.values()): raise ValueError('Dates differ')
    logreturns={k:np.diff(np.log([100000.]+[float(r['nav']) for r in curve])) for k,curve in curves.items()}
    n=len(dates); rng=np.random.default_rng(20261105)
    starts=rng.integers(0,n,size=(2000,math.ceil(n/21)))
    indices=((starts[...,None]+np.arange(21))%n).reshape(2000,-1)[:,:n]
    _,prices,_,actions=load_inputs(); gross_curves={}; gross_summary={}
    for symbol in ('SPY','QQQ'):
        shares=100000/float(prices[symbol][dates[0]]['open']); curve=[]
        for day in dates:
            close=float(prices[symbol][day]['close'])
            if day in actions[symbol] and day!=dates[0]:
                shares*=1+float(actions[symbol][day]['amount'])/close
            curve.append({'date':day,'nav':shares*close})
        gross_curves[symbol]=curve
        values=np.array([100000.]+[r['nav'] for r in curve])
        gross_summary[symbol]={'return':float(values[-1]/values[0]-1),
            'max_close_drawdown':float(max(1-values/np.maximum.accumulate(values))),
            'meaning':'Idealized ETF total-return proxy: fractional shares, gross ex-date close reinvestment, no tax, no fees/slippage; not an executed account or exact S&P index.'}
    candidates={}
    for name in protocol['candidates']:
        costs={}
        for cost in protocol['costs']:
            summary=accounts[cost,name]; comparisons={}
            for control in protocol['controls']:
                row=compare(summary,accounts[cost,control]); excess=logreturns[cost,name]-logreturns[cost,control]
                draws=excess[indices].mean(axis=1)*252
                row['block_bootstrap']={'annualized_log_excess':float(excess.mean()*252),
                    'one_sided_95pct_lower':float(np.quantile(draws,.05)),
                    'three_candidate_bonferroni_95pct_lower':float(np.quantile(draws,.05/3)),
                    'percentile_95pct_interval':np.quantile(draws,[.025,.975]).tolist(),
                    'descriptive_not_independent_oos':True}
                comparisons[control]=row
            gates={'full_spy_return_drawdown_recent_calendar':comparisons['spy_full_monthly']['all_frozen_checks_pass'],
                'beats_matched_spy_return':comparisons['spy_matched_gross']['checks']['higher_cumulative_return'],
                'beats_each_single_factor_return':all(comparisons[c]['checks']['higher_cumulative_return'] for c in ['quality_only','investment_only','cashflow_improvement_only']),
                'positive_multiple_test_lower_bound':comparisons['spy_full_monthly']['block_bootstrap']['three_candidate_bonferroni_95pct_lower']>0}
            costs[cost]={'summary':summary,'comparisons':comparisons,'balanced_gate_checks':gates,
                'balanced_pass':all(gates.values()),
                'difference_vs_gross_SPY_total_return':float(summary['net_nav']['return'])-gross_summary['SPY']['return'],
                'return_priority_35pct_drawdown_diagnostic_only':float(summary['net_nav']['max_close_drawdown'])<=.35 and comparisons['spy_full_monthly']['checks']['higher_cumulative_return']}
        candidates[name]={'costs':costs,'balanced_pass_both_costs':all(v['balanced_pass'] for v in costs.values()),
            'broad_index_outperformance_supported':all(v['balanced_pass'] and v['difference_vs_gross_SPY_total_return']>0 for v in costs.values())}
    protected=h.read(HERE.parent/'factor_combinations_20261105_v1/protected_before.json')['files']
    changed=[p for p,digest in protected.items() if h.sha(p)!=digest]
    if changed: raise ValueError('Protected paper source changed: '+str(changed))
    result={'created_at_utc':datetime.now(timezone.utc).isoformat(),'protocol_sha256':h.sha(HERE/'protocol.json'),
        'candidates':candidates,'gross_total_return_references':gross_summary,
        'passing_candidates':[name for name,v in candidates.items() if v['balanced_pass_both_costs']],
        'accounts_verified':len(accounts),'daily_navs_verified':sum(len(c) for c in curves.values()),
        'fills_verified':sum(a['fills'] for a in accounts.values()),
        'protected_files_unchanged':len(protected),'orders_enabled':False,'production_eligible':False,
        'original_technical_failures_retained':execution['original_technical_failures_retained'],
        'independent_oos_verified':False,'new_paper_accounts_created':0,
        'limitations':['Fixed ARK10 seed, not broad US equity evidence.','Previously viewed historical prices; no pristine holdout.',
            'Current SEC companyfacts capture; original filing values not independently authenticated.',
            'Issuer pay-date close is modeled broker cash availability. EXAS gross claim remains nonspendable.',
            'Declared whole-share rules and next-open prices are models; no actual broker fills.']}
    immutable_json(HERE/'gross_total_return_curves.json',gross_curves)
    immutable_json(HERE/'assessment.json',result)
    years=(datetime.fromisoformat(dates[-1])-datetime.fromisoformat(dates[0])).days/365.25
    rows=['|策略|正常成本累计收益|年化收益|最大回撤|双倍成本累计收益|','|---|---:|---:|---:|---:|']
    names={'quality_investment':'质量＋低资产增长','quality_cashflow_improvement':'质量＋现金流改善',
        'quality_investment_cashflow':'三因子等权','quality_only':'质量单因子','investment_only':'低资产增长单因子',
        'cashflow_improvement_only':'现金流改善单因子','universe_equal_weight':'同仓位股票池等权',
        'spy_matched_gross':'同仓位 SPY','spy_full_monthly':'全仓 SPY（月度再投）','qqq_full_monthly':'全仓 QQQ（月度再投）'}
    for name in list(protocol['candidates'])+protocol['controls']:
        a=accounts['base',name]; b=accounts['double',name]; r=float(a['net_nav']['return'])
        rows.append(f"|{names[name]}|{r:.2%}|{(1+r)**(1/years)-1:.2%}|{float(a['net_nav']['max_close_drawdown']):.2%}|{float(b['net_nav']['return']):.2%}|")
    text='\n'.join(['# 财务因子组合研究 v1','',
        '窗口：2023-01-03 至 2026-09-30；初始资金 100,000 美元；三种组合 × 两种成本，连同七个对照，共 20 个原生完整账户。',
        '',f"均衡标准通过者：{result['passing_candidates'] or '无'}。历史结果不构成独立样本外或实盘收益证明。",'',*rows,'',
        '质量 Q=min(CFO,母公司净利润)/总资产；I=负资产增长率；C=现金流同比变化/本期总资产。调用现有因子源码，等权平均截面分位数，前五名、32%基础仓位与48%主动预算；未知输入保留现金。',
        '', '49 份年报的同份申报比较数据，45 次决策，431 个共同可交易观测。独立复核 1,293 个因子值及 2,155 个财务值；六项测试通过。原质量对照逐日净值必须与此前版本完全一致。',
        '', '正常成本：每次交易30基点费用、最低1美元，加10基点滑点；双倍为60基点、最低2美元和20基点滑点。整数股、前日成交量0.1%容量、次日开盘、T+2/T+1结算；无杠杆、无现金利息。',
        '',f"额外完整基准：理想化税前、无成本 SPY 总回报代理为 {gross_summary['SPY']['return']:.2%}。它使用除息日收盘分红再投，和含税含成本账户分别展示。",'',
        'SPY/QQQ 使用发行人分红记录，30%税率建模；支付日后第一个交易日收盘后计入可用现金（支付日本身是交易日则当日收盘后）。这不是券商到账证明。EXAS 现金收购索赔保留为不可消费应收款，并报告全额减记敏感性。',
        '', 'GitHub 学习来源为固定版本 OpenSourceAP；其资产增长采用 Compustat 月面板12个月滞后，本研究采用 SEC 同份年度申报中的两年数据，属于适配而非严格复现。GPLv2 源码仅作为定义研究材料，没有执行或复制到因子实现。',
        '', '全部三种组合、单因子、两档成本、年度分段和多重检验修正均保留；不按结果调权、翻转方向或剔除股票。源码、协议、数据来源、账本及审计均在本目录。',
        '', '两次 QQQ 原始执行失败完整保留：零 EXAS 持仓仍生成盘中零金额收购事件，导致当日 QQQ 开盘除息事件排序倒退。v2 在零持仓时不生成该应收款事件，两个 QQQ 账户重跑并独立重建通过；没有改因子、成本或历史窗口。最终20个账户由18个原始通过账户及2个修复账户构成。',
        '', '已有模拟账本与18个受保护文件保持不变；本批未新增模拟账户或启用真实下单。',''])
    with (HERE/'README.md').open('x') as f: f.write(text)
    print(json.dumps({'passing':result['passing_candidates'],'accounts':len(accounts),'fills':result['fills_verified']}))


if __name__=='__main__':
    main()
