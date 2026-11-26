"""Run the owning native factor_analysis on repaired features and holding labels."""
import json
import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha

p=read(HERE/'feature_protocol.json'); prep=read(HERE/'features_prepared.json')
for f,d in {**p['input_hashes'],**p['owner_hashes'],**p['protected_hashes'],**prep['input_hashes']}.items(): assert sha(f)==d,f
folder=Path(prep['features_path']); out=HERE/'runtime/factor_diagnostics_v1'; out.mkdir(parents=True,exist_ok=False)
os.environ.update(VIBE_TRADING_HOME=str(out),VIBE_TRADING_STRATEGY_STORE_DB_PATH=str(out/'strategy_store.db'),VIBE_TRADING_HYPOTHESES_PATH=str(out/'hypotheses.json'),MPLCONFIGDIR=str(out/'matplotlib'))
sys.path.insert(0,str(ROOT/'agent'))
from src.config.accessor import reset_env_config
reset_env_config()
from src.tools.factor_analysis_tool import FactorAnalysisTool
scores={name:pd.read_csv(folder/(name+'.csv'),index_col=0,parse_dates=True)[prep['members']] for name in p['factors']}
index=next(iter(scores.values())).index
rows=[]
for window,period in p['diagnostic_windows'].items():
    start=int(index.searchsorted(pd.Timestamp(period['start'])))-1
    end=int(index.searchsorted(pd.Timestamp(period['end']),side='right'))
    for h in p['label_horizons']:
        positions=np.arange(start,end-h,h); dates=index[positions]
        labels=pd.read_csv(folder/f'holding_labels_{h}.csv',index_col=0,parse_dates=True)[prep['members']].loc[dates]
        both=labels.notna()
        for score in scores.values(): both &= score.loc[dates].notna()
        for name,score in scores.items():
            target=out/window/str(h)/name; target.mkdir(parents=True)
            fc,rc=target/'factor.csv',target/'returns.csv'
            score.loc[dates].where(both).to_csv(fc); labels.where(both).to_csv(rc)
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(fc),return_csv=str(rc),output_dir=str(target/'artifacts'),n_groups=5))
            row={'window':window,'horizon':h,'factor':name,'factor_id':p['factors'][name]['id'],'rows':len(dates),'names':len(prep['members']),
                'common_valid_cells':int(both.sum().sum()),'factor_csv':str(fc),'return_csv':str(rc),'factor_sha256':sha(fc),'return_sha256':sha(rc),'result':result,
                'predictive_power_gate':result.get('status')=='ok' and result.get('ic_mean',0)>.03 and result.get('ir',0)>.5 and result.get('ic_positive_ratio',0)>.55,
                'factor_selection':False,'diagnostic_groups_are_unfunded_and_not_net_strategy_returns':True}
            rows.append(row); save(HERE/'factor_summary.json',{'diagnostics':rows,'expected_calls':8,'no_new_factor_ids':True,'independent_oos':False})
            print(window,h,name,result.get('status'),result.get('ic_mean'),result.get('ir'),row['predictive_power_gate'],flush=True)
assert len(rows)==8 and all(r['result']['status']=='ok' for r in rows)
save(HERE/'factor_completion.json',{'calls':8,'passing_gates':sum(r['predictive_power_gate'] for r in rows),'financial_backtests':0,
    'feature_protocol_sha256':sha(HERE/'feature_protocol.json'),'summary_sha256':sha(HERE/'factor_summary.json'),
    'analysis_source_hashes':{str(HERE/f):sha(HERE/f) for f in ['freeze_features.py','prepare_features.py','analyze_factors.py']}})
