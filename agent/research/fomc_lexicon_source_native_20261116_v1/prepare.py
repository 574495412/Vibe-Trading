"""Owning native source and tone-state preparation;no account simulation."""
from copy import deepcopy
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

from common import HERE,ROOT,read,save,sha
from backtest.loaders.fomc_text import statement_text
from backtest.loaders.fomc_lexicon import released_statement_tones,monthly_tone_shift_states


def main():
    protocol=read(HERE/'protocol.json')
    for path,digest in protocol['inputs'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'implementation_freeze.json')['files'].items():assert sha(path)==digest,path
    out=HERE/'runtime/inputs_recent';out.mkdir(parents=True,exist_ok=False)
    original=pd.read_csv(HERE.parent/'fomc_text_response_native_20261112_v1/runtime/inputs_recent/statement_events.csv')
    docs=[]
    for row in original.to_dict('records'):
        assert sha(row['source_path'])==row['content_sha256']
        parsed=statement_text(Path(row['source_path']).read_bytes(),source_sha256=row['content_sha256'],published_at=row['published_at'])
        assert parsed['text']==row['text'] and parsed['text_sha256']==row['text_sha256']
        docs.append({**row,**parsed})
    documents=pd.DataFrame(docs)
    assert len(documents)==38
    native=released_statement_tones(documents)
    native['events'].to_csv(out/'statement_tones.csv',index=False)
    save(out/'pair_proofs.json',native['proofs'])
    item=deepcopy(read(protocol['parent_prepared'])['markets']['US'])
    for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
    for field in ['bridge','base_config','budget_path']:assert sha(item[field])==item[field.replace('_path','')+'_sha256'] if field=='budget_path' else sha(item[field])==item[field+'_sha256']
    labels=item['calendars']['monthly']['decisions']
    decisions=pd.to_datetime(labels)
    states=monthly_tone_shift_states(documents,decisions)
    states.to_csv(out/'tone_shift_states.csv',index=False)
    probes=[]
    for stop in [6,20,34,41]:
        cutoff=states.decision_at.iloc[stop]
        future=pd.to_datetime(documents.available_at,utc=True)>cutoff
        changed=documents.copy();changed.loc[future,'text']='inflation will not rise high'
        perturbed=monthly_tone_shift_states(changed,decisions[:stop+1])
        truncated=monthly_tone_shift_states(documents[~future],decisions[:stop+1])
        pd.testing.assert_frame_equal(states.iloc[:stop+1],perturbed,check_exact=True)
        pd.testing.assert_frame_equal(states.iloc[:stop+1],truncated,check_exact=True)
        probes.append(dict(cutoff=str(cutoff),future_documents=int(future.sum()),state_comparisons=(stop+1)*2))
    save(out/'causal_probes.json',probes)
    hot=states.state_known & states.risk_high.eq(True).fillna(False)
    cool=states.state_known & states.risk_high.eq(False).fillna(False)
    summary=dict(documents=38,known_document_tones=int(native['events'].tone.notna().sum()),monthly_decisions=42,
        known_states=int(states.state_known.sum()),hot_states=int(hot.sum()),cool_states=int(cool.sum()),unknown_states=int((~states.state_known).sum()),
        source_bytes_and_text_exact=True,original_native_parser_unchanged=True,future_and_truncation_state_comparisons=sum(x['state_comparisons']for x in probes),
        native_factor_analysis_calls=0,new_registry_factors=0,common_macro_state_not_stock_alpha=True,goal_complete=False)
    save(HERE/'screen_summary.json',summary)
    gate=protocol['minimum_support']
    if not(summary['known_states']>=gate['known_decisions_gte']and summary['hot_states']>=gate['hot_decisions_gte']and summary['cool_states']>=gate['cool_decisions_gte']):
        save(HERE/'results.json',dict(status='native_input_support_rejected',input_verification=summary,new_accounts=0,new_benches=0,
            calendar_cagr=None,max_drawdown=None,goal_complete=False))
        print('INPUT_SUPPORT_REJECTED',summary,flush=True);return
    schedule=pd.read_csv(item['budget_path'],float_precision='round_trip')
    assert list(schedule.decision)==labels
    schedule['baseline']=schedule.adaptive
    schedule['tone_shift']=np.where(hot,.5,np.where(cool,1.,schedule.adaptive))
    schedule['full_control']=np.where(states.state_known,1.,schedule.adaptive)
    schedule.to_csv(out/'budget_schedule.csv',index=False)
    for name,source in [('data_bridge.yaml',item['bridge']),('base_config.json',item['base_config'])]:(out/name).write_bytes(Path(source).read_bytes())
    bridge=yaml.safe_load((out/'data_bridge.yaml').read_text())
    seed=Path(protocol['quote_storage_seed'])
    assert sha(seed/'data_bridge.yaml')==sha(out/'data_bridge.yaml')
    quotes=list((seed/'artifacts').glob('ohlcv_*.csv'));assert len(quotes)==len(bridge['sources'])==503
    save(HERE/'storage_seed_admission.json',dict(seed=str(seed),source_bridge_exact=True,quote_hashes={str(p):sha(p)for p in quotes},new_prelinked_writer_files=0))
    item.update(bridge=str(out/'data_bridge.yaml'),bridge_sha256=sha(out/'data_bridge.yaml'),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),prior_run=str(seed),score_policy='baseline')
    save(out/'factor_receipts.json',[])
    dependencies=dict(protocol['inputs'])
    for p in [Path(row['source_path']) for row in docs]+list(HERE.glob('*.py'))+list(out.glob('*'))+[ROOT/'agent/backtest/loaders/fomc_lexicon.py',HERE/'implementation_freeze.json',HERE/'storage_seed_admission.json']:
        if p.is_file():dependencies[str(p)]=sha(p)
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=dependencies,markets={'US':item}))
    print('PREPARED',summary,flush=True)


if __name__=='__main__':main()
