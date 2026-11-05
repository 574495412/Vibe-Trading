"""Reconcile actual public vendor rows; preserve disagreements and old admission decisions."""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
import csv
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
UPSTREAM=Path('/Users/chrise/GitHub/TradingAgents')
SUPPLEMENT=UPSTREAM/'data/research/equity_pit_20261026_v001/supplemental'
GAP=UPSTREAM/'data/research/equity_exas_gap_20261027_v001'
REVIEW=UPSTREAM/'docs/research/equities_exas_lifecycle_20261027'
FIELDS=['open','high','low','close','volume']
D=Decimal


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())
def save(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def record(cells):
    day=datetime.strptime(cells[0],'%b %d, %Y').date().isoformat()
    return day,dict(zip(FIELDS,[D(cells[i].replace(',','')) for i in [1,2,3,4,len(cells)-1]]))


def validate(rows):
    out={}
    for day,values in rows:
        if day in out:raise ValueError('Duplicate vendor session: '+day)
        if set(values)!=set(FIELDS) or not all(x.is_finite() and x>0 for x in values.values()):
            raise ValueError('Invalid field values: '+day)
        if not values['low']<=min(values['open'],values['close'])<=max(values['open'],values['close'])<=values['high']:
            raise ValueError('OHLC bounds: '+day)
        if values['volume']!=values['volume'].to_integral_value():raise ValueError('Fractional volume')
        out[day]=values
    return out


def csv_source(path,*,start=None):
    rows=[]
    with path.open() as stream:
        for original in csv.DictReader(stream):
            row={k.lower():v for k,v in original.items()}
            if start is not None and row['date']<start:continue
            rows.append((row['date'],{k:D(row[k].replace(',','')) for k in FIELDS}))
    return validate(rows)


def compare(left,right,dates):
    rows=[]
    for day in dates:
        a,b=left[day],right[day]
        rows.append({'date':day,'differences_left_minus_right':{k:str(a[k]-b[k]) for k in FIELDS},
                     'prices_within_original_001_usd_tolerance':all(abs(a[k]-b[k])<=D('.01') for k in FIELDS[:-1]),
                     'volume_equal':a['volume']==b['volume'],
                     'volume_matches_rounding_right_to_nearest_100':a['volume']==(b['volume']/100).to_integral_value(rounding=ROUND_HALF_UP)*100})
    return {'rows':len(rows),'exact_rows':sum(all(D(x)==0 for x in r['differences_left_minus_right'].values()) for r in rows),
            'price_failures':[r['date'] for r in rows if not r['prices_within_original_001_usd_tolerance']],
            'volume_differences':sum(not r['volume_equal'] for r in rows),'details':rows}


def main():
    registration=read(REVIEW/'price-gap-registration.json')
    for name,expected in registration['inputs_sha256'].items():
        if sha(UPSTREAM/name)!=expected:raise ValueError('Existing frozen input changed: '+name)
    receipt=read(HERE/'quiver_table_receipt.json');quiver_path=HERE/receipt['file']
    if sha(quiver_path)!=receipt['sha256']:raise ValueError('New observed table changed')
    with quiver_path.open() as stream:quiver=validate(record(row) for row in csv.reader(stream,delimiter='\t'))
    stock_rows=[];files=[quiver_path,SUPPLEMENT/'EXAS_zenodo.csv',SUPPLEMENT/'EXAS_chartexchange_observed.csv',REVIEW/'missing-input-contract.json']
    for page in [4,5]:
        path=GAP/f'stockanalysis-page{page}-visible-rows.json';files.append(path)
        obj=read(path)
        for table in obj['rows']:
            assert table[0]==['Date','Open','High','Low','Close','Adj. Close','Change','Volume']
            stock_rows.extend(record(row) for row in table[1:])
    calendar_path=UPSTREAM/'data/research/equity_pit_20261026_v001/prices/TSLA.US.csv'
    with calendar_path.open() as stream:account_input_start=next(csv.DictReader(stream))['date']
    files.append(calendar_path)
    stock=validate(stock_rows);zenodo=csv_source(files[1],start=account_input_start);chart=csv_source(files[2])
    contract=read(REVIEW/'missing-input-contract.json')['prices']
    missing=contract['minimum_missing_sessions'];left=contract['left_overlap_sessions'];right=contract['right_overlap_sessions']
    required=sorted(left+missing+right)
    if sorted(quiver)!=required:raise ValueError('New table does not cover the exact frozen 84 sessions')
    if not set(required)<=stock.keys():raise ValueError('Old candidate incomplete')
    if D(str(contract['price_overlap_absolute_usd_tolerance']))!=D('.01'):raise ValueError('Original tolerance changed')
    comparisons={'quiver_vs_stockanalysis_84':compare(quiver,stock,required),
                 'quiver_vs_stockanalysis_gap64':compare(quiver,stock,missing),
                 'zenodo_vs_stockanalysis_left10':compare(zenodo,stock,left),
                 'quiver_vs_chartexchange_right10':compare(quiver,chart,right)}
    derived=HERE/'derived';derived.mkdir(exist_ok=True)
    for label,data in [('quiver_84',quiver),('stockanalysis_200',stock)]:
        with (derived/(label+'.csv')).open('w') as stream:
            writer=csv.DictWriter(stream,fieldnames=['date']+FIELDS);writer.writeheader()
            for day,values in sorted(data.items()):writer.writerow({'date':day,**{k:str(v) for k,v in values.items()}})
    # A complete candidate series is useful for explicitly provisional model studies.
    # Keep the original source intervals; do not replace the conflicting boundary day.
    merged={day:(v,'zenodo') for day,v in zenodo.items()}
    for day in missing:
        if day in merged:raise ValueError('Gap unexpectedly overlaps old source')
        merged[day]=(quiver[day],'quiver_public_table')
    for day,v in chart.items():
        if day in merged:raise ValueError('Later archive overlaps existing span')
        merged[day]=(v,'chartexchange')
    with (derived/'EXAS_candidate_joined.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=['date']+FIELDS+['source']);writer.writeheader()
        for day,(values,source) in sorted(merged.items()):writer.writerow({'date':day,**{k:str(v) for k,v in values.items()},'source':source})
    day='2024-06-26';delta=stock[day]['open']-zenodo[day]['open']
    # This is a static-size exposure diagnostic, not a bound on whole-account returns.
    order_budget=D('100000')*D('.128')
    one_trade={'symbol':'EXAS','date':day,'zenodo_open':str(zenodo[day]['open']),'stockanalysis_open':str(stock[day]['open']),
               'quiver_open':str(quiver[day]['open']),'difference_usd':str(delta),
               'difference_bps_on_reference_open':str(delta/zenodo[day]['open']*10000),
               'hypothetical_target_budget_usd':str(order_budget),
               'price_only_difference_at_fractional_target_usd':str(order_budget/zenodo[day]['open']*delta),
               'meaning':'One hypothetical 12.8%-of-100000USD buy, before fees/rounding/state dependence. Not historical account performance or a general error bound.'}
    capacity=[]
    for previous,current in zip(required,required[1:]):
        volumes=[source[previous]['volume'] for source in [zenodo,stock,quiver,chart] if previous in source]
        opens=[source[current]['open'] for source in [zenodo,stock,quiver,chart] if current in source]
        # Lower price and no fees/slippage give an upper bound for this static buy quantity.
        target=(order_budget/min(opens)).to_integral_value(rounding=ROUND_FLOOR)
        limit=(min(volumes)*D('.001')).to_integral_value(rounding=ROUND_FLOOR)
        capacity.append({'execution_session':current,'previous_session':previous,
                         'minimum_observed_previous_volume':str(min(volumes)),
                         'maximum_static_target_buy_shares':str(target),'minimum_daily_volume_cap_shares':str(limit),
                         'margin_shares':str(limit-target),'capacity_would_bind':target>limit})
    result={'schema':'exas-public-gap-reconciliation.v1','generated_at':datetime.now(timezone.utc).isoformat(),
            'source_files':{str(p):sha(p) for p in files},'old_registered_input_hashes_all_match':True,
            'quiver_observed_rows':len(quiver),'existing_stockanalysis_rows':len(stock),'missing_dates_with_candidates':len(missing),
            'restored_scope_start':account_input_start,
            'scope_basis':'Original ARK10 package input calendar begins 2022-12-30, before the 2023 account window. All of that original scope is retained.',
            'prior_probe_failure':'Whole Zenodo archive contains zero-volume 2014-03-27. It is preserved in the original file and lies outside the original account scope; it was not filled or changed.',
            'comparisons':comparisons,'june26_price_diagnostic':one_trade,
            'static_capacity_diagnostic':{'initial_nav_usd':'100000','maximum_single_target_weight':'0.128',
                'previous_day_volume_fraction':'0.001','whole_share_rounding':True,'checked_adjacent_sessions':len(capacity),
                'capacity_binding_sessions':sum(x['capacity_would_bind'] for x in capacity),
                'minimum_margin_shares':str(min(D(x['margin_shares']) for x in capacity)),
                'limits':'Static-size hypothetical new buys only. Not realized whole-account capacity, future NAV growth, sell sizing, auction liquidity or a venue fill guarantee.',
                'details':capacity},
            'old_readme_numeric_correction':'Old README gives 42.65 and 42.6249983215332; SHA-bound files instead give 43.41 and 43.3849983215332. The 0.0250016784668 difference remains correct.',
            'candidate_join':{'rows':len(merged),'first':min(merged),'last':max(merged),'file':'derived/EXAS_candidate_joined.csv',
                              'sha256':sha(derived/'EXAS_candidate_joined.csv'),'source_intervals_unchanged_except_actual_gap_rows':True,
                              'boundary_conflict_replaced':False,'synthetic_rows':0},
            'candidate_gap_rows_admitted_under_original_contract':0,
            'limits':['Cross-site agreement does not establish independent upstream feeds or official opening-auction identity.',
                      'Volume rounding pattern is descriptive evidence, not an authenticated provider methodology.',
                      'Original source conflict and cash availability remain unresolved; this candidate join is excluded from production and forward accounts.',
                      'No historical prices, source policies, frozen accounts or original admission criteria were overwritten.'],
            'merger_cash_spendable_at':None,'orders_enabled':False,'promotion':'NOT_PROMOTED'}
    save(HERE/'reconciliation.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['comparisons','source_files']},indent=2,ensure_ascii=False))
    print(json.dumps({k:{a:b for a,b in v.items() if a!='details'} for k,v in comparisons.items()},indent=2))


if __name__=='__main__':main()
