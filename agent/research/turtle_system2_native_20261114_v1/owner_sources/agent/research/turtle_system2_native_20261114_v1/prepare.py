"""Native source-feature preparation and exact quote staging,not account math."""
from pathlib import Path
from datetime import datetime,timezone
from copy import deepcopy
import hashlib,json,shutil
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from src.quantlib.turtle_system2 import system2_inputs

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    out=HERE/'runtime/inputs';out.mkdir(parents=True,exist_ok=False)
    protocol=read(HERE/'protocol.json');paths={k:ROOT/v for k,v in protocol['inputs'].items()}
    item=read(paths['parent'])['markets']['US']
    for p,h in item['input_hashes'].items():assert sha(p)==h,p
    assert sha(item['bridge'])==item['bridge_sha256']and sha(item['base_config'])==item['base_config_sha256']
    dependencies={str(p):sha(p)for p in paths.values()}
    dependencies.update(item['input_hashes']);dependencies[str(item['bridge'])]=sha(item['bridge']);dependencies[str(item['base_config'])]=sha(item['base_config'])
    owners=[ROOT/x for x in ['agent/src/quantlib/turtle_system2.py','agent/backtest/engines/cash_unit_orders.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/runner.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md','agent/tests/test_turtle_system2.py','agent/tests/test_cash_unit_orders.py']]
    owners+=list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'tests_final.log']
    hashes={str(p):sha(p)for p in owners}
    save(HERE/'implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_source_features_and_accounts=True,owner_hashes=hashes,input_hashes=dependencies))
    for p in owners:
        target=HERE/'owner_sources'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    price=panel(paths['price']);blocked=panel(paths['blocked']);fields=['open','high','low','close'];names=['nominal_candidate_'+x for x in fields]
    nominal=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date']+names,filter=ds.field('historical_symbol').isin([s[:-3]for s in price.columns])).to_pandas();nominal['date']=pd.to_datetime(nominal.date)
    ohlc={field:nominal.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+field).rename(columns=lambda x:x+'.US').reindex(index=price.index,columns=price.columns).rename_axis(columns=None).astype(float)for field in fields}
    print('SOURCE_FEATURES_START',price.shape,flush=True)
    result=system2_inputs(ohlc,price,blocked);print('SOURCE_FEATURES_COMPLETE',flush=True)
    cut=price.index.get_loc('2024-12-31')+1
    prefix=system2_inputs({k:f.iloc[:cut]for k,f in ohlc.items()},price.iloc[:cut],blocked.iloc[:cut])
    modified={k:f.copy()for k,f in ohlc.items()};p2=price.copy()
    for f in [*modified.values(),p2]:f.iloc[cut:]*=7
    future=system2_inputs(modified,p2,blocked)
    checked=0
    for key in result:
        pd.testing.assert_frame_equal(result[key].iloc[:cut],prefix[key],check_exact=True)
        pd.testing.assert_frame_equal(result[key].iloc[:cut],future[key].iloc[:cut],check_exact=True);checked+=result[key].iloc[:cut].size
    np.savez_compressed(out/'features.npz',dates=price.index.to_numpy(),codes=price.columns.to_numpy(dtype=str),**{k:v.to_numpy()for k,v in result.items()})
    sectors=read(paths['sectors']);groups={s+'.US':dict(close=sectors['issuer_sectors'][cik],loose='US_cash_equities')for cik,ss in sectors['issuer_members'].items()for s in ss if s+'.US'in price.columns}
    assert set(groups)==set(price.columns)and len(groups)==495
    save(out/'unit_limits.json',dict(market=4,close=6,loose=10,direction=12,groups=groups))
    bridge=deepcopy(yaml.safe_load(Path(item['bridge']).read_text()));source_hashes={};matched=0
    for entry in bridge['sources']:
        original=Path(entry['path']);old=panel(original);source=old[['open','high','low','close','volume']].copy();symbol=entry['symbol']
        for field,frame in result.items():source['turtle_'+field]=frame[symbol].reindex(old.index).astype(float)if symbol in price else np.nan
        dest=out/(symbol+'.csv');source.to_csv(dest);pd.testing.assert_frame_equal(panel(dest)[old.columns[:0].tolist()+['open','high','low','close','volume']],old[['open','high','low','close','volume']],check_exact=True)
        source_hashes[str(dest)]=sha(dest);entry.update(path=str(dest),columns={'turtle_'+k:'turtle_'+k for k in result});matched+=1
    bp=out/'source_bridge.yaml';bp.write_text(yaml.safe_dump(bridge,sort_keys=False));source_item=deepcopy(item);source_item.update(bridge=str(bp),bridge_sha256=sha(bp),input_hashes=source_hashes)
    save(out/'prepared.json',dict(baseline=item,source=source_item))
    checks=dict(source_shape=list(price.shape),feature_names=list(result),prefix_and_future_cells=checked,identical_nominal_ohlcv_sources=matched,source_firstseen_certified=False,new_market_requests=0,new_dividend_action_requests=0,source_generation_complete=True)
    save(out/'checks.json',checks)
    for p,h in {**hashes,**dependencies}.items():assert sha(p)==h,p
    assert shutil.disk_usage(HERE).free>1024**3
    print('PREPARED',json.dumps(checks),flush=True)

if __name__=='__main__':main()
