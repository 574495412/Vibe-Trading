"""Run native residual-volatility factor diagnostics and prepare account inputs."""
import argparse
import csv
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

from common import HERE, ROOT, read, save, sha

sys.path.insert(0,str(ROOT/'agent'))
from backtest.dividend_features import dividend_holding_labels
from backtest.engines.global_equity import GlobalEquityEngine
from backtest.loaders.monthly_volatility_inputs import lagged_monthly_moments, read_french_daily, session_returns
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool

OHLCV = ('open','high','low','close','volume')
RISK_FACTORS = {'residual':'core_equity_residual_volatility_monthly','total':'core_equity_total_volatility_monthly'}


def checked(hashes,path,digest=None):
    path=Path(path)
    actual=sha(path)
    assert digest is None or actual==digest,path
    assert str(path) not in hashes or hashes[str(path)]==actual,path
    hashes[str(path)]=actual
    return path


def price_panel(path):
    return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def momentum(registry,close,decisions):
    return registry.compute('core_momentum_252_21',
        {'close':close,'cash_dividend':close*0,'split_ratio':close*0+1}).reindex(decisions)


def us_inputs(paths,cfg,decisions,ends,registry,hashes,closures=()):
    assert not closures
    close=price_panel(paths['us_total_return'])
    ref=price_panel(paths['us_momentum_admission'])
    actions=read(paths['us_nonordinary_mask'])
    returns,censored=session_returns(close,market='XNYS',nonordinary_actions=actions)
    receipt=read(paths['us_ff_daily_receipt'])
    french_path=checked(hashes,receipt['path'],receipt['sha256'])
    french=read_french_daily(french_path,expected_vintage='202609').reindex(returns.index)
    excess=returns.sub(french['RF'],axis=0)
    regressors=french[['Mkt-RF','SMB','HML']]
    assert excess.columns.equals(close.columns) and len(close.columns)==495

    m=momentum(registry,close,decisions).where(ref.reindex(decisions).notna())
    a=registry.compute('core_momentum_acceleration_231_21',{'close':close}).reindex(decisions).where(ref.reindex(decisions).notna())
    meta=read(paths['filing_inputs'])['acceleration_filing']
    spy_path=next(path for path in meta['extra_input_hashes'] if path.endswith('/inputs/SPY.US.csv'))
    spy=price_panel(checked(hashes,spy_path,meta['extra_input_hashes'][spy_path])).total_return
    helper_spec=importlib.util.spec_from_file_location('frozen_filing_inputs',paths['filing_helper'])
    helper=importlib.util.module_from_spec(helper_spec)
    helper_spec.loader.exec_module(helper)
    events=read(paths['filing_events'])
    selected={s:[e for e in values if pd.Timestamp(e['decision']) in decisions] for s,values in events.items()}
    f=registry.compute('core_filing_response_excess_return',helper.window_panels(close,spy,m,selected)).reindex_like(m)
    label_source=price_panel(paths['us_labels'])
    labels=label_source.reindex(ends.to_period('M').end_time.normalize())
    labels.index=decisions
    for day,end in zip(decisions,ends,strict=True):
        valid=labels.loc[day].notna()
        np.testing.assert_allclose(labels.loc[day,valid],(close.loc[end]/close.loc[day]-1)[valid],atol=1e-10,rtol=1e-12)
    return close,excess,regressors,{'momentum':m,'acceleration':a,'filing':f},m.notna()&a.notna(),labels,censored,[]


def hk_inputs(paths,cfg,decisions,ends,registry,hashes,closures):
    source=read(paths['hk_features'])
    for path,digest in source['input_hashes'].items():
        checked(hashes,path,digest)
    folder=Path(source['features_path'])
    members=source['members']
    close=price_panel(checked(hashes,folder/'cash_reinvestment_feature.csv'))
    segments=price_panel(checked(hashes,folder/'segments.csv'))
    assert set(close.columns)==set(members)|{'2800.HK'}
    returns,censored=session_returns(close,market='XHKG',nonordinary_actions=cfg['hk_corporate_actions'],
                                     segments=segments,verified_closures=list(closures))
    raw={symbol:price_panel(checked(hashes,source['native_paths'][symbol])) for symbol in members}
    m=momentum(registry,close[members],decisions)
    eligible=pd.DataFrame({s:raw[s].active.eq(1)&raw[s].core_member.eq(1) for s in members})
    eligible &= segments[members].eq(segments[members].shift(252)) & segments[members].ge(0)
    labels=pd.DataFrame(np.nan,index=decisions,columns=members)
    spans=pd.Series(close.index.get_indexer(ends)-close.index.get_indexer(decisions),index=decisions)
    assert spans.gt(0).all()
    label_censoring=[]
    for symbol in members:
        events=[e for e in cfg['hk_corporate_actions'] if e['symbol']==symbol]
        for horizon in sorted(map(int,spans.unique())):
            dates=spans.index[spans.eq(horizon)]
            result=dividend_holding_labels(raw[symbol],symbol=symbol,
                events=[e for e in events if e['kind']=='dividend'],
                non_dividend_events=[e for e in events if e['kind']!='dividend'],
                fx_observations=cfg['hk_dividend_fx_observations'],horizon=horizon,max_fx_age_days=14)
            labels.loc[dates,symbol]=result.values.reindex(dates)
            label_censoring.extend(r for r in result.censoring if pd.Timestamp(r['observation_date']) in dates)
    return close[members],returns[members],returns[['2800.HK']],{'momentum':m},eligible.reindex(decisions)&m.notna(),labels,censored,label_censoring


