"""Fixed BTC/ETH rule through the actual validation ledger, in isolation.

Known history, synthetic historical observation clocks, and Nov-2026 quantity
rules applied to the past are explicit assumptions. Never a forward forecast.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil

import pandas as pd
from src.factors.zoo.core import spot_trend_28d
from research.cross_market_promotion_20261104 import validation_accounts as planner
from research.cross_market_promotion_20261104.market_inputs import latest_crypto
from research.cross_market_promotion_20261104.paper_ledger import Ledger,D
from research.cross_market_promotion_20261104.independent_audit import reconstruct

ROOT=Path(__file__).resolve().parent
CROSS=ROOT.parent/'cross_market_promotion_20261104'
NAMES=['spot_trend_28d','matched_target_gross_equal_weight','fixed_80_equal_weight']
EVIDENCE='RETROSPECTIVE_CURRENT_EXECUTION_SCENARIO_NOT_FORWARD_OOS'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,obj):
    with Path(path).open('x') as stream:json.dump(obj,stream,indent=2,allow_nan=False);stream.write('\n')
def now():return datetime.now(timezone.utc).isoformat()
def read_csv(path):
    with Path(path).open() as stream:return list(csv.DictReader(stream))


def metrics(curve,start,end,initial,field='nav_less_exit_fees'):
    rows=[r for r in curve if start<=r['date']<end];prior=[r for r in curve if r['date']<start]
    base=D(prior[-1][field]) if prior else D(initial);peak=base;dd=D(0)
    for row in rows:
        value=D(row[field]);peak=max(peak,value);dd=max(dd,1-value/peak)
    return {'start_nav':str(base),'end_nav':rows[-1][field],'net_return':str(D(rows[-1][field])/base-1),
            'max_close_drawdown':str(dd),'sessions':len(rows)}


def reconcile(source,bars):
    old=ROOT.parent/'core_factor_evidence_20261104/raw';reports=[];files=[]
    for symbol in ['BTCUSDT','ETHUSDT']:
        historic={}
        for path in sorted(old.glob(symbol+'*.json')):
            files.append(path)
            for row in json.loads(path.read_text())['data']:
                day=datetime.fromtimestamp(int(row[0])/1000,timezone.utc).date().isoformat()
                current={k:str(row[i]) for k,i in [('open',1),('high',2),('low',3),('close',4),('volume',5)]}
                if day in historic and any(D(historic[day][k])!=D(v) for k,v in current.items()):raise ValueError('Conflicting previously captured REST duplicates')
                historic[day]=current
        differences=[];missing=[]
        for day,row in bars[symbol].items():
            if day not in historic:missing.append(day);continue
            for k,v in row.items():
                if D(v)!=D(historic[day][k]):differences.append({'date':day,'field':k,'archive':v,'old_rest':historic[day][k]})
        reports.append({'symbol':symbol,'compared_days':len(bars[symbol])-len(missing),'missing_old_rest':missing,'differences':differences})
    write(source/'source_reconciliation.json',{'registered_at_utc':now(),'reports':reports,'old_rest_files':{str(p):sha(p) for p in files},
          'meaning':'Two separately retained delivery paths for the same venue data; not independent exchange or historical publication-time evidence.'})
    if any(r['missing_old_rest'] or r['differences'] for r in reports):raise ValueError('Archive/previous REST reconciliation requires review')
    return files


def main(root):
    root=root.resolve();out=root/'execution';out.mkdir(exist_ok=False)
    actual=now();quality=json.loads((root/'data_quality.json').read_text())
    if not quality['all_months_verified'] or quality['archives']!=46:raise ValueError('Incomplete source archive')
    manifest=json.loads((root/'manifest.json').read_text());files=[]
    for row in manifest['archives']:
        for key in ['archive','checksum']:
            r=row[key];path=root/'raw'/r['file']
            if sha(path)!=r['sha256']:raise ValueError('Changed raw archive/checksum')
            files.append(path)
    bars={}
    for row in quality['symbols']:
        path=root/'derived'/(row['symbol']+'.csv')
        if sha(path)!=row['csv_sha256']:raise ValueError('Changed daily table')
        files.append(path);records=read_csv(path)
        bars[row['symbol']]={r['date']:{k:r[k] for k in ['open','high','low','close','volume']} for r in records}
    files+=reconcile(root,bars)
    current=latest_crypto()
    capture=json.loads(Path(current['path']).read_text());source_manifest=Path(capture['manifest_path'])
    mf=json.loads(source_manifest.read_text());files += [Path(current['path']),source_manifest]
    files += [source_manifest.parent/r['path'] for r in mf['records']]
    reg=json.loads((CROSS/'validation_policy_v1.json').read_text())
    account=next(a for a in reg['accounts'] if a['market']=='CRYPTO')
    files += [Path(__file__),Path(spot_trend_28d.__file__),ROOT/'PROTOCOL_V002.md',ROOT/'registration_v002.json',
              root/'registration.json',root/'manifest.json',root/'data_quality.json',root/'source_reconciliation.json']
    files += [CROSS/n for n in ['validation_policy_v1.json','benchmark_policy_v1.json','paper_ledger.py','validation_accounts.py',
                               'market_inputs.py','independent_audit.py','paper_store.py','cash_allocator_amendment_v1.json']]
    files += [CROSS.parents[1]/'src/tools/paper_trade/order_lifecycle.py']
    record={'actual_registered_at_utc':actual,'evidence_type':EVIDENCE,'window':['2025-01-01','2026-10-31'],
            'warmup_start':'2024-12-01','strategies':NAMES,'initial_cash_usdt':'1000','cost_model':account,
            'rules':current['rules'],'actual_rules_observed_at':current['known_at'],
            'rule_assumption':'Current Nov-2026 step, minimum/maximum quantity and 5-USDT minimum notional applied to all historical orders; not historical rule certification.',
            'timing':'First formation Jan6 2025 Monday 00:05:30 UTC; use Jan5 completed close / Dec8 close. Quantities frozen then, execute Wednesday Jan8 open. Repeat each Monday; day orders expire at Wednesday close.',
            'comparison':'Candidate, same-target-gross equal BTC/ETH, and weekly rebalanced 40%/40%; each uses own NAV and identical fees/slip/quantity/capacity/cash model.',
            'fee_model':'20bps per side in USDT, plus 6bps adverse open; no BNB discount, funding, borrowing or interest. No tax/USDT-USD conversion included.',
            'limits':['Historical recording clock is simulated, not actual past capture','Previously viewed period; no independent forward OOS claim',
                      'No authentication of orderbook liquidity/queue or historical exchange filter vintages','Close mark and proxy fills, not actual trades'],
            'sources':{str(p):sha(p) for p in files},'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    write(out/'registration.json',record)
    code=out/'code';code.mkdir()
    for p in [Path(__file__),Path(spot_trend_28d.__file__),CROSS/'paper_ledger.py',CROSS/'validation_accounts.py',CROSS/'independent_audit.py']:
        shutil.copy2(p,code/p.name)
    dates=pd.date_range('2024-12-01','2026-10-31',tz='UTC')
    if any(list(bars[s])!=dates.strftime('%Y-%m-%d').tolist() for s in bars):raise ValueError('Incomplete 700-day input grid')
    prices=pd.DataFrame({s:[float(bars[s][str(d.date())]['close']) for d in dates] for s in bars},index=dates)
    scores=spot_trend_28d.compute({'close':prices})
    decisions=[]
    for formation in pd.date_range('2025-01-06','2026-10-26',freq='W-MON',tz='UTC'):
        day=formation-pd.Timedelta(days=1);prior=day-pd.Timedelta(days=28)
        values={s:D(bars[s][str(day.date())]['close'])/D(bars[s][str(prior.date())]['close'])-1 for s in bars}
        if any(abs(D(str(scores.loc[day,s]))-v)>D('1e-12') for s,v in values.items()):raise ValueError('Native factor differs from Decimal rule')
        weights={s:'.4' if v>0 else '0' for s,v in values.items()}
        decisions.append({'formation_day':str(formation.date()),'reference_day':str(day.date()),
                          'lookback_day':str(prior.date()),'scores':{s:str(v) for s,v in values.items()},'weights':weights})
    write(out/'decisions.json',decisions)
    decision_by={r['reference_day']:r for r in decisions}
    bundles={};source_dir=out/'sources';source_dir.mkdir()
    days=pd.date_range('2025-01-01','2026-10-31',tz='UTC')
    for date in days:
        day=str(date.date());previous=str((date-pd.Timedelta(days=1)).date())
        content={'market':'CRYPTO','day':day,'known_at':(date+pd.Timedelta(days=1,minutes=5)).isoformat(),
                 'bars':{s:{d:bars[s][d] for d in [previous,day]} for s in bars},'actions':{},'forecast_sealed':False,'monthend':False,
                 'evidence_type':EVIDENCE,'historical_recording_clock_not_actual':True,'actual_generated_at_utc':actual}
        path=source_dir/(day+'.json');write(path,content);bundles[day]={**content,'path':str(path),'source_sha256':sha(path)}
    summaries=[]
    for name in NAMES:
        folder=out/name;folder.mkdir()
        policy={**account,'id':name+'_historical_20261105','mode':'research_validation_paper','max_target_gross':reg['max_target_gross'],
                'created_at':'2025-01-01T00:00:00+00:00','actual_registered_at_utc':actual,'economic_admission':'NOT_PROMOTED',
                'evidence_type':EVIDENCE,'historical_recording_clock_not_actual':True,'orders_enabled':False}
        ledger=Ledger(policy);curve=[]
        for date in days:
            day=str(date.date());bundle=bundles[day]
            events,_=planner.build_plan(ledger,bundle,policy,bundle['known_at'],allow_targets=False)
            for event in events:
                event.update(evidence_type=EVIDENCE,historical_recording_clock_not_actual=True);ledger.apply(event)
            snap=ledger.snapshot();market=sum((ledger.positions[s]*ledger.marks[s] for s in bars),D(0))
            exit_fees=market*D(policy['fee_bps'])/10000
            curve.append({'date':day,'cash':snap['cash'],'nav':snap['equity'],'positions':snap['positions'],'market_value':str(market),
                          'exit_fee_reserve':str(exit_fees),'nav_less_exit_fees':str(ledger.equity()-exit_fees),'gross_exposure':str(market/ledger.equity())})
            if day in decision_by:
                decision=decision_by[day];gross=sum((D(v) for v in decision['weights'].values()),D(0))
                weights=decision['weights'] if name=='spot_trend_28d' else {s:str(D('.4') if name=='fixed_80_equal_weight' else gross/2) for s in bars}
                known=(date+pd.Timedelta(days=1,minutes=5,seconds=30)).isoformat();execute=date+pd.Timedelta(days=3);expires=execute+pd.Timedelta(days=1)-pd.Timedelta(milliseconds=1)
                rules={s:{**r,'known_at':known,'valid_from':known,'valid_until':(expires+pd.Timedelta(seconds=1)).isoformat(),
                          'actual_rule_observed_at':current['known_at'],'historical_rules_certified':False} for s,r in current['rules'].items()}
                event={'id':name+':target:'+day,'kind':'target','known_at':known,'source_path':bundle['path'],'source_sha256':bundle['source_sha256'],
                       'decision_session':day,'signal_at':(date+pd.Timedelta(days=1)-pd.Timedelta(milliseconds=1)).isoformat(),
                       'execute_at':execute.isoformat(),'expires_at':expires.isoformat(),'weights':weights,'marks':{s:bars[s][day]['close'] for s in bars},
                       'rules':rules,'evidence_type':EVIDENCE,'historical_recording_clock_not_actual':True}
                ledger.apply(event)
        snapshot=ledger.snapshot();audit=reconstruct(policy,ledger.events,snapshot)
        write(folder/'events_and_snapshot.json',{'events':ledger.events,'snapshot':snapshot})
        write(folder/'daily_curve.json',curve);write(folder/'audit.json',audit)
        summary={'strategy':name,'windows':{label:metrics(curve,start,end,policy['initial_cash']) for label,start,end in
                 [('all','2025-01-01','2026-11-01'),('2025','2025-01-01','2026-01-01'),('2026_ytd','2026-01-01','2026-11-01')]},
                 'nav_metrics':metrics(curve,'2025-01-01','2026-11-01',policy['initial_cash'],'nav'),
                 'targets':sum(e['kind']=='target' for e in ledger.events),'orders':len(snapshot['orders']),'fills':len(snapshot['fills']),
                 'canceled_partial_or_unfilled_orders':sum(o['status']=='canceled' for o in snapshot['orders'].values()),
                 'total_model_fees_usdt':audit['total_fees'],'mean_actual_gross':str(sum((D(r['gross_exposure']) for r in curve),D(0))/len(curve)),
                 'end_positions':snapshot['positions'],'arithmetic_audit':audit['arithmetic_audit'],'orders_enabled':False,'promotion':'NOT_PROMOTED'}
        write(folder/'summary.json',summary);summaries.append(summary)
        print(json.dumps({'strategy':name,'all':summary['windows']['all'],'fills':summary['fills']}),flush=True)
    if any(sha(path)!=digest for path,digest in record['sources'].items()):raise ValueError('Registered owning source changed during run')
    write(out/'summary.json',{'completed_at_utc':now(),'accounts':summaries,'registration_sha256':sha(out/'registration.json'),
                            'evidence_type':EVIDENCE,'orders_enabled':False,'promotion':'NOT_PROMOTED'})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path,required=True)
    main(parser.parse_args().source)
