"""Compute native relative-volume features, forward diagnostics and frozen scores."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

from common import HERE,ROOT,read,save,sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.dividend_features import dividend_holding_labels
from backtest.loaders.monthly_volatility_inputs import session_returns
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def frame(path,**kwargs):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip',**kwargs)


def bind(hashes,path,digest=None):
    path=Path(path)
    actual=sha(path)
    assert digest is None or actual==digest,path
    hashes[str(path)]=actual
    return path


def event_map(events,index,columns):
    """Map nonordinary legal/action dates to actual sessions conservatively."""
    output={}
    for event in events:
        symbol=event['symbol']
        if event['kind']=='dividend' or symbol not in columns:
            continue
        date=pd.Timestamp(min(event['date'],event.get('legal_date',event['date'])))
        if date<index[0] or date>index[-1]:
            continue
        day=index[index.searchsorted(date)]
        output.setdefault(symbol,set()).add(day)
    return output


def scalar_rank(volume,result,dates):
    count=unknown=0
    for day in dates:
        loc=volume.index.get_loc(day)
        previous=volume.iloc[loc-49:loc+1]
        assert len(previous)==50
        for symbol in volume:
            values=previous[symbol].to_numpy(dtype=float)
            actual=result.at[day,symbol]
            if not np.isfinite(values).all() or (values<=0).any():
                assert pd.isna(actual),(day,symbol,actual)
                unknown+=1
                continue
            last=values[-1]
            expected=((values<last).sum()+((values==last).sum()+1)/2)/50
            assert actual==expected,(day,symbol,actual,expected)
            count+=1
    return dict(valid_cells=count,unknown_cells=unknown)


def inputs(market,paths,cohort,item,cfg,hashes):
    if market=='US':
        close=frame(paths['us_total_return'])
        returns,_=session_returns(close,market='XNYS')
        volume=frame(paths['us_volume']).reindex(index=close.index,columns=close.columns)
        all_events=[]
        for other in ('US_early','US_recent'):
            entry=read(paths[other])['markets']['US']
            bind(hashes,entry['base_config'],entry['base_config_sha256'])
            all_events.extend(read(entry['base_config'])['us_corporate_actions'])
        raw={}
        action_map=event_map(all_events,close.index,close.columns)
        return close,returns,volume,action_map,raw,None
    hk=read(paths['source_hk_metadata'])
    close=frame(paths['source_hk_cash_reinvestment'])[hk['members']]
    segments=frame(paths['source_hk_segments'])[hk['members']]
    closures=read(paths['source_hk_closures'])
    for r in closures.values():
        assert r['trading_closed']
        bind(hashes,r['path'],r['sha256'])
    returns,_=session_returns(close,market='XHKG',segments=segments,verified_closures=list(closures))
    raw={s:frame(bind(hashes,hk['native_paths'][s])) for s in close}
    volume=pd.DataFrame({s:raw[s].volume.reindex(close.index) for s in close})
    actions=event_map(cfg['hk_corporate_actions'],close.index,close.columns)
    return close,returns,volume,actions,raw,segments


def volume_parity_and_base(item,volume,dates,score_policy,hashes):
    sources=yaml.safe_load(bind(hashes,item['bridge'],item['bridge_sha256']).read_text())['sources']
    score_field=f'score_monthly_{score_policy}'
    base=pd.DataFrame(np.nan,index=dates,columns=volume.columns)
    compared=rounded=0
    max_abs=0.
    for row in sources:
        symbol=row['symbol']
        path=bind(hashes,row['path'],item['input_hashes'][row['path']])
        if symbol not in base:
            continue
        data=frame(path,usecols=['date','volume',score_field])
        prior=data.volume.dropna()
        current=volume[symbol].reindex(prior.index)
        assert current.notna().all(),(symbol,current.index[current.isna()].tolist()[:5])
        x,y=current.to_numpy(),prior.to_numpy()
        assert np.allclose(x,y,rtol=1e-12,atol=1e-8),(symbol,float(np.max(np.abs(x-y))))
        if len(x):
            max_abs=max(max_abs,float(np.max(np.abs(x-y))))
        rounded+=int(np.sum(x!=y))
        compared+=len(x)
        base[symbol]=data[score_field].reindex(dates)
    return base,dict(overlap_observations=compared,within_roundoff_not_exact=rounded,max_abs_volume_difference=max_abs)


def future_labels(market,close,returns,actions,raw,cfg,dates):
    results={}
    support=[]
    endpoints={'5_sessions':close.index[close.index.get_indexer(dates)+5],
               'next_month_end':pd.DatetimeIndex([*dates[1:],pd.Timestamp(cfg['end_date'])])}
    assert all((end>dates).all() for end in endpoints.values())
    for name,ends in endpoints.items():
        labels=pd.DataFrame(np.nan,index=dates,columns=close.columns)
        if market=='US':
            for day,end in zip(dates,ends,strict=True):
                selection=returns.loc[(returns.index>day)&(returns.index<=end)]
                labels.loc[day]=(1+selection).prod(min_count=len(selection))-1
                for symbol,events in actions.items():
                    if any(day<event<=end for event in events):
                        labels.at[day,symbol]=np.nan
                        support.append(dict(symbol=symbol,observation_date=str(day.date()),horizon=name))
        else:
            spans=pd.Series(close.index.get_indexer(ends)-close.index.get_indexer(dates),index=dates)
            for symbol in labels:
                events=[e for e in cfg['hk_corporate_actions'] if e['symbol']==symbol]
                for h in sorted(map(int,spans.unique())):
                    selected=spans.index[spans.eq(h)]
                    outcome=dividend_holding_labels(raw[symbol],symbol=symbol,
                        events=[e for e in events if e['kind']=='dividend'],
                        non_dividend_events=[e for e in events if e['kind']!='dividend'],
                        fx_observations=cfg['hk_dividend_fx_observations'],horizon=h,max_fx_age_days=14)
                    labels.loc[selected,symbol]=outcome.values.reindex(selected)
                    support.extend(dict(horizon=name,**r) for r in outcome.censoring
                                   if pd.Timestamp(r['observation_date']) in selected)
        results[name]=(labels,ends)
    return results,support


def run_factor_analysis(out,scores,labelsets,dates,split):
    result=[]
    for horizon,(labels,ends) in labelsets.items():
        periods={'all':np.ones(len(dates),dtype=bool),'train':ends<split,'replay':dates>=split}
        for kind,mask in periods.items():
            target=out/'diagnostics'/horizon/kind
            target.mkdir(parents=True)
            label_path=target/'returns.csv'
            labels.loc[mask].to_csv(label_path,index_label='date')
            y=pd.read_csv(label_path,index_col=0,parse_dates=True)
            for name,data in scores.items():
                path=target/(name+'.csv')
                data.where(labels.notna()).loc[mask].to_csv(path,index_label='date')
                artifact=target/'artifacts'/name
                receipt=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(label_path),
                                                               output_dir=str(artifact),n_groups=5))
                assert receipt['status']=='ok',(horizon,kind,name,receipt)
                x=pd.read_csv(path,index_col=0,parse_dates=True)
                ic=pd.read_csv(artifact/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
                for day,value in ic.items():
                    valid=x.loc[day].notna()&y.loc[day].notna()
                    expected=spearmanr(x.loc[day,valid],y.loc[day,valid]).statistic
                    assert abs(value-expected)<1e-10 or (pd.isna(value) and pd.isna(expected))
                group=pd.read_csv(artifact/'group_equity.csv',index_col=0)
                assert group.shape==(int(mask.sum()),5)
                result.append(dict(horizon=horizon,split=kind,factor=name,result=receipt,
                    group_final=group.iloc[-1].to_dict(),group_sha256=sha(artifact/'group_equity.csv')))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cohort',required=True)
    parser.add_argument('--revision',default='v1')
    args=parser.parse_args()
    cohort=args.cohort
    out=HERE/'runtime'/f'inputs_{cohort}_{args.revision}'
    out.mkdir(parents=True)
    protocol=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    hashes={}
    paths={name:bind(hashes,row['path'],row['sha256']) for name,row in protocol['inputs'].items()}
    rules=protocol['cohorts'][cohort]
    market=rules['market']
    item=read(paths[cohort])['markets'][market]
    cfg=read(bind(hashes,item['base_config'],item['base_config_sha256']))
    dates=pd.DatetimeIndex(item['calendars']['monthly']['decisions'])
    close,returns,volume,actions,raw,segments=inputs(market,paths,cohort,item,cfg,hashes)
    base,parity=volume_parity_and_base(item,volume,dates,rules['score_policy'],hashes)
    volume=volume.copy()
    for symbol,days in actions.items():
        volume.loc[list(days),symbol]=np.nan
    if segments is not None:
        volume=volume.where(segments.ge(0)&segments.eq(segments.shift()))
    registry=Registry()
    assert registry.health()['failed']==0
    alpha_id=protocol['factor']['id']
    relative=registry.compute(alpha_id,{'volume':volume}).reindex(dates)
    rank_check=scalar_rank(volume,relative,dates)
    pivot=dates[len(dates)//2]
    perturbed=volume.copy()
    perturbed.loc[perturbed.index>pivot]*=4
    alternative=registry.compute(alpha_id,{'volume':perturbed}).reindex(dates)
    pd.testing.assert_frame_equal(alternative.loc[:pivot],relative.loc[:pivot],check_exact=True)
    common=base.notna()&relative.notna()
    assert common.sum(axis=1).min()>=max(5,rules['top_k'])
    base_rank=base.where(common).rank(axis=1,pct=True)
    factor_rank=relative.where(common).rank(axis=1,pct=True)
    result=combine_factors({'base':base_rank,'volume':factor_rank},method='explicit',
                          weights={'base':.75,'volume':.25},standardize=False)
    blend=result.composite.where(common)
    pd.testing.assert_frame_equal(blend,base_rank*.75+factor_rank*.25,check_exact=True)
    scores=dict(baseline=base_rank,raw_relative_volume=relative.where(common),volume_blend=blend)
    labelsets,censored=future_labels(market,close,returns,actions,raw,cfg,dates)
    labelsets={name:(labels.where(common),ends) for name,(labels,ends) in labelsets.items()}
    receipts=run_factor_analysis(out,scores,labelsets,dates,pd.Timestamp(rules['replay_split']))
    assert len(receipts)==18
    files={}
    for policy in rules['policies']:
        path=out/(policy+'.csv')
        scores[policy].to_csv(path,index_label='date')
        files[policy]=dict(path=str(path),sha256=sha(path))
        bind(hashes,path,files[policy]['sha256'])
    item['scores']=files
    item['volume_factor']=alpha_id
    item.pop('budget_path',None)
    item.pop('budget_sha256',None)
    save(out/'factor_receipts.json',receipts)
    save(out/'censored_labels.json',censored)
    save(out/'input_review.json',dict(cohort=cohort,decisions=len(dates),base_cells=int(base.notna().sum().sum()),
        common_cells=int(common.sum().sum()),min=int(common.sum(axis=1).min()),max=int(common.sum(axis=1).max()),
        masked_action_dates=sum(len(v) for v in actions.values()),
        label_cells={name:int(x[0].notna().sum().sum()) for name,x in labelsets.items()},
        volume_parity=parity,rank_check=rank_check,future_perturbation_invariant=True))
    owners=[HERE/'protocol.json',HERE/'freeze_receipt.json',Path(__file__),
            ROOT/'agent/src/factors/zoo/core/equity_relative_volume_50.py',
            ROOT/'agent/src/factors/registry.py',ROOT/'agent/src/quantlib/combination.py',
            ROOT/'agent/src/tools/factor_analysis_tool.py',ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py']
    for owner in owners:
        bind(hashes,owner)
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(out/'prepared.json',dict(cohort=cohort,protocol_sha256=sha(HERE/'protocol.json'),
         source_and_input_hashes=hashes,markets={market:item}))
    print('PREPARED',cohort,18,'native calls',int(common.sum().sum()),'stock-months',flush=True)


if __name__=='__main__':
    main()
