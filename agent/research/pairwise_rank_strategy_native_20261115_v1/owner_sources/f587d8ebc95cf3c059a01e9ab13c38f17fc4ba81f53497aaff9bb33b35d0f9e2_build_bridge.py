"""Augment source CSV inputs only; existing loaded fields remain exact."""
import copy,json
from pathlib import Path
import pandas as pd
import yaml
from common import HERE,read,save,sha
def main():
    assert read(HERE/'screen_results.json')['account_admission']
    p=read(HERE/'protocol.json');source=Path(p['baseline_runs']['standard'])/'data_bridge.yaml'
    original=yaml.safe_load(source.read_text());updated=copy.deepcopy(original)
    scores=pd.read_csv(HERE/'runtime/scores.csv',index_col=0,parse_dates=True,float_precision='round_trip')
    base=pd.read_csv(HERE.parent/'qlib_xgboost_source_native_20261113_v1/runtime/features/baseline.csv',index_col=0,parse_dates=True,float_precision='round_trip').reindex(scores.index)
    masked=base.where(scores.notna());dest=HERE/'runtime/bridge_inputs';dest.mkdir(exist_ok=False);checks=[]
    for old,new in zip(original['sources'],updated['sources'],strict=True):
        path=Path(old['path']);frame=pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip');symbol=old['symbol'];before=frame.copy()
        assert 'score_monthly_pairwise'not in frame
        for name,panel in [('score_monthly_pairwise',scores),('score_monthly_pairwise_masked',masked)]:
            frame[name]=float('nan')
            if symbol in panel:
                assert panel.index.isin(frame.index).all();frame.loc[panel.index,name]=panel[symbol].to_numpy()
            new['columns'][name]=name
        target=dest/path.name;frame.to_csv(target);new['path']=str(target)
        reread=pd.read_csv(target,index_col=0,parse_dates=True,float_precision='round_trip')
        pd.testing.assert_frame_equal(before,reread[before.columns],check_exact=True)
        checks.append(dict(symbol=symbol,source=str(path),source_sha256=sha(path),prepared=str(target),prepared_sha256=sha(target),old_fields_exact=True))
    (HERE/'runtime/data_bridge.yaml').write_text(yaml.safe_dump(updated,sort_keys=False))
    save(HERE/'bridge_verification.json',dict(sources=len(checks),source_fields_exact=True,checks=checks))
    assert len(checks)==503
    print('PAIRWISE_BRIDGE_READY',len(checks),flush=True)
if __name__=='__main__':main()
