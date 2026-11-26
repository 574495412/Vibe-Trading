"""Source native features and identical quote preparation;no account simulation."""
from copy import deepcopy
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pandas as pd
import yaml

from common import HERE, ROOT, read, save, sha
from src.quantlib.systematic_momentum import source_momentum_inputs


def panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    protocol=read(HERE/'protocol.json')
    source=HERE/'references/source'
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()==protocol['source_commit']
    assert 'MIT License' in (source/'LICENSE').read_text()
    assert shutil.disk_usage(HERE).free>=protocol['storage']['minimum_free_bytes']
    out=HERE/'runtime/inputs';out.mkdir(parents=True,exist_ok=False)
    inherited=HERE.parent/'us_momrev_bridge_native_20261113_v2/runtime/inputs_recent/prepared.json'
    item=deepcopy(read(inherited)['markets']['US'])
    for name,digest in item['input_hashes'].items():assert sha(name)==digest,name
    assert sha(item['bridge'])==item['bridge_sha256'] and sha(item['base_config'])==item['base_config_sha256']
    p=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    price,blocked=panel(p/'price.csv'),panel(p/'nonordinary.csv')
    spy_path=HERE.parent/'source_strategy_rd_20261106_v1/inputs/SPY.US.csv'
    spy=panel(spy_path).close.reindex(price.index)
    assert len(price.columns)==495 and blocked.dtypes.eq(bool).all()
    scores,regime=source_momentum_inputs(price,blocked,spy)
    first=pd.Series(price.index,index=price.index).groupby(price.index.to_period('M')).first()
    decisions=pd.DatetimeIndex(first[(first>=pd.Timestamp('2023-04-03'))&(first<pd.Timestamp('2026-09-30'))])
    executions=price.index[price.index.get_indexer(decisions)+1]
    assert len(decisions)==len(executions)==42
    source_calendar=dict(decisions=[str(d.date()) for d in decisions],executions=[str(d.date()) for d in executions])
    source_schedule={str(e.date()):[str(d.date()),bool(regime.at[d]) if pd.notna(regime.at[d]) else None]
                     for d,e in zip(decisions,executions,strict=True)}
    deps={str(path.resolve()):sha(path) for path in [HERE/'protocol.json',inherited,p/'price.csv',p/'nonordinary.csv',spy_path,
                                                   Path(item['base_config']),Path(item['bridge']),Path(item['budget_path'])]}
    scalar_count=0
    for day in decisions:
        j=price.index.get_loc(day)
        for symbol in price:
            left,right=price.iloc[j-126][symbol],price.iloc[j][symbol]
            expected=(right/left-1 if np.isfinite(left) and np.isfinite(right) and min(left,right)>0
                      and not blocked.iloc[j-125:j+1][symbol].any() else np.nan)
            actual=scores.at[day,symbol]
            assert (pd.isna(expected) and pd.isna(actual)) or abs(expected-actual)<1e-14
            scalar_count+=1
    cut=price.index.get_loc(decisions[20])+1
    altered=price.copy();altered.iloc[cut:]*=100
    other,other_regime=source_momentum_inputs(altered,blocked,spy)
    truncated,truncated_regime=source_momentum_inputs(price.iloc[:cut],blocked.iloc[:cut],spy.iloc[:cut])
    pd.testing.assert_frame_equal(scores.iloc[:cut],other.iloc[:cut],check_exact=True)
    pd.testing.assert_frame_equal(scores.iloc[:cut],truncated,check_exact=True)
    pd.testing.assert_series_equal(regime.iloc[:cut],truncated_regime,check_exact=True)
    scores.loc[decisions].to_csv(out/'source_scores.csv')
    bridge=yaml.safe_load(Path(item['bridge']).read_text())
    old_quote_checks=[]; input_hashes={}
    for source_row in bridge['sources']:
        original=Path(source_row['path']);frame=panel(original)
        symbol=source_row['symbol'];field='score_monthly_systematic'
        assert field not in frame and 'decision_systematic' not in frame
        frame[field]=scores[symbol].reindex(frame.index) if symbol in scores else np.nan
        frame['decision_systematic']=frame.index.isin(decisions).astype(int)
        dest=out/(symbol+'.csv');frame.to_csv(dest)
        rebuilt=panel(dest)
        old=panel(original)
        pd.testing.assert_frame_equal(rebuilt[old.columns],old,check_exact=True)
        source_row['path']=str(dest.resolve())
        source_row['columns'][field]=field
        source_row['columns']['decision_systematic']='decision_systematic'
        input_hashes[str(dest.resolve())]=sha(dest)
        deps[str(original)]=sha(original)
        old_quote_checks.append(dict(symbol=symbol,old_path=str(original),old_sha256=sha(original),old_fields_exact=True))
    bridge_path=out/'data_bridge.yaml';bridge_path.write_text(yaml.safe_dump(bridge,sort_keys=True))
    source_scores=panel(out/'source_scores.csv')
    pd.testing.assert_frame_equal(source_scores,scores.loc[decisions],check_exact=True,check_freq=False)
    save(out/'source_schedule.json',source_schedule)
    save(out/'quote_preservation.json',old_quote_checks)
    save(out/'input_checks.json',dict(independent_scalar_momentum_cells=scalar_count,
         future_prefix_cells=int(scores.iloc[:cut].size),future_truncation_exact=True,
         source_regime_known=int(regime.loc[decisions].notna().sum()),
         source_regime_allows_buys=int(regime.loc[decisions].eq(True).sum()),
         ranking_counts={str(d.date()):int(scores.loc[d].notna().sum()) for d in decisions},
         native_quote_sources=len(old_quote_checks),old_fields_exact=True))
    item.update(bridge=str(bridge_path.resolve()),bridge_sha256=sha(bridge_path),input_hashes=input_hashes)
    save(out/'prepared.json',dict(market=item,source_calendar=source_calendar,source_schedule=source_schedule,
                                 original_prepared=str(inherited.resolve()),protocol_sha256=sha(HERE/'protocol.json'),dependencies=deps))
    print('Prepared503unchangedquote sources;42source reviews;20790scalar source-score checks;no account returns')


if __name__=='__main__':main()
