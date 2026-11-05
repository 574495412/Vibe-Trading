"""Known-action coverage audit and fixed-rule 2026 retrospective follow-up.

This does not revise archived results, tune factors, or admit a paper strategy.
2026 prices were previously visible for observation; this is not unseen forward OOS.
"""
from __future__ import annotations
import argparse
import copy
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import statistics
import pandas as pd
import run
import audit

ROOT=Path(__file__).resolve().parent
SOURCES=ROOT/'data/company_actions_20261105'
ACTIONS=[
    {'symbol':'0700.HK','ex_date':'2022-01-20','record_date':'2022-01-25',
     'kind':'distribution_in_specie','child_symbol':'9618.HK','ratio_numerator':1,'ratio_denominator':21,
     'issuer_source':'jd_interim2022.pdf','source_url':'https://static.www.tencent.com/uploads/2022/08/17/791713851693e0db85c6e7f5c870d9d6.pdf',
     'source_page':50,'source_sha256':'85bdcca38c86d012ecf441693e82e86a34a874e7387029fb32c57790e6c7f6b8'},
    {'symbol':'0700.HK','ex_date':'2023-01-05','record_date':'2023-01-10',
     'kind':'distribution_in_specie','child_symbol':'3690.HK','ratio_numerator':1,'ratio_denominator':10,
     'issuer_source':'meituan_declaration.pdf','source_url':'https://static.www.tencent.com/uploads/2022/11/16/b92d6f78a14cbcc512c2b48f0942dd9f.pdf',
     'source_page':9,'source_sha256':'eeefd33ce5b8fd1a0579d955e8b98b59bffc245f922ee8a9db230a177a56e717'},
]


def source_actions(yahoo):
    result=[]
    records={r['symbol']:r for r in json.loads((yahoo/'manifest.json').read_text())['symbols']}
    for action in ACTIONS:
        if run.sha(SOURCES/action['issuer_source'])!=action['source_sha256']:raise ValueError('Issuer document changed')
        raw=yahoo/(action['symbol']+'.json')
        if run.sha(raw)!=records[action['symbol']]['raw_sha256']:raise ValueError('Vendor raw source changed')
        obj=json.loads(raw.read_text())['chart']['result'][0]
        same_day=[]
        for kind,items in obj.get('events',{}).items():
            for row in items.values():
                day=str(pd.Timestamp(row['date'],unit='s',tz='UTC').tz_convert('Asia/Hong_Kong').date())
                if day==action['ex_date']:same_day.append({'kind':kind,**row})
        result.append({**action,'vendor_raw_sha256':run.sha(raw),'vendor_event_kinds':list(obj.get('events',{})),
                       'vendor_events_on_ex_date':same_day,'distribution_in_specie_supported_by_account':False})
    return result


def held_before(result,symbol,day):
    return sum((Decimal(str(f['quantity']))*(1 if f['side']=='BUY' else -1)
                for f in result['fills'] if f['symbol']==symbol and f['date']<day),Decimal(0))


def historical_impact(p,cal,actions):
    accounts=[]
    for path in sorted((ROOT/'results_v2').glob('*bps.json')):
        r=json.loads(path.read_text());exposures=[]
        for action in actions:
            held=held_before(r,action['symbol'],action['ex_date'])
            exposures.append({'action':action['child_symbol'],'ex_date':action['ex_date'],
                              'parent_shares_before_ex_date':str(held),
                              'material_position_at_existing_1e_10_share_tolerance':abs(held)>Decimal('1e-10'),
                              'missing_asset_value_hkd':None,
                              'reason':'No child-share valuation, cash-in-lieu/eligibility, payment or disposal model; do not fabricate cash.'})
        accounts.append({'account':path.stem,'source_sha256':run.sha(path),'exposures':exposures})
    windows={}
    for module in run.MODULES:
        warmup=module.__alpha_meta__['min_warmup_bars'];name=module.__alpha_meta__['id'];affected=[]
        for day in sorted(run.monthly_dates(cal)):
            if not '2019-01-01'<=str(day.date())<'2026-01-01':continue
            i=cal.index.get_loc(day)
            if i<warmup-1:continue
            start=cal.index[i-warmup+1]
            if any(start<pd.Timestamp(a['ex_date'])<=day for a in actions):affected.append(str(day.date()))
        windows[name]={'warmup':warmup,'potentially_affected_monthends':affected,
                       'meaning':'Conservative lookback overlap, not a claim that selection necessarily changed.'}
    return {'known_actions_only':True,'all_corporate_actions_covered':False,'accounts':accounts,
            'signal_windows':windows,'unchanged_archived_results':True,
            'economic_result_recognition':'Historical arithmetic PASS remains valid within its incomplete model; complete economic returns and relative alpha are not certified.'}


