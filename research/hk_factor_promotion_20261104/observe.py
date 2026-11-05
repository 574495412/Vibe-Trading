"""Capture a completed HK session and freeze read-only research observations."""
from __future__ import annotations
import argparse,datetime as dt,json
from pathlib import Path
import pandas as pd
import capture,capture_tencent,run,forward_prices

ROOT=Path(__file__).resolve().parent

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--output-root',type=Path,required=True)
    a.add_argument('--tencent-cache',type=Path,default=ROOT/'data/tencent_20261104')
    a.add_argument('--allow-verified-yahoo-failover',action='store_true')
    args=a.parse_args()
    now=pd.Timestamp.now(tz='UTC');local=now.tz_convert('Asia/Hong_Kong')
    cal=run.calendar_module.sessions('HK',str((local-pd.Timedelta(days=15)).date()),str((local+pd.Timedelta(days=2)).date()))
    finished=cal[cal['close']+pd.Timedelta(minutes=5)<=now]
    if finished.empty:raise ValueError('No fully completed session')
    day=finished.index[-1];end=str((day+pd.Timedelta(days=1)).date())
    output=args.output_root/now.strftime('%Y%m%dT%H%M%S.%fZ')
    if output.exists():raise FileExistsError('Immutable observation already exists')
    output.mkdir(parents=True)
    try:
        capture.capture(output/'yahoo',end)
        capture_tencent.capture(output/'tencent',end,args.tencent_cache)
        unavailable=[]
        for vendor,field in [('yahoo','data_status'),('tencent','status')]:
            manifest=json.loads((output/vendor/'manifest.json').read_text())
            unavailable.extend({'source':vendor,'symbol':r['symbol'],'error':r.get('error')}
                               for r in manifest['symbols'] if r.get(field)=='unavailable')
        nominal=output/'tencent'
        if unavailable:
            if not args.allow_verified_yahoo_failover or any(r['source']=='yahoo' for r in unavailable):
                raise ValueError('Unavailable capture inputs: '+json.dumps(unavailable))
            nominal=output/'verified_nominal'
            forward_prices.capture_fallback(output/'yahoo',args.tencent_cache,nominal,day)
        p,calendar,frames,quality=run.inputs(output/'yahoo',nominal)
        if any(not f.loc[day,'valid'] for f in frames.values()):
            raise ValueError('Current completed session has invalid nominal inputs')
        scores,checks=run.score_panels(p,frames)
        observed=run.shadow(p,calendar,frames,scores,output/'observation.json',
                           {'yahoo_manifest_sha256':run.sha(output/'yahoo/manifest.json'),
                            'nominal_manifest_path':str(nominal/'manifest.json'),
                            'nominal_manifest_sha256':run.sha(nominal/'manifest.json'),
                            'tencent_attempt_manifest_sha256':run.sha(output/'tencent/manifest.json'),
                            'forward_source_amendment_sha256':run.sha(ROOT/'forward_source_amendment_v2.json') if nominal.name=='verified_nominal' else None})
        run.write(output/'data_quality.json',quality);run.write(output/'causality.json',checks)
    except Exception as error:
        failure={'generated_at':dt.datetime.now(dt.timezone.utc).isoformat(),'requested_session':str(day.date()),
                 'latest_data_cutoff':None,'next_scheduled_decision':None,
                 'status':'unknown_inputs','error':f'{type(error).__name__}: {error}',
                 'orders_enabled':False,'paper_orders_enabled':False,'promotion_status':'NOT_PROMOTED_RESEARCH_SHADOW',
                 'strategies':[{'strategy_id':name,'status':'unknown_inputs','orders_enabled':False}
                               for name in json.loads((ROOT/'protocol.json').read_text())['factors']],
                 'source_manifests':[str(output/'yahoo/manifest.json'),str(output/'tencent/manifest.json')]}
        run.write(output/'observation_error.json',failure);print(json.dumps(failure,indent=2));return 2
    print(json.dumps({'observation_file':str(output/'observation.json'),'latest_data_cutoff':observed['latest_data_cutoff'],
                      'next_scheduled_decision':observed['next_scheduled_decision'],'promotion_status':observed['promotion_status'],
                      'orders_enabled':False,'paper_orders_enabled':False},indent=2))

if __name__=='__main__':raise SystemExit(main())
