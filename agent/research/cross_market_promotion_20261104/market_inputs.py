"""Read and verify frozen public captures for three research paper accounts."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parents[2]
HK=REPO/'research/hk_factor_promotion_20261104'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def when(value):return pd.Timestamp(value).tz_convert('UTC')


def checked(path,expected):
    path=Path(path)
    if sha(path)!=expected:raise ValueError(f'Source hash mismatch: {path}')
    return read(path)


def schedule(market,start,end):
    if market=='CRYPTO':
        idx=pd.date_range(start,end,inclusive='left',tz='UTC')
        frame=pd.DataFrame({'open':idx,'close':idx+pd.Timedelta(days=1)-pd.Timedelta(milliseconds=1)},index=idx.tz_localize(None))
        return frame.loc[frame.index<pd.Timestamp(end)]
    if xcals.__version__!='4.13.2':raise ValueError('Calendar version changed')
    calendar=xcals.get_calendar('XNYS' if market=='US' else 'XHKG',start='2026-01-01',end='2028-01-01')
    return calendar.schedule.loc[start:end].loc[lambda x:x.index<pd.Timestamp(end)]


def clocks(market,generated):
    now=when(generated);cal=schedule(market,str((now-pd.Timedelta(days=45)).date()),str((now+pd.Timedelta(days=60)).date()))
    completed=cal[cal.close+pd.Timedelta(minutes=5)<=now]
    day=completed.index[-1];future=cal[cal.open>now].iloc[0]
    following=cal.loc[cal.index>day].index[0]
    return cal,day,future,following.month!=day.month


def valid_bar(bar):
    if any(bar.get(k) is None or not math.isfinite(float(bar[k])) or float(bar[k])<=0 for k in ['open','high','low','close','volume']):return False
    return float(bar['low'])<=min(float(bar['open']),float(bar['close']))<=max(float(bar['open']),float(bar['close']))<=float(bar['high'])


def yahoo_bars(obj,symbol,currency,tz):
    if not obj.get('chart',{}).get('result'):return {},[]
    result=obj['chart']['result'][0];meta=result['meta']
    if meta['symbol']!=symbol or meta['currency']!=currency:raise ValueError('Yahoo identity/currency mismatch')
    q=result['indicators']['quote'][0];bars={}
    for i,stamp in enumerate(result.get('timestamp',[])):
        day=str(pd.Timestamp(stamp,unit='s',tz='UTC').tz_convert(tz).date())
        if day in bars:raise ValueError('Duplicate daily source bar')
        bars[day]={k:q[k][i] for k in ['open','high','low','close','volume']}
    actions=[]
    for kind,events in result.get('events',{}).items():
        for e in events.values():
            actions.append({'kind':kind,'date':str(pd.Timestamp(e['date'],unit='s',tz='UTC').tz_convert(tz).date()),**e})
            actions[-1]['date']=str(pd.Timestamp(e['date'],unit='s',tz='UTC').tz_convert(tz).date())
    return bars,actions


def verify_us_resolution(folder,signal,manifest):
    """Verify nested proof bytes without importing any captured Python code."""
    binding=manifest.get('reviewed_amendments')
    resolved=[(symbol,row['fundamental']) for symbol,row in signal['members'].items()
              if 'input_resolution' in row['fundamental']]
    if signal.get('reviewed_amendments')!=binding:
        raise ValueError('US resolution manifest/signal mismatch')
    if binding is None:
        if resolved or 'input_policy_revision' in signal:raise ValueError('US resolution has no frozen proof')
        return
    def artifact(relative):
        path=(folder/relative).resolve()
        if not path.is_relative_to(folder.resolve()):raise ValueError('US resolution escapes snapshot')
        return path
    policy=checked(artifact(binding['policy_file']),binding['policy_sha256'])
    if (policy['schema']!='reviewed-financial-amendment-policy.v1' or policy['orders_enabled'] is not False
            or policy['base_policy_sha256']!=signal['policy_sha256']
            or policy['revision_id']!=binding['revision_id'] or policy['revision_id']!=signal['input_policy_revision']):
        raise ValueError('US resolution policy binding mismatch')
    if sha(artifact(binding['module_file']))!=binding['module_sha256']:raise ValueError('US resolution code changed')
    if not when(policy['registered_at_utc'])<=when(manifest['generated_at_utc'])<=when(signal['computed_at_utc']):
        raise ValueError('US resolution unavailable at capture time')
    verified={}
    for r in binding['artifacts']:
        if r['name'] in verified or r['name'] not in policy['artifacts']:raise ValueError('Unexpected US resolution proof')
        path=artifact(r['file'])
        if r['sha256']!=policy['artifacts'][r['name']]['sha256'] or sha(path)!=r['sha256']:
            raise ValueError('US resolution proof changed')
        verified[r['name']]=path
    if set(verified)!=set(policy['artifacts']):raise ValueError('Missing US resolution proof')
    for entry in policy['entries']:
        review=read(verified[entry['review_artifact']])
        if (review['actual_reviewed_at']!=entry['reviewed_at_utc']
                or when(entry['reviewed_at_utc'])>when(policy['registered_at_utc'])):
            raise ValueError('US amendment review time mismatch')
    for symbol,f in resolved:
        resolution=f['input_resolution']
        entries=[e for e in policy['entries'] if e['symbol']==symbol and e['cik']==signal['members'][symbol]['cik']
                 and e['amendment_accession']==resolution['latest_annual_accession']]
        if len(entries)!=1:raise ValueError('Unregistered US resolved filing')
        entry=entries[0]
        if (resolution['policy_sha256']!=binding['policy_sha256'] or resolution['revision_id']!=policy['revision_id']
                or f['resolution_available_at_utc']!=policy['registered_at_utc']
                or f['accession']!=entry['financial_accession'] or f['period_end']!=entry['period_end']
                or f['annual_start']!=entry['annual_start'] or f['facts_usd']!=entry['verified_fields_usd']):
            raise ValueError('US resolved values do not match reviewed filing')


def latest_us():
    paths=sorted((ROOT.parent/'us_factor_promotion_20261104/snapshots').glob('*/signal.json'))
    if not paths:raise ValueError('No US capture')
    path=max(paths,key=lambda p:read(p)['computed_at_utc']);signal=read(path);folder=path.parent
    manifest=checked(folder/'capture.json',signal['capture_manifest_sha256'])
    if sha(folder/'policy.json')!=signal['policy_sha256']:raise ValueError('US frozen policy mismatch')
    if manifest['policy_sha256']!=signal['policy_sha256']:raise ValueError('US manifest policy mismatch')
    if sha(folder/'signal.py')!=signal['signal_code_sha256']:raise ValueError('US frozen signal code mismatch')
    verify_us_resolution(folder,signal,manifest)
    generated=signal['computed_at_utc'];cal,day,future,monthend=clocks('US',generated)
    if str(day.date())!=signal['reference_completed_session']:raise ValueError('US completed-session clock mismatch')
    bars={};actions={}
    for key,r in manifest['records'].items():
        if when(r['known_at_utc'])>when(generated):raise ValueError('Future US source receipt')
        if r['status']!='captured':continue
        raw=folder/'raw'/r['file']
        obj=checked(raw,r['sha256'])
        if key.startswith('quote:'):
            symbol=key.split(':')[1]
            try:bars[symbol],actions[symbol]=yahoo_bars(obj,symbol,'USD','America/New_York')
            except ValueError:
                if signal['members'][symbol]['eligible_for_reference_weights']:raise
                bars[symbol],actions[symbol]={},[]
    return {'market':'US','path':str(path),'source_sha256':sha(path),'known_at':generated,
            'day':str(day.date()),'close_at':cal.loc[day,'close'].isoformat(),'bars':bars,'actions':actions,
            'weights':signal['reference_weights'],'eligible':{s:r['eligible_for_reference_weights'] for s,r in signal['members'].items()},
            'execute_at':future['open'].isoformat(),'expires_at':future['close'].isoformat(),
            'monthend':monthend,'forecast_sealed':True,'rules':None}


def latest_hk():
    paths=list((HK/'observations_live').glob('*/observation.json'))
    if not paths:raise ValueError('No HK observation')
    path=max(paths,key=lambda p:read(p)['generated_at']);signal=read(path);folder=path.parent
    files=signal['capture_files'];ym=checked(folder/'yahoo/manifest.json',files['yahoo_manifest_sha256'])
    nominal=Path(files['nominal_manifest_path'])
    if not nominal.resolve().is_relative_to(folder.resolve()):raise ValueError('Nominal input outside capture')
    nm=checked(nominal,files['nominal_manifest_sha256']);generated=signal['generated_at']
    if when(ym['generated_at'])>when(generated) or when(nm['generated_at'])>when(generated):raise ValueError('Future HK input')
    cal,day,future,monthend=clocks('HK',generated)
    if signal['requested_session']!=str(day.date()) or signal['latest_data_cutoff']!=str(day.date()):raise ValueError('Stale HK observation')
    bars={};actions={};yrecords={r['symbol']:r for r in ym['symbols']}
    for r in nm['symbols']:
        symbol=r['symbol'];csv=nominal.parent/(symbol+'.csv')
        if sha(csv)!=r['csv_sha256']:raise ValueError('HK nominal CSV hash mismatch')
        f=pd.read_csv(csv,index_col='date');bars[symbol]=f.tail(45).to_dict(orient='index')
        yr=yrecords[symbol];raw=folder/'yahoo'/(symbol+'.json')
        obj=checked(raw,yr['raw_sha256']);_,actions[symbol]=yahoo_bars(obj,symbol,'HKD','Asia/Hong_Kong')
    strategy=next(x for x in signal['strategies'] if x['strategy_id']=='core_risk_adjusted_momentum_252_21')
    return {'market':'HK','path':str(path),'source_sha256':sha(path),'known_at':generated,
            'day':str(day.date()),'close_at':cal.loc[day,'close'].isoformat(),'bars':bars,'actions':actions,
            'weights':strategy['target_weights'] or {},'eligible':{s:True for s in bars},
            'execute_at':future['open'].isoformat(),'expires_at':future['close'].isoformat(),
            'monthend':monthend,'forecast_sealed':strategy['status']=='ready_for_observation','rules':None}


def joint_step(steps):
    values=[Decimal(str(s)) for s in steps if Decimal(str(s))>0]
    if not values:raise ValueError('No active lot step')
    decimals=max(max(0,-v.as_tuple().exponent) for v in values);scale=10**decimals
    return Decimal(math.lcm(*(int(v*scale) for v in values)))/scale


def latest_crypto():
    root=ROOT.parent/'crypto_factor_promotion_20261104';pointer=read(root/'latest.json')
    path=Path(pointer['observation']);signal=checked(path,pointer['sha256'])
    manifest_path=Path(signal['manifest_path']);manifest=checked(manifest_path,signal['input_sha256']['manifest'])
    generated=signal['actual_generated_at_utc'];payloads={}
    for r in manifest['records']:
        if r.get('error') or r.get('http_status')!=200:raise ValueError('Incomplete crypto capture')
        if when(r['received_utc'])>when(generated):raise ValueError('Future crypto input')
        payloads[r['name']]=checked(manifest_path.parent/r['path'],r['sha256'])
    cal,day,_,_=clocks('CRYPTO',generated);bars={};rules={}
    info={r['symbol']:r for r in payloads['exchange_info']['symbols']}
    for symbol in ['BTCUSDT','ETHUSDT']:
        bars[symbol]={}
        for r in payloads[symbol+'_daily']:
            d=str(pd.Timestamp(r[0],unit='ms',tz='UTC').date())
            if r[6]>=when(generated).timestamp()*1000:continue
            if r[0]%86400000 or r[6]!=r[0]+86400000-1 or d in bars[symbol]:raise ValueError('Invalid crypto candle clock')
            bars[symbol][d]={k:r[i] for k,i in [('open',1),('high',2),('low',3),('close',4),('volume',5)]}
        item=info[symbol]
        if item['status']!='TRADING' or not item['isSpotTradingAllowed']:raise ValueError('Spot trading unavailable')
        fs={f['filterType']:f for f in item['filters']};lots=[fs[k] for k in ['LOT_SIZE','MARKET_LOT_SIZE'] if k in fs]
        rule={'step':str(joint_step([f['stepSize'] for f in lots])),
              'min_qty':str(max(Decimal(f['minQty']) for f in lots)),
              'max_qty':str(min(Decimal(f['maxQty']) for f in lots if Decimal(f['maxQty'])>0)),
              'min_notional':str(max([Decimal('0')]+[Decimal(fs[k].get('minNotional','0')) for k in ['MIN_NOTIONAL','NOTIONAL'] if k in fs]))}
        rules[symbol]=rule
    base=when(signal['scheduled_time_utc']).normalize() if signal['scheduled_time_utc'] else when(generated).normalize()
    execute=base+pd.Timedelta(days=2)
    return {'market':'CRYPTO','path':str(path),'source_sha256':sha(path),'known_at':generated,
            'day':str(day.date()),'close_at':cal.loc[day,'close'].isoformat(),'bars':bars,'actions':{},
            'weights':{s:r['observed_rule_weight'] for s,r in signal['scores'].items()},
            'eligible':{s:True for s in bars},'execute_at':execute.isoformat(),
            'expires_at':(execute+pd.Timedelta(days=1)-pd.Timedelta(milliseconds=1)).isoformat(),
            'forecast_sealed':signal['scheduled_forecast'] and not signal['errors'],
            'monthend':False,'rules':rules}


LOADERS={'US':latest_us,'HK':latest_hk,'CRYPTO':latest_crypto}
