"""Evidence-bound refinements to the anchor snapshot; preserve unresolved banks."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import csv
import hashlib
import json
from lxml import html

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    with Path(p).open('x') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')


def run():
    original=read(HERE/'historical_security_links.json'); recent=read(HERE/'recent_cover_evidence.json')
    with (HERE/'historical_github_snapshot/sp500.csv').open(newline='') as f:historical={r['Symbol']:r for r in csv.DictReader(f)}
    if set(historical)!=set(original['members']):raise ValueError('Historical snapshot cohort differs')
    aliases={'BAX':{'source_symbol':'BAX (NYSE)','cik':'0000010456','title_contains':'Common Stock',
                    'reason':'Filed symbol includes the explicitly named exchange in parentheses.'},
             'CBRE':{'source_symbol':'“CBRE”','cik':'0001138118','title_contains':'Class A Common Stock',
                    'reason':'Paired typographic quotation marks surround the exact filed ticker.'},
             'BF.B':{'source_symbol':'BFB','cik':'0000014693','title_contains':'Class B Common Stock',
                    'reason':'Specific Brown-Forman Class B representation; require the explicit nonvoting Class B title, same CIK, and historical BF.B entry. Do not strip dots globally.'}}
    save(HERE/'reviewed_symbol_spellings.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'scope':'Only three explicit anchor label spellings, not a generic symbol resolver','aliases':aliases,
        'historical_snapshot_sha256':sha(HERE/'historical_github_snapshot/sp500.csv'),
        'recent_evidence_sha256':sha(HERE/'recent_cover_evidence.json'),'returns_loaded':False})
    output=original['members']; changes=[]
    for symbol,observations in recent['results'].items():
        if output[symbol]['status']!='UNKNOWN':continue
        expected=historical[symbol]['CIK'].zfill(10);matches=[]
        for source in observations:
            if source.get('status')!='CAPTURED':continue
            if sha(source['path'])!=source['source_sha256']:raise ValueError('Supplement changed')
            for security in source['securities']:
                literal=security['symbol'];alias=aliases.get(symbol)
                direct=literal==symbol
                reviewed=bool(alias and literal==alias['source_symbol'] and expected==alias['cik'] and
                    any(alias['title_contains'].casefold() in t.casefold() for t in security['titles']))
                if (direct or reviewed) and security['entity'].get('ciks')==[expected] and security['titles']:
                    matches.append({**{k:v for k,v in source.items() if k!='securities'},**security,
                        'mapping_method':'exact_current_report_cover' if direct else 'explicit_reviewed_spelling',
                        'requested_symbol':symbol})
        if matches:
            output[symbol].update(status='HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED',issuer_cik=expected,
                matches=matches,current_cik_differs=bool(output[symbol]['current_exact_ticker_ciks']) and output[symbol]['current_exact_ticker_ciks']!=[expected])
            changes.append(symbol)
    # Citi explicitly incorporates its 12(b) securities exhibit in the annual
    # cover; the exhibit's context is declared in that same annual document.
    exhibit=read(HERE/'citigroup_exhibit_evidence.json')
    annual_path=next((HERE/'official_covers_v2').glob('0000831001*.facts.json'));annual=read(annual_path)
    if sha(exhibit['path'])!=exhibit['source_sha256'] or sha(annual['file'])!=annual['source_sha256']:raise ValueError('Citi source changed')
    root=html.fromstring(Path(annual['file']).read_bytes())
    if not any(a.attrib.get('href')=='c-20211231_d2.htm' and '99.01' in a.text_content() for a in root.iter('a')):
        raise ValueError('Annual does not link the securities exhibit')
    matches=[]
    for security in exhibit['securities']:
        if security['symbol']!='C' or not security['titles']:continue
        context=root.xpath('//*[@id=$value]',value=security['context'])
        if len(context)!=1:raise ValueError('Exhibit context missing or ambiguous in parent')
        ciks=[' '.join(n.text_content().split()).zfill(10) for n in context[0].iter()
              if str(n.tag).lower().endswith(':identifier') and n.attrib.get('scheme')=='http://www.sec.gov/CIK']
        if ciks!=['0000831001']:raise ValueError('Exhibit context belongs to another issuer')
        matches.append({**{k:v for k,v in exhibit.items() if k!='securities'},**security,
            'entity':{'ciks':ciks},'context_parent_file':annual['file'],'context_parent_sha256':annual['source_sha256'],
            'mapping_method':'annual_incorporated_exhibit_with_shared_context'})
    if matches:
        output['C'].update(status='HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED',issuer_cik='0000831001',matches=matches);changes.append('C')
    for symbol,row in output.items():
        row['anchor_sector']=historical[symbol]['GICS Sector']
        row['anchor_subindustry']=historical[symbol]['GICS Sub-Industry']
        row['historical_snapshot_cik']=historical[symbol]['CIK'].zfill(10)
        if row['issuer_cik'] is not None and row['issuer_cik']!=row['historical_snapshot_cik']:
            raise ValueError('Primary cover and prior GitHub snapshot disagree')
    counts=Counter(r['status'] for r in output.values())
    sources=[HERE/'historical_security_links.json',HERE/'recent_cover_evidence.json',HERE/'reviewed_symbol_spellings.json',
        HERE/'citigroup_exhibit_evidence.json',HERE/'historical_github_snapshot/capture.json',HERE/'historical_github_snapshot/sp500.csv']
    result={'status':'ANCHOR_LINKS_ONLY_NOT_FULL_PERIOD_PRICE_ADMISSION','created_at_utc':datetime.now(timezone.utc).isoformat(),
        'cohort':503,'counts':dict(counts),'refined_symbols':changes,'members':output,
        'unresolved':[s for s,r in output.items() if r['status']=='UNKNOWN'],
        'later_cik_changes_requiring_review':[s for s,r in output.items() if r['current_cik_differs']],
        'sources':{str(p):sha(p) for p in sources},'code_sha256':sha(Path(__file__)),
        'historical_gics_vintage':'Git commit 22aeb7a542c7c69568f81f0bac637ff217b3d466, 2022-12-30T03:01:37Z; timestamp metadata is not independent publication authentication.',
        'financial_and_price_admission':False,'orders_enabled':False,'returns_loaded':False}
    save(HERE/'anchor_security_links_v2.json',result)
    print(json.dumps({k:result[k] for k in ['counts','refined_symbols','unresolved','later_cik_changes_requiring_review']}))


if __name__=='__main__':run()
