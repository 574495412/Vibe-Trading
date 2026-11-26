"""Restore provider-volume units alongside the existing nominal-price restoration."""
import sys
from pathlib import Path
import pandas as pd
import numpy as np
from common import HERE,ROOT,read,save,sha

def main():
 prior=HERE.parent/'broad_price_units_20261105_v1';inventory=read(prior/'unit_inventory.json');plan=read(prior/'normalization_plan.json')
 for p,d in plan['inputs'].items():assert sha(p)==d,p
 source=Path(inventory['release_subset_file']);raw=pd.read_parquet(source)
 out=HERE/'runtime/restored_volume_v1';out.mkdir(parents=True,exist_ok=False)
 save(out/'protocol.json',{'source':str(source),'sha256':sha(source),'price_normalization_plan_sha256':sha(prior/'normalization_plan.json'),
  'contract':'Retain published Tiingo nominal share volume; undo Yahoo split-factor restatement by inverse of the exact factor used to restore nominal OHLC. These are source-unit reconstruction scenarios, not original tape or capacity certification.',
  'directions_and_portfolio_rules_changed':False,'account_outcomes_seen_and_disclosed':True,'no_issuer_or_window_selection':True})
 panels={};checks=[]
 for symbol,member in inventory['members'].items():
  f=raw.loc[raw.ticker.eq(member['package_label'])].sort_values('date').set_index('date')
  assert f.index.is_unique
  volume=f.volume.astype(float).copy();multiplier=pd.Series(1.,index=f.index)
  for e in plan['adjustment_histories_as_published'][symbol]:
   mask=(f.index<pd.Timestamp(e['date'])) & f.source.eq('yahoo')
   multiplier.loc[mask]*=e['numerator']/e['denominator']
  restored=volume/multiplier
  assert np.isfinite(restored.dropna()).all() and restored.dropna().ge(0).all()
  assert np.allclose((restored*multiplier).dropna(),volume.dropna(),rtol=1e-12,atol=1e-5)
  panels[symbol+'.US']=restored
  checks.append({'symbol':symbol,'source_label':member['package_label'],'rows':len(f),'positive_volume':int(restored.gt(0).sum()),'missing':int(restored.isna().sum()),'zero':int(restored.eq(0).sum()),'changed_unit_rows':int(multiplier.ne(1).sum())})
 panel=pd.DataFrame(panels).sort_index();path=out/'volume.csv';panel.to_csv(path,index_label='date')
 save(HERE/'restored_volume.json',{'protocol':str(out/'protocol.json'),'panel':str(path),'panel_sha256':sha(path),'source_sha256':sha(source),'source_path':str(source),'symbols':len(panel.columns),'profile':checks,'capacity_certified':False,'source_vintage_certified':False})
 print('RESTORED_VOLUME',panel.shape,flush=True)
if __name__=='__main__':main()
