"""Independent raw-window/integer-grid reconciliation;no native helper imports."""
from pathlib import Path
from decimal import Decimal,ROUND_FLOOR,ROUND_CEILING
import json,hashlib
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p):return pd.read_csv(p,index_col=0,parse_dates=True,float_precision='round_trip')

def main():
    assert not(HERE/'independent_input_verification.json').exists()
    protocol=read(HERE/'protocol.json');base=Path(protocol['input_owner_study']);old=Path(protocol['source_study']);spec=read(base/'protocol.json');paths={k:ROOT/v for k,v in spec['inputs'].items()}
    frozen=read(HERE/'implementation_freeze.json')
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(p)==h,p
    price=panel(paths['price']);z=np.load(HERE/'runtime/inputs/features.npz',allow_pickle=False);legacy=np.load(base/'runtime/inputs/features.npz',allow_pickle=False)
    for k in ['known','N','weekly_N','strength','scale']:assert np.array_equal(z[k],legacy[k],equal_nan=True),k
    assert price.shape==(1695,495)
    fields=['open','high','low','close'];table=ds.dataset(paths['nominal']).to_table(columns=['historical_symbol','date']+['nominal_candidate_'+k for k in fields],filter=ds.field('historical_symbol').isin([s[:-3]for s in price.columns])).to_pandas();table['date']=pd.to_datetime(table.date)
    raw={k:table.pivot(index='date',columns='historical_symbol',values='nominal_candidate_'+k).rename(columns=lambda s:s+'.US').reindex(index=price.index,columns=price.columns).to_numpy(dtype=float)for k in fields}
    p=price.to_numpy();valid=np.isfinite(p)&(p>0)
    for a in raw.values():valid&=np.isfinite(a)&(a>0)
    valid&=raw['high']>=raw['low']
    for k in ['open','close']:valid&=(raw[k]>=raw['low']-raw['high']*1e-10)&(raw[k]<=raw['high']+raw['high']*1e-10)
    scale=np.where(valid,p/raw['close'],np.nan);upper=raw['high']*scale;lower=raw['low']*scale
    checked=missing=0;maximum_error=0.;meaningful={};maximum_legacy_difference={}
    for field,width,side,values in [('entry',55,'above',upper),('exit',20,'below',lower)]:
        expected=np.full(p.shape,np.nan)
        for i,j in np.argwhere(z['known']):
            window=values[i-width+1:i+1,j]
            assert len(window)==width and np.isfinite(window).all()
            boundary=float((np.max(window)if side=='above'else np.min(window))/scale[i,j]);n=Decimal(str(boundary))
            multiplier=Decimal(100)if n>1 or(side=='above'and n==1)else Decimal(10000)
            units=(n*multiplier).to_integral_value(rounding=ROUND_FLOOR if side=='above'else ROUND_CEILING)+(1 if side=='above'else-1)
            candidate=units/multiplier
            if candidate>0:
                expected[i,j]=float(candidate)
                assert candidate>n if side=='above'else candidate<n
                legal_multiplier=100 if candidate>=1 else 10000
                assert candidate*legal_multiplier==(candidate*legal_multiplier).to_integral_value()
                checked+=1
            else:missing+=1
        assert np.array_equal(np.isnan(expected),np.isnan(z[field])),field
        delta=float(np.nanmax(np.abs(expected-z[field])));assert delta<1e-12,(field,delta);maximum_error=max(maximum_error,delta)
        differences=np.abs(z[field]-legacy[field]);meaningful[field]=int((differences>1e-10).sum());maximum_legacy_difference[field]=float(np.nanmax(differences))
    prepared=read(HERE/'runtime/inputs/prepared.json');current=yaml.safe_load(Path(prepared['source_bridge']).read_text())['sources'];old_rows=read(old/'runtime/accounts.json');oldrun=Path(next(r['run_dir']for r in old_rows if r['key']=='source_standard'));prior=yaml.safe_load((oldrun/'data_bridge.yaml').read_text())['sources'];oldpaths={r['symbol']:r['path']for r in prior};other_cells=0
    for entry in current:
        a=panel(entry['path']);b=panel(oldpaths[entry['symbol']]);cols=[k for k in b if k not in ['turtle_entry','turtle_exit']]
        pd.testing.assert_frame_equal(a[cols],b[cols],check_exact=True);other_cells+=a[cols].size
    for p,h in {**frozen['owner_hashes'],**frozen['input_hashes']}.items():assert sha(p)==h,p
    output=dict(status='verified',actual_reference_levels_checked=checked,known_history_without_positive_reference_exit=missing,maximum_reference_level_error=maximum_error,nonchannel_matrix_cells_exact=5*1695*495,source_staged_nonchannel_cells_exact=other_cells,meaningful_legacy_channel_changes_gt_1e_10=meaningful,maximum_legacy_channel_differences=maximum_legacy_difference,source_profile_target_eligible=False,actual_venue_and_broker_acceptance_certified=False,no_independent_account_simulator=True,goal_complete=False)
    (HERE/'independent_input_verification.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n');print(json.dumps(output),flush=True)

if __name__=='__main__':main()
