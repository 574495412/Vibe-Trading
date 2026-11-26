"""Original quotes -> explicit native chart inputs -> frozen probabilities;no NAV."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import yaml
import pyarrow.dataset as ds

from backtest.loaders.chart_image_inputs import render_chart_20
from backtest.loaders.chart_warmup_inputs import cached_chart_context

HERE=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')


def require_complete_inputs():
    receipt=HERE/'runtime/inputs/receipt.json'
    if not receipt.exists() or read(receipt)['status']!='complete':
        raise RuntimeError('Complete fixed42decision chart inputs and inference required')
    value=read(receipt)
    if value['snapshots']!=20790 or value['decisions']!=42 or value['symbols']!=495:
        raise ValueError('Full chart cohort required')
    return value


def main():
    protocol=read(HERE/'validation_protocol.json')
    dependencies=dict(protocol['source_dependencies'])
    for path,digest in dependencies.items():assert sha(path)==digest,path
    parent=read(protocol['parent_prepared'])['markets']['US']
    for path,digest in parent['input_hashes'].items():assert sha(path)==digest,path
    dependencies.update(parent['input_hashes'])
    bridge=yaml.safe_load(Path(parent['bridge']).read_text())
    dependencies[parent['bridge']]=sha(parent['bridge'])
    dates=pd.DatetimeIndex(parent['calendars']['monthly']['decisions'])
    codes=pd.read_csv(protocol['price_label_path'],nrows=0,index_col=0).columns.tolist()
    mask=pd.read_csv(protocol['nonordinary_path'],index_col=0,parse_dates=True)
    assert list(mask.columns)==codes and all(pd.api.types.is_bool_dtype(t) for t in mask.dtypes)
    calendar=xcals.get_calendar('XNYS',start=mask.index[0],end=mask.index[-1])
    clocks=read(protocol['decision_clocks'])
    spans={day:calendar.sessions[calendar.sessions<=day][-39:] for day in dates}
    assert all(len(span)==39 and span[-1]==day for day,span in spans.items())
    for day in dates:
        assert pd.Timestamp(calendar.schedule.loc[day,'close'])<=pd.Timestamp(clocks[str(day.date())]['asof'])
    followup=protocol['warmup_completion']
    start=str(min(span[0] for span in spans.values()).date())
    end=read(protocol['parent_input_rejection'])['failed_decisions'][-1]['decision']
    nominal=ds.dataset(followup['nominal_ohlc_source']).to_table(filter=
        (ds.field('date')>=start)&(ds.field('date')<=end)&
        ds.field('historical_symbol').isin([s[:-3] for s in codes])).to_pandas()
    volumes=ds.dataset(followup['raw_volume_source']).to_table(columns=['date','ticker','volume','source'],filter=
        (ds.field('date')>=pd.Timestamp(start).to_pydatetime())&
        (ds.field('date')<=pd.Timestamp(end).to_pydatetime())&
        ds.field('ticker').isin(nominal['package_label'].dropna().unique().tolist())).to_pandas()
    nominal_groups={k:v for k,v in nominal.groupby('historical_symbol',sort=False)}
    empty_nominal=nominal.iloc[:0]
    cache=read(HERE/'cache_reuse_implementation.json');prior=Path(cache['parent_inputs'])
    assert sha(prior/'images.npy')==cache['parent_images_sha256']
    assert sha(prior/'probabilities.npy')==cache['parent_probabilities_sha256']
    assert sha(prior/'rejected_snapshots.json')==cache['parent_rejected_snapshots_sha256']
    old_images=np.load(prior/'images.npy',mmap_mode='r',allow_pickle=False)
    old_rows=[r for r in read(prior/'rejected_snapshots.json') if r['score'] is not None]
    old_index={(r['symbol'],r['decision']):i for i,r in enumerate(old_rows)}
    assert len(old_index)==19460
    reused=[];warmup_reasons=Counter();warmup_rows=warmup_contexts=0
    snapshots,images,reasons=[],[],Counter()
    sources={x['symbol']:x for x in bridge['sources']}
    for symbol in codes:
        path=sources[symbol]['path']
        quote=pd.read_csv(path,usecols=['date','open','high','low','close','volume'],
                          parse_dates=['date'],float_precision='round_trip').set_index('date')
        assert quote.index.is_unique and quote.index.is_monotonic_increasing
        for day in dates:
            span=spans[day]
            context=cached_chart_context(quote,nominal_groups.get(symbol[:-3],empty_nominal),volumes,
                                        symbol=symbol[:-3],sessions=span)
            outcome=render_chart_20(context['frame'],span,mask[symbol].reindex(span))
            if context['reason']:warmup_reasons[context['reason']]+=1
            if context['warmup_rows_added']:
                warmup_rows+=context['warmup_rows_added'];warmup_contexts+=1
            number=None
            if outcome['image'] is not None:
                number=len(images);images.append(outcome['image'])
                old=old_index.get((symbol,str(day.date())))
                if old is not None:
                    assert np.array_equal(outcome['image'],old_images[old]),(symbol,str(day))
                    reused.append(dict(new_index=number,parent_index=old))
            else:reasons[outcome['reason']]+=1
            snapshots.append(dict(symbol=symbol,decision=str(day.date()),image_index=number,
                reason=outcome['reason'],score=None,window_start=str(span[0].date()),
                window_end=str(span[-1].date()),window_source_rows=39,
                warmup_rows_added=context['warmup_rows_added'],warmup_reason=context['reason'],
                asof_overlap_rows=context['asof_overlap_rows'],
                author_encoder_bitwise_certified=False))
    assert len(snapshots)==20790 and len(dates)==42 and len(codes)==495
    out=HERE/'runtime/inputs';out.mkdir(exist_ok=False)
    array=np.stack(images);np.save(out/'images.npy',array,allow_pickle=False)
    assert len(reused)==19460
    save(out/'reused_probability_indices.json',reused)
    save(out/'image_manifest.json',dict(snapshots=len(snapshots),known_images=len(images),
         images_sha256=sha(out/'images.npy'),renderer_contract=protocol['renderer_contract'],
         reused_indices_sha256=sha(out/'reused_probability_indices.json'),
         source_unknown_reasons=dict(reasons),native_factor_analysis_calls=0,native_accounts=0))
    save(out/'warmup_receipt.json',dict(added_contexts=warmup_contexts,added_source_bar_uses=warmup_rows,
         warmup_unknown_reasons=dict(warmup_reasons),prior19460images_exact=True,
         reused_native_probability_images=len(reused),source_rows={'nominal':len(nominal),'volume':len(volumes)},
         original_account_bars_unchanged=True,only_asof_overlaps_used=True,new_market_http_requests=0))
    command=[protocol['inference_interpreter'],'-u',str(HERE/'infer_images.py')]
    with (out/'inference.log').open('x') as log:
        child=subprocess.Popen(command,cwd=HERE.parents[2],env=dict(os.environ,
            PYTHONPATH=str(HERE.parents[2]/'agent')),stdout=log,stderr=subprocess.STDOUT)
        save(out/'inference_process.json',dict(pid=child.pid,command=command,
             started_at=datetime.now(timezone.utc).isoformat()))
        code=child.wait()
    if code!=0:raise RuntimeError('Frozen chart inference failed;preserve logs;no partial financial run')
    inference=read(out/'inference_receipt.json');assert inference['status']=='complete' and inference['images']==len(images)
    assert sha(out/'probabilities.npy')==inference['probabilities_sha256']
    probabilities=np.load(out/'probabilities.npy',allow_pickle=False)
    assert probabilities.shape==(len(images),2) and np.isfinite(probabilities).all()
    for row in snapshots:
        if row['image_index'] is not None:row['score']=float(probabilities[row['image_index'],1])
    old_probabilities=np.load(prior/'probabilities.npy',allow_pickle=False)
    assert all(np.array_equal(probabilities[r['new_index']],old_probabilities[r['parent_index']]) for r in reused)
    support={day:np.array([r['score'] for r in snapshots if r['decision']==str(day.date()) and r['score'] is not None]) for day in dates}
    gate=protocol['input_support_gate']['minimum_varied_finite_stocks_each_decision']
    assert all(len(x)>=gate and len(np.unique(x))>1 for x in support.values()),'Frozen full-cohort input support gate failed'
    save(out/'snapshots.json',snapshots)
    project=HERE.parents[2]
    for path in [HERE/'validation_protocol.json',*HERE.glob('*.py'),out/'images.npy',out/'image_manifest.json',
                 out/'probabilities.npy',out/'inference_receipt.json',*[project/n for n in (
                     'agent/backtest/loaders/chart_image_inputs.py','agent/src/quantlib/frozen_chart_model.py',
                     'agent/backtest/loaders/chart_warmup_inputs.py',
                     'agent/src/factors/zoo/core/chart_up_probability_20.py')]]:
        dependencies[str(path)]=sha(path)
    for path in [HERE/'cache_reuse_implementation.json',out/'warmup_receipt.json',out/'reused_probability_indices.json']:
        dependencies[str(path)]=sha(path)
    save(out/'receipt.json',dict(status='complete',snapshots=len(snapshots),symbols=len(codes),decisions=len(dates),
         finite=len(images),reasons=dict(reasons),finite_by_decision={str(d.date()):len(v) for d,v in support.items()},
         model_identity=inference['model_identity'],dependencies=dependencies,
         native_factor_analysis_calls=0,native_accounts=0,author_encoder_bitwise_certified=False,
         all_original_quote_bytes_preserved=True,goal_complete=False))
    print('CHART_INPUTS_COMPLETE',len(images),'finite of',len(snapshots),flush=True)


if __name__=='__main__':main()
