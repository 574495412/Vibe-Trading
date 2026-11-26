"""Owning native admission and budget input preparation; no account returns."""
from copy import deepcopy
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from common import HERE,ROOT,read,save,sha
from backtest.loaders.fomc_nli import admit_policy_classifications,monthly_policy_states


def main():
    protocol=read(HERE/'protocol.json')
    assert read(HERE/'semantic_preflight.json')['passed']
    complete=read(HERE/'inference_complete.json')
    assert sha(HERE/'runtime/classifications.json')==complete['classifications_sha256']
    assert sha(HERE/'runtime/documents.json')==complete['source_sha256']
    for frozen in ['inference_freeze.json','implementation_freeze.json']:
        for path,digest in read(HERE/frozen)['files'].items():assert sha(path)==digest,path
    for path,digest in protocol['inputs'].items():assert sha(path)==digest,path
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False)
    docs=read(HERE/'runtime/documents.json')
    events=admit_policy_classifications(pd.DataFrame(docs),read(HERE/'runtime/classifications.json'))
    events.to_csv(out/'statement_stances.csv',index=False)
    item=deepcopy(read(protocol['parent_prepared'])['markets']['US'])
    for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
    for path,hashfield in [('bridge','bridge_sha256'),('base_config','base_config_sha256'),('budget_path','budget_sha256')]:assert sha(item[path])==item[hashfield]
    labels=item['calendars']['monthly']['decisions'];decisions=pd.to_datetime(labels)
    states=monthly_policy_states(events,decisions)
    states.to_csv(out/'policy_states.csv',index=False)
    probes=[]
    for stop in [6,20,34,41]:
        cutoff=states.decision_at.iloc[stop]
        future=events.available_at>cutoff
        changed=events.copy();changed.loc[future,'stance']='invalid'
        pd.testing.assert_frame_equal(states.iloc[:stop+1],monthly_policy_states(changed,decisions[:stop+1]),check_exact=True)
        pd.testing.assert_frame_equal(states.iloc[:stop+1],monthly_policy_states(events[~future],decisions[:stop+1]),check_exact=True)
        probes.append(dict(cutoff=str(cutoff),future_documents=int(future.sum()),state_comparisons=(stop+1)*2))
    save(out/'causal_probes.json',probes)
    hawk=states.state_known & states.stance.eq('hawkish')
    dove=states.state_known & states.stance.eq('dovish')
    summary=dict(documents=len(docs),monthly_decisions=len(states),known_states=int(states.state_known.sum()),
        hawkish_states=int(hawk.sum()),dovish_states=int(dove.sum()),neutral_states=int(states.stance.eq('neutral').sum()),
        unknown_states=int((~states.state_known).sum()),source_bytes_and_text_exact=True,original_native_parser_unchanged=True,
        future_and_truncation_state_comparisons=sum(x['state_comparisons']for x in probes),
        native_factor_analysis_calls=0,new_registry_factors=0,common_macro_state_not_stock_alpha=True,goal_complete=False)
    gate=protocol['minimum_support']
    passed=summary['known_states']>=gate['known_decisions_gte'] and summary['hawkish_states']>=gate['hawkish_decisions_gte'] and summary['dovish_states']>=gate['dovish_decisions_gte']
    summary['support_gate_passed']=passed;save(HERE/'screen_summary.json',summary)
    if not passed:
        save(HERE/'results.json',dict(status='native_input_support_rejected',input_verification=summary,new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
        print('INPUT_SUPPORT_REJECTED',summary,flush=True);return
    schedule=pd.read_csv(item['budget_path'],float_precision='round_trip')
    assert list(schedule.decision)==labels
    schedule['baseline']=schedule.adaptive
    schedule['nli_stance']=np.where(hawk,.5,np.where(dove,1.,schedule.adaptive))
    schedule['full_control']=np.where(hawk|dove,1.,schedule.adaptive)
    schedule.to_csv(out/'budget_schedule.csv',index=False)
    for name,source in [('data_bridge.yaml',item['bridge']),('base_config.json',item['base_config'])]:(out/name).write_bytes(Path(source).read_bytes())
    bridge=yaml.safe_load((out/'data_bridge.yaml').read_text());seed=Path(protocol['quote_storage_seed'])
    assert sha(seed/'data_bridge.yaml')==sha(out/'data_bridge.yaml')
    quotes=list((seed/'artifacts').glob('ohlcv_*.csv'));assert len(quotes)==len(bridge['sources'])==503
    save(HERE/'storage_seed_admission.json',dict(seed=str(seed),source_bridge_exact=True,quote_hashes={str(p):sha(p)for p in quotes},new_prelinked_writer_files=0))
    item.update(bridge=str(out/'data_bridge.yaml'),bridge_sha256=sha(out/'data_bridge.yaml'),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),prior_run=str(seed),score_policy='baseline')
    save(out/'factor_receipts.json',[])
    dependencies=dict(protocol['inputs'])
    for p in [Path(row['source_path'])for row in docs]+list(HERE.glob('*.py'))+list(out.glob('*'))+[ROOT/'agent/backtest/loaders/fomc_nli.py',ROOT/'agent/src/quantlib/frozen_nli.py',HERE/'implementation_freeze.json',HERE/'storage_seed_admission.json',HERE/'runtime/classifications.json',HERE/'semantic_preflight.json']:
        if p.is_file():dependencies[str(p)]=sha(p)
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=dependencies,markets={'US':item}))
    print('PREPARED',summary,flush=True)


if __name__=='__main__':main()
