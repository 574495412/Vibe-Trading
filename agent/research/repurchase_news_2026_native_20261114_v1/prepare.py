"""Freeze the whole 2026authorization-candidate source cohort."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
PREVIOUS=HERE.parent/'repurchase_news_2025_native_20261114_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def merge(intervals):
    out=[]
    for start,end in sorted(intervals):
        if out and start<=out[-1][1]:out[-1][1]=max(end,out[-1][1])
        else:out.append([start,end])
    return out
def main():
    assert not (HERE/'protocol.json').exists()
    prior=read(PARENT/'evidence_manifest.json')
    assert sha(PARENT/'evidence_manifest.json')=='1b1661f8ca23c63f48c149321ba9b8c8da65d34fa40c21b57eb3ccc5a45483c2'
    for p,h in prior['files'].items():
        if str(p).startswith(str(PARENT)+'/'):assert sha(p)==h,p
    assert sha(PREVIOUS/'evidence_manifest.json')=='01f9540232876398086da732a042f563b241f240449aa9437e167077c65c0453'
    for p,h in read(PREVIOUS/'evidence_manifest.json')['files'].items():assert sha(p)==h,p
    queue=[e for e in read(PARENT/'review_queue.json')if'2026-01-01'<=e['filing_date']<='2026-12-31']
    assert len(queue)==49
    paths=['agent/backtest/loaders/issuer_repurchase_news.py','agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_policy_news.py']
    save('protocol.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),stage='Before reading/classifying the whole49 2026candidate documents;no prices or returns',
        scope='All49ready-source literal candidates from2026Jan1-Dec31withinsealedcorpus;combine with237sealed2022-2025reviews gives286candidates;not all news coverage',
        parent_seal_sha256=sha(PARENT/'evidence_manifest.json'),previous_completion_seal_sha256=sha(PREVIOUS/'evidence_manifest.json'),source_pin=read(PARENT/'source_pin.json'),
        schema='Reuse current native reviewed repurchase source/relation/terms clocks;extend owning native input only if required by actual source facts',
        review_policy='FullItem8sectionscontaining literal hits plus every outside hit context and source identity;no attachment downloads;do not infer ordinary/common class,approval date,new authorization orcompleted cash from other clauses',
        actual_review_clock='Current actual2026manual review;sourceacceptance+1h kept only as separately explicit counterfactual',
        economic_gate='No factor/account from incomplete inventory;freeze eventual full-window feature/coverage/labels separately;keep original50/25fullaccount contract and failures',
        new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,
        source_requests=0,stock_OHLC_requests=0,dividend_requests=0,corporate_action_requests=0,orders=0,services_changed=False,goal_complete=False,
        native_owner_before={str(ROOT/p):sha(ROOT/p)for p in paths},documents=queue))
    packets=[];deps={str(PREVIOUS/'evidence_manifest.json'):sha(PREVIOUS/'evidence_manifest.json'),str(PARENT/'evidence_manifest.json'):sha(PARENT/'evidence_manifest.json'),str(PARENT/'review_queue.json'):sha(PARENT/'review_queue.json')}
    for e in queue:
        p=Path(e['admission_path']);deps[str(p)]=sha(p);text=read(p)['visible_text'];spans=[]
        headings=[m.start()for m in re.finditer(r'\bItem\.?\s*8\.01\b',text,re.I)]
        for hit in e['matches']:
            before=[s for s in headings if s<=hit['literal_start']]
            if before:
                start=before[-1];m=re.search(r'\bItem\.?\s*9\.01\b',text[start+1:],re.I)
                end=start+1+m.start()if m else len(text)
                spans.append([start,end])
            spans.append([hit['context_start'],hit['context_end']])
        intervals=merge(spans)
        packets.append(dict(accession=e['accession'],symbols=e['symbols'],filing_date=e['filing_date'],filer_name=e['filer_name'],source_multiple_filers=e['source_multiple_filers'],
            full_document_characters=len(text),cover_identity_text=text[:900],intervals=[dict(start=a,end=b,text=text[a:b])for a,b in intervals],all_frozen_candidate_contexts_included=True))
    save('reading_packets.json',packets);save('input_dependencies.json',deps)
    save('preparation_status.json',dict(source_candidates=49,source_multiple_filers=sum(p['source_multiple_filers']for p in packets),
        context_characters=sum(sum(x['end']-x['start']for x in p['intervals'])for p in packets),
        source_before_return_review=True,goal_complete=False))
    print('FROZEN49',sum(sum(x['end']-x['start']for x in p['intervals'])for p in packets),'sourcecharacters')
if __name__=='__main__':main()
