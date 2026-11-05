"""Point-in-time quality review of current frozen execution inputs, no orders."""
from datetime import datetime,timezone
import json
from pathlib import Path
try:
    from .market_inputs import ROOT,LOADERS,clocks,read,sha,valid_bar,when
    from .paper_store import immutable_json
except ImportError:
    from market_inputs import ROOT,LOADERS,clocks,read,sha,valid_bar,when
    from paper_store import immutable_json


def review(now):
    results=[];policy=read(ROOT/'validation_policy_v1.json')
    for account in policy['accounts']:
        market=account['market']
        try:
            b=LOADERS[market]();_,expected,_,_=clocks(market,now)
            expected_day=str(expected.date());symbols=account['symbols']
            eligible=[s for s in symbols if b['eligible'].get(s,False)]
            missing=[s for s in eligible if not valid_bar(b['bars'].get(s,{}).get(expected_day,{}))]
            errors=[]
            if b['day']!=expected_day:errors.append('STALE_COMPLETED_SESSION')
            if when(b['known_at'])>when(now):errors.append('FUTURE_SOURCE_RECEIPT')
            if missing:errors.append('MISSING_OR_INVALID_REQUIRED_BAR')
            item={'market':market,'source':b['path'],'source_sha256':b['source_sha256'],
                  'capture_known_at':b['known_at'],'capture_age_seconds':(when(now)-when(b['known_at'])).total_seconds(),
                  'expected_last_completed_session':expected_day,'source_last_completed_session':b['day'],
                  'fixed_members':len(symbols),'eligible_reference_members':len(eligible),
                  'ineligible_members':[s for s in symbols if s not in eligible],
                  'required_latest_bar_missing':missing,'errors':errors,
                  'timeliness_status':'CURRENT_FOR_LAST_COMPLETED_SESSION' if not errors else 'INPUT_QUALITY_GAP',
                  'full_factor_panel_audited_here':False,'all_corporate_actions_certified':False,
                  'quotes_are_actual_execution_prices':False}
            if market=='US':
                source=read(b['path'])
                item['unknown_fundamentals']={s:r['fundamental'].get('reason') for s,r in source['members'].items() if r['fundamental']['status']=='UNKNOWN'}
                item['unknown_is_not_zero']='Unknown quality input cannot enter the quality selection; any eligible base weight follows the frozen policy.'
            results.append(item)
        except Exception as error:results.append({'market':market,'timeliness_status':'UNKNOWN','error':f'{type(error).__name__}: {error}'})
    return {'checked_at':now,'grain':'One fixed-universe member per completed exchange/UTC session; source receipts separately timestamped.',
            'markets':results,'promotion':'NOT_PROMOTED','orders_enabled':False,
            'limits':'Current source and last-session execution inputs only; does not certify historical constituents, exhaustive corporate actions, quote capacity or economic performance.'}


if __name__=='__main__':
    now=datetime.now(timezone.utc);report=review(now.isoformat())
    destination=ROOT/'runtime'/('input_quality_'+now.strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    immutable_json(destination,report)
    print(json.dumps({'report':str(destination),**report},indent=2))
