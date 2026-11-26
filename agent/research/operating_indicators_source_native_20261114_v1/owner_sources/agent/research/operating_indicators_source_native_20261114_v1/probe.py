"""Pre-score cached-field and annual-clock audit for operating indicators."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,re
import pandas as pd

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(HERE/n).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not(HERE/'inventory.json').exists()
    parent=read(HERE.parent/'market_leverage_source_native_20261114_v1/protocol.json');root=Path(parent['inputs']['financial_source_root'])
    sources={};files=sorted(root.glob('*.json'));assert len(files)==501
    for receipt in read(HERE/'source_receipts.json'):
        assert receipt['status']==200 and sha(receipt['path'])==receipt['sha256']
    save('admission_protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before all cached tag/clock profiling;no operating scores or returns',
        intended_grain='CIK/accession/form/currency/annual period and known-at monthly observation',issuer_cache_records=501,
        candidates=dict(OrderBacklog='Negative literal orderbacklog/(mean Assets at current monthly snapshot and exact12monthlag);zero backlog excluded',
                        GrSaleToGrOverhead='Positive sales growth minus SGA growth versus mean exact12/24calendar-month asof snapshots;source12month fallback when primary missing'),
        no_equivalence=['RevenueRemainingPerformanceObligation is not literal orderbacklog','Generic Item1.01 is not an operating sales order','Comparative fiscal-year values are not historical calendar-lag snapshots','GandAonly is not full SellingGeneralAndAdministrativeExpense'],
        score_selection=False,prices_or_return_labels_read=False,new_source_requests_for_financial_data=0,new_market_requests=0,new_dividend_action_requests=0,
        source_commit='9f053398c4995651d822e90d81526d0644c6f3e5',new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    tags=defaultdict(lambda:dict(issuers=set(),rows=0,units=Counter(),ends=[]));annuals=[];temporal=Counter();source_keys=[]
    for file in files:
        document=read(file);cik=document['cik'];sources[str(file)]=sha(file)
        for path,h in document['sources'].items():assert sha(path)==h,path;sources[path]=h
        facts_path=next((x for x in document['sources']if x.endswith('/companyfacts.json')),None)
        if facts_path is None:temporal['missing_facts_source']+=1;continue
        facts=read(facts_path)
        for namespace,concepts in facts.get('facts',{}).items():
            for tag,node in concepts.items():
                if not any(word in tag.lower()for word in ['backlog','unfilled','remainingperformance','sellinggeneralandadministrative']):continue
                key=namespace+':'+tag;x=tags[key];x['issuers'].add(cik)
                for unit,rows in node.get('units',{}).items():
                    x['units'][unit]+=len(rows);x['rows']+=len(rows);x['ends'] += [r['end']for r in rows if r.get('end')]
        sub_path=next((x for x in document['sources']if x.endswith('/submissions.json')),None)
        if sub_path is None:temporal['missing_submissions_source']+=1;continue
        recent=read(sub_path).get('filings',{}).get('recent',{});n=len(recent.get('form',[]));needed=['form','accessionNumber','filingDate','reportDate','acceptanceDateTime']
        if any(len(recent.get(k,[]))!=n for k in needed):temporal['unaligned_submission_arrays']+=1;continue
        for i,form in enumerate(recent['form']):
            if form not in ['10-K','10-K/A']:continue
            row={k:recent[k][i]for k in needed};row['cik']=cik
            try:
                clock=pd.Timestamp(row['acceptanceDateTime']);report=pd.Timestamp(row['reportDate']);filed=pd.Timestamp(row['filingDate'])
                valid=(clock.tzinfo is not None and not pd.isna(clock)and not pd.isna(report)and not pd.isna(filed)
                       and re.fullmatch(r'\d{10}-\d{2}-\d{6}',row['accessionNumber'])is not None)
            except (ValueError,TypeError):valid=False
            if not valid:temporal['unknown_annual_clock_rows']+=1;continue
            temporal['explicit_annual_clock_rows']+=1
            if clock<pd.Timestamp('2022-01-01',tz='UTC'):temporal['known_annual_clocks_before2022']+=1
            annuals.append(row)
        source_keys.append(dict(cik=cik,cached_snapshot_count=len(document['states']),earliest_cached_snapshot=min(document['states'])if document['states']else None,
                                cached_annual_records=len(document['annual_records']),submissions_path=sub_path,facts_path=facts_path))
    flat={key:dict(issuer_records=len(x['issuers']),issuer_ids=sorted(x['issuers']),raw_rows=x['rows'],raw_units=dict(x['units']),min_period_end=min(x['ends'])if x['ends']else None,max_period_end=max(x['ends'])if x['ends']else None,
                   raw_tag_presence_only_not_point_in_time_admission=True)for key,x in tags.items()}
    save('input_dependencies.json',sources);save('annual_clock_rows.json',annuals);save('issuer_cache_keys.json',source_keys)
    save('inventory.json',dict(issuer_cache_records=len(files),facts_sources_checked=len(source_keys),source_files_rehashed=len(sources),tag_inventory=flat,annual_clock_inventory=dict(temporal),
        literal_backlog_matching_tags=[k for k in flat if 'backlog'in k.lower()or'unfilled'in k.lower()],remaining_performance_obligation_tags=[k for k in flat if 'remainingperformance'in k.lower()],
        native_history_gap='Existing selected annual archive starts2022Dec;source12/24month lag needs earlier point-in-time snapshots from raw cached annual filing clocks,not comparative prior-year values',
        source_time_records_are_not_historical_API_vintage_certification=True,prices_or_return_labels_read=False,new_FA=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('CACHED_OPERATING_INPUT_INVENTORY',len(files),len(annuals),dict(temporal),flush=True)
    print('TAG_ISSUER_COUNTS',{k:v['issuer_records']for k,v in flat.items()},flush=True)

if __name__=='__main__':main()
