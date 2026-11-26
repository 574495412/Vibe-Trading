"""Native predictive diagnostics for frozen inputs after model rejection.

These outputs cannot rescue the failed model or select replacement parameters.
"""
import json
import pandas as pd
from common import HERE, save, read, sha, verify_freeze
from prepare_features import panel
from src.tools.factor_analysis_tool import FactorAnalysisTool

def main():
    protocol=verify_freeze();folder=HERE/'runtime/features'
    verification=read(folder/'verification.json')
    frozen=read(HERE/'prediction_freeze.json')
    for path,digest in frozen['inputs'].items():assert sha(path)==digest,path
    dates=pd.DatetimeIndex(verification['evaluation_dates']);labels=panel(folder/'labels.csv')
    frames={name:panel(folder/(name+'.csv')) for name in protocol['factor_ids']}
    frames['baseline']=panel(folder/'baseline.csv');receipts=[]
    out=HERE/'runtime/input_diagnostics';out.mkdir(parents=True,exist_ok=False)
    for split,subset in [('all',dates),('first_half',dates[:21]),('second_half',dates[21:])]:
        target=out/split;target.mkdir();y=labels.reindex(subset);y.to_csv(target/'returns.csv')
        for name,frame in frames.items():
            frame.reindex(subset).where(y.notna()).to_csv(target/(name+'.csv'))
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(target/(name+'.csv')),return_csv=str(target/'returns.csv'),output_dir=str(target/name),n_groups=5))
            receipts.append(dict(split=split,factor=name,result=result,factor_csv=str(target/(name+'.csv')),return_csv=str(target/'returns.csv')))
            save(out/'receipts.json',receipts)
    save(out/'verification.json',dict(calls=len(receipts),successes=sum(r['result']['status']=='ok' for r in receipts),model_still_rejected=True,new_feature_selection=False,native_account_returns_computed=False))
    print('NATIVE_INPUT_DIAGNOSTICS',len(receipts),flush=True)

if __name__=='__main__':main()
