"""Write exact reviewed2022remaining source records; no prices or account."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,json
HERE=Path(__file__).resolve().parent
PARENT=HERE.parent/'repurchase_news_2023_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def excerpt(text,start,end):
    a=text.index(start);b=text.index(end,a)+len(end);return text[a:b],a,b
def main():
    assert not (HERE/'manual_reviews.json').exists()
    protocol=read(HERE/'protocol.json');packets=read(HERE/'reading_packets.json')
    plans=[r for p in sorted(HERE.glob('review_plan_*.json'))for r in read(p)]
    assert sorted(r['i']for r in plans)==list(range(55))
    quals={r['i']:r for r in read(HERE/'qualification_plan.json')}
    reviewed_at=datetime.now(timezone.utc).isoformat();docs=[];links=[];terms=[];reviews=[];source_paths={}
    for plan in sorted(plans,key=lambda r:r['i']):
        item=protocol['documents'][plan['i']];assert item['accession']==packets[plan['i']]['accession']
        assert len(item['symbols'])==1
        symbol=item['symbols'][0];text=read(item['admission_path'])['visible_text']
        span,a,b=excerpt(text,plan['start'],plan['end'])
        termspan,ta,tb=excerpt(text,plan.get('term_start',plan['start']),plan.get('term_end',plan['end']));assert termspan in span
        identity=packets[plan['i']]['cover_identity_text'];assert text.startswith(identity)
        event_id=item['cik']+'__'+item['accession']+'__'+symbol;version=item['content_sha256'][:16];link=event_id+':repurchase-v1'
        docs.append(dict(event_id=event_id,version_id=version,symbol=symbol,issuer_id='cik:'+item['cik'],published_at=item['published_at'],available_at=item['modeled_available_at'],source_url=item['source_url'],content_sha256=item['content_sha256']))
        links.append(dict(link_id=link,event_id=event_id,version_id=version,symbol=symbol,issuer_id='cik:'+item['cik'],known_at=reviewed_at,
            relation='direct_business_subject',identity_evidence=identity,relation_evidence=span,
            review_method='Manual exact-source2024year review at'+reviewed_at+';not contemporaneous model;no price/return labels'))
        q=quals.get(plan['i']);status='not_classified';qspan=None
        if q and q['status']!='not_classified':
            status=q['status'];qspan,_,_=excerpt(termspan,q['start'],q['end']);assert qspan in termspan,(symbol,'effectiveness outside selected evidence')
        term=dict(link_id=link,terms_known_at=reviewed_at,authorization_state=plan['state'],program_change=plan['change'],instrument_scope=plan['scope'],
            authorization_date=plan['date'],authorization_date_text=plan['date_text'],effective_date=plan.get('effective'),effective_date_text=plan.get('effective_text'),
            terms_evidence=termspan,completion_status='not_certified',effectiveness_status=status,effectiveness_evidence=qspan)
        terms.append(term)
        reviews.append(dict(number=plan['i'],symbol=symbol,accession=item['accession'],source_sha256=item['content_sha256'],reviewed_at=reviewed_at,
            state=plan['state'],program_change=plan['change'],instrument_scope=plan['scope'],authorization_date=plan['date'],effective_date=plan.get('effective'),
            effectiveness_status=status,evidence=termspan,exact_review_span_start=ta,exact_review_span_end=tb,relation_evidence=span,relation_span_start=a,relation_span_end=b,review_note=plan['note'],
            source_multiple_filers=item['source_multiple_filers'],quantity_or_cap_amount_parsed=False,execution_completed_certified=False,security_class_purchase_certified=False))
        source_paths[item['content_sha256']]=str(Path(item['admission_path']).parent/'primary.receipt.json')
    for n,v in [('documents.json',docs),('relations.json',links),('terms.json',terms),('manual_reviews.json',reviews),('source_receipt_paths.json',source_paths)]:save(n,v)
    # An enriched union carries old missing qualifications as explicitly not
    # classified;it does not invent unconditional availability for old programs.
    uniondocs=read(PARENT/'union_documents.json')+docs;unionlinks=read(PARENT/'union_relations.json')+links
    oldterms=read(PARENT/'union_terms.json')
    unionterms=oldterms+terms
    for n,v in [('union_documents.json',uniondocs),('union_relations.json',unionlinks),('union_terms.json',unionterms)]:save(n,v)
    save('review_summary.json',dict(new_documents=55,new_states=dict(Counter(r['state']for r in reviews)),new_effectiveness=dict(Counter(r['effectiveness_status']for r in reviews)),
        union_reviewed_documents=len(uniondocs),union_states=dict(Counter(r['authorization_state']for r in unionterms)),
        all2024literal_candidates_reviewed=True,remaining_full_window_literal_candidates=286-len(uniondocs),
        full_news_coverage=False,actual_reviewed_at=reviewed_at,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('NEW_REVIEWS',len(reviews),dict(Counter(r['state']for r in reviews)),'UNION',len(uniondocs))
if __name__=='__main__':main()
