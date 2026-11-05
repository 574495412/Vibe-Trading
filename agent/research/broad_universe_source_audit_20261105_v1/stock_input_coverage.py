"""Independent eligibility-mask checks, retaining every historical stock label."""
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal as D
from datetime import datetime,timezone
import json
import hashlib

HERE=Path(__file__).resolve().parent
GROUPS={'quality':['assets','cfo','income'],'cashflow_improvement':['assets','cfo','previous_cfo'],
 'asset_growth':['assets','previous_assets'],'cash_profit_after_capex':['assets','cfo','capex'],
 'cash_profit_after_share_compensation':['assets','cfo','share_compensation'],
 'gross_profitability':['assets','gross_profit'],'operating_profitability':['assets','operating_income'],
 'three_year_profit_floor':['assets','cfo','income','previous_cfo','previous_income','two_year_prior_cfo','two_year_prior_income']}


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,data):
    with Path(p).open('x') as f:json.dump(data,f,indent=2,sort_keys=True);f.write('\n')


def run():
    summary=read(HERE/'financial_coverage_summary.json');links=read(HERE/'anchor_security_links_v2.json')
    verification=read(HERE/'financial_coverage_verification.json')
    if verification['summary_sha256']!=sha(HERE/'financial_coverage_summary.json'):raise ValueError('Unaudited financial summary')
    counts=Counter();issuer_records={};checked=0
    for issuer in summary['issuers']:
        if issuer['status']!='AUDITED_INPUTS_ONLY':continue
        cik=issuer['cik'];r=read(HERE/'financial_coverage'/(cik+'.json'));issuer_records[cik]=r
        for day,state in r['states'].items():
            if state['status']=='UNKNOWN':continue
            annual=r['annual_records'][state['accession']];f=annual['fields']
            valid=lambda k:k in f and f[k]['status']=='AVAILABLE'
            positive=valid('assets') and D(f['assets']['value'])>0
            for family,fields in GROUPS.items():
                expected=positive and not annual['annual_start_conflict'] and all(valid(k) for k in fields)
                if expected and family=='asset_growth':expected=D(f['previous_assets']['value'])>0
                if expected and family=='cash_profit_after_capex':expected=D(f['capex']['value'])>=0
                if expected!=state['usable_inputs'][family]:raise ValueError('Input mask differs: '+cik+'/'+day+'/'+family)
                counts[family]+=int(expected);checked+=1
    if dict(counts)!=summary['input_usable_counts']:raise ValueError('Issuer-level coverage differs')
    dates=list(next(iter(issuer_records.values()))['states']);decisions={};stock_counts=Counter();sector_counts=defaultdict(Counter)
    for day in dates:
        known={k:[] for k in GROUPS};unknown={};sector_totals=Counter()
        for symbol,identity in links['members'].items():
            sector=identity['anchor_sector'];sector_totals[sector]+=1;cik=identity['issuer_cik']
            if not cik or cik not in issuer_records:
                unknown[symbol]='anchor_identity_or_financial_source_unknown';continue
            state=issuer_records[cik]['states'][day]
            if state['status']=='UNKNOWN':unknown[symbol]=state['reason'];continue
            for family,usable in state['usable_inputs'].items():
                if usable:known[family].append(symbol);stock_counts[family]+=1;sector_counts[sector][family]+=1
        decisions[day]={'total_members':len(links['members']),'known_input_symbols':known,'unknown_source_reasons':unknown,
            'sector_denominators':dict(sector_totals),'continuous_security_identity_and_price_admission':False}
    result={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'INPUT_MASKS_VERIFIED_PRICE_AND_LIFECYCLE_PENDING',
        'independently_checked_issuer_masks':checked,'stock_decision_denominator':503*len(dates),
        'unique_linked_issuers':len({r['issuer_cik'] for r in links['members'].values() if r['issuer_cik']}),
        'stock_input_coverage':dict(stock_counts),'sector_input_counts':{s:dict(c) for s,c in sector_counts.items()},
        'decisions':decisions,'sources':{str(p):sha(p) for p in [HERE/'financial_coverage_summary.json',HERE/'financial_coverage_verification.json',HERE/'anchor_security_links_v2.json']},
        'code_sha256':sha(Path(__file__)),'orders_enabled':False,'returns_loaded':False}
    save(HERE/'stock_input_coverage.json',result)
    print(json.dumps({k:result[k] for k in ['independently_checked_issuer_masks','stock_decision_denominator','unique_linked_issuers','stock_input_coverage']}))


if __name__=='__main__':run()
