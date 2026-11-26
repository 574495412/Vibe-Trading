"""Prepare65exact-source2026reviews;require unique spans inside read packets."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,json,re
HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'repurchase_news_2025_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def excerpt(text,start,end,intervals):
 candidates=[]
 for m in re.finditer(re.escape(start),text):
  a=m.start();b=text.find(end,a)
  if b>=0:
   b+=len(end)
   if any(x['start']<=a and b<=x['end']for x in intervals):candidates.append((text[a:b],a,b))
 assert len(candidates)==1,('Exact one reviewed interval-bound span required',start,len(candidates))
 return candidates[0]
def main():
 assert not (HERE/'manual_reviews.json').exists()
 protocol=read(HERE/'protocol.json');packets=read(HERE/'reading_packets.json');plans=[r for p in sorted(HERE.glob('review_plan_*.json'))for r in read(p)];assert sorted(r['i']for r in plans)==list(range(49));quals={r['i']:r for r in read(HERE/'qualification_plan.json')}
 # Validate every span before writing any accepted review rows or native call.
 selected={}
 for p in plans:
  item=protocol['documents'][p['i']];assert item['accession']==packets[p['i']]['accession']and len(item['symbols'])==1
  text=read(item['admission_path'])['visible_text'];span,a,b=excerpt(text,p['start'],p['end'],packets[p['i']]['intervals']);q=quals.get(p['i']);status='not_classified';qspan=None
  if q and q['status']!='not_classified':
   status=q['status'];qspan,_,_=excerpt(span,q['start'],q['end'],[dict(start=0,end=len(span))])
  selected[p['i']]=(span,a,b,status,qspan)
 reviewed_at=datetime.now(timezone.utc).isoformat();docs=[];links=[];terms=[];reviews=[];source_paths={}
 for p in sorted(plans,key=lambda p:p['i']):
  item=protocol['documents'][p['i']];symbol=item['symbols'][0];span,a,b,status,qspan=selected[p['i']];identity=packets[p['i']]['cover_identity_text']
  eid=item['cik']+'__'+item['accession']+'__'+symbol;vid=item['content_sha256'][:16];lid=eid+':repurchase-v1'
  docs.append(dict(event_id=eid,version_id=vid,symbol=symbol,issuer_id='cik:'+item['cik'],published_at=item['published_at'],available_at=item['modeled_available_at'],source_url=item['source_url'],content_sha256=item['content_sha256']))
  links.append(dict(link_id=lid,event_id=eid,version_id=vid,symbol=symbol,issuer_id='cik:'+item['cik'],known_at=reviewed_at,relation='direct_business_subject',identity_evidence=identity,relation_evidence=span,review_method='Manual exact-source2026review at'+reviewed_at+';not contemporaneous model;no price/return labels'))
  terms.append(dict(link_id=lid,terms_known_at=reviewed_at,authorization_state=p['state'],program_change=p['change'],instrument_scope=p['scope'],authorization_date=p['date'],authorization_date_text=p['date_text'],effective_date=p.get('effective'),effective_date_text=p.get('effective_text'),terms_evidence=span,completion_status='not_certified',effectiveness_status=status,effectiveness_evidence=qspan))
  reviews.append(dict(number=p['i'],symbol=symbol,accession=item['accession'],source_sha256=item['content_sha256'],reviewed_at=reviewed_at,state=p['state'],program_change=p['change'],instrument_scope=p['scope'],authorization_date=p['date'],effective_date=p.get('effective'),effectiveness_status=status,evidence=span,exact_review_span_start=a,exact_review_span_end=b,relation_evidence=span,relation_span_start=a,relation_span_end=b,review_note=p['note'],source_multiple_filers=item['source_multiple_filers'],quantity_or_cap_amount_parsed=False,execution_completed_certified=False,security_class_purchase_certified=False))
  source_paths[item['content_sha256']]=str(Path(item['admission_path']).parent/'primary.receipt.json')
 for name,v in [('documents.json',docs),('relations.json',links),('terms.json',terms),('manual_reviews.json',reviews),('source_receipt_paths.json',source_paths)]:save(name,v)
 completion=read(PREVIOUS/'completion.json');ud=read(PREVIOUS/completion['final_union_documents'])+docs;ul=read(PREVIOUS/completion['final_union_relations'])+links;ut=read(PREVIOUS/completion['final_union_terms'])+terms
 for name,v in [('union_documents.json',ud),('union_relations.json',ul),('union_terms.json',ut)]:save(name,v)
 save('review_summary.json',dict(new_documents=49,new_states=dict(Counter(r['state']for r in reviews)),new_effectiveness=dict(Counter(r['effectiveness_status']for r in reviews)),union_reviewed_documents=len(ud),union_states=dict(Counter(r['authorization_state']for r in ut)),all2026literal_candidates_reviewed=True,remaining_full_window_literal_candidates=286-len(ud),full_news_coverage=False,actual_reviewed_at=reviewed_at,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,goal_complete=False))
 print('NEW_REVIEWS49',dict(Counter(r['state']for r in reviews)),'UNION',len(ud))
if __name__=='__main__':main()
