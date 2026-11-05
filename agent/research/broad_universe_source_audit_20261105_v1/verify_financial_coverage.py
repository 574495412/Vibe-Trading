"""Independent raw-SEC field and latest-filing check; no factor or return engine."""
from collections import Counter
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def check(c,m):
    if not c:raise ValueError(m)


def run():
    plan=read(HERE/'financial_coverage_plan.json');summary=read(HERE/'financial_coverage_summary.json')
    dates=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
    tags=plan['tags'];checked=Counter();coverage=Counter();failures=[]
    for issuer in summary['issuers']:
        cik=issuer['cik']
        if issuer['status']!='AUDITED_INPUTS_ONLY':continue
        record=read(HERE/'financial_coverage'/(cik+'.json'));rawfolder=HERE/'sec_raw'/cik
        for source,digest in record['sources'].items():check(sha(source)==digest,'Source changed')
        gaap=read(rawfolder/'companyfacts.json').get('facts',{}).get('us-gaap',{})
        metadata={}
        history=[p for p in sorted(rawfolder.glob('CIK*-submissions-*.json')) if not p.name.endswith('.receipt.json')]
        for path in [rawfolder/'submissions.json',*history]:
            obj=read(path);columns=obj['filings']['recent'] if 'filings' in obj else obj
            for i,acc in enumerate(columns['accessionNumber']):
                row={k:v[i] for k,v in columns.items()};metadata[acc]=row
        for acc,annual in record['annual_records'].items():
            m=metadata[acc];check(m['reportDate']==annual['period_end'],'Report date changed')
            available=datetime.fromisoformat(m['acceptanceDateTime'].replace('Z','+00:00'))+timedelta(hours=1)
            check(available.isoformat()==annual['available_at'],'Availability differs')
            start=annual['annual_start'];fields=annual['fields']
            for name,saved in fields.items():
                base=name.removeprefix('two_year_prior_').removeprefix('previous_')
                source_tags,unit,instant=tags[base];period=annual['period_end'];start_filter=start
                prior=name.startswith('previous_');two=name.startswith('two_year_prior_')
                if (prior or two) and start is None:
                    check(saved['status']=='UNKNOWN','Unanchored comparative became known');checked['unknown_fields']+=1;continue
                if prior:period=(datetime.fromisoformat(start)-timedelta(days=1)).date().isoformat();start_filter=None
                if two:
                    preceding=fields['previous_'+base]
                    check(preceding['status']=='AVAILABLE','Two-year prior lacks intervening period')
                    period=(datetime.fromisoformat(preceding['start'])-timedelta(days=1)).date().isoformat();start_filter=None
                choices=set();source_fingerprints=set()
                for tag in source_tags:
                    for value in gaap.get(tag,{}).get('units',{}).get(unit,[]):
                        if value.get('accn')!=acc or value.get('end')!=period:continue
                        beginning=value.get('start')
                        if instant and beginning is not None:continue
                        if not instant:
                            if not beginning:continue
                            length=(datetime.fromisoformat(period)-datetime.fromisoformat(beginning)).days+1
                            if length<330 or length>400 or (start_filter is not None and beginning!=start_filter):continue
                        number=Decimal(str(value['val']))
                        if not number.is_finite():continue
                        choices.add((beginning,number))
                        source_fingerprints.add(json.dumps({'tag':tag,**value},sort_keys=True))
                forced_unknown=name=='income' and gaap.get('NetIncomeLoss',{}).get('label')!='Net Income (Loss) Attributable to Parent'
                expected_known=len(choices)==1 and not forced_unknown
                check((saved['status']=='AVAILABLE')==expected_known,f'Availability mismatch: {cik}/{acc}/{name}')
                if expected_known:
                    check(choices=={(saved['start'],Decimal(saved['value']))},'Value mismatch')
                    check(saved['unit']==unit and saved['end']==period,'Unit or period mismatch')
                    check({json.dumps(r,sort_keys=True) for r in saved['source_rows']}==source_fingerprints,'Source evidence rows differ')
                    checked['available_fields']+=1
                else:checked['unknown_fields']+=1
            checked['annual_filings']+=1
        for day,state in record['states'].items():
            asof=datetime.fromisoformat(dates[day]['asof']);possible=[]
            for row in metadata.values():
                if row['form'] not in plan['annual_forms'] or not row.get('reportDate'):continue
                at=datetime.fromisoformat(row['acceptanceDateTime'].replace('Z','+00:00'))+timedelta(hours=1)
                if at<=asof:possible.append((row['reportDate'],at,row['accessionNumber']))
            if not possible:check(state.get('reason')=='no_annual','Unavailable filing differs');continue
            latest=max(possible);check(state['accession']==latest[2],'Did not use latest report/amendment')
            if (asof-latest[1]).days>550:check(state.get('reason')=='stale_latest_annual','Staleness differs')
            else:
                check(state['status']=='DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED','State mislabeled')
                for name,ok in state['usable_inputs'].items():coverage[name]+=int(ok)
            checked['issuer_decisions']+=1
        checked['issuers']+=1
        if checked['issuers']%50==0:print(json.dumps({'verified_issuers':checked['issuers'],'fields':checked['available_fields']+checked['unknown_fields']}),flush=True)
    check(dict(coverage)==summary['input_usable_counts'],'Summary coverage totals differ')
    result={'status':'PASS_RAW_FIELDS_AND_LATEST_FILING_SELECTION','completed_at_utc':datetime.now(timezone.utc).isoformat(),
        'checked':dict(checked),'summary_sha256':sha(HERE/'financial_coverage_summary.json'),'code_sha256':sha(Path(__file__)),
        'security_admission_verified':False,'original_filing_financial_values_authenticated':False,'returns_loaded':False,'orders_enabled':False}
    with (HERE/'financial_coverage_verification.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
    print(json.dumps(result))


if __name__=='__main__':run()
