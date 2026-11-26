"""Inspect actual funded books and execution interactions; no external simulator."""
from pathlib import Path
import importlib.util
import sqlite3,json
import numpy as np
import pandas as pd
from common import HERE,read,save,sha

FINANCIAL=['equity.csv','fills.jsonl','trades.csv','positions.csv','target_positions.csv','cash_account_journal.json','corporate_action_journal.json','metrics.csv']


def main():
    p=read(HERE/'protocol.json');assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    spec=importlib.util.spec_from_file_location('account_audit',HERE/'audit_cash.py');owner=importlib.util.module_from_spec(spec);spec.loader.exec_module(owner)
    accounts=[];failures=[];parity=[];freshness=[];benchmarks={};comparisons=[];pairs=[];interaction=[]
    for cohort,rules in p['cohorts'].items():
        folder=HERE/'runtime'/f'accounts_{cohort}_v1';rows=read(folder/'accounts.json');audits=read(folder/'per_account_audits.json');assert len(rows)==8
        assert read(folder/'completion.json')['attempts']==8
        prepared=read(HERE/'runtime'/f'inputs_{cohort}/prepared.json')['markets']['US']
        prior=read(p['inputs'][cohort+'_accounts']['path'])
        parent=read(p['inputs']['parent_protocol']['path'])
        source_parent=read(parent['inputs']['parent_protocol']['path'])
        original=read(source_parent['inputs'][cohort+'_accounts']['path'])
        # Original input verification files carry both the full and independent
        # SPY accounts. They are reused references, not newly counted benches.
        original_rows=original['completed_accounts' if cohort=='early' else 'final_accounts']
        benchmarks[cohort]=[a for a in original_rows if a['policy']=='benchmark']
        assert len(benchmarks[cohort])==2
        with sqlite3.connect((folder/'strategy_store.db').as_uri()+'?mode=ro',uri=True) as db:
            db.row_factory=sqlite3.Row
            assert db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]==len(audits)
            for row in rows:
                if row['status']!='ok':
                    audited=owner.audit_account(row,prepared,dict(p,markets={'US':dict(rules,**p['policy_overrides'][row['policy']])}),db)
                    assert not audited['complete'] and audited['return_evidence']=='UNKNOWN' and row['bench_rows']==0
                    failures.append(audited)
        # Rank diagnostics use the fixed original decision panel, independent of
        # actual holdings; observation is D+5 for every arm, including retry-off.
        import yaml
        sources=yaml.safe_load(Path(prepared['bridge']).read_text())['sources']
        cal=prepared['calendars']['monthly'];decisions=pd.DatetimeIndex(cal['decisions']);scores={}
        for s in sources:
            table=pd.read_csv(s['path'],index_col=0,parse_dates=True,float_precision='round_trip')
            scores[s['symbol']]=table['score_monthly_full'].reindex(decisions)
        for a in audits:
            assert a['complete'] and a['status']=='ok'
            run=Path(a['run_dir']);art=run/'artifacts';cfg=read(run/'config.json')
            assert cfg['cash_rebalance_retry_sessions']==p['policy_overrides'][a['policy']]['retry_sessions']
            assert read(run/'state.json')['status']=='success' and len(read(run/'bench_readback.json'))==1
            if a['policy']=='drop1_retry0':
                b=next(x for x in prior if x['cost']==a['cost']);before=Path(b['run_dir'])/'artifacts'
                for name in FINANCIAL:assert sha(art/name)==sha(before/name),(a['key'],name)
                parity.append(dict(key=a['key'],prior_run=b['run_dir'],exact_financial_files=FINANCIAL))
            pos=pd.read_csv(art/'positions.csv',index_col=0,parse_dates=True);assert float(pos.iloc[-1].abs().max())<1e-10
            records=[]
            selection=read(run/'independent_selection_audit.json')
            for select,decision,execution in zip(selection,cal['decisions'],cal['executions'],strict=True):
                values={s:series.loc[pd.Timestamp(decision)] for s,series in scores.items() if pd.notna(series.loc[pd.Timestamp(decision)])}
                ordered=sorted(values,key=lambda s:(-values[s],s));rank={s:i+1 for i,s in enumerate(ordered)};top=set(ordered[:10])
                if a['policy'].startswith('drop10'):assert set(select['selected'])==top
                observed=pos.index[min(pos.index.get_loc(pd.Timestamp(execution))+5,len(pos)-1)]
                weights=pos.loc[observed];gross=float(weights.sum());known=[s for s in weights.index if s in rank]
                records.append(dict(decision=decision,execution=execution,common_observation=str(observed.date()),target_fresh_top10_count=len(set(select['selected'])&top),funded_fresh_top10_NAV_weight=float(weights.reindex(sorted(top)).fillna(0).sum()),funded_gross_NAV_weight=gross,funded_unknown_rank_NAV_weight=float(weights.drop(labels=known).sum()),gross_weighted_original_rank=float(sum(weights[s]*rank[s] for s in known)/weights.reindex(known).sum()) if weights.reindex(known).sum()>0 else None))
            save(run/'score_freshness_diagnostics.json',records)
            freshness.append(dict(key=a['key'],target_top10_count_mean=float(np.mean([x['target_fresh_top10_count'] for x in records])),funded_top10_NAV_weight_D5_mean=float(np.mean([x['funded_fresh_top10_NAV_weight'] for x in records])),funded_gross_NAV_weight_D5_mean=float(np.mean([x['funded_gross_NAV_weight'] for x in records])),gross_weighted_original_rank_D5_mean=float(np.mean([x['gross_weighted_original_rank'] for x in records if x['gross_weighted_original_rank'] is not None])),funded_unknown_rank_NAV_weight_D5_mean=float(np.mean([x['funded_unknown_rank_NAV_weight'] for x in records]))))
            accounts.append(a)
        cases={(a['policy'],a['cost']):a for a in audits}
        def compare(candidate,control,cost):
            a=cases.get((candidate,cost));b=cases.get((control,cost))
            if a is None or b is None:return dict(cohort=cohort,candidate=candidate,control=control,cost=cost,complete=False,passed=None,return_evidence='UNKNOWN')
            return dict(cohort=cohort,candidate=candidate,control=control,cost=cost,complete=True,CAGR_delta=a['calendar_cagr']-b['calendar_cagr'],drawdown_delta=a['max_drawdown']-b['max_drawdown'],passed=a['calendar_cagr']>b['calendar_cagr'] and a['max_drawdown']>=b['max_drawdown'])
        for candidate in p['economic']['candidates']:
            for cost in p['costs']:comparisons.append(compare(candidate,'drop1_retry0',cost))
        for cost in p['costs']:
            for candidate,control in [('drop1_retry5','drop1_retry0'),('drop10_retry5','drop10_retry0'),('drop10_retry0','drop1_retry0'),('drop10_retry5','drop1_retry5')]:pairs.append(compare(candidate,control,cost))
            if all((policy,cost) in cases for policy in p['policies']):
                # Difference-in-differences of complete realized native log
                # growth, descriptive only; never a synthesized book or CAGR.
                g={policy:np.log(cases[policy,cost]['final_value']/10000) for policy in p['policies']}
                interaction.append(dict(cohort=cohort,cost=cost,log_growth_interaction=g['drop10_retry5']-g['drop10_retry0']-g['drop1_retry5']+g['drop1_retry0'],descriptive_not_account=True))
    gates={c:all(x.get('complete') and x.get('passed') for x in comparisons if x['candidate']==c) for c in p['economic']['candidates']}
    save(HERE/'results.json',dict(native_attempts=16,actual_successful_native_accounts=len(accounts),actual_initial_bench_rows=len(accounts),failed_unknown_accounts=failures,accounts=accounts,baseline_parity=parity,score_freshness=freshness,comparisons=comparisons,within_factorial_pairs=pairs,log_growth_interaction=interaction,candidate_execution_gate=gates,benchmarks=benchmarks,unchanged_factor_predictive_failures_retained=True,new_factor_diagnostics=0,reused_phase_native_factor_receipts=120,new_market_requests=0,new_dividend_requests=0,new_event_requests=0,independent_oos=False,production_eligible=False,broader_goal_complete=False))
    print('EVALUATED',len(accounts),'native benches;',len(failures),'UNKNOWN failures;4 controls expected;execution gates',gates)
    for a in accounts:print(a['key'],f"CAGR {a['calendar_cagr']:.4%} DD {a['max_drawdown']:.4%}")

if __name__=='__main__':main()
