"""Freeze an execution-only completion of the already frozen pairwise study."""
from pathlib import Path
from datetime import datetime, timezone
import ast, copy, hashlib, json, shutil
import numpy as np
import pandas as pd
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = HERE.parent/'pairwise_rank_strategy_native_20261115_v1'
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x): Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'protocol.json').exists()
    assert not (HERE/'native_results.json').exists()
    assert shutil.disk_usage(HERE).free > 1024**3
    previous = read(PRIOR/'protocol.json')
    manifest = read(PRIOR/'evidence_manifest.json')
    for name,digest in manifest['files'].items(): assert sha(PRIOR/name)==digest, name
    base = read(Path(previous['baseline_runs']['standard'])/'config.json')
    source = yaml.safe_load((PRIOR/'runtime/data_bridge.yaml').read_text())
    assert len(source['sources'])==len(base['codes'])==503
    assert 'PSKY.US' not in base['codes']
    old = [e for e in base['us_corporate_actions'] if e['symbol']=='PARA.US']
    assert len(old)==1 and old[0]['kind']=='unsupported' and old[0]['date']=='2025-08-07'
    terms = HERE.parent/'broad_security_lifecycle_20261105_v1/legal_text/0000813828__0001193125-25-175027.txt'
    text = terms.read_text()
    assert 'neither a cash or stock election was made' in text
    assert 'one (1) New Paramount Class B Share' in text
    publisher = HERE/'references/publisher_completion.txt'
    assert 'Aug 07, 2025, 08:48 ET' in publisher.read_text()
    action = dict(symbol='PARA.US',child='PSKY.US',kind='merger',date='2025-08-07',legal_date='2025-08-07',
        last_trade_date='2025-08-06',amount=0.,ratio=1.,source=str(terms),stock_entitlement_source=str(terms),
        completion_source=str(publisher),stock_entitlement_id='PARA_ClassB_nonelection_PSKY_20250807',
        us_sourced_stock_successor_contract=True,old_issuer_cik='0000813828',new_issuer_cik='0002041610',
        old_share_class='Class B common stock',new_share_class='Class B common stock',
        old_security_type='common_stock',new_security_type='common_stock',quote_currency='USD',
        completion_confirmed=True,completion_published_at='2025-08-07T12:48:00Z',
        completion_available_at='2025-08-07T13:48:00Z',availability_source=str(publisher),
        availability_model='Publisher explicit Eastern timestamp plus original one-hour buffer',
        broker_delivery_certified=False,stock_delivery_model='effective_session_then_native_liquidation',
        successor_processing_phase='close',stock_consideration_basis='non_election_default_1to1',
        stock_consideration_basis_source=str(terms))
    from backtest.engines.global_equity import GlobalEquityEngine
    cfg = copy.deepcopy(base); cfg['codes'].append('PSKY.US')
    cfg['us_corporate_actions']=[action if e==old[0] else e for e in cfg['us_corporate_actions']]
    GlobalEquityEngine(cfg,market='us')
    out=HERE/'runtime';out.mkdir(exist_ok=False)
    from backtest.loaders.yahoo_client import _parse_chart
    from backtest.loaders.yahoo_loader import _rows_to_frame
    payload=read(HERE/'references/SKYD_historical_PSKY_chart.json')
    rows,currency=_parse_chart(payload,'SKYD',price_basis='provider_quote')
    assert currency=='USD' and len(rows)==2
    frame=_rows_to_frame(rows,'2025-08-07','2025-08-08','1D')
    assert [str(d.date())for d in frame.index]==['2025-08-07','2025-08-08']
    template=pd.read_csv(source['sources'][0]['path'],nrows=0,index_col=0)
    frame.index.name='date'
    for column in template.columns:
        if column not in frame: frame[column]=0. if column.startswith('decision_') else np.nan
    frame=frame.reindex(columns=template.columns)
    child=out/'PSKY.US.csv';frame.to_csv(child)
    expanded=copy.deepcopy(source); entry=copy.deepcopy(source['sources'][0])
    entry.update(symbol='PSKY.US',path=str(child));expanded['sources'].append(entry)
    bridge=out/'data_bridge.yaml';bridge.write_text(yaml.safe_dump(expanded,sort_keys=False))
    from backtest.loaders.local_loader import DataLoader
    loaded=DataLoader(config_path=bridge).fetch(['PSKY.US'],'2023-03-31','2026-09-30',interval='1D')
    assert len(loaded['PSKY.US'])==2
    assert loaded['PSKY.US']['score_monthly_pairwise'].isna().all()
    assert (loaded['PSKY.US']['decision_monthly']==0).all()
    p=dict(frozen_at=datetime.now(timezone.utc).isoformat(),head=previous['head'],
        source_url=previous['source_url'],prior_study=str(PRIOR),prior_manifest_sha256=sha(PRIOR/'evidence_manifest.json'),
        purpose='Complete two frozen UNKNOWN strategy paths through native execution extension;no model change',
        baseline_runs=previous['baseline_runs'],original_financial_hashes=previous['original_financial_hashes'],
        monthly=previous['monthly'],costs=previous['costs'],
        policies=dict(control='Exact original503 baseline control',expanded_control='504execution-only interface control;no new eligible alpha',ranker='Exact previously frozen pairwise SignalEngine/model/scores'),
        rule=previous['rule'],no_rescue=previous['no_rescue'],
        original_bridge=str(PRIOR/'runtime/data_bridge.yaml'),expanded_bridge=str(bridge),replacement_action=action,
        model_and_factors='Reused selected trial2 and frozen42month scores;0new fits,0new FA,0new Registry definitions',
        acceptance=dict(calendar_cagr_min=.5,max_drawdown_floor=-.25,full_NAV_sessions=877,independent_OOS=False),
        execution_only='Child only2 observed sessions,all alpha fields unknown,decision flags0;new symbol not stock-universe expansion',
        quote_identity=dict(historical='PSKY.US',provider_current_query='SKYD',
            identity_source='https://www.sec.gov/Archives/edgar/data/2041610/000110465926113913/tm2626659d7_8k.htm',
            identity_date='2026-10-06',after_cutoff=True,role='Lookup alias only;never historical signal/entitlement',
            historical_firstseen_certified=False,provider_quote_units_certified_by_independent_feed=False),
        limits=['Retrospective modeled stock delivery is not broker custody confirmation',
            'Current provider quote history,not a certified historical vintage;after-cutoff alias only resolves lookup',
            'Fixed pool/window already repeatedly observed;not independent out-of-sample',
            'Previous two failures and all frozen financial/source failures remain sealed'],
        new_factor_analysis_calls=0,new_Registry_definitions=0,orders=0,services_changed=False,goal_complete=False)
    save(HERE/'protocol.json',p)
    save(HERE/'input_verification.json',dict(old_sources_unchanged=503,old_source_sha256={s['path']:sha(s['path'])for s in source['sources']},
        added_source=str(child),added_sha256=sha(child),native_child_rows=2,child_alpha_fields_unknown=True,
        prior_seal_all_files_verified=len(manifest['files'])))
    owners=[ROOT/'agent/backtest/engines'/n for n in ['base.py','global_equity.py','us_cash_account.py','stock_successor.py']]
    owners += [ROOT/'agent/backtest/loaders'/n for n in ['local_loader.py','yahoo_client.py','yahoo_loader.py']]
    owners += [ROOT/'agent/src/tools'/n for n in ['backtest_tool.py','autopilot_tool.py','hypothesis_tool.py','sdm_register_tool.py']]
    owners += [ROOT/'agent/tests/test_stock_successor_close.py']
    owners += [ROOT/'agent/backtest/engines/stock_successor.md', ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']
    owners += [HERE/n for n in ['prepare.py','run_native.py','audit_cash.py','target_audit.py','verify.py']]
    inputs=[HERE/'protocol.json',HERE/'input_verification.json',HERE/'tests_v2.log',terms,
        HERE/'references/publisher_completion.html',publisher,HERE/'references/SKYD_historical_PSKY_chart.json',
        HERE/'quote_alias_source_receipt.json',PRIOR/'runtime/scores.csv',PRIOR/'evidence_manifest.json',bridge,child]
    inputs += [Path(s['path'])for s in source['sources']]
    for run in previous['baseline_runs'].values(): inputs.extend([Path(run)/'config.json',Path(run)/'code/signal_engine.py'])
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_funded_accounts=True,
        owner_hashes={str(f):sha(f)for f in owners},input_hashes={str(f):sha(f)for f in inputs}))
    print('PARA_EXECUTION_COMPLETION_FROZEN',len(manifest['files']),503,2,flush=True)

if __name__=='__main__': main()
