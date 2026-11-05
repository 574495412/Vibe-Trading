"""Independent Decimal arithmetic, manual tie ranks and correlation verification.

Does not import the factor calculator, builder, pandas, numpy or source selector.
The raw SEC field selector has a separate independent audit receipt.
"""
from collections import Counter, defaultdict
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import math
import statistics

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'broad_universe_source_audit_20261105_v1'
REQUIRED={'Q':['cfo','income'],'I':['previous_assets'],'C':['cfo','previous_cfo'],
    'F':['cfo','capex'],'S':['cfo','share_compensation'],'G':['gross_profit'],
    'O':['operating_income'],'D':['cfo','income','previous_cfo','previous_income','two_year_prior_cfo','two_year_prior_income']}


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def expected(annual, asof, source_status):
    result=dict.fromkeys(REQUIRED)
    if annual is None or source_status=='UNKNOWN':return result
    available=datetime.fromisoformat(annual['available_at'])
    if available>asof or (asof-available).days>550 or annual['annual_start_conflict']:return result
    fields=annual['fields'];end=annual['period_end'];start=annual['annual_start'];valid={};vals={}
    for key,row in fields.items():
        if row.get('status')!='AVAILABLE':continue
        v=Decimal(row['value'])
        if row.get('unit')!='USD' or not v.is_finite() or not row.get('source_rows'):continue
        if {r.get('accn') for r in row['source_rows']}!={annual['accession']}:continue
        is_instant=key in ('assets','previous_assets')
        if key.startswith('two_year_prior_'):
            prior_start=fields.get('previous_cfo',{}).get('start')
            required_end=(date.fromisoformat(prior_start)-timedelta(days=1)).isoformat() if prior_start else None
        elif key.startswith('previous_'):
            required_end=(date.fromisoformat(start)-timedelta(days=1)).isoformat() if start else None
        else:required_end=end
        if required_end is None or row.get('end')!=required_end:continue
        if is_instant:
            if row.get('start') is not None:continue
        else:
            beginning=row.get('start')
            if not beginning or not 330<=(date.fromisoformat(required_end)-date.fromisoformat(beginning)).days+1<=400:continue
            if not key.startswith(('previous_','two_year_prior_')) and start and beginning!=start:continue
        valid[key]=True;vals[key]=v
    if not valid.get('assets') or vals['assets']<=0:return result
    for k,keys in REQUIRED.items():
        if not all(valid.get(x) for x in keys):continue
        a=vals['assets']
        if k=='Q':result[k]=min(vals['cfo'],vals['income'])/a
        if k=='I' and vals['previous_assets']>0:result[k]=(vals['previous_assets']-a)/vals['previous_assets']
        if k=='C':result[k]=(vals['cfo']-vals['previous_cfo'])/a
        if k=='F' and vals['capex']>=0:result[k]=(vals['cfo']-vals['capex'])/a
        if k=='S':result[k]=(vals['cfo']-vals['share_compensation'])/a
        if k=='G':result[k]=vals['gross_profit']/a
        if k=='O':result[k]=vals['operating_income']/a
        if k=='D':
            if any(fields[p+'cfo']['start']!=fields[p+'income']['start'] for p in ('previous_','two_year_prior_')):continue
            result[k]=min(vals[x] for x in keys)/a
    return result


def ranks(mapping):
    ordered=sorted(mapping,key=lambda x:(mapping[x],x));result={};i=0
    while i<len(ordered):
        j=i+1
        while j<len(ordered) and mapping[ordered[j]]==mapping[ordered[i]]:j+=1
        value=(i+1+j)/2
        for key in ordered[i:j]:result[key]=value
        i=j
    return result


def correlation(x,y):
    keys=sorted(set(x)&set(y));a=ranks({k:x[k] for k in keys});b=ranks({k:y[k] for k in keys})
    ax=statistics.mean(a.values());by=statistics.mean(b.values())
    sx=sum((a[k]-ax)**2 for k in keys);sy=sum((b[k]-by)**2 for k in keys)
    return sum((a[k]-ax)*(b[k]-by) for k in keys)/math.sqrt(sx*sy) if sx and sy else None


