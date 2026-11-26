"""Admit gold quotes and stage one native book; do not compose account returns."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
import json
import numpy as np
import pandas as pd
import yaml
from src.factors.registry import Registry
from src.quantlib.multi_asset_strategies import monthly_trend
from common import HERE,ROOT,STUDIES,read,save,sha


def frame(path):return pd.read_csv(path,index_col=0,parse_dates=True,float_precision='round_trip')


def main():
    p=read(HERE/'protocol.json')
    assert sha(HERE/'protocol.json')==read(HERE/'freeze_receipt.json')['protocol_sha256']
    for v in p['inputs'].values():assert sha(v['path'])==v['sha256'],v['path']
    source=read(p['inputs']['prepared']['path']);old=deepcopy(source['markets']['HK']);cfg=read(old['base_config'])
    assert sha(old['base_config'])==old['base_config_sha256'] and sha(old['bridge'])==old['bridge_sha256']
    hashes={};remapped=[]
    for path,h in source['source_and_input_hashes'].items():
        if sha(path)==h:hashes[path]=h
        else:
            assert path==str(ROOT/'agent/backtest/loaders/monthly_volatility_inputs.py')
            archive=STUDIES/'equity_downside_semivariance_native_20261111_v1/runtime/US_early_sources_check_v1/owner_sources/agent/backtest/loaders/monthly_volatility_inputs.py'
            assert sha(archive)==h;hashes[str(archive)]=h;remapped.append(dict(original=path,archive=str(archive),sha256=h,reason='Reuse frozen scores and archived diagnostic source; no current recomputation'))
    bridge=yaml.safe_load(Path(old['bridge']).read_text())
    for path,h in old['input_hashes'].items():assert sha(path)==h
    raw={r['symbol']:frame(r['path']) for r in bridge['sources']};baseline=frame(p['inputs']['stock_scores']['path'])
    reference=raw['2800.HK'];calendar=reference.index
    assert calendar.is_unique and calendar.is_monotonic_increasing
    pieces=[]
    for year in range(2020,2027):
        payload=read(p['inputs']['gold_'+str(year)]['path'])
        rows=payload['data']['hk02840']['day']
        f=pd.DataFrame([r[:6] for r in rows],columns=['date','open','close','high','low','volume']).set_index('date').astype(float)
        f.index=pd.to_datetime(f.index);pieces.append(f)
    gold=pd.concat(pieces).sort_index()
    assert gold.index.is_unique and (gold[['open','high','low','close']]>0).all().all() and gold.volume.ge(0).all()
    assert np.isfinite(gold.to_numpy()).all() and (gold.low<=gold[['open','close']].min(axis=1)).all() and (gold.high>=gold[['open','close']].max(axis=1)).all()
    y=read(p['inputs']['gold_yahoo']['path'])['chart']['result'][0]
    assert y['meta']['currency']=='HKD' and not y.get('events',{}).get('dividends') and not y.get('events',{}).get('splits')
    index=pd.to_datetime(y['timestamp'],unit='s',utc=True).tz_convert(y['meta']['exchangeTimezoneName']).tz_localize(None).normalize()
    yf=pd.DataFrame(y['indicators']['quote'][0],index=index)
    both=gold.join(yf,lsuffix='_t',rsuffix='_y',how='inner')
    valid=both.volume_t.gt(0)&both.volume_y.gt(0)&both.close_y.gt(0)
    rel=(both.loc[valid,'close_t']/both.loc[valid,'close_y']-1).abs();ratios=both.loc[valid,'volume_t']/both.loc[valid,'volume_y']
    assert rel.max()<.003 and .98<ratios.median()<1.02
    out=HERE/'runtime/inputs_v1';out.mkdir(parents=True,exist_ok=False)
    missing=calendar.difference(gold.index);assert len(missing)==0,list(missing)
    gold=gold.loc[:'2026-09-30'];gold.to_csv(out/'gold_all_history.csv')
    months=gold.groupby(gold.index.to_period('M')).tail(1).index
    decisions=pd.DatetimeIndex(old['calendars']['monthly']['decisions']);executions=pd.DatetimeIndex(old['calendars']['monthly']['executions'])
    assert decisions.isin(months).all()
    trend=monthly_trend(gold.close,months,10).reindex(decisions)
    assert gold.close.reindex(months).rolling(10,min_periods=10).mean().reindex(decisions).notna().all()
    # Independent scalar source rule; equality retains prior known state.
    previous=0.;scalar={}
    values=gold.close.reindex(months)
    for i,day in enumerate(months):
        if i<9:expected=0.
        else:
            mean=sum(values.iloc[i-9:i+1])/10
            expected=1. if values.iloc[i]>mean else 0. if values.iloc[i]<mean else previous
        scalar[day]=expected;previous=expected
    np.testing.assert_allclose(trend,[scalar[d] for d in decisions],rtol=0,atol=0)
    changed=gold.close.copy();pivot=decisions[35];changed.loc[changed.index>pivot]*=3
    alternate=monthly_trend(changed,months,10).reindex(decisions)
    pd.testing.assert_series_equal(trend.loc[:pivot],alternate.loc[:pivot],check_exact=True)
    exits=calendar[(calendar>='2026-09-01')&(calendar<='2026-09-30')]
    schedule=dict(zip(executions.strftime('%Y-%m-%d'),decisions.strftime('%Y-%m-%d')))
    for day in exits:schedule[day.date().isoformat()]=calendar[calendar.get_loc(day)-1].date().isoformat()
    schedule=dict(sorted(schedule.items()));obs=list(schedule.values());exe=list(schedule)
    gate_by_execution={day:0. if day in exits.strftime('%Y-%m-%d') else float(trend.loc[decision]) for day,decision in schedule.items()}
    plan=dict(stock_members=list(baseline),gold_gate_by_execution=gate_by_execution,exit_executions=exits.strftime('%Y-%m-%d').tolist())
    save(out/'portfolio_plan.json',plan)
    entries=[]
    gold_native=gold.reindex(calendar).copy();gold_native['active']=1;gold_native['core_member']=0
    raw['2840.HK']=gold_native
    # Stock score files are copied verbatim: only execution scheduling changes.
    for symbol,q in raw.items():
        path=out/(symbol+'.csv');q.to_csv(path,index_label='date')
        entries.append(dict(symbol=symbol,type='csv',path=str(path),columns={}))
    newbridge=out/'bridge.yaml';newbridge.write_text(yaml.safe_dump(dict(sources=entries),sort_keys=False))
    cfg.pop('artifact_id',None);cfg.pop('bench_type',None)
    cfg.update(codes=[e['symbol'] for e in entries],hk_capacity_execution='partial',rebalance_mask=exe)
    cfg['hk_lot_sizes']['2840.HK']=5
    cfg['hk_board_lot_reductions']=[dict(symbol='2840.HK',old_lot=5,new_lot=1,effective_date='2025-06-30',
        known_at='2025-05-31T00:59:59+08:00',shares_unchanged=True,
        source=p['references'][2],source_file=p['inputs']['gold_lot2025']['path'],source_sha256=p['inputs']['gold_lot2025']['sha256'],
        availability_model='Issuer date30May2025 at HK day-end plus1h; current source archive, not feed-vintage certification')]
    save(out/'base_config.json',cfg)
    scores={}
    for policy in p['policies']:
        path=out/(policy+'.csv');Path(path).write_bytes(Path(p['inputs']['stock_scores']['path']).read_bytes())
        scores[policy]=dict(path=str(path),sha256=sha(path))
    prior=read(p['inputs']['prior_results']['path'])
    controls=[a for a in prior['accounts'] if a['cohort']=='HK' and a['policy']=='baseline']
    assert len(controls)==4 and all(a['complete'] for a in controls)
    save(out/'prior_stock_accounts.json',controls)
    (out/'factor_receipts.json').write_bytes(Path(p['inputs']['factor_diagnostics']['path']).read_bytes())
    registry=Registry();save(out/'registry_metadata.json',{f:registry.get(f).meta for f in ['core_momentum_252_21','core_equity_total_volatility_monthly']})
    info=dict(bridge=str(newbridge),bridge_sha256=sha(newbridge),base_config=str(out/'base_config.json'),base_config_sha256=sha(out/'base_config.json'),
        input_hashes={e['path']:sha(e['path']) for e in entries},calendars={'monthly':dict(decisions=obs,executions=exe)},
        scores=scores,portfolio_plan=str(out/'portfolio_plan.json'),prior_run=controls[0]['run_dir'])
    hashes.update({v['path']:v['sha256'] for v in p['inputs'].values()})
    for f in [Path(__file__),out/'portfolio_plan.json',out/'prior_stock_accounts.json']:
        hashes[str(f)]=sha(f)
    save(out/'prepared.json',dict(cohort='HK',protocol_sha256=sha(HERE/'protocol.json'),source_and_input_hashes=hashes,markets={'HK':info}))
    (out/'protocol.json').write_bytes((HERE/'protocol.json').read_bytes())
    save(HERE/'input_verification.json',dict(gold_source_rows=len(gold),native_sessions=len(calendar),stock_members=len(baseline.columns),
        ordinary_monthly_decisions=len(decisions),execution_sessions=len(schedule),exit_sessions=len(exits),exit_start=str(exits[0].date()),
        complete_gold_quotes=True,volume_in_shares=True,overlap_executable_sessions=int(valid.sum()),maximum_close_relative_difference=float(rel.max()),median_volume_ratio=float(ratios.median()),
        independent_trend_rule_verified=True,future_gold_prices_invariant=True,monthly_volatility_owner_archived=remapped,
        new_market_requests=3,new_primary_document_requests=1,new_dividend_data_requests=0,new_factor_diagnostics=0,
        reused_factor_diagnostic_receipts=len(read(out/'factor_receipts.json')),production_eligible=False))
    print('PREPARED',len(gold),'gold rows;',len(schedule),'native execution sessions;',len(exits),'planned exits;24 attempts;no new dividends')


if __name__=='__main__':main()
