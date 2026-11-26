"""Reconcile actual native budget accounts and report their frozen comparison."""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import HERE,read,save,sha


def main():
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    rows=[];parities=[];comparisons=[];benchmarks={};disabled=[]
    fig,axes=plt.subplots(2,2,figsize=(13,8),sharex='col',gridspec_kw={'height_ratios':[2,1]})
    colors={'full':'#176B87','constant':'#A56D33','adaptive':'#428A59','SPY':'#6B7280'}
    for col,cohort in enumerate(['early','later']):
        folder=HERE/'runtime'/f'accounts_{cohort}_v1'
        prep=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['markets']['US']
        actual=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json')
        assert len(actual)==len(audits)==6 and all(a['status']=='ok' and a['complete'] for a in audits)
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==6
            assert db.execute("SELECT COUNT(*) FROM artifacts WHERE status!='disabled'").fetchone()[0]==0
        clones=read(folder/'research_artifacts_disabled.json');assert len(clones)==9
        disabled.extend(clones)
        for a in audits:
            run=Path(a['run_dir']);e=pd.read_csv(run/'artifacts/equity.csv')
            assert read(run/'state.json')['status']=='success'
            assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
            bench=read(run/'bench_readback.json');assert len(bench)==1 and bench[0]['bench_type']=='initial'
            values=np.r_[10000.,e.equity.to_numpy()]
            total=values[-1]/values[0]-1
            dd=float(np.min(values/np.maximum.accumulate(values)-1))
            assert abs(total-a['total_return'])<1e-11 and abs(dd-a['max_drawdown'])<1e-11
            assert not any(x['kind']=='dividend' for x in read(run/'artifacts/corporate_action_journal.json'))
            rows.append(a)
        prior=read(HERE/'runtime'/f'inputs_{cohort}/prior_full_accounts.json')
        for a in audits:
            if a['policy']!='full':continue
            base=next(x for x in prior if x['cost']==a['cost'])
            new=Path(a['run_dir'])/'artifacts';old=Path(base['run_dir'])/'artifacts'
            left=pd.read_csv(new/'equity.csv');right=pd.read_csv(old/'equity.csv')
            pd.testing.assert_frame_equal(left[['timestamp','ret','equity','drawdown']],right[['timestamp','ret','equity','drawdown']],check_exact=True)
            names=['fills.jsonl','trades.csv','positions.csv','cash_account_journal.json','corporate_action_journal.json']
            for name in names:assert sha(new/name)==sha(old/name),(cohort,a['cost'],name)
            parities.append(dict(key=a['key'],baseline=base['run_dir'],account_nav_return_drawdown_exact=True,identical_financial_files=names))
        source=read(protocol['inputs'][cohort+'_accounts']['path'])
        baseline_rows=source['completed_accounts'] if cohort=='early' else source['final_accounts']
        spy=[a for a in baseline_rows if a['policy']=='benchmark']
        assert len(spy)==2
        benchmarks[cohort]=spy
        for cost in protocol['costs']:
            by={a['policy']:a for a in audits if a['cost']==cost}
            checks={}
            for control in ['full','constant']:
                checks[control]=dict(cagr_delta=by['adaptive']['calendar_cagr']-by[control]['calendar_cagr'],
                    drawdown_delta=by['adaptive']['max_drawdown']-by[control]['max_drawdown'])
                checks[control]['passed']=checks[control]['cagr_delta']>0 and checks[control]['drawdown_delta']>=0
            bm=next(a for a in spy if a['cost']==cost)
            comparisons.append(dict(cohort=cohort,cost=cost,controls=checks,
                joint_passed=all(v['passed'] for v in checks.values()),
                adaptive_lower_drawdown_than_SPY=by['adaptive']['max_drawdown']>=bm['max_drawdown']))
        for a in audits+[next(x for x in spy if x['cost']=='standard')]:
            if a['cost']!='standard':continue
            e=pd.read_csv(Path(a['run_dir'])/'artifacts/equity.csv')
            dates=pd.to_datetime(e.timestamp);policy='SPY' if a['policy']=='benchmark' else a['policy']
            axes[0,col].plot(dates,e.equity/10000,label=policy,color=colors[policy],lw=1.6)
            axes[1,col].plot(dates,100*e.drawdown,color=colors[policy],lw=1.1)
        axes[0,col].set_title('2021 - 2022' if cohort=='early' else 'Jan 2023 - Sep 2026',loc='left')
        axes[0,col].legend(frameon=False,ncol=2)
    for ax in axes.ravel():ax.grid(alpha=.2);ax.spines[['top','right']].set_visible(False)
    axes[0,0].set_ylabel('Native NAV / initial USD 10,000');axes[1,0].set_ylabel('Drawdown (%)')
    fig.suptitle('Unchanged three-factor blend | existing causal variance budget',x=.07,ha='left')
    fig.text(.07,.015,'Separate USD 10,000 native accounts. Standard costs included; cash dividends excluded. Observed conditional history, not independent OOS.',fontsize=9)
    fig.tight_layout(rect=(0,.035,1,.96));fig.savefig(HERE/'native_results.png',dpi=150);plt.close(fig)
    joint=all(x['joint_passed'] for x in comparisons)
    save(HERE/'results.json',dict(accounts=rows,benchmarks=benchmarks,baseline_parity=parities,comparisons=comparisons,
        actual_native_accounts=12,actual_initial_bench_rows=12,new_factor_diagnostics=0,
        reused_unchanged_factor_diagnostics=True,disabled_local_clones=len(disabled),
        frozen_joint_economic_gate_passed=joint,HTTP_requests=0,production_eligible=False,independent_oos=False,broader_goal_complete=False))
    names={'full':'满预算','constant':'事前固定预算','adaptive':'因果动态预算','benchmark':'独立 SPY'}
    lines=['# 原三因子组合：既定风险预算原生比较','',
        '完全沿用现有市场方差预算规则和原三因子股票评分，比较满预算、事前固定预算和因果动态预算。每个窗口分别重新起资 10,000 美元；12 个实际原生账户及 12 条 initial bench 已完成，4 个满预算复跑与封存基线逐项一致。', '',
        '| 窗口 | 预算 | 成本 | 年化收益 | 最大回撤 | 期末美元 |','|---|---|---|---:|---:|---:|']
    for cohort in ['early','later']:
        for a in [x for x in rows if x['cohort']==cohort]+benchmarks[cohort]:
            lines.append(f"| {'2021–2022' if cohort=='early' else '2023–2026.09'} | {names[a['policy']]} | {'标准' if a['cost']=='standard' else '压力'} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | {a['final_value']:,.2f} |")
    lines+=['','![原生净值与回撤](native_results.png)','',
        '月末以 SPY 已完成月份日收益方差为分母，前 12 个完整月份方差的中位数为分子，预算乘数为 `0.5 + 0.5 × min(1, 历史中位方差/当月方差)`，下一交易日执行。固定预算只用首个决策前 12 个乘数的平均值；前期约 76.98%，后期约 75.06%。无杠杆，不根据本轮结果调系数。', '',
        '风险输入直接复用现有 SPY total_return 特征代理，账户仍全部排除现金分红、计入费用与滑点。没有新增数据下载。拆股、实际股东权利和终止本金沿用已有原生处理；未做全池分红补全。', '',
        '冻结门槛要求：动态预算同时高于满预算及固定预算的 CAGR，且最大回撤均不更差；标准和压力成本、两个窗口全部通过。结果：'+('通过。' if joint else '未通过，保留失败，不选取单个有利窗口宣布成功。'), '',
        '| 窗口/成本 | 动态减满预算 CAGR | 动态减固定预算 CAGR | 双对照门槛 | 动态回撤优于 SPY |',
        '|---|---:|---:|---|---|']
    for x in comparisons:
        lines.append(f"| {x['cohort']}/{x['cost']} | {x['controls']['full']['cagr_delta']:.2%} | {x['controls']['constant']['cagr_delta']:.2%} | {'通过' if x['joint_passed'] else '未通过'} | {'是' if x['adaptive_lower_drawdown_than_SPY'] else '否'} |")
    lines+=['',
        '使用原生 hypothesis/config/SignalEngine/backtest/bench 链。每个账户在完成后立即独立复核现金、股数、目标、费用和净值，另核对实际 SQLite bench 及成功运行状态。风险预算以独立标量方差公式复算，改动未来收益不影响过去预算。满预算复跑自身 NAV/收益/回撤精确一致，成交、持仓、资金和公司行动 5 类文件哈希一致。', '',
        '全部 18 个本地研究克隆停用。本地半幅风险缩放是已有研究扩展，不等于论文原样复现。本次输入和历史结果已被观察，条件化行情与原固定 505 股票池的限制仍在；没有独立样本外或交易部署结论。既有因子预测力失败继续保留。', '',
        '证据：[冻结协议](protocol.json) · [实际账户、对照与审计](results.json) · [后期原组合](../us_pre2021_later_validation_20261111_v1/README.md) · [前期原组合](../us_pre2021_multifactor_native_20261111_v1/README.md)。总体目标未完成，后续研究继续围绕多因子有效性和回撤，不扩大低价值数据补全。','']
    (HERE/'README.md').write_text('\n'.join(lines))
    print('VERIFIED12 actual native accounts/benches,4 exact baseline replicas;frozen joint gate',joint,';18 clones disabled;goal incomplete')
    for a in rows:print(a['key'],f"CAGR {a['calendar_cagr']:.4%} DD {a['max_drawdown']:.4%}")


if __name__=='__main__':main()