def equal(got,want):
    if want is None:
        if got is not None:raise ValueError('Unknown converted to number')
    elif got is None or not math.isfinite(got) or not math.isclose(got,float(want),rel_tol=2e-12,abs_tol=2e-12):
        raise ValueError('Independent numerical mismatch')


def run():
    plan=read(HERE/'protocol.json');features=read(HERE/'features.json');diag=read(HERE/'diagnostics.json');sector=read(HERE/'sector_ranks.json')
    for path,digest in (plan['sources']|plan['code']).items():
        if sha(path)!=digest:raise ValueError('Source or code changed: '+path)
    for name,key in [('protocol.json','protocol_sha256'),('features.json','features_sha256'),('sector_ranks.json','sector_ranks_sha256')]:
        if sha(HERE/name)!=diag[key]:raise ValueError('Output changed')
    dates={d:r['asof'] for d,r in read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json').items()}
    if set(features)!=set(dates):raise ValueError('Decision dates changed')
    counts=Counter();checked=0;source_states=0
    for cik in plan['issuer_members']:
        record=read(SOURCE/'financial_coverage'/(cik+'.json'))
        for day,at in dates.items():
            state=record['states'][day];annual=record['annual_records'].get(state.get('accession'))
            expect=expected(annual,datetime.fromisoformat(at),state['status']);out=features[day][cik]
            if out['accession']!=state.get('accession') or out['source_state']!=state['status']:raise ValueError('Filing lineage mismatch')
            if set(out['values'])!=set(REQUIRED):raise ValueError('Factor keys changed')
            for k,v in expect.items():
                equal(out['values'][k],v);counts[k]+=int(v is not None);checked+=1
            source_states+=1
    if dict(counts)!=diag['factor_coverage']:raise ValueError('Coverage differs')
    rank_values=0;corr_values=0
    for day,values in features.items():
        if set(values)!=set(plan['issuer_members']):raise ValueError('Issuer silently removed')
        for group,items in sector[day].items():
            for k,item in items.items():
                vals={c:r['values'][k] for c,r in values.items() if plan['issuer_sectors'][c]==group and r['values'][k] is not None}
                if item['count']!=len(vals):raise ValueError('Sector denominator mismatch')
                if len(vals)<plan['sector_rank_minimum_issuers']:
                    if item['ranks'] is not None:raise ValueError('Insufficient sector silently ranked')
                    continue
                want=ranks(vals)
                if set(want)!=set(item['ranks']):raise ValueError('Sector member mismatch')
                for c,v in want.items():equal(item['ranks'][c],v/(len(vals)+1));rank_values+=1
    for pair,result in diag['dependence'].items():
        a,b=pair.split('__');valid=[]
        for row in result['dates']:
            data=features[row['date']];common={c for c,r in data.items() if r['values'][a] is not None and r['values'][b] is not None}
            if row['common_issuers']!=len(common):raise ValueError('Pairwise denominator mismatch')
            x={c:data[c]['values'][a] for c in common};y={c:data[c]['values'][b] for c in common}
            want=correlation(x,y) if len(common)>=plan['minimum_pairwise_issuers'] else None
            equal(row['spearman'],want);corr_values+=1
            if want is not None:valid.append(want)
        for key,fn in [('median',statistics.median),('minimum',min),('maximum',max)]:equal(result[key],fn(valid) if valid else None)
    result={'verified_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS_INDEPENDENT_INPUT_ARITHMETIC_AND_RANK_DIAGNOSTICS',
        'factor_cells_including_unknown':checked,'issuer_decision_states':source_states,'sector_rank_values':rank_values,
        'pairwise_date_correlations':corr_values,'factor_coverage':dict(counts),
        'sources':{str(HERE/n):sha(HERE/n) for n in ('protocol.json','features.json','sector_ranks.json','diagnostics.json','verify.py')},
        'raw_field_verification_receipt_sha256':sha(SOURCE/'financial_coverage_verification.json'),
        'economic_evidence_created':False,'orders_enabled':False}
    with (HERE/'verification.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
    print({k:v for k,v in result.items() if k not in ('sources','factor_coverage')})


if __name__=='__main__':run()
