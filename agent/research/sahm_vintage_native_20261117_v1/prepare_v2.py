"""Native published-vintage states and supporting input custody; no account NAV."""
from pathlib import Path
from copy import deepcopy
import os

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from backtest.loaders.alfred_sahm_realtime import load_sahm_vintage_archive, monthly_sahm_states


def main():
    assert not (HERE/'screen_summary.json').exists()
    protocol=read(HERE/'protocol_v2.json')
    for path,digest in protocol['inputs'].items():assert sha(path)==digest,path
    for path,digest in read(HERE/'implementation_freeze_v2.json')['files'].items():assert sha(path)==digest,path
    plan=read(HERE/'download_plan.json');receipt=read(HERE/'download_receipt_v2.json')
    source=Path(receipt['path']);assert receipt['zip_signature'] and sha(source)==receipt['sha256']
    snapshots=load_sahm_vintage_archive(source,expected_vintages=plan['vintage_dates'].split(),
        observation_start=plan['observation_range'][0],observation_end=plan['observation_range'][1])
    item=deepcopy(read(protocol['parent_prepared'])['markets']['US'])
    for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
    for name in ['bridge','base_config']:assert sha(item[name])==item[name+'_sha256']
    labels=item['calendars']['monthly']['decisions'];decisions=pd.to_datetime(labels)
    assert labels==[r['decision']for r in plan['decisions']]
    states=monthly_sahm_states(snapshots,decisions)
    probes=[]
    for index in [6,20,34,41]:
        end=decisions[index];vintage=states.vintage_date.iloc[index]
        changed=snapshots.copy();changed.loc[:,changed.columns>vintage]=-999.
        changed.loc[changed.index>=(end.to_period('M')).start_time]=-777.
        altered=monthly_sahm_states(changed,decisions[:index+1])
        truncated=monthly_sahm_states(snapshots.loc[snapshots.index<end.to_period('M').start_time,
            snapshots.columns<=vintage],decisions[:index+1])
        pd.testing.assert_frame_equal(states.iloc[:index+1],altered,check_exact=True)
        pd.testing.assert_frame_equal(states.iloc[:index+1],truncated,check_exact=True)
        probes.append(dict(decision=str(end.date()),prefix_comparisons=(index+1)*2,
            later_vintages_changed=int((snapshots.columns>vintage).sum()),
            later_observation_months_changed=int((snapshots.index>=end.to_period('M').start_time).sum())))
    out=HERE/'runtime/inputs_recent';out.mkdir()
    snapshots.to_csv(out/'sahm_snapshots.csv');states.to_csv(out/'sahm_states.csv',index=False)
    save(out/'causal_probes.json',probes)
    hot=states.state_known & states.risk_high.eq(True).fillna(False)
    cool=states.state_known & states.risk_high.eq(False).fillna(False)
    summary=dict(exact_vintages=len(snapshots.columns),monthly_archive_rows=len(snapshots),
        monthly_decisions=len(states),known_states=int(states.state_known.sum()),
        hot_states=int(hot.sum()),cool_states=int(cool.sum()),unknown_states=int((~states.state_known).sum()),
        future_mutation_truncation_state_comparisons=sum(r['prefix_comparisons']for r in probes),
        native_factor_analysis_calls=0,new_registry_factors=0,
        common_macro_state_not_stock_alpha=True,goal_complete=False)
    save(HERE/'screen_summary.json',summary)
    gate=protocol['minimum_support']
    if not (summary['known_states']>=gate['known_decisions_gte'] and summary['hot_states']>=gate['hot_decisions_gte']
            and summary['cool_states']>=gate['cool_decisions_gte']):
        save(HERE/'results.json',dict(status='native_input_support_rejected',input_verification=summary,
            new_accounts=0,new_benches=0,calendar_cagr=None,max_drawdown=None,goal_complete=False))
        print('INPUT_SUPPORT_REJECTED',summary,flush=True);return
    schedule=pd.read_csv(item['budget_path'],float_precision='round_trip')
    assert list(schedule.decision)==labels
    schedule['baseline']=schedule.adaptive
    schedule['sahm_switch']=np.where(hot,.5,np.where(cool,1.,schedule.adaptive))
    schedule['full_control']=np.where(states.state_known,1.,schedule.adaptive)
    schedule.to_csv(out/'budget_schedule.csv',index=False)
    for name,field in [('data_bridge.yaml','bridge'),('base_config.json','base_config')]:
        (out/name).write_bytes(Path(item[field]).read_bytes())
    seed=Path(protocol['quote_storage_seed']);assert sha(seed/'data_bridge.yaml')==sha(out/'data_bridge.yaml')
    quotes=list((seed/'artifacts').glob('ohlcv_*.csv'))
    assert len(quotes)==len(yaml.safe_load((out/'data_bridge.yaml').read_text())['sources'])==503
    save(HERE/'storage_seed_admission.json',dict(seed=str(seed),source_bridge_exact=True,
        quote_hashes={str(p):sha(p)for p in quotes},new_prelinked_writer_files=0))
    item.update(bridge=str(out/'data_bridge.yaml'),bridge_sha256=sha(out/'data_bridge.yaml'),
        base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        budget_path=str(out/'budget_schedule.csv'),budget_sha256=sha(out/'budget_schedule.csv'),
        prior_run=str(seed),score_policy='baseline')
    save(out/'factor_receipts.json',[])
    dependencies=dict(protocol['inputs'])
    paths=list(HERE.glob('*.py'))+list(out.glob('*'))+[source,HERE/'download_plan.json',HERE/'download_receipt_v2.json',
        HERE/'implementation_freeze_v2.json',HERE/'storage_seed_admission.json',ROOT/'agent/backtest/loaders/alfred_sahm_realtime.py']
    for p in paths:
        if p.is_file():dependencies[str(p)]=sha(p)
    (out/'protocol.json').write_bytes((HERE/'protocol_v2.json').read_bytes())
    save(out/'prepared.json',dict(cohort='recent',protocol_sha256=sha(HERE/'protocol_v2.json'),
        source_and_input_hashes=dependencies,markets={'US':item}))
    print('PREPARED',summary,flush=True)


if __name__=='__main__':main()
