"""Inventory disclosed quarter sequences only; no factor or return selection."""
from collections import Counter
from datetime import datetime, timezone
import pandas as pd
import exchange_calendars as xcals
from common import HERE, ROOT, save, read, sha

def main():
    source=ROOT/'agent/research/quarterly_earnings_inputs_20261105_v1'
    seal=read(source/'input_completion.json')['files']
    plan=read(source/'readiness_plan_v2.json')
    dates=read(HERE/'runtime/features/verification.json')['evaluation_dates']
    codes=set(pd.read_csv(HERE/'runtime/features/baseline.csv',nrows=0).columns[1:])
    files=sorted((source/'readiness_issuers_v2').glob('*.json'))
    dependencies={str(p):sha(p) for p in files+[source/'readiness_plan_v2.json',source/'input_completion.json',HERE/'fundamental_readiness.py',HERE/'runtime/fundamental_sources/receipts.json']}
    # The chain length is a coverage question, not a newly selected alpha rule.
    save(HERE/'fundamental_readiness_plan.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_new_factor_or_return_labels=True,
        source_dependencies=dependencies,scope='Cached source definitions and four/eight consecutive distinct reported quarter-pair coverage. No sign, score, ranking or returns.',
        prospective_definition='Any SEC parent-net-income adaptation must have a local name and preserve missing quarters;it is not Compustat ibq or an IBES surprise replication.'))
    calendar=xcals.get_calendar('XNYS');records=[];counts=Counter();by_date={}
    for path in files:
        assert str(path) in seal and sha(path)==seal[str(path)],str(path)
        issuer=read(path);cik=issuer['cik'];symbols=plan['issuer_members'][cik]
        members=[s+'.US' for s in symbols if s+'.US' in codes]
        if len(symbols)!=1 or len(members)!=1:continue
        for day in dates:
            state=issuer['states'].get(day,{})
            latest=issuer['filings'].get(state.get('accession'))
            status='latest_not_admissible';chains={}
            if latest and not state.get('stale_period_end') and not state.get('lifecycle_exclusion'):
                cutoff=calendar.session_close(pd.Timestamp(day));status='latest_admissible'
                for field in ['parent_income','revenue']:
                    by_period={}
                    for record in issuer['filings'].values():
                        if pd.Timestamp(record['filing']['available_at'])>cutoff:continue
                        pair=record['fields'][field]
                        if pair['status']!='SAME_FILING_QUARTER_PAIR_AVAILABLE':continue
                        end=pd.Timestamp(pair['current']['end']);stamp=pd.Timestamp(record['filing']['available_at'])
                        if end not in by_period or stamp>by_period[end]:by_period[end]=stamp
                    latest_pair=latest['fields'][field];chain=0
                    if latest_pair['status']=='SAME_FILING_QUARTER_PAIR_AVAILABLE':
                        end=pd.Timestamp(latest_pair['current']['end']);ordered=sorted((d for d in by_period if d<=end),reverse=True)
                        if ordered and ordered[0]==end:
                            chain=1
                            for newer,older in zip(ordered,ordered[1:]):
                                if not 70<=(newer-older).days<=110:break
                                chain+=1
                    chains[field]=chain
                    counts[field+'_latest_pair']+=chain>0
                    counts[field+'_four_quarter_sequence']+=chain>=4
                    counts[field+'_eight_quarter_sequence']+=chain>=8
                    for n in [4,8]:
                        label=field+'_'+str(n)+'q'
                        by_date.setdefault(day,Counter())[label]+=chain>=n
            records.append(dict(decision=day,cik=cik,symbol=members[0],latest_accession=state.get('accession'),status=status,consecutive_distinct_current_quarter_pairs=chains))
    save(HERE/'runtime/fundamental_readiness_records.json',records)
    save(HERE/'fundamental_readiness.json',dict(issuer_decisions_reviewed=len(records),evaluation_decisions=len(dates),counts=dict(counts),by_date={d:dict(c) for d,c in by_date.items()},
        source_definitions=dict(NumEarnIncrease='Compustat ibq and monthly 3-month lags;upstream missing growth counts as positive in streak conditions;SEC NetIncomeLoss is a different scope.',
        EarningsConsistency='Annual Compustat epspx and multiple years of growth,not quarterly basic/diluted EPS.',EarningsStreak='IBES actuals versus contemporaneous analyst consensus,not SEC reported actuals alone.'),
        excluded_substitutions=['Repeated monthly snapshots are not distinct quarters','No annual-minus-YTD Q4 synthesis','No inferred analyst expectations','No missing growth interpreted as known positive'],
        outcome='Not admitted as source-faithful factors;full historical inputs or separately frozen native local adaptations required',new_factors=0,new_return_labels=0,new_market_requests=0,new_dividend_requests=0))
    print(dict(counts),flush=True)

if __name__=='__main__':main()
