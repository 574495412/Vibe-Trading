"""Freeze execution completion using existing source receipts; no new data capture."""
from pathlib import Path
from datetime import datetime,timezone
import copy,shutil
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
OLD=HERE.parent/'bensdorp_mrl_native_20261113_v1'
COMPLETION=HERE.parent/'pairwise_para_completion_native_20261115_v2'

def main():
    assert not (HERE/'protocol.json').exists()
    assert shutil.disk_usage(HERE).free > 300*1024**2
    pre=read(HERE/'execution_prestate.json');old=read(OLD/'protocol.json')
    assert sha(OLD/'protocol.json')==pre['original_protocol_sha256']
    assert sha(OLD/'runtime/inputs_recent/prepared.json')==pre['unchanged_source_input_prepared_sha256']
    assert sha(OLD/'mrl_signal_engine.py')==sha(HERE/'mrl_signal_engine.py')==pre['unchanged_strategy_sha256']
    assert sha(COMPLETION/'protocol.json')==pre['source_completion_protocol_sha256']
    manifest=read(OLD/'evidence_manifest.json')
    for f,digest in manifest['files'].items():assert sha(OLD/f)==digest,f
    prep=read(OLD/'runtime/inputs_recent/prepared.json');source=prep['markets']['US']
    for p,digest in source['input_hashes'].items():assert sha(p)==digest,p
    bridge=yaml.safe_load(Path(source['bridge']).read_text())
    assert len(bridge['sources'])==503
    base=read(source['base_config']);assert len(base['codes'])==503
    replacement=read(COMPLETION/'protocol.json')['replacement_action']
    for key in ['source','stock_entitlement_source','completion_source','availability_source','stock_consideration_basis_source']:
        assert Path(replacement[key]).exists()
    runtime=HERE/'runtime';runtime.mkdir(exist_ok=False)
    original=copy.deepcopy(base)
    expanded=copy.deepcopy(base);expanded['codes'].append('PSKY.US')
    events=[e for e in expanded['us_corporate_actions'] if e['symbol']=='PARA.US'];assert len(events)==1 and events[0]['kind']=='unsupported'
    expanded['us_corporate_actions']=[replacement if e==events[0] else e for e in expanded['us_corporate_actions']]
    save(runtime/'original_config.json',original);save(runtime/'expanded_config.json',expanded)
    # The already admitted two bars, reindexed only to the original MRL schema.
    child=pd.read_csv(COMPLETION/'runtime/PSKY.US.csv',index_col=0,parse_dates=True)
    template=pd.read_csv(bridge['sources'][0]['path'],index_col=0,nrows=0)
    assert list(child.index.strftime('%Y-%m-%d'))==['2025-08-07','2025-08-08']
    for c in template.columns:
        if c not in child:child[c]=0. if c=='mrl_candidate' or c.startswith('decision_') else float('nan')
    child=child.reindex(columns=template.columns);child['mrl_candidate']=0.
    child.to_csv(runtime/'PSKY.US.csv')
    expanded_bridge=copy.deepcopy(bridge);entry=copy.deepcopy(bridge['sources'][0]);entry.update(symbol='PSKY.US',path=str(runtime/'PSKY.US.csv'));expanded_bridge['sources'].append(entry)
    (runtime/'data_bridge.yaml').write_text(yaml.safe_dump(expanded_bridge,sort_keys=False))
    assert child[[c for c in child if c.startswith('score_')]].isna().all().all()
    assert child[['mrl_rsi3','mrl_limit','mrl_stop','mrl_target']].isna().all().all()
    from backtest.engines.global_equity import GlobalEquityEngine
    GlobalEquityEngine(dict(expanded,position_adjustment='hold',rebalance_mask=None,us_cash_day_orders=True,us_cash_day_successor_retirement=True),market='us')
    protocol=copy.deepcopy(old)
    protocol.update(version=HERE.name,frozen_at=datetime.now(timezone.utc).isoformat(),before_new_MRL_native_account_outcomes=True,
       purpose='Same source MRL execution completion using existing admitted PARA successor,no new strategy or data',prior_study=str(OLD),
       prior_manifest_sha256=sha(OLD/'evidence_manifest.json'),execution_prestate_sha256=sha(HERE/'execution_prestate.json'),
       replacement_action=replacement,execution_only_child='504th ticker is two-session execution-only successor;no alpha/selection expansion',
       default_off_extension='us_cash_day_successor_retirement;only close/nonunit/cash/day hold;related orderscancelled,sourcecampaignretired,engineownedsale nextopen',
       original14financial_files_exact=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact'],
       disk_floor_bytes=300*1024**2,new_network_requests=0)
    protocol['policies']={'baseline':old['policies']['baseline'],'expanded_baseline':'Exact baseline with 504th execution-only child;no new eligible alpha','mrl_source':old['policies']['mrl_source']}
    protocol['cohorts']['recent']['policies']=list(protocol['policies'])
    protocol['limitations'] += read(COMPLETION/'protocol.json')['limits']
    protocol['limitations'] += ['Automatic equalweighted reference columns differ for504tickers;compare accountNAV not active/reference returns','First failed/UNKNOWN MRL study preserved;this completion is a separate experiment']
    save(HERE/'protocol.json',protocol)
    pdir=runtime/'inputs_recent';pdir.mkdir()
    source=copy.deepcopy(source);source.update(base_config=str(runtime/'original_config.json'),base_config_sha256=sha(runtime/'original_config.json'),score_policy='baseline')
    expanded_p=dict(bridge=str(runtime/'data_bridge.yaml'),bridge_sha256=sha(runtime/'data_bridge.yaml'),base_config=str(runtime/'expanded_config.json'),base_config_sha256=sha(runtime/'expanded_config.json'))
    expanded_p['input_hashes']={**source['input_hashes'],str(runtime/'PSKY.US.csv'):sha(runtime/'PSKY.US.csv')}
    original_accounts=read(OLD/'runtime/accounts_v1/accounts.json')
    baseline={r['cost']:r['run_dir'] for r in original_accounts if r['policy']=='baseline'}
    save(HERE/'reference_accounts.json',dict(original_accounts=original_accounts,baseline_runs=baseline))
    prepared=dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes={str(OLD/'runtime/inputs_recent/prepared.json'):sha(OLD/'runtime/inputs_recent/prepared.json'),str(HERE/'mrl_signal_engine.py'):sha(HERE/'mrl_signal_engine.py')},markets={'US':source},expanded=expanded_p)
    save(pdir/'prepared.json',prepared);save(pdir/'protocol.json',protocol)
    owners=[ROOT/'agent/backtest/engines'/n for n in ['base.py','global_equity.py','us_cash_account.py','cash_day_orders.py','stock_successor.py']]
    owners += [ROOT/'agent/src/tools'/n for n in ['backtest_tool.py','autopilot_tool.py','hypothesis_tool.py','sdm_register_tool.py']]
    owners += [ROOT/'agent/backtest/loaders/local_loader.py',ROOT/'agent/tests/test_cash_day_successor.py']
    owners += list(HERE.glob('*.py'))
    inputs=[HERE/'protocol.json',HERE/'execution_prestate.json',HERE/'tests_v5.log',pdir/'prepared.json',pdir/'protocol.json',runtime/'original_config.json',runtime/'expanded_config.json',runtime/'data_bridge.yaml',runtime/'PSKY.US.csv']
    inputs += [Path(x)for x in source['input_hashes']] + [Path(source['bridge']),Path(source['budget_path'])]
    inputs += [Path(replacement[x])for x in ['source','completion_source']]
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_funded_accounts=True,owner_hashes={str(p):sha(p)for p in owners},input_hashes={str(p):sha(p)for p in inputs}))
    save(HERE/'input_verification.json',dict(old_study_all_files_verified=len(manifest['files']),original_csv_sources_unchanged=503,new_quote_bars=0,new_network_requests=0,reused_child_quote_rows=2,unchanged_MRL_signal_sha256=sha(HERE/'mrl_signal_engine.py'),planned_accounts=6))
    print('EXECUTION_COMPLETION_FROZEN',len(manifest['files']),503,2,flush=True)

if __name__=='__main__':main()
