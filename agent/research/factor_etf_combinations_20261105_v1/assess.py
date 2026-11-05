"""Report every frozen result, including failed candidates and weak controls."""
from datetime import datetime, timezone
from pathlib import Path
import math
import numpy as np
from .run import HERE,read,save,sha


def compare(a,b):
    differences={k:a['block_returns'][k]-b['block_returns'][k] for k in a['block_returns']}
    checks={'higher_return':a['return']>b['return'],'drawdown_not_larger':a['max_close_drawdown']<=b['max_close_drawdown'],
            'recent_block_better':differences['2023_2026Sep']>0,'two_of_three_blocks_better':sum(v>0 for v in differences.values())>=2}
    return {'return_difference':a['return']-b['return'],'cagr_difference':a['cagr']-b['cagr'],
            'terminal_wealth_relative_return':(1+a['return'])/(1+b['return'])-1,
            'drawdown_difference':a['max_close_drawdown']-b['max_close_drawdown'],
            'block_differences':differences,'checks':checks,'balanced_pass':all(checks.values())}


def main():
    out=HERE/'execution';protocol=read(HERE/'protocol.json');verified=read(out/'verification.json')
    assert verified['status']=='PASS_WITH_DECLARED_LIMITS'
    supp=read(out/'control_summary.json');assert all(a['status']=='PASS' for a in supp['audits'])
    summaries=read(out/'summary.json')['accounts']+supp['accounts'];accounts={(s['cost'],s['name']):s for s in summaries}
    curves={};ledgers={}
    for key in accounts:
        ledger=read(out/('__'.join(key))/'account.json');ledgers[key]=ledger
        curves[key]=np.log(np.array([100000.]+[float(r['nav']) for r in ledger['curve']]))
    n=len(next(iter(curves.values())))-1;rng=np.random.default_rng(20261105)
    start=rng.integers(0,n,size=(2000,math.ceil(n/21)));ix=((start[...,None]+np.arange(21))%n).reshape(2000,-1)[:,:n]
    comparisons={};decisions={}
    for name in protocol['candidates']:
        comparisons[name]={}
        for cost in protocol['costs']:
            comparisons[name][cost]={}
            for ref in ['SPY_buyhold','QQQ_buyhold','equal_four','QUAL_monthly','MTUM_monthly','USMV_monthly','VLUE_monthly']:
                d=compare(accounts[cost,name],accounts[cost,ref]);excess=np.diff(curves[cost,name])-np.diff(curves[cost,ref])
                draws=excess[ix].mean(axis=1)*252
                d['bootstrap']={'annualized_log_excess':float(excess.mean()*252),
                    'one_sided_95pct_lower':float(np.quantile(draws,.05)),
                    'four_candidate_bonferroni_95pct_lower':float(np.quantile(draws,.05/4)),
                    'two_sided_95pct_interval':[float(x) for x in np.quantile(draws,[.025,.975])]}
                comparisons[name][cost][ref]=d
        decisions[name]={'balanced_gate_both_costs':all(comparisons[name][c]['SPY_buyhold']['balanced_pass'] for c in protocol['costs']),
            'return_priority_35pct_drawdown_diagnostic_both_costs':all(accounts[c,name]['return']>accounts[c,'SPY_buyhold']['return'] and accounts[c,name]['max_close_drawdown']<=.35 for c in protocol['costs']),
            'bonferroni_positive_lower_vs_SPY_both_costs':all(comparisons[name][c]['SPY_buyhold']['bootstrap']['four_candidate_bonferroni_95pct_lower']>0 for c in protocol['costs']),
            'beats_each_monthly_single_factor_return_both_costs':all(accounts[c,name]['return']>accounts[c,s+'_monthly']['return'] for c in protocol['costs'] for s in ['QUAL','MTUM','USMV','VLUE'])}
    protected=read(HERE.parent/'factor_combinations_20261105_v1/protected_before.json')['files']
    assert all(sha(p)==d for p,d in protected.items())
    result={'completed_at_utc':datetime.now(timezone.utc).isoformat(),'status':'RETROSPECTIVE_RETURN_CANDIDATE_NO_BALANCED_OR_STATISTICAL_PROMOTION',
        'decisions':decisions,'comparisons':comparisons,'summaries':summaries,
        'bootstrap':{'method':'paired circular moving-block percentile','block':21,'draws':2000,'seed':20261105,'annualization':252,
            'bonferroni_scope':'four registered candidates per fixed cost/control; descriptive, no independent OOS'},
        'control_limit':'Original single-factor buyholds remain severely underfilled after one day. Monthly controls are post-result benchmark-completeness supplement, not new tuned candidates.',
        'return_priority_preference_confirmed':False,'protected_paper_files_unchanged':len(protected),
        'native_engine_parity_verified':False,'independent_oos_verified':False,'prospective_profit_verified':False,
        'production_eligible':False,'orders_enabled':False,
        'inputs':{str(p):sha(p) for p in [out/'summary.json',out/'verification.json',out/'control_summary.json',Path(__file__)]}}
    save(HERE/'assessment.json',result)
    watch={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'DESIGN_ONLY_NOT_ADMITTED_OR_RUNNING',
        'candidate':'quality_momentum','weights':{'QUAL':.5,'MTUM':.5},'reason':'Only pre-registered combination beating SPY return under both costs; balanced and statistical gates still not met. Monthly MTUM and QQQ both earn more in sample.',
        'capital_usd':100000,'leverage':False,'controls':['SPY_monthly_full','QQQ_monthly_full','QUAL_monthly_full','MTUM_monthly_full'],
        'formation':'Only after admission: first future US monthend with fully captured source data, then monthly; never backfill a signal already observed.',
        'execution':'Next session open with whole shares, cash constraints, costs and capacity; only a dedicated new model account after native-engine verification. Existing seven accounts unchanged.',
        'splits':'Before any future observation, explicitly handle 2026-11-05 QUAL/MTUM4:1 share and price units. Historical pre-split targets cannot be reused.',
        'data':'Capture raw bars, exact issuer dividends and action receipts, publish source hashes and timestamps. No missing-price fills. Payment-date close remains a declared assumption.',
        'readouts':['net NAV and drawdown','relative returns versus all four controls','turnover and full costs','unfilled orders and source gaps','holdings overlap and style concentration'],
        'promotion_requirements':['Choose risk mandate explicitly; do not relabel balanced failure as pass','Verify candidate against native paper execution and restart/replay','Independent future evidence before any live eligibility claim'],
        'orders_enabled':False,'paper_account_created':False,'real_orders_enabled':False}
    save(HERE/'prospective_observation_design.json',watch)
    lines=['# 因子ETF组合：收益领先候选与尚未通过的门槛','','目标：在更广泛股票覆盖中检验质量、动量、价值、低波动的互补性。固定四种组合，禁止结果后调权重或窗口。',
        '本批结论：质量/动量各50%的组合在已看历史中超过SPY的含成本收益，但回撤稍大；没有通过原均衡门槛，也没有证明优于动量单因子。不能据此接入实盘。','',
        '2015-01-02至2026-09-30，100,000 USD、无杠杆、月末形成次日开盘执行。累计收益不是年收益。','',
        '| 策略 | 标准成本累计 | 年化 | 最大日回撤 | 双倍成本累计 |', '|---|---:|---:|---:|---:|']
    for name in list(protocol['candidates'])+['equal_four','QUAL_monthly','MTUM_monthly','USMV_monthly','VLUE_monthly','SPY_buyhold','QQQ_buyhold']:
        a,b=accounts['base',name],accounts['double',name]
        lines.append(f"| {name} | {a['return']:.2%} | {a['cagr']:.2%} | {a['max_close_drawdown']:.2%} | {b['return']:.2%} |")
    q=decisions['quality_momentum'];bs=comparisons['quality_momentum']['base']['SPY_buyhold']['bootstrap']
    lines+=['','原均衡门槛要求两档成本均跑赢SPY、回撤不大于SPY、最近块领先且三块至少两块领先。质量/动量组合的回撤项失败。',
        '另列“回撤不超过35%的收益优先”诊断，并未把尚未回复的偏好问题视作用户接受。组合在该诊断下通过，但它仍不比动量单因子或QQQ收益高。',
        f"标准成本对SPY的年化对数超额为 {bs['annualized_log_excess']:.2%}；四候选Bonferroni单侧95%下界为 {bs['four_candidate_bonferroni_95pct_lower']:.2%}。完整区间见 assessment.json，不将历史领先冒充确定优势。",'',
        '原一日买入持有的四个因子ETF对照，因2015年初低成交量限制而长期留有大量现金，其低收益不能用来证明组合优越。原结果全部保留，额外补八个同月调仓的单因子账户用于公平对照；补充登记明确发生于原结果之后。','',
        '两个成本档：手续费30/60bp，最低1/2美元，滑点10/20bp；前日成交量0.1%上限、当日零成交量不成交、整数股、日单到期、无借款。T+3/T+2/T+1按历史区间，卖款在结算日收盘释放。',
        '分红统一扣30%，发行人支付日收盘后可用；不是认证券商回执。SPY与QQQ买入持有不自动再投资，组合月末分配可用现金；这是策略差异，表中公开平均实际仓位。现金利息为零，基金管理费已含于基金价格，不重复收取。','',
        '发行人原始表格补齐QUAL两笔、VLUE一笔被行情接口遗漏的分红；SPY2021年12月金额差异按发行人精确值保留。原始文件不改动。第一版检查把零成交量错误归为坏价格，失败记录和修正原因均保留。',
        'QUAL/MTUM在2026-11-05进行4:1拆股；本包捕获的旧价格仍为拆股前单位，并与发行人历史NAV核对，未盲目再乘/除4。研究截止9月，不包括该拆股；未来数据必须重新核对单位。','',
        '四项针对时序、缺失、现金、分红归属和历史结算的测试通过。22个原账户的64,966日净值、3,661笔成交独立复核；八个补充对照也逐账户核对。2,272个因子标量和142期目标持仓独立计算。',
        '这是一套独立离线账户模型，未宣称与已准入模拟引擎一致。21日配对区块自助法2,000次只表示已看历史的不确定度；时间分段不称独立样本外。',
        '数据是当前版本；未重建历年ETF指数方法变更。ETF的质量/价值等暴露由发行人构造，不能称为本地逐股复刻。所有缺失、成交限制、成本、年度与三块结果保存。','',
        '独立前瞻观察设计见 prospective_observation_design.json，状态仅为设计，尚未准入或启动。现有七个模拟账户的18份关键文件哈希未变，没有真实订单。','',
        '发行人来源：[iShares QUAL](https://www.ishares.com/us/products/256101/ishares-msci-usa-quality-factor-etf)、[MTUM](https://www.ishares.com/us/products/251614/ishares-msci-usa-momentum-factor-etf)、[USMV](https://www.ishares.com/us/products/239695/ishares-msci-usa-minimum-volatility-etf)、[VLUE](https://www.ishares.com/us/products/251616/ishares-msci-usa-value-factor-etf)。',
        '基准分红：[SPY官方记录](https://www.ssga.com/library-content/products/fund-data/etfs/us/spdr-etf-historical-distributions.xlsx)、[QQQ官方产品页](https://www.invesco.com/us/en/financial-products/etfs/invesco-qqq-trust-series-1.html)。',
        '历史结算：[SEC 2017年T+2实施](https://www.sec.gov/newsroom/press-releases/2017-163)、[SEC T+1](https://www.sec.gov/exams/educationhelpguidesfaqs/t1-faq)。所有下载URL、时钟和哈希见 capture 与 capture_extra。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    print({'decisions':decisions,'quality_momentum_vs_SPY_bootstrap':bs})


if __name__=='__main__':main()
