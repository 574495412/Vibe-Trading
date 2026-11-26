"""Supporting independent raw-source, calendar-lag and native-output audit.

Does not import the native loaders/Registry, rerun selection, or create accounts.
"""
from collections import defaultdict, Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from math import fsum
from pathlib import Path
import hashlib, json, sqlite3
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def panel(p): return pd.read_csv(p, index_col=0, parse_dates=True, float_precision='round_trip')
def number(x):
    if isinstance(x, bool): return None
    try: n = Decimal(str(x))
    except (InvalidOperation, ValueError): return None
    return n if n.is_finite() else None
def same(a, b):
    if a is None: assert pd.isna(b), (a, b)
    else: assert np.isfinite(b) and abs(float(a)-float(b)) <= max(1e-10, abs(float(a))*1e-12), (a,b)

def main():
    assert not (HERE/'independent_verification.json').exists()
    p = read(HERE/'research_protocol.json'); frozen = read(HERE/'implementation_freeze.json')
    out = HERE/'runtime/analysis'
    hashes = {**frozen['owner_hashes'], **frozen['input_hashes'], **read(out/'additional_input_hashes.json')}
    for path, h in hashes.items(): assert sha(path) == h, path
    baseline = panel(p['inputs']['baseline']); raw = panel(out/'raw.csv')
    members = read(p['inputs']['issuer_plan'])['issuer_members']
    names = ['annual_'+f+('_lag'+str(l)+'m' if l else '') for f in ['sales','inventory'] for l in [0,12,24]]
    fields = {n:panel(out/(n+'.csv')) for n in names}
    expected_fields = {n:baseline*np.nan for n in names}
    clocks = read(HERE/'input_verification.json')['history_clock_labels']
    states = values = source_rows = selected_ids = 0; reasons = Counter()
    for path in sorted((out/'snapshots').glob('*.json')):
        cik = path.stem; recorded = read(path); assert recorded['metadata_error'] is None
        source = read(Path(p['inputs']['financial_source_root'])/(cik+'.json'))
        facts_path = next(x for x in source['sources'] if x.endswith('/companyfacts.json'))
        meta = {}
        for original in source['sources']:
            if original == facts_path: continue
            obj = read(original); cols = obj['filings']['recent'] if 'filings' in obj else obj
            for i, form in enumerate(cols['form']):
                if form not in {'10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'} or cols['filingDate'][i] < '2019-01-01': continue
                r = {k:cols[k][i] for k in ['accessionNumber','reportDate','filingDate','acceptanceDateTime']}
                r['form'] = form; r['available'] = pd.Timestamp(r['acceptanceDateTime'])+pd.Timedelta(hours=1)
                assert r['available'].tzinfo is not None
                if r['accessionNumber'] in meta: assert r == meta[r['accessionNumber']]
                meta[r['accessionNumber']] = r
        facts = read(facts_path)['facts'].get('us-gaap', {}); indexed = defaultdict(list)
        for field, tags in [('sales',['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet']), ('inventory',['InventoryNet'])]:
            for tag in tags:
                for unit, rows in facts.get(tag, {}).get('units', {}).items():
                    for row in rows:
                        if field=='inventory' and row.get('start') is not None: continue
                        indexed[field,row.get('accn'),row.get('end'),row.get('form')].append(dict(row,tag=tag,unit=unit))
        history = {}
        assert len(recorded['states']) == 66
        for state in recorded['states']:
            states += 1; day = state['decision']; now = pd.Timestamp(clocks[day]); assert state['asof'] == clocks[day]
            proof = recorded['proofs'][state['proof_sha256']]
            assert hashlib.sha256(json.dumps(proof,sort_keys=True,allow_nan=False).encode()).hexdigest() == state['proof_sha256']
            known = [r for r in meta.values() if r['available'] <= now and r['reportDate'] <= day and r['filingDate'] <= day]
            expected = dict(sales=None,inventory=None); reason = 'no_known_annual'
            if known:
                r = max(known,key=lambda x:(x['reportDate'],x['available'],x['accessionNumber']))
                for target, original in [('accession','accessionNumber'),('period_end','reportDate'),('filed','filingDate'),('form','form')]: assert proof[target] == r[original]
                assert pd.Timestamp(proof['available_at']) == r['available']; selected_ids += 1
                if now-r['available'] > pd.Timedelta(days=550): reason = 'stale_latest_annual'
                elif r['form'] not in {'10-K','10-K/A'}: reason = 'unsupported_latest_annual_form'
                else:
                    visible = {}; starts = set(); bad_period = False
                    for field in ['sales']:
                        rows = []
                        for fact in indexed[field,r['accessionNumber'],r['reportDate'],r['form']]:
                            try:
                                if fact.get('filed') and date.fromisoformat(fact['filed']) > now.date(): continue
                                if not fact.get('start'): continue
                                duration = (date.fromisoformat(fact['end'])-date.fromisoformat(fact['start'])).days+1
                                if duration < 330 or duration > 400: continue
                            except (TypeError,ValueError): bad_period = True; rows.append(fact); continue
                            rows.append(fact)
                            if fact['unit'] == 'USD': starts.add(fact['start'])
                        visible[field] = rows
                    reason = 'missing_or_conflicting_annual_start'
                    if not bad_period and len(starts) == 1:
                        reason = 'same_selected_annual_sales_inventory_no_old_rescue'; start = starts.pop(); assert start == proof['annual_start']
                        for field, rows in visible.items():
                            rows = [v for v in rows if v.get('start') == start]; usd = [v for v in rows if v['unit'] == 'USD']
                            status = 'missing' if not rows else 'wrong_unit' if not usd else 'known'
                            nums = [number(v.get('val')) for v in usd]
                            if usd and any(v.get('filed') != r['filingDate'] or n is None for v,n in zip(usd,nums)): status = 'invalid_value_or_filing_date'
                            elif len(set(nums)) > 1: status = 'conflict'
                            if status == 'known':
                                n = nums[0]
                                if not np.isfinite(float(n)) or (float(n) == 0 and n != 0): status = 'unrepresentable'
                                else: expected[field] = n; values += 1
                            assert proof['fields'][field]['status'] == status
                            assert proof['fields'][field]['source_rows'] == usd; source_rows += len(usd)
                        invrows=[]
                        for v in indexed['inventory',r['accessionNumber'],r['reportDate'],r['form']]:
                            try:
                                if v.get('filed') and date.fromisoformat(v['filed'])>now.date(): continue
                            except (TypeError,ValueError): pass
                            invrows.append(v)
                        usd=[v for v in invrows if v['unit']=='USD'];nums=[number(v.get('val'))for v in usd]
                        status='missing'if not invrows else'wrong_unit'if not usd else'known'
                        if usd and any(v.get('filed')!=r['filingDate']or n is None for v,n in zip(usd,nums)):status='invalid_value_or_filing_date'
                        elif len(set(nums))>1:status='conflict'
                        if status=='known':
                            n=nums[0]
                            if not np.isfinite(float(n))or(float(n)==0 and n!=0):status='unrepresentable'
                            else:expected['inventory']=n;values+=1
                        assert proof['fields']['inventory']['status']==status
                        assert proof['fields']['inventory']['source_rows']==usd;source_rows+=len(usd)
            assert proof['reason'] == reason; reasons[reason] += 1
            for field,n in expected.items():
                assert (proof[field] is None) if n is None else number(proof[field]) == n
            history[day[:7]] = expected
        for decision in baseline.index:
            ordinal = decision.year*12+decision.month-1
            for field in ['sales','inventory']:
                for lag in [0,12,24]:
                    y,m = divmod(ordinal-lag,12); key = f'{y:04d}-{m+1:02d}'
                    value = history.get(key,{}).get(field)
                    name = 'annual_'+field+('_lag'+str(lag)+'m' if lag else '')
                    for symbol in members[cik]:
                        symbol += '.US'
                        if symbol not in baseline: continue
                        observed = fields[name].at[decision,symbol]; same(value,observed)
                        if value is not None: expected_fields[name].at[decision,symbol] = float(value)
        if states % 6600 == 0: print('INDEPENDENT_RAW_HISTORY',states,flush=True)
    max_error = 0.; methods = Counter()
    for day in raw.index:
        for symbol in raw:
            vals = [number(expected_fields[n].at[day,symbol]) for n in names]
            a,b,c,d,e,f = vals; expected = None; method = 'unknown'
            if np.isfinite(baseline.at[day,symbol]) and all(x is not None for x in [a,b,d,e]):
                if c is not None and f is not None and b+c != 0 and e+f != 0:
                    expected = (a-(b+c)/2)/((b+c)/2)-(d-(e+f)/2)/((e+f)/2); method = 'primary'
                elif b != 0 and e != 0:
                    expected = (a-b)/b-(d-e)/e; method = 'fallback'
            same(expected,raw.at[day,symbol]); methods[method] += 1
            if expected is not None: max_error = max(max_error,abs(float(expected)-raw.at[day,symbol]))
    result = read(HERE/'screen_results.json'); ic_rows = nav_points = 0; max_ic = max_nav = 0.
    for split in result['summaries']:
        folder = out/'diagnostics'/split; factor = pd.read_csv(folder/'factor.csv',index_col=0,parse_dates=True); labels = pd.read_csv(folder/'returns.csv',index_col=0,parse_dates=True)
        observed_ic = panel(folder/'analysis/ic_series.csv'); observed_nav = panel(folder/'analysis/group_equity.csv'); equity = np.ones(5)
        for day in factor.index:
            valid = [s for s in factor if np.isfinite(factor.at[day,s]) and np.isfinite(labels.at[day,s])]
            ic = spearmanr([factor.at[day,s] for s in valid],[labels.at[day,s] for s in valid]).statistic
            delta = abs(float(observed_ic.loc[day].iloc[0])-ic); assert delta < 1e-12; max_ic = max(max_ic,delta); ic_rows += 1
            groups = [[] for _ in range(5)]
            for rank,s in enumerate(sorted(valid,key=lambda s:factor.at[day,s]),1): groups[min(4,max(0,(5*(rank-1)-1)//(len(valid)-1)))].append(s)
            equity *= 1+np.array([fsum(float(labels.at[day,s]) for s in group)/len(group) for group in groups])
            delta = float(np.max(np.abs(equity-observed_nav.loc[day].to_numpy()))); assert delta < 1e-12; max_nav = max(max_nav,delta); nav_points += 5
    import exchange_calendars as xcals
    labels=panel(p['inputs']['labels']);source=HERE.parent/'us_connors_vix_native_20261112_v1/runtime/inputs_full_history'
    close=panel(source/'price.csv');events=panel(source/'nonordinary.csv').astype(bool)
    mask_plan=read(HERE.parent/'dollar_volume_source_native_20261115_v1/protocol.json')['inputs']['labels']
    assert sha(mask_plan['path'])==mask_plan['sha256'];prior_mask=panel(mask_plan['path']).notna()
    assert labels.notna().equals(prior_mask)
    cal=xcals.get_calendar('XNYS',start='2019-12-01',end='2027-12-31');labelcells=0;labelerror=0.
    for day in raw.index:
        m=day.to_period('M')+1;end=cal.sessions_in_range(m.start_time,m.end_time.normalize())[-1];window=close.loc[day:end];future=window.index[1:]
        for symbol in raw.columns:
            v=window[symbol].to_numpy(dtype=float);good=bool(prior_mask.at[day,symbol])and np.isfinite(v).all()and(v>0).all()and not events.loc[future,symbol].any()
            if good:
                expected=v[-1]/v[0]-1;observed=labels.at[day,symbol];e=abs(expected-observed)
                assert pd.notna(observed)and e<1e-14;labelerror=max(labelerror,e);labelcells+=1
            else:assert pd.isna(labels.at[day,symbol])
    assert labelcells==20314
    artifact = read(out/'sdm_registration.json')['artifact']['id']
    with sqlite3.connect((out/'sdm/strategy_store.db').resolve().as_uri()+'?mode=ro',uri=True) as db:
        status = db.execute('SELECT status FROM artifacts WHERE id=?',(artifact,)).fetchone()[0]
        benches = db.execute('SELECT COUNT(*) FROM bench_history').fetchone()[0]
    assert benches==0 and status==('created'if result['conditional_account_admission']else'disabled')
    assert states == 32670 and nav_points==5*ic_rows
    assert methods['primary']+methods['fallback']==read(HERE/'input_verification.json')['raw_finite_cells']
    for path,h in hashes.items(): assert sha(path) == h,path
    audit = dict(raw_historical_snapshots=states,independent_nominal_price_label_cells=labelcells,max_label_error=labelerror,independently_selected_annual_ids=selected_ids,raw_known_field_values=values,raw_source_rows=source_rows,reasons=dict(reasons),calendar_lag_cells=6*42*495,Decimal_factor_methods=dict(methods),maximum_factor_error=max_error,actual_IC_rows=ic_rows,actual_group_NAV_points=nav_points,maximum_IC_error=max_ic,maximum_group_NAV_error=max_nav,actual_SQLite_status=status,actual_bench_rows=benches,verified_frozen_paths=len(hashes),account_CAGR=None,account_max_drawdown=None,no_independent_funded_return_engine=True,historical_API_firstseen_certified=False,goal_complete=False)
    (HERE/'independent_verification.json').write_text(json.dumps(audit,indent=2,allow_nan=False)+'\n')
    print('INDEPENDENT_OPERATING_VERIFIED',json.dumps(audit),flush=True)

if __name__ == '__main__': main()
