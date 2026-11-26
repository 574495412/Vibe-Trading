"""Independent original fact/clock/snapshot reconciliation;no account model."""
from collections import defaultdict
from decimal import Decimal,InvalidOperation
from pathlib import Path
import pandas as pd

from common import HERE,read,save,sha


def number(v):
    if isinstance(v,bool):return None
    try:
        x=Decimal(str(v));return x if x.is_finite() else None
    except (ValueError,InvalidOperation):return None


def main():
    receipt=read(HERE/'snapshot_receipt.json');out=HERE/'runtime/snapshots'
    for path,digest in {**receipt['sources'],**receipt['files']}.items():assert sha(path)==digest,path
    clocks=read(out/'decision_clocks.json');records_checked=fields_checked=snapshots_checked=ratio_checked=0
    for path in sorted((out/'issuers').glob('*.json')):
        issuer=read(path);cik=issuer['cik'];source=HERE.parent/'broad_universe_source_audit_20261105_v1/sec_raw'/cik
        facts=read(source/'companyfacts.json')['facts'].get('us-gaap',{});metadata={}
        for filename in receipt['sources']:
            p=Path(filename)
            if p.parent!=source or p.name=='companyfacts.json':continue
            body=read(p);rows=body.get('filings',{}).get('recent',body)
            for i,acc in enumerate(rows['accessionNumber']):
                record={k:v[i] for k,v in rows.items() if isinstance(v,list)}
                assert acc not in metadata or metadata[acc]==record;metadata[acc]=record
        index=defaultdict(list)
        for field,tags,unit in [('revenue',['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet'],'USD'),('shares',['WeightedAverageNumberOfSharesOutstandingBasic'],'shares')]:
            for tag in tags:
                for f in facts.get(tag,{}).get('units',{}).get(unit,[]):index[field,f.get('accn')].append(f)
        expected_accessions=set()
        for acc,m in metadata.items():
            if m.get('form') not in {'10-Q','10-Q/A','10-K','10-K/A'} or not m.get('reportDate'):continue
            end=pd.Timestamp(m['reportDate']);direct=[]
            for field in ['revenue','shares']:
                direct += [f for f in index[field,acc] if f.get('start') and f.get('end')==m['reportDate'] and 75<=(end-pd.Timestamp(f['start'])).days+1<=105]
            if m['form'] in {'10-Q','10-Q/A'} or direct:expected_accessions.add(acc)
        assert expected_accessions=={r['accession'] for r in issuer['records']}
        for r in issuer['records']:
            m=metadata[r['accession']];assert r['period_end']==m['reportDate'] and r['form']==m['form']
            assert pd.Timestamp(r['available_at'])==pd.Timestamp(m['acceptanceDateTime'])+pd.Timedelta(hours=1)
            good={}
            for field in ['revenue','shares']:
                choices=[f for f in index[field,r['accession']] if f.get('start') and f.get('end')==m['reportDate'] and 75<=(pd.Timestamp(f['end'])-pd.Timestamp(f['start'])).days+1<=105]
                unique={(f['start'],f['end'],number(f.get('val'))) for f in choices}
                valid=bool(choices) and len(unique)==1 and all(number(f.get('val')) is not None and f.get('filed')==m['filingDate'] and f.get('form')==m['form'] for f in choices)
                observed=r['fields'][field];assert (observed['status']=='KNOWN')==valid
                if valid:
                    start,end,value=next(iter(unique));assert observed['start']==start and observed['end']==end and Decimal(observed['value'])==value
                    good[field]=(start,value)
                fields_checked+=1
            valid=len(good)==2 and good['revenue'][0]==good['shares'][0] and good['shares'][1]>0
            assert (r['value'] is not None)==valid
            if valid:assert Decimal(r['value'])==good['revenue'][1]/good['shares'][1];ratio_checked+=1
            records_checked+=1
        ordered=[(r['period_end'],pd.Timestamp(r['available_at']),r['accession'],r) for r in issuer['records']]
        for day,clock in clocks.items():
            now=pd.Timestamp(clock);known=[r for r in ordered if r[0]<=day and r[1]<=now];observed=issuer['snapshots'][day]
            if not known:assert observed['status']=='NO_KNOWN_QUARTER' and observed['value'] is None
            else:
                chosen=max(known,key=lambda r:r[:3])[3];assert observed['accession']==chosen['accession']
                stale=(now.date()-pd.Timestamp(chosen['period_end']).date()).days>183
                assert observed['value']==(None if stale else chosen['value'])
                assert observed['status']==('STALE' if stale else chosen['status'])
            snapshots_checked+=1
    result=dict(original_quarter_records_checked=records_checked,original_field_contracts_checked=fields_checked,original_ratio_values_checked=ratio_checked,source_snapshot_states_checked=snapshots_checked,source_and_acceptance_metadata_hashes_verified=len(receipt['sources']),all_match=True,factor_and_return_values_changed=False,account_returns_computed=False)
    save(HERE/'independent_verification.json',result);print(result,flush=True)


if __name__=='__main__':main()
