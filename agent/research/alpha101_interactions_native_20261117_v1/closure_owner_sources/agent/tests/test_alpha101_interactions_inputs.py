"""Nested support and explicit source interaction selections."""
from copy import deepcopy
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from backtest.loaders.alpha101_inputs import alpha101_snapshots,INTERACTION_SUPPORTED,SUPPORTED,ADDITIONAL_SUPPORTED,CORRECTED_SUPPORTED,CONDITIONAL_SUPPORTED
from src.factors.registry import Registry
from tests.test_alpha101_volume_range_inputs import inputs


def test_prior_all_selectors_preserved():
 path=Path(__file__).parents[1]/'research/alpha101_interactions_native_20261117_v1/references/prior_alpha101_inputs.py.txt'
 spec=importlib.util.spec_from_loader('prior_interaction_owner',SourceFileLoader('prior_interaction_owner',str(path)));old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
 d=inputs();reg=Registry()
 for names in [None,list(ADDITIONAL_SUPPORTED),list(CORRECTED_SUPPORTED),list(CONDITIONAL_SUPPORTED)]:
  a=old.alpha101_snapshots(**d,registry=reg,identifiers=names);b=alpha101_snapshots(**d,registry=reg,identifiers=names)
  assert a['ledger']==b['ledger']and a['registry_errors']==b['registry_errors']
  for name in a['scores']:
   pd.testing.assert_frame_equal(a['scores'][name],b['scores'][name],check_exact=True)
   pd.testing.assert_frame_equal(a['support'][name],b['support'][name],check_exact=True)


@pytest.mark.parametrize('name',list(INTERACTION_SUPPORTED))
def test_exact_unit_span_and_native_cohort(name):
 d=inputs();day=d['decision_clocks'].index[0];t=d['volume'].index.get_loc(day);span=max(INTERACTION_SUPPORTED[name].values())
 d['boundaries'].iloc[t-span,0]=True;d['boundaries'].iloc[t-span+1,1]=True
 result=alpha101_snapshots(**d,registry=Registry(),identifiers=[name])
 assert result['support'][name].at[day,'A']and not result['support'][name].at[day,'B']
 names=[x for x in d['volume'].columns if x!='B'];prefix={k:v.loc[:day,names]for k,v in d['ohlc'].items()};prefix['volume']=d['volume'].loc[:day,names]
 pd.testing.assert_series_equal(result['scores'][name].loc[day,names],Registry().compute(name,prefix).loc[day],check_exact=True)


@pytest.mark.parametrize('name,field,span',[(n,k,v)for n,r in INTERACTION_SUPPORTED.items()for k,v in r.items()])
def test_first_required_observation_is_never_silently_skipped(name,field,span):
 d=inputs();day=d['decision_clocks'].index[0];t=d['volume'].index.get_loc(day)
 target=d['volume']if field=='volume'else d['ohlc'][field];target.iloc[t-span+1,0]=np.nan
 result=alpha101_snapshots(**d,registry=Registry(),identifiers=[name])
 assert not result['support'][name].at[day,'A']and pd.isna(result['scores'][name].at[day,'A'])


def test_future_changes_and_actual_truncation():
 d=inputs();reg=Registry();names=list(INTERACTION_SUPPORTED);a=alpha101_snapshots(**d,registry=reg,identifiers=names)
 cut=d['decision_clocks'].index[1];changed=deepcopy(d)
 for x in changed['ohlc'].values():x.loc[x.index>cut]*=19
 changed['volume'].loc[changed['volume'].index>cut]*=37
 changed['decision_clocks']=changed['decision_clocks'].loc[:cut];changed['eligible']=changed['eligible'].loc[:cut]
 b=alpha101_snapshots(**changed,registry=reg,identifiers=names)
 short={**changed,'ohlc':{k:v.loc[:cut]for k,v in d['ohlc'].items()},'volume':d['volume'].loc[:cut],'boundaries':d['boundaries'].loc[:cut]}
 c=alpha101_snapshots(**short,registry=reg,identifiers=names)
 for n in names:
  pd.testing.assert_frame_equal(a['scores'][n].loc[:cut],b['scores'][n],check_exact=True)
  pd.testing.assert_frame_equal(b['scores'][n],c['scores'][n],check_exact=True)
