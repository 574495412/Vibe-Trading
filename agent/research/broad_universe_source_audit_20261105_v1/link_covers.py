"""Bind annual cover labels to entity contexts and security titles, not prices."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from lxml import html

HERE=Path(__file__).resolve().parent


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,data):
    with Path(p).open('x') as f:json.dump(data,f,indent=2,sort_keys=True);f.write('\n')


def linked_securities(body):
    root=html.fromstring(body);contexts={};titles=defaultdict(set);symbols=[]
    for node in root.iter():
        tag=str(node.tag).lower();name=node.attrib.get('name','')
        if tag.endswith(':context') or tag=='context':
            ciks=[];dimensions=[]
            for child in node.iter():
                childtag=str(child.tag).lower();value=' '.join(child.text_content().split())
                if (childtag.endswith(':identifier') or childtag=='identifier') and child.attrib.get('scheme','').rstrip('/')=='http://www.sec.gov/CIK' and value.isdigit():
                    ciks.append(value.zfill(10))
                if childtag.endswith(':explicitmember') or childtag=='explicitmember':
                    dimensions.append({'axis':child.attrib.get('dimension'),'member':value})
            contexts[node.attrib.get('id')]={'ciks':sorted(set(ciks)),'dimensions':dimensions}
        if name=='dei:Security12bTitle':titles[node.attrib.get('contextref')].add(' '.join(node.text_content().split()))
        if name=='dei:TradingSymbol':symbols.append(node)
    result=[]
    for node in symbols:
        context=node.attrib.get('contextref');symbol=' '.join(node.text_content().split())
        direct=titles.get(context,set());row_titles=set();row_exchanges=set();row_text=None
        for ancestor in node.iterancestors():
            if str(ancestor.tag).lower()!='tr':continue
            for child in ancestor.iter():
                name=child.attrib.get('name','');text=' '.join(child.text_content().split())
                if name=='dei:Security12bTitle':row_titles.add(text)
                if name=='dei:SecurityExchangeName':row_exchanges.add(text)
            row_text=' '.join(ancestor.text_content().split())
            break
        # Same table row is an explicit filing association. Do not pair facts
        # across unrelated class contexts simply because their issuer is equal.
        matched=direct or row_titles
        result.append({'symbol':symbol,'context':context,'entity':contexts.get(context,{}),
            'titles':sorted(matched),'title_link':'same_xbrl_context' if direct else 'same_security_table_row' if row_titles else 'UNKNOWN',
            'exchange_names_in_same_row':sorted(row_exchanges),'security_table_row_text':row_text})
    return result


def run():
    summary=read(HERE/'cover_capture_summary_v2.json');leads=read(HERE/'issuer_leads.json');jobs=read(HERE/'sec_capture_jobs.json')
    plan={'created_at_utc':datetime.now(timezone.utc).isoformat(),'summary_sha256':sha(HERE/'cover_capture_summary_v2.json'),
        'leads_sha256':sha(HERE/'issuer_leads.json'),'code_sha256':sha(Path(__file__)),
        'rules':'Exact filed symbol; same XBRL context or same nearest security table row for title; exactly one numeric SEC entity CIK in symbol context. No fuzzy symbols, shared-issuer class substitution, or future-price checks.',
        'orders_enabled':False}
    save(HERE/'cover_link_plan.json',plan)
    captures={};sources={};parse_issues=[]
    for row in summary['results']:
        if row['status']!='COVER_PARSED':continue
        path=Path(row['facts_file']);record=read(path);body=Path(record['file'])
        if sha(path)!=row['facts_sha256'] or sha(body)!=record['source_sha256']:raise ValueError('Captured cover changed')
        sources[str(body)]=record['source_sha256'];sources[str(path)]=row['facts_sha256']
        try:securities=linked_securities(body.read_bytes())
        except Exception as error:parse_issues.append({'cik':row['cik'],'error':str(error)});continue
        captures[row['cik']]={'record':record,'securities':securities}
    output={};counts=Counter()
    for symbol,lead in leads['labels'].items():
        possible=[cik for cik,symbols in jobs['ciks'].items() if symbol in symbols]
        matches=[];observations=[]
        for cik in possible:
            source=captures.get(cik)
            if source is None:continue
            filing=source['record']
            for security in source['securities']:
                if security['symbol']!=symbol:continue
                item={'source_cik':cik,'accession':filing['accession'],'available_at':filing['available_at'],
                    'report_date':filing['report_date'],'form':filing['form'],'url':filing['url'],
                    'source_file':filing['file'],'source_sha256':filing['source_sha256'],**security}
                observations.append(item)
                if security['entity'].get('ciks')==[cik] and security['titles']:
                    matches.append(item)
        ciks=sorted({m['source_cik'] for m in matches})
        status='HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED' if len(ciks)==1 else 'MULTIPLE_COVER_ISSUERS' if ciks else 'UNKNOWN'
        counts[status]+=1
        output[symbol]={'status':status,'issuer_cik':ciks[0] if len(ciks)==1 else None,'candidate_ciks':possible,
            'matches':matches,'exact_symbol_observations':observations,'historical_insider_class':lead['class'],
            'current_exact_ticker_ciks':lead['current_exact_ticker_ciks'],
            'current_cik_differs':len(ciks)==1 and bool(lead['current_exact_ticker_ciks']) and ciks!=lead['current_exact_ticker_ciks'],
            'security_price_continuity_verified':False,'full_research_period_identity_verified':False}
    result={'completed_at_utc':datetime.now(timezone.utc).isoformat(),'status':'ANCHOR_COVER_LINKS_ONLY',
        'asof':'2022-12-30T21:05:00+00:00','cohort_members':len(output),'counts':dict(counts),'members':output,
        'parse_issues':parse_issues,'sources':sources,'plan_sha256':sha(HERE/'cover_link_plan.json'),
        'membership_admitted':False,'price_identity_verified':False,'orders_enabled':False,'returns_loaded':False}
    save(HERE/'historical_security_links.json',result)
    print(json.dumps({'counts':dict(counts),'unresolved':[s for s,r in output.items() if r['status']!='HISTORICAL_COVER_ENTITY_AND_CLASS_LINKED'],
        'current_cik_changed':[s for s,r in output.items() if r['current_cik_differs']],'parse_issues':parse_issues}))


if __name__=='__main__':run()
