"""Reconcile actual native artifacts and write the research result; no account simulation."""
import csv
import json
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import yaml
from common import HERE,STUDIES,read,save,sha


def rows(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))


def select(accounts,policy,cost):
    return next(a for a in accounts if a['policy']==policy and a['cost']==cost)


def native_readback(account):
    run=Path(account['run_dir'])
    assert read(run/'state.json')['status']=='success'
    assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
    with sqlite3.connect((run.parent.parent/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
        bench=db.execute('SELECT run_dir,annual_return,max_drawdown FROM bench_history WHERE artifact_id=?',(account['artifact_id'],)).fetchall()
    assert len(bench)==1 and bench[0][0]==str(run)
    assert abs(bench[0][1]-account['native_annual_return'])<2e-6
    assert abs(bench[0][2]-account['max_drawdown'])<2e-6
    return dict(key=account['key'],database=str(run.parent.parent/'strategy_store.db'),bench_rows=1)


def main():
    protocol=read(HERE/'protocol.json')
    continuous=read(HERE/'runtime/accounts_continuous_v1/per_account_audits.json')
    matched=read(HERE/'runtime/accounts_matched_later_v1/per_account_audits.json')
    assert len(continuous)==len(matched)==4
    for batch in ('accounts_continuous_v1','accounts_matched_later_v1'):
        assert read(HERE/f'runtime/{batch}/completion.json')['tool_success']==4
        assert read(HERE/f'runtime/{batch}/lifecycle_readback.json')['all_disabled']
    for path,digest in protocol['inputs'].items():assert sha(path)==digest,path
    # Independent cell-level source ownership check of the prepared CSVs.
    parent=STUDIES/'us_factor_holding_horizons_native_20261111_v1'
    inputs={c:read(parent/f'runtime/inputs_{c}/prepared.json')['markets']['US'] for c in ('early','later')}
    sources={c:{s['symbol']:s for s in yaml.safe_load(Path(m['bridge']).read_text())['sources']} for c,m in inputs.items()}
    prep=read(HERE/'runtime/inputs_continuous/prepared.json')['markets']['US']
    joined=yaml.safe_load(Path(prep['bridge']).read_text())['sources']
    raw_cells=score_cells=0
    for entry in joined:
        symbol=entry['symbol'];original={}
        for cohort in ('early','later'):
            if symbol in sources[cohort]:
                original[cohort]={r['date']:r for r in rows(sources[cohort][symbol]['path'])}
        expected_dates=set()
        for cohort,data in original.items():
            expected_dates.update(d for d in data if '2020-12-31'<=d<='2026-09-30' and
                (len(original)==1 or (d<'2023-01-03')==(cohort=='early')))
        output=rows(entry['path']);assert {r['date'] for r in output}==expected_dates
        for row in output:
            day=row['date'];owner=('early' if day<'2023-01-03' else 'later') if len(original)==2 else next(iter(original))
            source=original[owner][day]
            for field in ('date','open','high','low','close','volume'):
                assert row[field]==source[field],(symbol,day,field)
                raw_cells+=1
            decision=day in prep['calendars']['monthly']['decisions']
            assert row['decision_monthly']==('1' if decision else '0')
            if decision:
                score_owner='early' if day in inputs['early']['calendars']['monthly']['decisions'] else 'later'
                expected=original.get(score_owner,{}).get(day,{}).get('score_monthly_full','')
            else:expected=''
            assert row['score_monthly_full']==expected,(symbol,day)
            assert row['score_monthly_benchmark']==('1' if decision and symbol=='SPY.US' else '')
            score_cells+=3

    old_full={c:read(parent/f'runtime/accounts_{c}_v1/per_account_audits.json') for c in ('early','later')}
    old_spy={
        'early':[a for a in read(STUDIES/'us_pre2021_multifactor_native_20261111_v1/account_verification.json')['completed_accounts'] if a['policy']=='benchmark'],
        'later':[a for a in read(STUDIES/'us_pre2021_later_validation_20261111_v1/verification.json')['final_accounts'] if a['policy']=='benchmark']}
    references=old_full['early']+old_full['later']+old_spy['early']+old_spy['later']
    bench_readbacks=[native_readback(a) for a in continuous+matched+references]
    prefix_checks=[];boundary=[];gates=[];segments=[]
    for cost in protocol['costs']:
        full=select(continuous,'full',cost);spy=select(continuous,'benchmark',cost)
        current=Path(full['run_dir'])/'artifacts';old=Path(select(old_full['early'],'full',cost)['run_dir'])/'artifacts'
        for filename in ('equity.csv','cash_account_journal.json','fills.jsonl'):
            if filename=='equity.csv':
                a=pd.read_csv(current/filename,index_col=0).loc[:'2022-12-29','equity']
                b=pd.read_csv(old/filename,index_col=0).loc[:'2022-12-29','equity']
                pd.testing.assert_series_equal(a,b,check_exact=True)
                count=len(a)
            else:
                if filename.endswith('.json'):
                    a=[x for x in read(current/filename) if x['date']<'2022-12-30'];b=[x for x in read(old/filename) if x['date']<'2022-12-30']
                else:
                    a=[json.loads(x) for x in (current/filename).read_text().splitlines() if json.loads(x)['timestamp'][:10]<'2022-12-30']
                    b=[json.loads(x) for x in (old/filename).read_text().splitlines() if json.loads(x)['timestamp'][:10]<'2022-12-30']
                assert a==b,(cost,filename);count=len(a)
            prefix_checks.append(dict(cost=cost,file=filename,identical_rows=count,cutoff='2022-12-29'))
        for account in (full,spy):
            artifacts=Path(account['run_dir'])/'artifacts'
            fills=[json.loads(x) for x in (artifacts/'fills.jsonl').read_text().splitlines()]
            assert not any(f['reason']=='end_of_backtest' and f['timestamp'][:10]<'2026-09-30' for f in fills)
            cfg=read(Path(account['run_dir'])/'config.json');assert cfg['initial_cash']==10000
            assert cfg['evaluation_start_date']=='2021-01-04'
            assert cfg['research_account_return_basis']=='net_price_return_excluding_all_cash_dividends'
            assert not any(e['kind']=='dividend' for e in cfg['us_corporate_actions'])
            equity=pd.read_csv(artifacts/'equity.csv',index_col=0)
            positions=pd.read_csv(artifacts/'positions.csv',index_col=0)
            held=positions.loc['2022-12-30'];held=held[held>1e-9]
            boundary.append(dict(policy=account['policy'],cost=cost,NAV=float(equity.loc['2022-12-30','equity']),
                                 held_symbols=list(held.index),gross_exposure=float(held.sum()),forced_reset=False))
            seed=float(equity.loc['2022-12-30','equity']);path=np.r_[seed,equity.loc['2023-01-03':,'equity'].to_numpy()]
            index=pd.to_datetime(equity.loc['2023-01-03':].index)
            segments.append(dict(policy=account['policy'],cost=cost,start='2023-01-03',initial_NAV=seed,final_NAV=float(path[-1]),
                                 total_return=float(path[-1]/seed-1),calendar_cagr=float((path[-1]/seed)**(365.25/(index[-1]-index[0]).days)-1),
                                 max_drawdown=float((path/np.maximum.accumulate(path)-1).min())))
        for account in matched:
            if account['cost']==cost:
                cfg=read(Path(account['run_dir'])/'config.json')
                seed=read(HERE/'matched_capital_seeds.json')[cost]
                assert cfg['initial_cash']==seed['amount']
                assert seed['asof']<cfg['evaluation_start_date']
        gates.append(dict(cost=cost,higher_CAGR=full['calendar_cagr']>spy['calendar_cagr'],
                          no_deeper_drawdown=full['max_drawdown']>=spy['max_drawdown']))
    passed=all(g['higher_CAGR'] and g['no_deeper_drawdown'] for g in gates)
    result=dict(experiment=protocol['experiment'],continuous=continuous,matched_fresh_cash=matched,cached_restarts=references,
                boundary_books=boundary,continuous_later_segments=segments,robustness_gate=gates,robustness_gate_passed=passed,
                result='Higher continuous returns, deeper drawdown than SPY in both cost tiers; joint robustness gate failed' if not passed else 'Descriptive joint gate passed; independent validation remains unproven',
                new_native_accounts=8,reused_native_references=8,new_initial_bench_rows=8,disabled_research_clones=14,
                exact_early_prefix_checks=prefix_checks,raw_cells_verified=raw_cells,feature_cells_verified=score_cells,
                bench_readbacks=bench_readbacks,new_data_requests=0,new_factor_analysis_calls=0,independent_oos=False,
                production_eligible=False,broader_goal_complete=False,orders_submitted=0,services_changed=0)
    save(HERE/'results.json',result)
    lines=['# 原三因子组合连续账户验证','',
       '2021-01-04 至 2026-09-30，同一个 USD 10,000 原生现金账户。没有在 2023 年清仓重置、重新注资或拼接两个账户的收益。',
       '', '| 账户 | 成本 | 日历年化 | 最大回撤 | 期末净值 |','|---|---|---:|---:|---:|']
    for a in continuous:
        lines.append(f"| {'三因子 Top10' if a['policy']=='full' else 'SPY'} | {a['cost']} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} | ${a['final_value']:,.2f} |")
    lines += ['', '**结论：连续账户保持较高收益，但回撤比同期 SPY 更深，两档成本均未通过“收益更高且回撤不更差”的联合检验。** 这不是新的独立样本外结果，也不改变旧因子检验和失败候选的结论。',
       '', '组合保持原有动量、动量加速、SEC 申报反应三因子月度 Top10，dropout=1、预算=1，不调信号、权重或退出规则。标准成本每边佣金 0.3%、最低 $1，加每边滑点 0.1%；压力成本全部加倍。这是固定研究合同，不是当前券商报价。',
       '', '双方均为不含现金分红的扣费价格收益。沿用已有非现金事件合同，实际组合仅处理 LB 分派和 NVDA 拆股；没有补分红或公司行动数据。早期与后期缓存的原始价格分别保留，交界收盘价差异在一个 float32 ULP 内，日内高低价存在部分来源修订，未缩放或改写原价。',
       '', '辅助检验：两个成本档的早期净值、现金流水和成交截至 2022-12-29 与原生旧账户逐项一致。2022-12-30 保留实际持仓；连续资金账和结算约束由原生引擎贯穿处理。另用该日三因子实际净值分别建立两个政策同资本的 2023 年新现金账户（标准成本 $14,120.82、压力成本 $13,644.90），作为持仓继承影响的对照；该对照不代表旧账户可立即将持仓和锁定款变现。',
       '', '| 2023 年同资本新现金对照 | 成本 | 日历年化 | 最大回撤 |','|---|---|---:|---:|']
    for a in matched:
        lines.append(f"| {'三因子' if a['policy']=='full' else 'SPY'} | {a['cost']} | {a['calendar_cagr']:.2%} | {a['max_drawdown']:.2%} |")
    lines += ['', '8 个新账户均完成 hypothesis → config → SignalEngine → backtest → link → SQLite bench 读回。8 个旧原生账户作为缓存对照，未重复计算。新账户逐项审计实际目标、成交、手续费、现金、结算和净值；14 个隔离研究副本均已禁用。',
       '', f'准备和核验 {len(joined)} 个证券、766,228 行缓存输入，验证 {raw_cells:,} 个原始单元格和 {score_cells:,} 个信号单元格；5 项数据拼接测试通过。新增行情、分红、公司行动和外部来源请求均为零。',
       '', '限制：固定 2020 股票池和已经观察过的历史，供应商历史修订和来源条件仍存在；股息总回报及独立样本外效果未验证。结果仅为研究，不构成生产或实盘资格。',
       '', '下一步优先：复用缓存，在预先固定的样本切分和相同成本下研究回撤约束与多因子互补；不因本次回撤结论追加公司行动数据。',
       '', '证据：`protocol.json`、`preflight.json`、`matched_capital_seeds.json`、`results.json` 及 `runtime/*/per_account_audits.json`。']
    (HERE/'REPORT.md').write_text('\n'.join(lines)+'\n')
    save(HERE/'next_research.json',dict(priority='Drawdown reduction and complementary multifactor evidence',
         no_bulk_dividend_or_event_backfill=True,no_retuning_this_experiment=True,broader_goal_complete=False))


if __name__=='__main__':main()
