"""Replay old default and prior opt-ins on actual source-cache decision anchors."""
import importlib.util
from importlib.machinery import SourceFileLoader
import pandas as pd
from backtest.loaders.alpha101_inputs import alpha101_snapshots,SUPPORTED,ADDITIONAL_SUPPORTED,CORRECTED_SUPPORTED,CONDITIONAL_SUPPORTED
from src.factors.registry import Registry
from common import HERE,read,save,sha,panel

def main():
 path=HERE/'references/prior_alpha101_inputs.py.txt';assert sha(path)==read(HERE/'execution_prestate.json')['prior_loader_sha256']
 spec=importlib.util.spec_from_loader('prior_real_conditional_owner',SourceFileLoader('prior_real_conditional_owner',str(path)))
 old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
 out=HERE/'runtime';frames={k:panel(out/(k+'.csv'))for k in ['open','high','low','close']};v=panel(out/'volume.csv');units=panel(out/'unit_boundaries.csv').astype(bool)
 eligible=panel(out/'asof_baseline.csv');raw_clocks=read(out/'decision_clocks.json');anchors=eligible.index[[0,len(eligible)//2,-1]]
 clocks=pd.Series([pd.Timestamp(raw_clocks[str(d.date())])for d in anchors],index=anchors)
 reg=Registry();calls=[];cells=0
 for names in [None,list(ADDITIONAL_SUPPORTED),list(CORRECTED_SUPPORTED),list(CONDITIONAL_SUPPORTED)]:
  kwargs=dict(ohlc=frames,volume=v,boundaries=units,decision_clocks=clocks,eligible=eligible.loc[anchors].notna(),registry=reg,identifiers=names)
  prior=old.alpha101_snapshots(**kwargs);new=alpha101_snapshots(**kwargs)
  assert prior['ledger']==new['ledger']and prior['registry_errors']==new['registry_errors']
  assert prior['registry_calls']==new['registry_calls']and not new['registry_errors']
  for name in prior['scores']:
   pd.testing.assert_frame_equal(prior['scores'][name],new['scores'][name],check_exact=True)
   pd.testing.assert_frame_equal(prior['support'][name],new['support'][name],check_exact=True)
   cells+=int(new['scores'][name].size)
  calls.append(dict(selection=names,old_Registry_calls=prior['registry_calls'],new_Registry_calls=new['registry_calls'],all_scores_support_and_ledger_exact=True))
 save(HERE/'actual_default_legacy_compatibility.json',dict(anchors=[str(x.date())for x in anchors],calls=calls,score_cells_checked=cells,total_actual_Registry_calls=sum(x['new_Registry_calls']+x['old_Registry_calls']for x in calls),original_default_and_old_optins_preserved=True,new_primary_results_unchanged=True))
 print('ACTUAL_COMPATIBILITY',cells,flush=True)

if __name__=='__main__':main()
