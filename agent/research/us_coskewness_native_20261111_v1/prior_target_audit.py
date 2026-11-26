"""Apply the newly supplied target to a pinned old native-account inventory.

Retrospective filtering is explicitly labelled. Recompute only actual equity
metrics, never new targets, fills or counterfactual dividends.
"""
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from common import HERE,STUDIES,read,save,sha


def main():
    path=STUDIES/'equity_frontier_audit_20261111_v1/results.json'
    inventory=read(path)
    matches=[a for a in inventory['accounts'] if a['calendar_cagr']>=.25 and a['max_drawdown']>=-.25]
    # Each economic path once. Prefer the retained zero-claim reference if it
    # shares a path with a gross-claim reference. This is not performance tuning.
    unique={}
    for a in sorted(matches,key=lambda a:(a['claim']!='zero',a['study'],a['key'])):
        unique.setdefault(a['financial_signature'],a)
    verified=[]
    for a in unique.values():
        run=Path(a['run_dir']);cfg=read(run/'config.json');assert read(run/'state.json')['status']=='success'
        assert sha(a['source_report'])==a['source_report_sha256']
        for file,h in a['financial_sha256'].items():assert sha(run/'artifacts'/file)==h
        with sqlite3.connect(Path(a['database']).as_uri()+'?mode=ro',uri=True) as db:
            bench=db.execute('SELECT run_dir,max_drawdown FROM bench_history WHERE artifact_id=?',(a['artifact_id'],)).fetchall()
            assert len(bench)==1 and bench[0][0]==str(run) and abs(bench[0][1]-a['max_drawdown'])<2e-6
        equity=pd.read_csv(run/'artifacts/equity.csv',index_col=0,parse_dates=True)
        values=np.r_[cfg['initial_cash'],equity.equity.to_numpy()]
        cagr=float((values[-1]/values[0])**(365.25/(equity.index[-1]-equity.index[0]).days)-1)
        drawdown=float((values/np.maximum.accumulate(values)-1).min())
        assert abs(cagr-a['calendar_cagr'])<2e-12 and abs(drawdown-a['max_drawdown'])<2e-12
        assert cagr>=.25 and drawdown>=-.25
        actions=read(run/'artifacts/corporate_action_journal.json')
        dividends=[e for e in actions if e['kind']=='dividend' and e.get('held_size',0)>0]
        verified.append(dict(study=a['study'],policy=a['policy'],key=a['key'],market=a['market'],capital=cfg['initial_cash'],
            start=a['start'],end=a['end'],cost=a['cost'],claim=a['claim'],run_dir=str(run),artifact_id=a['artifact_id'],
            calendar_cagr=cagr,max_drawdown=drawdown,retrospective_preformation=a['retrospective_preformation_US'],
            cash_dividend_journal_entries=len(dividends),return_basis=cfg.get('research_account_return_basis','legacy_unspecified'),
            comparable_to_current2021_2026_no_dividend_book=False,
            scope='Previously observed historical account,not a new or independent validation',production_eligible=False))
    save(HERE/'prior_25_25_audit.json',dict(source_inventory=str(path),source_sha256=sha(path),
        audited_inventory_scope='20 studies and407 native accounts from the existing frontier audit only;not all project experiments',
        new_user_target={'calendar_cagr_gte':.25,'max_drawdown_gte':-.25},raw_matching_references=len(matches),unique_matching_financial_paths=len(verified),
        verified_accounts=verified,post_result_target_filter=True,not_a_global_winner_ranking=True,
        preformation_tainted_paths=sum(a['retrospective_preformation'] for a in verified),
        independently_recomputed_actual_equity=True,actual_SQLite_bench_readback=True,new_data_requests=0,
        current_primary_contract_qualified=False,broader_goal_complete=False))
    print('PRIOR_TARGET_AUDIT',len(matches),'matching references;',len(verified),'actual paths;',sum(a['retrospective_preformation'] for a in verified),'preformation-tainted')


if __name__=='__main__':main()
