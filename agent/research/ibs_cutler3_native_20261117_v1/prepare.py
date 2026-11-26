"""Native source features and quote-identical bridge preparation; no NAV."""
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import shutil
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml
from common import HERE,ROOT,read,save,sha
from src.quantlib.ibs_cutler import ibs_cutler_inputs
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')
def main():
 p=read(HERE/'protocol.json');assert not(HERE/'runtime/inputs').exists()
 assert '17 passed' in(HERE/'tests_indicator.log').read_text()
 assert 'passed' in(HERE/'tests_policy.log').read_text()
 assert len(read(HERE/'native_document_readback.json'))==27
 paths={k:Path(v['path']) for k,v in p['inputs'].items()}
 for k,v in p['inputs'].items():assert sha(v['path'])==v['sha256']
 item=read(paths['parent'])['markets']['US'];dependencies={v['path']:v['sha256'] for v in p['inputs'].values()}
 for path,digest in item['input_hashes'].items():assert sha(path)==digest,path
 for field in ['bridge','base_config']:assert sha(item[field])==item[field+'_sha256']
 priority_path=Path(p['priority_monthly']);dependencies[str(priority_path)]=sha(priority_path)
 dependencies.update(item['input_hashes']);dependencies.update({item[k]:item[k+'_sha256'] for k in ['bridge','base_config']})
 owners=[ROOT/n for n in ['agent/src/quantlib/ibs_cutler.py','agent/src/quantlib/ibs_cutler.md','agent/src/quantlib/ibs_cutler_policy.py','agent/src/quantlib/ibs_cutler_policy.md','agent/tests/test_ibs_cutler.py','agent/tests/test_ibs_cutler_policy.py','agent/backtest/engines/cash_day_orders.py','agent/backtest/engines/base.py','agent/backtest/engines/global_equity.py','agent/backtest/engines/us_cash_account.py','agent/backtest/loaders/local_loader.py','agent/src/tools/backtest_tool.py','agent/src/tools/autopilot_tool.py','agent/src/tools/sdm_register_tool.py','agent/src/tools/hypothesis_tool.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']]
 owners += list(HERE.glob('*.py'))+[HERE/'protocol.json',HERE/'tests_indicator.log',HERE/'tests_policy.log',HERE/'source_receipt.json']
 for path in owners:
  target=HERE/'owner_sources'/path.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
 freeze=dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_first_actual_source_features_and_accounts=True,files={str(x):sha(x) for x in owners},inputs=dependencies)
 save(HERE/'implementation_freeze.json',freeze)
 price=panel(paths['price']);blocked=panel(paths['blocked']);assert price.shape[1]==495
 fields=['open','high','low','close'];names=['nominal_candidate_'+x for x in fields]
 nominal=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date']+names,filter=ds.field('historical_symbol').isin([s[:-3] for s in price.columns])).to_pandas();nominal['date']=pd.to_datetime(nominal.date)
 ohlc={field:nominal.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+field).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=price.columns).rename_axis(columns=None).astype(float) for field in fields}
 result=ibs_cutler_inputs(ohlc,price,blocked)
 base=panel(priority_path);assert base.shape==(42,495) and base.columns.equals(price.columns)
 positions=base.index.get_indexer(price.index,method='pad');priority=pd.DataFrame(np.nan,index=price.index,columns=price.columns);valid=positions>=0
 priority.loc[price.index[valid]]=base.iloc[positions[valid]].to_numpy();result['priority']=priority
 cut=price.index.get_loc('2024-12-31')+1
 prefix=ibs_cutler_inputs({k:v.iloc[:cut] for k,v in ohlc.items()},price.iloc[:cut],blocked.iloc[:cut])
 changed={k:v.copy() for k,v in ohlc.items()};pp=price.copy()
 for f in [*changed.values(),pp]:f.iloc[cut:]*=7
 future=ibs_cutler_inputs(changed,pp,blocked);cells=0
 for key in prefix:
  pd.testing.assert_frame_equal(result[key].iloc[:cut],prefix[key],check_exact=True)
  pd.testing.assert_frame_equal(prefix[key],future[key].iloc[:cut],check_exact=True);cells+=prefix[key].size
 out=HERE/'runtime/inputs';out.mkdir(parents=True)
 np.savez_compressed(out/'features.npz',dates=price.index.to_numpy(),codes=price.columns.to_numpy(dtype=str),**{k:v.to_numpy() for k,v in result.items()})
 bridge=deepcopy(yaml.safe_load(Path(item['bridge']).read_text()));checks=[]
 for entry in bridge['sources']:
  source=Path(entry['path']);old=panel(source);frame=old[['open','high','low','close','volume']].copy();s=entry['symbol']
  for key,value in result.items():frame['ibs_'+key]=value[s].reindex(old.index).astype(float) if s in price else np.nan
  dest=out/(s+'.csv');frame.to_csv(dest);reread=panel(dest)
  pd.testing.assert_frame_equal(reread[['open','high','low','close','volume']],old[['open','high','low','close','volume']],check_exact=True)
  entry.update(path=str(dest),columns={'ibs_'+k:'ibs_'+k for k in result})
  checks.append(dict(symbol=s,source=str(source),source_sha256=sha(source),prepared=str(dest),prepared_sha256=sha(dest),OHLCV_exact=True))
 assert len(checks)==503
 bp=out/'data_bridge.yaml';bp.write_text(yaml.safe_dump(bridge,sort_keys=False))
 save(HERE/'prepared.json',dict(baseline=item,source_bridge=str(bp),source_bridge_sha256=sha(bp),checks=checks,dependencies=dependencies,features_shape=list(price.shape),feature_fields=list(result),future_prefix_cells_each_comparison=cells,source_shape=[len(price),495],new_data_requests=0,goal_complete=False))
 save(HERE/'input_verification.json',dict(source_cells=price.size,source_features=list(result),known_cells=int(result['known'].sum().sum()),active_cells=int(result['active'].eq(1).sum().sum()),RSI_active_cells=int(result['latch'].eq(1).sum().sum()),priority_finite_cells=int(priority.notna().sum().sum()),exact_OHLCV_sources=503,future_prefix_cells_each=cells,indicator_native_calls=3,new_Registry=0,new_FA=0,no_account_math=True))
 for group in ['files','inputs']:
  for name,h in freeze[group].items():assert sha(name)==h,name
 assert shutil.disk_usage(HERE).free>p['resources']['minimum_free_bytes']
 print('PREPARED_NATIVE_IBS',price.shape,503,cells,flush=True)
if __name__=='__main__':main()
