"""Persist the17 source-explicit manual reviews; no prices or performance."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,json

HERE=Path(__file__).resolve().parent
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
CURRENT='current_authorization_disclosure';OLD='historical_authorization_execution'

# Date pairs are literal source dates,not automatic announcement/approval aliases.
PLAN={
'HCA.US':(CURRENT,'additional','common_equity','HCA HEALTHCARE, INC.',None,None,None,None,
    'On January 27, 2022, the Company announced that its Board of Directors had authorized','Company’s outstanding common stock.'),
'TSCO.US':(CURRENT,'increase','issuer_share_program_unspecified','Tractor Supply Company','2022-01-26','January 26, 2022',None,None,
    "On January 26, 2022, the Company's Board of Directors also authorized",'program to $6.5 billion.'),
'AMCR.US':(CURRENT,'additional','ordinary_equity_and_CDI','AMCOR PLC','2022-02-01','February 1, 2022',None,None,
    "On February 1, 2022, the Company's Board of Directors approved",'approved in August 2021.'),
'NWL.US':(CURRENT,'unspecified','common_equity','NEWELL BRANDS INC.',None,None,None,None,
    'The press release, which is attached to this report as Exhibit 99.1, also announced','permitted by federal securities laws and other legal requirements.'),
'FMC.US':(CURRENT,'replacement','common_equity','FMC Corporation',None,None,None,None,
    'its Board of Directors authorized the repurchase','available for repurchase.'),
'CMG.US':(CURRENT,'additional','common_equity','CHIPOTLE MEXICAN GRILL, INC.',None,None,None,None,
    'On February 08, 2022, we announced','previously announced repurchase authorizations.'),
'BMY.US':(OLD,'not_current','common_equity','BRISTOL-MYERS SQUIBB COMPANY','2021-12-10','December 10, 2021',None,None,
    'On December 10, 2021, the Board of Directors','closing share price on February 8, 2022.'),
'MHK.US':(CURRENT,'new','common_equity','MOHAWK INDUSTRIES, INC.','2022-02-10','February 10, 2022',None,None,
    'The Company announced that its Board of Directors approved','Company’s prior share repurchase program.'),
'VRSN.US':(CURRENT,'additional','common_equity','VERISIGN, INC.',None,None,'2022-02-10','February 10, 2022',
    'Effective February 10, 2022, the Company’s Board of Directors authorized','$1.0 billion of common stock under the program.'),
'WHR.US':(CURRENT,'additional','common_equity','WHIRLPOOL CORPORATION','2022-02-14','February 14, 2022',None,None,
    'On February 14, 2022, the Board of Directors','Approximately $1.5 billion remained available under the program as of December 31, 2021.'),
'LDOS.US':(CURRENT,'replacement','common_equity','LEIDOS HOLDINGS, INC.','2022-02-11','February 11, 2022',None,None,
    "On February 11, 2022, the Company's Board of Directors authorized",'prior February 2018 share repurchase authorization.'),
'WAB.US':(CURRENT,'increase','common_equity','WESTINGHOUSE AIR BRAKE TECHNOLOGIES CORPORATION','2022-02-10','February 10, 2022',None,None,
    'On February 10, 2022, the Board of Directors of the Company authorized','Company’s common stock.'),
'SJM.US':(OLD,'not_current','common_equity','The J. M. Smucker Company',None,None,None,None,
    'As of the fiscal quarter ended January 31, 2022','All repurchased shares will be held in treasury.'),
'XRAY.US':(OLD,'not_current','common_equity','DENTSPLY SIRONA Inc.',None,None,None,None,
    'On March 8, 2022, DENTSPLY SIRONA Inc.','reports filed with the Securities and Exchange Commission.'),
'AMZN.US':(CURRENT,'replacement','common_equity','AMAZON.COM, INC.','2022-03-09','March 9, 2022',None,None,
    'On March 9, 2022, the Board of Directors also authorized','under which the Company had repurchased $2.12 billion of its shares.'),
'AZO.US':(CURRENT,'additional','common_equity','AUTOZONE, INC.',None,None,None,None,
    'On March 22, 2022, AutoZone, Inc. issued a press release announcing','ongoing share repurchase program.'),
'NTAP.US':(CURRENT,'additional','common_equity','NetApp, Inc.','2022-03-17','March 17, 2022',None,None,
    'On March 22, 2022, NetApp, Inc.','with no expiration date.'),
}

def main():
    assert not (HERE/'manual_reviews.json').exists()
    protocol=read(HERE/'review_protocol.json');assert sha(HERE/'review_queue.json')==protocol['inventory_sha256']
    reviewed_at=datetime.now(timezone.utc).isoformat();docs=[];links=[];terms=[];reviews=[];sources={}
    assert len(PLAN)==len(protocol['documents'])==17
    for item in protocol['documents']:
        assert len(item['symbols'])==1 and not item['source_multiple_filers']
        symbol=item['symbols'][0];state,change,scope,identity,approved,approved_text,effective,effective_text,start,end=PLAN[symbol]
        admission=read(item['admission_path']);text=admission['visible_text']
        begin=text.index(start);finish=text.index(end,begin)+len(end);evidence=text[begin:finish]
        assert identity in text, (symbol,identity)
        event_id=item['cik']+'__'+item['accession']+'__'+symbol;version=item['content_sha256'][:16];link_id=event_id+':repurchase-v1'
        docs.append(dict(event_id=event_id,version_id=version,symbol=symbol,issuer_id='cik:'+item['cik'],published_at=item['published_at'],available_at=item['modeled_available_at'],source_url=item['source_url'],content_sha256=item['content_sha256']))
        links.append(dict(link_id=link_id,event_id=event_id,version_id=version,symbol=symbol,issuer_id='cik:'+item['cik'],known_at=reviewed_at,relation='direct_business_subject',identity_evidence=identity,relation_evidence=evidence,review_method='Manual exact2022Q1repurchase source reading at'+reviewed_at+';not contemporaneous automatic classification;no price labels'))
        terms.append(dict(link_id=link_id,terms_known_at=reviewed_at,authorization_state=state,program_change=change,instrument_scope=scope,
            authorization_date=approved,authorization_date_text=approved_text,effective_date=effective,effective_date_text=effective_text,
            terms_evidence=evidence,completion_status='not_certified'))
        reviews.append(dict(symbol=symbol,accession=item['accession'],source_sha256=item['content_sha256'],reviewed_at=reviewed_at,
            authorization_state=state,program_change=change,instrument_scope=scope,authorization_date=approved,effective_date=effective,
            exact_review_span_start=begin,exact_review_span_end=finish,evidence=evidence,quantity_or_cap_amount_parsed=False,
            execution_completed_certified=False,security_class_purchase_certified=False))
        sources[item['content_sha256']]=str(Path(item['admission_path']).parent/'primary.receipt.json')
    for name,value in [('documents.json',docs),('relations.json',links),('terms.json',terms),('manual_reviews.json',reviews),('source_receipt_paths.json',sources)]:save(name,value)
    save('manual_review_summary.json',dict(reviewed=17,states=dict(Counter(r['authorization_state']for r in reviews)),
        current_program_changes=dict(Counter(r['program_change']for r in reviews if r['authorization_state']==CURRENT)),
        current_instrument_scopes=dict(Counter(r['instrument_scope']for r in reviews if r['authorization_state']==CURRENT)),
        current_approval_dates_explicit=sum(r['authorization_date']is not None for r in reviews if r['authorization_state']==CURRENT),
        actual_reviewed_at=reviewed_at,source_context_and_complete_Item8_reading=True,external_attachments_read=False,
        all_literal_inventory_documents_reviewed=False,remaining_literal_candidates=286-17,new_factors=0,new_accounts=0,new_benches=0,goal_complete=False))
    print('REVIEWS_CLOSED',len(reviews),dict(Counter(r['authorization_state']for r in reviews)))
if __name__=='__main__':main()
