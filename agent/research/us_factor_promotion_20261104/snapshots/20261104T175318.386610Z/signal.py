"""Capture real public SEC/quote inputs and freeze a prospective quality signal.

No credentials, brokers, orders, simulated fills, or historical return results.
Each --capture uses a fresh output directory. Offline mode verifies captured bytes.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import shutil
import time

import exchange_calendars as xcals
import pandas as pd
import requests
from src.factors.zoo.core import negaccr
from src.factors import research_portfolio_weights

HERE = Path(__file__).resolve().parent
UTC = timezone.utc


def now():
    return datetime.now(UTC).isoformat()


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stamp(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError('Timezone-aware input required')
    return t.astimezone(UTC)


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')


def retrieve(url, path, source):
    headers = {'User-Agent': ('Vibe-Trading/ProspectiveEquityResearch (public SEC data)' if source == 'SEC'
                             else 'Mozilla/5.0 Vibe-Trading Research')}
    began = now()
    try:
        r = requests.get(url, headers=headers, timeout=(15, 60))
        path.write_bytes(r.content)
        return {'url':url, 'file':path.name, 'started_at_utc':began, 'known_at_utc':now(),
            'http_status':r.status_code, 'sha256':digest(path), 'bytes':path.stat().st_size,
            'status':'captured' if r.status_code == 200 else 'http_error'}
    except requests.RequestException as exc:
        return {'url':url, 'file':path.name, 'started_at_utc':began, 'known_at_utc':now(),
                'status':'capture_error', 'error_type':type(exc).__name__}


def capture(policy, output, *, reviewed_amendments=False):
    if output.exists():
        raise ValueError('Capture output already exists: use a new snapshot directory')
    output.mkdir(parents=True)
    shutil.copyfile(HERE/'policy.json', output/'policy.json')
    shutil.copyfile(Path(__file__), output/'signal.py')
    resolution = None
    if reviewed_amendments:
        helper = load_resolution_module(HERE/'reviewed_amendments.py')
        resolution = helper.freeze(output, HERE/'reviewed_amendments_policy_v1.json')
    raw = output/'raw'; raw.mkdir()
    jobs = []
    for m in policy['members']:
        cik, s = m['cik'], m['symbol']
        jobs.extend([
            ('submissions:'+s, f'https://data.sec.gov/submissions/CIK{cik}.json', f'{s}_submissions.json','SEC'),
            ('facts:'+s, f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json', f'{s}_facts.json','SEC'),
            ('quote:'+s, f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?range=1mo&interval=1d&events=div%2Csplits',f'{s}_quote.json','Yahoo')])
    def job(item):
        key,url,name,source = item
        time.sleep(.2)
        return key,retrieve(url,raw/name,source)
    with ThreadPoolExecutor(max_workers=2) as pool:
        records = dict(pool.map(job,jobs))
    manifest = {'schema':'us-prospective-capture.v1','generated_at_utc':now(),
                'policy_sha256':digest(HERE/'policy.json'),'records':records}
    if resolution is not None:
        manifest['reviewed_amendments'] = resolution
    save(output/'capture.json', manifest)
    return manifest


def load_source(output, capture_manifest, kind, symbol):
    r = capture_manifest['records'][kind+':'+symbol]
    if r['status'] != 'captured':
        return None, r
    p = output/'raw'/r['file']
    if digest(p) != r['sha256']:
        raise ValueError('Captured input hash changed: '+str(p))
    try:
        return json.loads(p.read_text()),r
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None,r|{'status':'invalid_json'}


def load_resolution_module(path):
    spec = importlib.util.spec_from_file_location('us_frozen_reviewed_amendments', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def annual_signal(facts, submissions, asof, rules):
    """Latest annual filing wins even when that version has unusable facts."""
    if facts is None or submissions is None:
        return {'status':'UNKNOWN', 'reason':'missing_current_SEC_capture'}
    cols = submissions.get('filings',{}).get('recent',{})
    lengths = {len(v) for v in cols.values()}
    if len(lengths) != 1:
        raise ValueError('Malformed SEC filing arrays')
    annual = []
    for vals in zip(*cols.values()):
        row = dict(zip(cols,vals))
        if row['form'] not in rules['annual_forms'] or not row.get('reportDate'):
            continue
        accepted = stamp(row['acceptanceDateTime'])
        available = accepted + timedelta(hours=rules['availability_delay_hours'])
        if available <= asof:
            annual.append((row['reportDate'],available,row['accessionNumber'],row))
    if not annual:
        return {'status':'UNKNOWN','reason':'no_available_annual_in_recent_SEC_filings'}
    period,available,accession,row = max(annual,key=lambda x:x[:3])
    base = {'accession':accession,'period_end':period,'filing_available_at_utc':available.isoformat(),
            'filing_form':row['form'],'filing_url':f"https://www.sec.gov/Archives/edgar/data/{int(submissions['cik'])}/{accession.replace('-','')}/{row['primaryDocument']}"}
    if (asof-available).days > rules['freshness_days']:
        return base|{'status':'UNKNOWN','reason':'stale_latest_annual'}
    gaap = facts.get('facts',{}).get(rules['taxonomy'],{})
    definitions = {k:gaap.get(rules[k+'_tag'],{}).get('label') for k in ['cfo','income','assets']}
    if definitions['income'] != 'Net Income (Loss) Attributable to Parent':
        return base|{'status':'UNKNOWN','reason':'income_semantics_unverified','source_labels':definitions}
    selected = {}
    for field in ['cfo','income','assets']:
        choices = set()
        for f in gaap.get(rules[field+'_tag'],{}).get('units',{}).get('USD',[]):
            if f.get('accn') != accession or f.get('end') != period:
                continue
            start = f.get('start')
            if field == 'assets':
                if start is not None:
                    continue
            elif not start or not rules['annual_duration_days_inclusive'][0] <= (
                datetime.fromisoformat(period)-datetime.fromisoformat(start)).days+1 <= rules['annual_duration_days_inclusive'][1]:
                continue
            value = Decimal(str(f['val']))
            if not value.is_finite():
                continue
            choices.add((start,value))
        if len(choices) != 1:
            return base|{'status':'UNKNOWN','reason':'latest_annual_missing_or_conflicting_'+field,
                         'source_labels':definitions}
        selected[field] = next(iter(choices))
    if selected['cfo'][0] != selected['income'][0] or selected['assets'][1] <= 0:
        return base|{'status':'UNKNOWN','reason':'fiscal_period_or_assets_invalid'}
    score = (selected['cfo'][1]-selected['income'][1])/selected['assets'][1]
    return base|{'status':'AVAILABLE','score':str(score),'annual_start':selected['cfo'][0],
        'facts_usd':{k:str(v[1]) for k,v in selected.items()},'source_labels':definitions,
        'raw_filing_values_independently_verified':False}


def quote_reference(obj, symbol, expected_session):
    if obj is None:
        return {'status':'UNKNOWN','reason':'missing_current_quote_capture'}
    chart = obj.get('chart',{})
    if chart.get('error') or not chart.get('result'):
        return {'status':'UNKNOWN','reason':'quote_provider_error'}
    r = chart['result'][0]; meta = r.get('meta',{})
    if meta.get('symbol') != symbol or meta.get('currency') != 'USD' or meta.get('instrumentType') != 'EQUITY':
        return {'status':'UNKNOWN','reason':'quote_identity_currency_type_mismatch'}
    qs = r['indicators']['quote'][0]
    records=[]
    for i,t in enumerate(r.get('timestamp',[])):
        local = datetime.fromtimestamp(t,UTC).astimezone(__import__('zoneinfo').ZoneInfo('America/New_York'))
        if local.date().isoformat() == expected_session:
            records.append({k:qs[k][i] for k in ['open','high','low','close','volume']})
    if len(records) != 1:
        return {'status':'UNKNOWN','reason':'missing_or_ambiguous_last_completed_session'}
    bar = records[0]
    if any(v is None or isinstance(v,bool) or not math.isfinite(v) or v <= 0 for v in bar.values()):
        return {'status':'UNKNOWN','reason':'invalid_reference_bar'}
    return {'status':'AVAILABLE','session':expected_session,'source_symbol':meta['symbol'],
            'currency':'USD','exchange':meta.get('exchangeName'),'reference_bar':bar,
            'price_role':'last_completed_daily_close_reference_only_not_executable_quote'}


def portfolio(members, member_states, rule):
    n = len(members)
    if n != rule['quality_available_fraction_denominator'] or n < rule['top_n']:
        raise ValueError('Frozen universe/portfolio denominator mismatch')
    usable = [m['symbol'] for m in members if member_states[m['symbol']]['eligible_for_reference_weights']]
    known = [s for s in usable if member_states[s]['fundamental']['status']=='AVAILABLE']
    ranked = sorted(known,key=lambda s:(-Decimal(member_states[s]['fundamental']['score']),s))
    selected = ranked[:rule['top_n']] if len(known) >= rule['top_n'] else []
    base = Decimal(rule['equal_weight_budget'])/n
    quality = (Decimal(rule['quality_budget'])*len(known)/n/rule['top_n']) if selected else Decimal(0)
    weights = {m['symbol']:base if m['symbol'] in usable else Decimal(0) for m in members}
    for s in selected:
        weights[s] += quality
    # Reuse the workspace policy function; it assumes every base member is tradable.
    # Explicitly send noneligible names' existing base allocations to cash.
    symbols = [m['symbol'] for m in members]
    workspace_target = research_portfolio_weights.quality_equal_weight_targets(
        symbols,{s:float(member_states[s]['fundamental']['core_score']) if s in known else None for s in symbols})
    adjusted = {s:workspace_target.weights[s] if s in usable else 0.0 for s in symbols}
    if any(abs(adjusted[s]-float(weights[s])) > 1e-12 for s in symbols):
        raise ValueError('Workspace target policy and independent Decimal weights differ')
    return {'ranking':ranked,'selected':selected,'known_factor_members':len(known),
            'reference_weights':{s:str(w) for s,w in weights.items()},
            'cash_weight':str(Decimal(1)-sum(weights.values())),
            'portfolio_status':'REFERENCE_SIGNAL_ONLY_NOT_AN_ORDER_OR_POSITION'}


def bind_workspace_factor(states, asof):
    """Run the owning factor and compare each value with the Decimal extraction."""
    symbols=list(states)
    index=pd.DatetimeIndex([pd.Timestamp(asof)])
    panels={key:pd.DataFrame(float('nan'),index=index,columns=symbols) for key in
            ['fund:cfo','fund:net_income','fund:total_assets']}
    available=pd.DataFrame({s:pd.Series(pd.NaT,index=index,dtype='datetime64[ns, UTC]') for s in symbols})
    for s,state in states.items():
        f=state['fundamental']
        if f['status']!='AVAILABLE':
            continue
        for key,field in [('fund:cfo','cfo'),('fund:net_income','income'),('fund:total_assets','assets')]:
            panels[key].loc[index[0],s]=float(f['facts_usd'][field])
        available.loc[index[0],s]=max(pd.Timestamp(f['filing_available_at_utc']),pd.Timestamp(state['source_known_at_utc']),
            pd.Timestamp(f.get('resolution_available_at_utc', f['filing_available_at_utc'])))
    values=negaccr.compute(panels|{'available_at':available}).iloc[0]
    errors=[]
    for s,state in states.items():
        f=state['fundamental']; val=values[s]
        if f['status']=='AVAILABLE':
            expected=Decimal(f['score'])
            if not math.isfinite(val) or abs(Decimal(str(val))-expected)>Decimal('1e-12')*max(Decimal(1),abs(expected)):
                raise ValueError('Owning core_negaccr differs from independent Decimal arithmetic')
            f['core_score']=str(val)
            errors.append(float(abs(Decimal(str(val))-expected)))
        elif not math.isnan(val):
            raise ValueError('Owning core factor fabricated an unknown input')
    return {'factor_id':'core_negaccr','module':str(Path(negaccr.__file__).resolve()),
        'sha256':digest(negaccr.__file__),'compared_known_values':len(errors),
        'preserved_unknown_values':len(states)-len(errors),'max_abs_decimal_difference':max(errors,default=0),
        'weight_module':str(Path(research_portfolio_weights.__file__).resolve()),
        'weight_sha256':digest(research_portfolio_weights.__file__)}


def decision_clocks(asof):
    """Completed bars, future session entry, and month-end close-plus-five decision."""
    calendar = xcals.get_calendar('XNYS',start=(asof-timedelta(days=40)).date().isoformat(),
                                  end=(asof+timedelta(days=70)).date().isoformat())
    sched = calendar.schedule
    prior = sched.loc[sched['close'] <= pd.Timestamp(asof)]
    expected = str(prior.index[-1].date())
    future = sched.loc[sched['open'] > pd.Timestamp(asof)]
    next_open = future.iloc[0]['open'].isoformat()
    future_month_ends = [i for i in range(len(sched)-1) if sched.index[i].month != sched.index[i+1].month
                         and sched.iloc[i]['close'] + pd.Timedelta(minutes=5) > pd.Timestamp(asof)]
    next_decision = (sched.iloc[future_month_ends[0]]['close']+pd.Timedelta(minutes=5)).isoformat()
    return expected, next_open, next_decision


def run(output, policy, manifest):
    if manifest['policy_sha256'] != digest(HERE/'policy.json'):
        raise ValueError('Frozen policy changed')
    if xcals.__version__ != '4.13.2':
        raise ValueError('Expected exchange_calendars 4.13.2')
    asof = stamp(manifest['generated_at_utc'])
    resolution = None
    if 'reviewed_amendments' in manifest:
        binding = manifest['reviewed_amendments']
        helper_path = (output/binding['module_file']).resolve()
        if not helper_path.is_relative_to(output.resolve()) or digest(helper_path) != binding['module_sha256']:
            raise ValueError('Frozen amendment module mismatch')
        resolver = load_resolution_module(helper_path)
        resolution = resolver.load(output, binding, manifest['policy_sha256'])
        if stamp(resolution['policy']['registered_at_utc']) > asof:
            raise ValueError('Resolution policy was not known at capture time')
    expected, next_open, next_decision = decision_clocks(asof)
    states = {}
    for m in policy['members']:
        s = m['symbol']
        sub,sr = load_source(output,manifest,'submissions',s)
        facts,fr = load_source(output,manifest,'facts',s)
        q,qr = load_source(output,manifest,'quote',s)
        sec_identity = sub is not None and str(sub.get('cik','')).zfill(10)==m['cik'] and s in sub.get('tickers',[])
        ref = quote_reference(q,s,expected)
        fundamental = annual_signal(facts,sub,asof,policy['formula'])
        if resolution is not None:
            fundamental = resolver.resolve(fundamental,facts,sub,asof,policy['formula'],annual_signal,resolution)
        if facts is not None and str(facts.get('cik','')).zfill(10)!=m['cik']:
            fundamental={'status':'UNKNOWN','reason':'companyfacts_CIK_mismatch'}
        states[s] = {'cik':m['cik'],'current_SEC_ticker_confirmed':sec_identity,
            'identity_status':'CURRENT_ISSUER_TICKER_MATCH_NOT_FULL_SECURITY_MASTER' if sec_identity else 'UNKNOWN_CURRENT_LISTING',
            'eligible_for_reference_weights':sec_identity and ref['status']=='AVAILABLE',
            'fundamental':fundamental,'quote':ref,
            'source_known_at_utc':max(x['known_at_utc'] for x in [sr,fr,qr])}
    binding=bind_workspace_factor(states,asof)
    result = {'schema':'us-prospective-quality-signal.v1','strategy_id':policy['candidate_id'],
        'generated_at_utc':manifest['generated_at_utc'],'computed_at_utc':now(),
        'policy_registered_at_utc':policy['registered_at_utc'],'policy_sha256':digest(HERE/'policy.json'),
        'capture_manifest_sha256':digest(output/'capture.json'),'signal_code_sha256':digest(Path(__file__)),
        'workspace_factor_binding':binding,
        'latest_source_known_at_utc':max(v['known_at_utc'] for v in manifest['records'].values()),
        'reference_completed_session':expected,'earliest_future_reference_execution_utc':next_open,
        'next_decision_utc':next_decision,'members':states,
        **portfolio(policy['members'],states,policy['portfolio']),
        'gate':'not_promoted','economic_validation':'UNKNOWN_AWAITING_COSTED_FORWARD_EVIDENCE',
        'observed_forward_completed_accounts':0,'paper_admitted':False,'orders_enabled':False,
        'production_eligible':False,'signal_input_vintage':'captured_now_no_claim_of_past_availability',
        'limits':policy['source_limits']}
    if resolution is not None:
        result['reviewed_amendments'] = manifest['reviewed_amendments']
        result['input_policy_revision'] = resolution['policy']['revision_id']
    dest=output/'signal.json'
    if dest.exists():
        old=json.loads(dest.read_text())
        # Offline verification may differ only in calculation timestamp.
        if {k:v for k,v in old.items() if k!='computed_at_utc'} != {k:v for k,v in result.items() if k!='computed_at_utc'}:
            raise ValueError('Offline reproduction differs from frozen signal')
    else:
        save(dest,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',action='store_true')
    p.add_argument('--reviewed-amendments',action='store_true',
                   help='Apply the explicitly registered filing resolution to a fresh capture only')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.reviewed_amendments and not args.capture:
        p.error('--reviewed-amendments requires --capture; offline runs use their frozen manifest')
    policy=json.loads((HERE/'policy.json').read_text())
    m=capture(policy,args.output,reviewed_amendments=args.reviewed_amendments) if args.capture else json.loads((args.output/'capture.json').read_text())
    r=run(args.output,policy,m)
    print(json.dumps({k:r[k] for k in ['strategy_id','generated_at_utc','reference_completed_session',
        'earliest_future_reference_execution_utc','next_decision_utc','known_factor_members','selected',
        'reference_weights','cash_weight','gate','orders_enabled']},indent=2))


if __name__=='__main__':
    main()