def calculate_risk(registry,close,returns,regressors,decisions):
    moments,coverage=lagged_monthly_moments(returns,regressors,decisions)
    scores={name:registry.compute(factor,{'close':close.reindex(decisions),**moments})
            for name,factor in RISK_FACTORS.items()}
    count=0
    error=0.
    unknown=0
    periods=returns.index.to_period('M')
    for day in decisions:
        form=periods == day.to_period('M')-1
        x=regressors.loc[form].to_numpy(dtype=float)
        design=np.column_stack([np.ones(len(x)),x])
        estimable=len(x)>=15 and np.isfinite(x).all() and np.linalg.matrix_rank(design)==design.shape[1]
        for col in returns:
            y=returns.loc[form,col].to_numpy(dtype=float)
            actual=scores['residual'].at[day,col]
            if not (estimable and np.isfinite(y).all() and np.isfinite(close.at[day,col]) and close.at[day,col]>0):
                assert pd.isna(actual) and pd.isna(scores['total'].at[day,col])
                unknown+=1
                continue
            beta=np.linalg.lstsq(design,y,rcond=None)[0]
            expected=-np.std(y-design@beta,ddof=1)
            assert np.isfinite(actual)
            error=max(error,abs(expected-actual),abs(scores['total'].at[day,col]+np.std(y,ddof=1)))
            count+=1
    assert error<1e-10 and count
    pivot=decisions[len(decisions)//2]
    change=returns.copy()
    drivers=regressors.copy()
    change.loc[pivot.to_period('M').start_time:] *= 1.7
    drivers.loc[pivot.to_period('M').start_time:,drivers.columns[0]] *= .83
    changed,_=lagged_monthly_moments(change,drivers,decisions)
    for field,frame in changed.items():
        pd.testing.assert_frame_equal(frame.loc[:pivot],moments[field].loc[:pivot],check_exact=True)
    return scores,moments,dict(coverage=coverage,scalar_cells=count,unknown_cells=unknown,
        max_scalar_error=error,future_perturbation_through=str(pivot.date()))


def make_scores(components,risk,eligible):
    common=eligible & risk['residual'].notna() & risk['total'].notna()
    inputs={name:frame.where(common) for name,frame in {**components,**risk}.items()}
    ranks={name:frame.rank(axis=1,pct=True) for name,frame in inputs.items()}
    def mix(**frames):
        return combine_factors(frames,method='equal',standardize=False).composite.where(common)
    baseline=ranks['momentum']
    if 'acceleration' in ranks:
        price=(2*baseline+ranks['acceleration'])/3
        baseline=mix(price=price,filing=ranks['filing'])
    scores=dict(baseline=baseline,residual=ranks['residual'],
                baseline_residual=mix(baseline=baseline,residual=ranks['residual']),
                baseline_total=mix(baseline=baseline,total=ranks['total']))
    assert all(frame.notna().equals(common) for frame in scores.values())
    return inputs,scores,common


def diagnostics(out,components,scores,labels,decisions,ends,replay):
    masks={'all':np.ones(len(decisions),dtype=bool),'train':ends<replay,'replay':decisions>=replay}
    receipts=[]
    for split,mask in masks.items():
        folder=out/'diagnostics'/split
        folder.mkdir(parents=True)
        label_path=folder/'returns.csv'
        labels.loc[mask].to_csv(label_path,index_label='date')
        serialized_labels=pd.read_csv(label_path,index_col=0,parse_dates=True)
        for name,frame in {**{f'raw_{k}':v for k,v in components.items()},**scores}.items():
            path=folder/(name+'.csv')
            values=frame.where(labels.notna()).loc[mask]
            values.to_csv(path,index_label='date')
            target=folder/'artifacts'/name
            result=json.loads(FactorAnalysisTool().execute(factor_csv=str(path),return_csv=str(label_path),
                                                           output_dir=str(target),n_groups=5))
            assert result['status']=='ok',result
            serialized_values=pd.read_csv(path,index_col=0,parse_dates=True)
            ic=pd.read_csv(target/'ic_series.csv',index_col=0,parse_dates=True).iloc[:,0]
            for day,value in ic.items():
                keep=serialized_values.loc[day].notna() & serialized_labels.loc[day].notna()
                expected=spearmanr(serialized_values.loc[day,keep],serialized_labels.loc[day,keep]).statistic
                assert abs(value-expected)<1e-10 or (pd.isna(value) and pd.isna(expected)), (split,name,day,value,expected)
            groups=pd.read_csv(target/'group_equity.csv',index_col=0)
            assert len(groups)==int(mask.sum()) and len(groups.columns)==5
            receipts.append(dict(factor=name,split=split,result=result,factor_csv=str(path),
                return_csv=str(label_path),group_final=groups.iloc[-1].to_dict(),group_sha256=sha(target/'group_equity.csv')))
    return receipts


def bridge_inputs(out,item,decisions,policies,scores,benchmark,hashes):
    bridge=checked(hashes,item['bridge'],item['bridge_sha256'])
    sources=[]
    quote_cells=0
    fields=[f'score_monthly_{p}' for p in policies]+['decision_monthly']
    for entry in yaml.safe_load(bridge.read_text())['sources']:
        path=checked(hashes,entry['path'],item['input_hashes'][entry['path']])
        symbol=entry['symbol']
        target=out/'quotes'/(symbol+'.csv')
        target.parent.mkdir(exist_ok=True)
        with path.open(newline='') as original,target.open('w',newline='') as output:
            writer=csv.DictWriter(output,fieldnames=['date',*OHLCV,*fields])
            writer.writeheader()
            for row in csv.DictReader(original):
                day=pd.Timestamp(row['date'])
                emitted={k:row[k] for k in ('date',*OHLCV)}
                is_decision=day in decisions
                emitted['decision_monthly']=int(is_decision)
                for name in policies:
                    value=np.nan
                    if is_decision:
                        if name=='benchmark':
                            value=1. if symbol==benchmark else np.nan
                        elif symbol in scores[name]:
                            value=scores[name].at[day,symbol]
                    emitted[f'score_monthly_{name}']='' if pd.isna(value) else repr(float(value))
                writer.writerow(emitted)
                quote_cells+=5
        np.testing.assert_array_equal(price_panel(path)[list(OHLCV)].to_numpy(),
                                      price_panel(target)[list(OHLCV)].to_numpy())
        sources.append(dict(symbol=symbol,type='csv',path=str(target),columns={name:name for name in fields}))
    result=out/'data_bridge.yaml'
    result.write_text(yaml.safe_dump(dict(sources=sources)))
    return result,sources,quote_cells


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--batch',required=True)
    args=parser.parse_args()
    out=HERE/'runtime'/args.batch
    out.mkdir()
    protocol_path=HERE/'protocol.json'
    protocol=read(protocol_path)
    assert sha(protocol_path)==read(HERE/'freeze_receipt.json')['protocol_sha256']
    hashes={}
    paths={name:checked(hashes,row['path'],row['sha256']) for name,row in protocol['inputs'].items()}
    refs=read(HERE/'sources.json')
    assert refs['opap.txt']['http']==refs['ang_2006_working.pdf']['http']==200
    checked(hashes,HERE/'sources.json')
    for row in refs.values():
        if row.get('path'):
            checked(hashes,row['path'],row['sha256'])
    prior_reference=HERE.parent/'broad_trend_combinations_20261105_v1/references/ZZ0_RealizedVol_IdioVol3F_ReturnSkew3F.py.txt'
    assert sha(prior_reference)==refs['opap.txt']['sha256']
    checked(hashes,prior_reference)
    registry=Registry()
    assert registry.health()['failed']==0
    markets={}
    result={}
    receipts=[]
    for market,loader in [('US',us_inputs),('HK',hk_inputs)]:
        folder=out/market
        folder.mkdir()
        rules=protocol['markets'][market]
        item=read(paths[market])['markets'][market]
        cfg=read(checked(hashes,item['base_config'],item['base_config_sha256']))
        cfg.pop('artifact_id',None)
        cfg.pop('bench_type',None)
        closures={}
        if market=='HK':
            closure_path=checked(hashes,HERE/'hk_closures.json')
            closures=read(closure_path)
            assert set(closures)=={'2023-09-01','2023-09-08'}
            for day,record in closures.items():
                assert record['date']==day and record['trading_closed'] and record['clearing_and_settlement_closed']
                checked(hashes,record['path'],record['sha256'])
                assert day in cfg['hk_settlement_dates']
            cfg['hk_settlement_dates']=[day for day in cfg['hk_settlement_dates'] if day not in closures]
            save(folder/'settlement_amendment.json',dict(removed_dates=closures,
                 before_config_sha256=item['base_config_sha256'],prior_runs_retained=True,
                 change='Remove HKEX-confirmed closed days from risk and native settlement calendars'))
        GlobalEquityEngine(cfg,market=market.lower())
        dates=item['calendars']['monthly']
        decisions=pd.DatetimeIndex(dates['decisions'])
        ends=pd.DatetimeIndex([*decisions[1:],pd.Timestamp(cfg['end_date'])])
        close,returns,regressors,components,eligible,labels,censored,censor_labels=loader(paths,cfg,decisions,ends,registry,hashes,closures)
        observed_executions=returns.index[returns.index.get_indexer(decisions)+1].strftime('%Y-%m-%d').tolist()
        assert observed_executions==dates['executions']
        risk,moments,risk_audit=calculate_risk(registry,close,returns,regressors,decisions)
        risk_audit['action_months']=censored
        risk_audit['label_censoring']=censor_labels
        inputs,scores,common=make_scores(components,risk,eligible)
        assert common.sum(axis=1).min()>=rules['top_k']
        corr={f'residual_{k}':float(inputs['residual'].corrwith(inputs[k],axis=1,method='spearman').mean())
              for k in ('momentum','total')}
        # The study explicitly compares two potentially similar risk signals.
        # Record high correlation instead of silently picking a new comparator.
        for name,frame in {**moments,**risk}.items():
            target=folder/(name+'.csv')
            frame.to_csv(target,index_label='date')
            checked(hashes,target)
        labels=labels.where(common)
        diagnostics_rows=diagnostics(folder,inputs,scores,labels,decisions,ends,pd.Timestamp(rules['replay_split']))
        receipts.extend(dict(market=market,**r) for r in diagnostics_rows)
        bridge,sources,cells=bridge_inputs(folder,item,decisions,rules['policies'],scores,rules['benchmark'],hashes)
        save(folder/'base_config.json',cfg)
        save(folder/'risk_audit.json',risk_audit)
        markets[market]=dict(bridge=str(bridge),bridge_sha256=sha(bridge),
            base_config=str(folder/'base_config.json'),base_config_sha256=sha(folder/'base_config.json'),
            input_hashes={s['path']:sha(s['path']) for s in sources},calendars=item['calendars'])
        result[market]=dict(decisions=len(decisions),native_factor_diagnostics=len(diagnostics_rows),
            common_min=int(common.sum(axis=1).min()),common_max=int(common.sum(axis=1).max()),
            common_stock_months=int(common.sum().sum()),label_cells=int(labels.notna().sum().sum()),
            rank_correlations=corr,quote_cells_exact=cells,ols_audit=risk_audit)
        print('PREPARED',market,len(diagnostics_rows),'native diagnostics',result[market]['common_stock_months'],'common stock-months',flush=True)

    (out/'protocol.json').write_bytes(protocol_path.read_bytes())
    save(out/'factor_receipts.json',receipts)
    for file in [Path(__file__),HERE/'signal_engine.py',protocol_path,HERE/'freeze_receipt.json',
        ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py',ROOT/'agent/src/factors/registry.py',
        ROOT/'agent/src/quantlib/combination.py',ROOT/'agent/src/tools/factor_analysis_tool.py',
        ROOT/'agent/src/skills/factor-research/SKILL.md',ROOT/'agent/src/skills/multi-factor/SKILL.md',
        ROOT/'agent/src/skills/strategy-dev-manager/SKILL.md']:
        checked(hashes,file)
    for name in protocol['factor_ids']:
        checked(hashes,importlib.util.find_spec(registry.get(name).module_path).origin)
    save(out/'prepared.json',dict(protocol_sha256=sha(protocol_path),markets=markets,source_and_input_hashes=hashes))
    save(HERE/'screen_summary.json',dict(markets=result,receipts=receipts,independent_oos=False))


if __name__=='__main__':
    main()
