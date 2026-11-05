"""Annual disclosure availability audit for every issuer lead, before returns.

An issuer-lead coverage table is not an admitted security universe or backtest.
Latest amendments with missing fields remain unknown; never backfill old facts.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
import json
from .identity_leads import HERE, read, save, sha

TAGS={
    'assets':(['Assets'],'USD',True),
    'cfo':(['NetCashProvidedByUsedInOperatingActivities'],'USD',False),
    'income':(['NetIncomeLoss'],'USD',False),
    'gross_profit':(['GrossProfit'],'USD',False),
    'operating_income':(['OperatingIncomeLoss'],'USD',False),
    'revenue':(['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet'],'USD',False),
    'equity':(['StockholdersEquity'],'USD',True),
    'capex':(['PaymentsToAcquirePropertyPlantAndEquipment'],'USD',False),
    'cash':(['CashAndCashEquivalentsAtCarryingValue'],'USD',True),
    'share_compensation':(['ShareBasedCompensation'],'USD',False),
    'shares_outstanding':(['CommonStockSharesOutstanding'],'shares',True),
    'weighted_average_diluted_shares':(['WeightedAverageNumberOfDilutedSharesOutstanding'],'shares',False),
}


def metadata_rows(columns):
    if len({len(v) for v in columns.values()})!=1:raise ValueError('Unequal metadata arrays')
    return [dict(zip(columns,v)) for v in zip(*columns.values())]


def annuals(folder):
    data=read(folder/'submissions.json'); records=metadata_rows(data['filings']['recent']);sources={}
    for item in data['filings'].get('files',[]):
        if item['filingTo']>='2020-01-01' and item['filingFrom']<='2026-09-30':
            path=folder/item['name']; receipt=read(path.with_name(path.name+'.receipt.json'))
            if receipt['status']!='CAPTURED' or sha(path)!=receipt['sha256']:raise ValueError('Missing history capture')
            sources[str(path)]=receipt['sha256'];records.extend(metadata_rows(read(path)))
    unique={}
    for row in records:
        if row['form'] not in ('10-K','10-K/A','20-F','20-F/A','40-F','40-F/A') or not row.get('reportDate'):continue
        accepted=datetime.fromisoformat(row['acceptanceDateTime'].replace('Z','+00:00'))
        if accepted.tzinfo is None:raise ValueError('Naive accepted time')
        new={**row,'available_at':(accepted+timedelta(hours=1)).isoformat()}
        if row['accessionNumber'] in unique and unique[row['accessionNumber']]!=new:raise ValueError('Conflicting filing')
        unique[row['accessionNumber']]=new
    return list(unique.values()),sources


def fact_index(gaap):
    indexed=defaultdict(list)
    for tags,unit,_ in TAGS.values():
        for tag in tags:
            for row in gaap.get(tag,{}).get('units',{}).get(unit,[]):
                indexed[tag,unit,row.get('accn'),row.get('end')].append(row)
    return indexed


def select(index,field,accession,end,start=None):
    tags,unit,instant=TAGS[field]; choices={}
    for tag in tags:
        for row in index.get((tag,unit,accession,end),[]):
            beginning=row.get('start')
            if instant:
                if beginning is not None:continue
            else:
                if not beginning or not 330<=(datetime.fromisoformat(end)-datetime.fromisoformat(beginning)).days+1<=400:continue
                if start is not None and beginning!=start:continue
            value=D(str(row['val']))
            if value.is_finite():choices.setdefault((beginning,value),[]).append({'tag':tag,**row})
    if len(choices)!=1:return {'status':'UNKNOWN','reason':'missing' if not choices else 'conflicting','distinct_values':len(choices)}
    (beginning,value),evidence=next(iter(choices.items()))
    return {'status':'AVAILABLE','value':str(value),'start':beginning,'end':end,'unit':unit,'source_rows':evidence}


def extract(index,gaap,filing):
    acc=filing['accessionNumber'];end=filing['reportDate']
    fields={k:select(index,k,acc,end) for k in TAGS}
    anchor_starts={fields[k]['start'] for k in ('cfo','income') if fields[k]['status']=='AVAILABLE'}
    if len(anchor_starts)==1:
        start=next(iter(anchor_starts))
        for k,(_,_,instant) in TAGS.items():
            if not instant:fields[k]=select(index,k,acc,end,start)
        previous_end=(datetime.fromisoformat(start)-timedelta(days=1)).date().isoformat()
        for k in ('assets','cfo','income'):
            fields['previous_'+k]=select(index,k,acc,previous_end)
        for k in ('cfo','income'):
            p=fields['previous_'+k]
            if p['status']=='AVAILABLE':
                end2=(datetime.fromisoformat(p['start'])-timedelta(days=1)).date().isoformat()
                fields['two_year_prior_'+k]=select(index,k,acc,end2)
    else:
        start=None
        for k in ('previous_assets','previous_cfo','previous_income','two_year_prior_cfo','two_year_prior_income'):
            fields[k]={'status':'UNKNOWN','reason':'annual_start_missing_or_conflicting'}
    income_label=gaap.get('NetIncomeLoss',{}).get('label')
    if income_label!='Net Income (Loss) Attributable to Parent':
        fields['income']={'status':'UNKNOWN','reason':'income_label_unverified','observed_label':income_label}
    return {'accession':acc,'form':filing['form'],'period_end':end,'available_at':filing['available_at'],
        'annual_start':start,'annual_start_conflict':len(anchor_starts)>1,'fields':fields,
        'raw_original_filing_values_verified':False,'historical_security_identity_verified':False}


def run():
    source_dates=HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json'
    dates={d:r['asof'] for d,r in read(source_dates).items()}; capture=read(HERE/'sec_capture_summary.json')
    protocol={'created_at_utc':datetime.now(timezone.utc).isoformat(),'code_sha256':sha(Path(__file__)),
        'capture_summary_sha256':sha(HERE/'sec_capture_summary.json'),'decision_dates_sha256':sha(source_dates),
        'tags':TAGS,'annual_forms':['10-K','10-K/A','20-F','20-F/A','40-F','40-F/A'],
        'latest_annual_including_amendments_wins':True,'availability_delay_hours':1,'freshness_days':550,
        'duration_days_inclusive':[330,400],'same_accession_comparatives':True,
        'current_capture_vintage':True,'returns_loaded':False,'strategy_registered':False}
    save(HERE/'financial_coverage_plan.json',protocol)
    out=HERE/'financial_coverage';out.mkdir(exist_ok=False)
    totals=Counter();reason_counts=Counter();issuers=[];all_sources={}
    required={'quality':['assets','cfo','income'],'cashflow_improvement':['assets','cfo','previous_cfo'],
        'asset_growth':['assets','previous_assets'],'cash_profit_after_capex':['assets','cfo','capex'],
        'cash_profit_after_share_compensation':['assets','cfo','share_compensation'],
        'gross_profitability':['assets','gross_profit'],'operating_profitability':['assets','operating_income'],
        'three_year_profit_floor':['assets','cfo','income','previous_cfo','previous_income','two_year_prior_cfo','two_year_prior_income']}
    for result in capture['results']:
        cik=result['cik'];folder=HERE/'sec_raw'/cik;data={};local_sources={};status='CAPTURED'
        for name in ('submissions.json','companyfacts.json'):
            path=folder/name;receipt=read(path.with_name(path.name+'.receipt.json'))
            if sha(path)!=receipt['sha256']:raise ValueError('SEC bytes changed')
            local_sources[str(path)]=receipt['sha256']
            if receipt['status']!='CAPTURED':status='SOURCE_UNAVAILABLE'
        if status!='CAPTURED':
            issuers.append({'cik':cik,'status':status});reason_counts[status]+=len(dates);continue
        filings,extra=annuals(folder);local_sources.update(extra)
        facts=read(folder/'companyfacts.json');gaap=facts.get('facts',{}).get('us-gaap',{});indexed=fact_index(gaap)
        cache={};states={};usable=Counter()
        for day,text in dates.items():
            asof=datetime.fromisoformat(text)
            possible=[r for r in filings if datetime.fromisoformat(r['available_at'])<=asof]
            if not possible:states[day]={'status':'UNKNOWN','reason':'no_annual'};reason_counts['no_annual']+=1;continue
            selected=max(possible,key=lambda r:(r['reportDate'],r['available_at'],r['accessionNumber']))
            acc=selected['accessionNumber']
            if acc not in cache:cache[acc]=extract(indexed,gaap,selected)
            if (asof-datetime.fromisoformat(selected['available_at'])).days>550:
                states[day]={'status':'UNKNOWN','reason':'stale_latest_annual','accession':acc};reason_counts['stale_latest_annual']+=1;continue
            row=cache[acc];fields=row['fields'];known={k:v['status']=='AVAILABLE' for k,v in fields.items()}
            positive_assets=known['assets'] and D(fields['assets']['value'])>0
            quality_mask={k:positive_assets and not row['annual_start_conflict'] and all(known.get(f,False) for f in fields_needed) for k,fields_needed in required.items()}
            if quality_mask['asset_growth'] and D(fields['previous_assets']['value'])<=0:quality_mask['asset_growth']=False
            # Capex is a reported cash outflow magnitude; negative value is not accepted as positive investment.
            if quality_mask['cash_profit_after_capex'] and D(fields['capex']['value'])<0:quality_mask['cash_profit_after_capex']=False
            states[day]={'status':'DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED','accession':acc,'usable_inputs':quality_mask}
            for k,ok in quality_mask.items():usable[k]+=int(ok);totals[k]+=int(ok)
        record={'cik':cik,'current_official_name':facts.get('entityName'),'states':states,'annual_records':cache,
            'input_coverage':dict(usable),'sources':local_sources,'returns_loaded':False}
        save(out/(cik+'.json'),record);all_sources.update(local_sources)
        issuers.append({'cik':cik,'status':'AUDITED_INPUTS_ONLY','input_coverage':dict(usable),'annual_filings':len(cache)})
        if len(issuers)%50==0:print(json.dumps({'issuers_audited':len(issuers),'total':len(capture['results'])}),flush=True)
    result={'completed_at_utc':datetime.now(timezone.utc).isoformat(),'status':'ISSUER_INPUT_COVERAGE_NOT_STRATEGY_ADMISSION',
        'issuer_leads':len(issuers),'decisions_per_issuer':len(dates),'issuer_decision_denominator':len(issuers)*len(dates),
        'input_usable_counts':dict(totals),'unavailable_decision_reasons':dict(reason_counts),'issuers':issuers,
        'sources':all_sources,'plan_sha256':sha(HERE/'financial_coverage_plan.json'),'returns_loaded':False,'orders_enabled':False}
    save(HERE/'financial_coverage_summary.json',result)
    print(json.dumps({k:result[k] for k in ['issuer_leads','issuer_decision_denominator','input_usable_counts','unavailable_decision_reasons']}))


if __name__=='__main__':run()