def scalar_2026(p,cal,frames,scores):
    first=cal.index[cal.index<pd.Timestamp('2026-01-01')][-1]
    days=[first]+[d for d in sorted(run.monthly_dates(cal)) if '2026-01-01'<=str(d.date())<'2026-11-05']
    checked=0;maximum=0.
    for day in days:
        i=cal.index.get_loc(day);raw={k:{} for k in scores}
        for s in p['members']:
            # Rebuild the local return index from nominal closes plus observed cash dividends.
            f=frames[s].iloc[i-252:i+1]
            if not f.valid.all():raise ValueError('Incomplete scalar factor window')
            prices=[1.]
            for j in range(1,len(f)):prices.append(prices[-1]*(f.close.iloc[j]+f.dividend.iloc[j])/f.close.iloc[j-1])
            returns=[b/a-1 for a,b in zip(prices,prices[1:])];sigma=statistics.stdev(returns[-63:])
            raw['core_low_volatility_63'][s]=-sigma
            raw['core_risk_adjusted_momentum_252_21'][s]=(prices[-22]/prices[0]-1)/sigma
            raw['core_path_efficiency_63'][s]=(prices[-1]/prices[-64]-1)/sum(abs(x) for x in returns[-63:])
        for name,values in raw.items():
            mean=statistics.mean(values.values());sd=statistics.stdev(values.values())
            for s,value in values.items():
                error=abs((value-mean)/sd-float(scores[name].at[day,s]));maximum=max(maximum,error);checked+=1
                if error>1e-8:raise ValueError('2026 scalar factor mismatch')
    return {'cells':checked,'max_absolute_error':maximum,'consistent':True,'source_independence':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=False)
    yahoo=ROOT/'data/capture_20261104_v2';tencent=ROOT/'data/tencent_20261104'
    # Freeze this follow-up before computing its returns. The prior observations
    # and prior 2019-2025 selection remain disclosed; no untouched-data claim.
    registration={'registered_at':datetime.now(timezone.utc).isoformat(),'schema':'hk-retrospective-followup-2026.v1',
        'window':['2026-01-01','2026-11-05'],'calendar_segments':{'H1':['2026-01-01','2026-07-01'],
            'Q3':['2026-07-01','2026-10-01'],'October_through_Nov4':['2026-10-01','2026-11-05']},
        'strategies':'All original three factors and two comparators, both original 30/50bps cost cases.',
        'initialization':'New 100000 HKD cash account at 2026 start, prior month-end signal only; does not inherit 2019-2025 NAV.',
        'independent_unseen_forward_oos':False,'prior_2026_usage':'Prices and latest factor scores already inspected for current observation; other workspace studies may overlap.',
        'parameter_changes':False,'fractional_shares':True,'historical_lot_capacity_settlement_certified':False,
        'known_action_check':'Fail if either verified unsupported noncash action falls in any 2026 initial/rebalance lookback; not exhaustive action certification.',
        'sources':{str(x):run.sha(x) for x in [yahoo/'manifest.json',tencent/'manifest.json',ROOT/'protocol.json',
                    ROOT/'source_amendment_v1.json',ROOT/'run.py',ROOT/'audit.py',Path(__file__)]},
        'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    run.write(out/'registration.json',registration)
    p,cal,frames,quality=run.inputs(yahoo,tencent);actions=source_actions(yahoo)
    run.write(out/'known_actions.json',actions)
    impact=historical_impact(p,cal,actions);run.write(out/'historical_action_impact.json',impact)
    first=cal.index[cal.index<pd.Timestamp('2026-01-01')][-1];earliest=cal.index[cal.index.get_loc(first)-252]
    if any(earliest<pd.Timestamp(a['ex_date'])<pd.Timestamp('2026-11-05') for a in actions):
        raise ValueError('Known unsupported action in follow-up causal window')
    scores,checks=run.score_panels(p,frames);scalar=scalar_2026(p,cal,frames,scores)
    run.write(out/'input_quality.json',{'quality':quality,'known_action_earliest_causal_input':str(earliest.date()),
                                       'known_action_overlap':False,'factor_checks':checks,'scalar_2026':scalar})
    protocol=copy.deepcopy(p);protocol.update(historical_account=registration['window'],
        train=registration['calendar_segments']['H1'],validation=registration['calendar_segments']['Q3'],
        retrospective_oos=registration['calendar_segments']['October_through_Nov4'])
    summaries=[];audits=[]
    for name in list(scores)+p['comparators']:
        for bps in p['cost_bps_per_side']:
            stem=f'{name}_{bps}bps'
            try:
                result=run.replay(protocol,cal,frames,scores,name,bps)
                result['metrics']={new:result['metrics'][old] for old,new in [('all','2026_all'),('train','H1'),('validation','Q3'),('oos','October_through_Nov4')]}
                result.update(independent_unseen_forward_oos=False,economic_scope='Retrospective fractional account; no lot/capacity/settlement or complete-action certification.')
                run.write(out/(stem+'.json'),result)
                check=audit.audit_account(result,protocol,cal,frames);check['account_sha256']=run.sha(out/(stem+'.json'));audits.append(check)
                summaries.append({k:result[k] for k in ['strategy_id','cost_bps','metrics','promotion_status']})
            except Exception as error:summaries.append({'strategy_id':name,'cost_bps':bps,'error':str(error),'promotion_status':'UNKNOWN'})
    run.write(out/'independent_arithmetic.json',{'accounts':audits,'all_consistent':len(audits)==10 and all(x['arithmetic_consistent'] for x in audits),
                                               'scalar_2026':scalar,'economic_admission':False})
    report={'generated_at':datetime.now(timezone.utc).isoformat(),'registration_sha256':run.sha(out/'registration.json'),
            'accounts':summaries,'promotion':'NOT_PROMOTED','orders_enabled':False,
            'limits':['Retrospective follow-up, not independent forward validation.','Fractional shares; no historical lots, capacity, settlement or exhaustive action qualification.',
                      'Old equal-weight benchmark omitted the two verified Tencent distributions; old relative results remain conditional.']}
    run.write(out/'summary.json',report)
    print(json.dumps({'output':str(out),'action_exposed_old_accounts':sum(any(e['material_position_at_existing_1e_10_share_tolerance'] for e in a['exposures']) for a in impact['accounts']),
                      'scalar':scalar,'accounts':len(audits),'all_arithmetic_consistent':all(x['arithmetic_consistent'] for x in audits),
                      'results_50bps':[{k:r[k] for k in ['strategy_id','metrics']} for r in summaries if r['cost_bps']==50 and 'metrics' in r],
                      'errors':[r for r in summaries if 'error' in r],'promotion':'NOT_PROMOTED'},indent=2))
    return 0 if len(audits)==10 and all(x['arithmetic_consistent'] for x in audits) else 2


if __name__=='__main__':raise SystemExit(main())
