"""Inspect actual native books and unchanged controls; no external account model."""
from pathlib import Path
import json,sqlite3
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','timed_dividend_journal.json']

def main():
    p=read(HERE/'protocol.json');freeze=read(HERE/'freeze_receipt.json');assert sha(HERE/'protocol.json')==freeze['protocol_sha256']
    folder=HERE/'runtime/accounts_v1';rows=read(folder/'per_account_audits.json')
    assert len(rows)==24 and all(a['complete'] for a in rows)
    assert read(folder/'completion.json')['tool_success']==24
    with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==24
    parent=read(Path(p['inputs']['parent_results']['path']))['accounts']
    cases={(a['policy'],a['cost'],a['claim']):a for a in rows};controls=[];parity=[];exp=[];capacity=0;entry_checks=0
    prep=read(HERE/'runtime/inputs_v1/prepared.json')['markets']['HK'];plan=read(prep['portfolio_plan'])
    fig,axes=plt.subplots(2,1,figsize=(11,7),sharex=True)
    colors=dict(zip(p['policies'],['#777777','#b47722','#4c9b72','#222222','#d38211','#086a4b']))
    for a in rows:
        art=Path(a['run_dir'])/'artifacts';pos=pd.read_csv(art/'positions.csv',index_col=0)
        assert float(pos.iloc[-1].abs().max())<1e-10
        exp.append(dict(key=a['key'],stock_mean_NAV_weight=float(pos.reindex(columns=plan['stock_members']).sum(axis=1).mean()),gold_mean_NAV_weight=float(pos['2840.HK'].mean()),total_mean_NAV_weight=float(pos.sum(axis=1).mean())))
        if not a['policy'].endswith('_feasible'):
            b=next(x for x in parent if x['key']==a['key']);old=Path(b['run_dir'])/'artifacts'
            assert all(sha(art/f)==sha(old/f) for f in FINANCIAL),a['key']
            controls.append(dict(key=a['key'],parent_run=b['run_dir'],exact_financial_files=FINANCIAL))
        else:
            journal=read(art/'entry_feasibility.json');assert len(journal)==a['entry_open_equity_checks']
            assert all(x['symbol'] in plan['stock_members'] for x in journal)
            entry_checks+=len(journal)
        for d in read(art/'capacity_decisions.json'):
            assert d['admitted_quantity']<=d['prior_session_limit']+1e-8;capacity+=1
        for line in (art/'fills.jsonl').read_text().splitlines():
            f=json.loads(line);assert not(f['timestamp'][:10] in plan['exit_executions'] and f['signed_quantity']>0)
        if a['cost']=='standard' and a['claim']=='zero':
            e=pd.read_csv(art/'equity.csv',index_col=0,parse_dates=True)
            axes[0].plot(e.index,e.equity/100000,label=a['policy'],color=colors[a['policy']],lw=1.3)
            axes[1].plot(e.index,e.drawdown*100,color=colors[a['policy']],lw=1)
    for policy in p['policies']:
        for cost in p['costs']:
            one,two=[Path(cases[(policy,cost,claim)]['run_dir'])/'artifacts' for claim in p['claim_scenarios']]
            assert all(sha(one/f)==sha(two/f) for f in FINANCIAL)
            parity.append(dict(policy=policy,cost=cost,financial_files_identical=True))
    checks=[];mixtures=[]
    def comparison(a,b):return dict(candidate=a['policy'],control=b['policy'],cost=a['cost'],claim=a['claim'],cagr_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown'],passed=a['calendar_cagr']>b['calendar_cagr'] and a['max_drawdown']>=b['max_drawdown'])
    for candidate,control in p['economic']['paired_parent'].items():
        for cost in p['costs']:
            for claim in p['claim_scenarios']:checks.append(comparison(cases[(candidate,cost,claim)],cases[(control,cost,claim)]))
    for candidate in ['mix_feasible','mix_trend_feasible']:
        for cost in p['costs']:
            for claim in p['claim_scenarios']:mixtures.append(comparison(cases[(candidate,cost,claim)],cases[('stock_feasible',cost,claim)]))
    gates={c:all(x['passed'] for x in checks if x['candidate']==c) for c in p['economic']['candidates']}
    mixture_gates={c:all(x['passed'] for x in mixtures if x['candidate']==c) for c in ['mix_feasible','mix_trend_feasible']}
    smoke=read(HERE/'runtime/smoke_v1/per_account_audits.json')[0];matched=cases[(smoke['policy'],smoke['cost'],smoke['claim'])]
    assert all(sha(Path(smoke['run_dir'])/'artifacts'/f)==sha(Path(matched['run_dir'])/'artifacts'/f) for f in FINANCIAL)
    axes[0].set_ylabel('NAV / initial cash');axes[1].set_ylabel('Drawdown (%)');axes[0].legend(ncol=3,fontsize=8)
    axes[0].set_title('Observed HK cohort: scoped entry feasibility, native standard costs')
    for ax in axes:ax.grid(alpha=.18)
    fig.tight_layout();fig.savefig(HERE/'comparison.png',dpi=150);plt.close(fig)
    result=dict(primary_native_attempts=24,primary_complete_native_accounts=24,primary_actual_initial_benches=24,smoke_native_benches=1,accounts=rows,exposure=exp,default_off_parent_full_path_parity=controls,gross_zero_parity=parity,smoke_main_financial_parity=True,candidate_gate=gates,candidate_checks=checks,mixture_vs_feasible_stock_gate=mixture_gates,mixture_checks=mixtures,entry_open_equity_checks=entry_checks,capacity_checks=capacity,all_accounts_fully_liquidated=True,new_market_requests=0,new_dividend_requests=0,independent_oos=False,production_eligible=False,goal_complete=False)
    save(HERE/'results.json',result)
    es={x['key']:x for x in exp};lines=['# 港股整手可成交过滤：原生对照研究','', '完成24个主要原生账户及1个试跑账户，实际 SQLite initial bench 共25条。原始失败核对记录已保留并修正；未调整经济假设或策略。','', '行情、股票池、因子、费用、仓位预算和退出规则沿用上一轮；本轮新增行情和分红请求均为0。','', '|配置|标准费用年化|最大回撤|股票平均净值仓位|黄金平均净值仓位|压力费用年化|压力最大回撤|','|---|---:|---:|---:|---:|---:|---:|']
    for policy in p['policies']:
        a=cases[(policy,'standard','zero')];b=cases[(policy,'stress','zero')];e=es[a['key']]
        lines.append(f"|{policy}|{a['calendar_cagr']:.2%}|{a['max_drawdown']:.2%}|{e['stock_mean_NAV_weight']:.2%}|{e['gold_mean_NAV_weight']:.2%}|{b['calendar_cagr']:.2%}|{b['max_drawdown']:.2%}|")
    lines+=['','评价窗口2021-01-04至2026-09-30。年化按首末实际交易日的日历跨度计算；最大回撤含初始资金。两档费用均含原生费用、滑点、整手、T+2和上一实际交易日成交量0.1%的部分成交限制。资金HKD100000。','',f'过滤策略相对各自原配置的严格改进门槛（更高年化且回撤不恶化，全部费用与既有债权估值情景）结果：`{gates}`。',f'混合策略相对同样启用过滤的纯股票对照：`{mixture_gates}`。','',f'验证：12个默认关闭过滤的完整账户路径、每账户8份财务文件均与上一轮完全相同；12组 gross/zero 对照路径也完全相同，并不代表24次独立策略验证。{entry_checks}条判断的开盘净值由实际现金和持仓独立核对；候选股票的整手数量、费用、持仓豁免和选股结果均另行核对。全部账户最终平仓。','', '![原生净值与回撤](comparison.png)','', '局限：固定10只股票；历史与前序结果已观察，不构成独立样本外；开盘过滤会改变选股结果。正的计划整手数量仍可能受到组合现金和成交量约束。沿用已有公司行动口径，不新增补齐工作；已有缺失与估值假设仍然保留。','', 'PyPortfolioOpt v1.5.6（已固定commit与源文件）仅用于解释连续权重和整数单位的差异。本地过滤直接调用Vibe原生订单规划，不是其整数优化算法的复现。','', '本轮研究已完成；寻找跨窗口稳定高收益、较好回撤组合的总体目标尚未完成。无部署或下单。']
    (HERE/'REPORT.md').write_text('\n'.join(lines)+'\n')
    print('EVALUATED',gates,mixture_gates,entry_checks,'entry checks;12 exact full-path controls')

if __name__=='__main__':main()
