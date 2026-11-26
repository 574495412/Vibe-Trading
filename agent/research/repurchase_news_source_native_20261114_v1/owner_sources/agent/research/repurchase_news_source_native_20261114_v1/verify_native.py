"""Real-source native replay, source/review/terms boundaries and old parity."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import xml.etree.ElementTree as ET
import pandas as pd
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.sec_policy_documents import admit_policy_document
from backtest.loaders.issuer_event_news import issuer_event_news_at
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at
from src.tools.doc_reader_tool import DocReaderTool

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'native_results.json').exists()
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=49,failures=0,errors=0,skipped=0)
    source_deps=read(HERE/'input_dependencies.json')
    for p,h in source_deps.items():assert sha(p)==h,p
    for r in read(HERE/'reference_receipts.json'):assert r['status']==200 and sha(r['path'])==r['sha256']
    source_paths=['agent/backtest/loaders/issuer_repurchase_news.py','agent/backtest/loaders/issuer_event_news.py',
        'agent/backtest/loaders/issuer_policy_news.py','agent/backtest/loaders/sec_policy_documents.py','agent/backtest/loaders/source_archive.py',
        'agent/tests/test_issuer_repurchase_news.py','agent/tests/test_issuer_event_news.py','agent/tests/test_issuer_policy_news.py']
    owner_hashes={str(ROOT/p):sha(ROOT/p)for p in source_paths}
    for p in list(HERE.glob('*.py'))+[HERE/n for n in ['protocol.json','review_protocol.json','documents.json','relations.json','terms.json','manual_reviews.json']]:owner_hashes[str(p)]=sha(p)
    save('implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_native_source_replay=True,owner_hashes=owner_hashes,input_dependencies=source_deps,JUnit=counts,checks_actual_exit_code=0))
    events={(e['cik'],e['accession']):e for e in read(PARENT/'manifest.json')['events']}
    bodies={};proofs=[]
    for item in read(HERE/'review_protocol.json')['documents']:
        directory=Path(item['admission_path']).parent;event=events[(item['cik'],item['accession'])]
        header=read_capture_bytes(read(directory/'header.receipt.json'));body=read_capture_bytes(read(directory/'primary.receipt.json'))
        proof=admit_policy_document(header,body,event=event,allow_exact_coregistrant=True)
        assert proof==read(item['admission_path'])
        bodies[proof['document_sha256']]=body;proofs.append(dict(accession=item['accession'],source_sha256=proof['document_sha256'],exact_original_admission_replay=True,external_exhibits_included=False))
    save('original_source_replay.json',proofs)
    docs=pd.DataFrame(read(HERE/'documents.json'));links=pd.DataFrame(read(HERE/'relations.json'));terms=pd.DataFrame(read(HERE/'terms.json'))
    modeled_links=links.copy();modeled_terms=terms.copy()
    available=dict(zip(docs.event_id,docs.available_at));link_event=dict(zip(links.link_id,links.event_id))
    modeled_links['known_at']=modeled_links.event_id.map(available)
    modeled_terms['terms_known_at']=modeled_terms.link_id.map(lambda k:available[link_event[k]])
    tests=[];calls=0;legacy_calls=0;actual_historical=0;current=old=0
    for i,doc in docs.iterrows():
        d=docs.iloc[[i]];r=links.iloc[[i]];t=terms.iloc[[i]];mr=modeled_links.iloc[[i]];mt=modeled_terms.iloc[[i]]
        source_at=pd.Timestamp(doc.available_at);review_at=pd.Timestamp(r.known_at.iloc[0])
        def query(r,t,clock,lookback_days=30):
            nonlocal calls
            calls+=1
            return issuer_repurchase_news_at(d,r,t,bodies,symbol=doc.symbol,as_of=clock,lookback_days=lookback_days)
        assert query(mr,mt,pd.Timestamp(doc.published_at)-pd.Timedelta(nanoseconds=1)).empty
        assert query(mr,mt,source_at-pd.Timedelta(nanoseconds=1)).empty
        historical=query(r,t,source_at);actual_historical+=int(historical.repurchase_terms_known.sum())
        assert not historical.repurchase_terms_known.any()
        modeled=query(mr,mt,source_at);assert len(modeled)==1 and modeled.repurchase_terms_known.all()
        row=modeled.iloc[0]
        assert row.authorization_state==t.authorization_state.iloc[0]
        assert row.completion_status=='not_certified'
        current+=int(row.is_current_authorization_disclosure is True or row.is_current_authorization_disclosure==True)
        old+=int(row.authorization_state=='historical_authorization_execution')
        before_review=query(r,t,review_at-pd.Timedelta(nanoseconds=1),2000);assert not before_review.repurchase_terms_known.any()
        actual=query(r,t,review_at,2000);assert actual.repurchase_terms_known.all()
        delayed=mt.copy();delayed['terms_known_at']=(source_at+pd.Timedelta(days=1)).isoformat()
        assert not query(mr,delayed,source_at).repurchase_terms_known.any()
        legacy=issuer_event_news_at(d,mr,bodies,symbol=doc.symbol,as_of=source_at);legacy_calls+=1
        pd.testing.assert_frame_equal(modeled.loc[:,legacy.columns],legacy,check_exact=True,check_flags=False)
        # Future source/reviews for other issuers cannot change this exact prefix.
        full=issuer_repurchase_news_at(docs,modeled_links,modeled_terms,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
        known=pd.to_datetime(docs.available_at,utc=True).le(source_at)
        shortdocs=docs[known];ids=set(shortdocs.event_id)
        shortr=modeled_links[modeled_links.event_id.isin(ids)];keys=set(shortr.link_id);shortt=modeled_terms[modeled_terms.link_id.isin(keys)]
        short=issuer_repurchase_news_at(shortdocs,shortr,shortt,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
        pd.testing.assert_frame_equal(full,short,check_exact=True)
        tests.append(dict(symbol=doc.symbol,source_available_at=source_at.isoformat(),actual_reviewed_at=review_at.isoformat(),
            actual_historical_terms_admitted=False,counterfactual_source_clock_terms_admitted=True,state=row.authorization_state,
            instrument_scope=row.instrument_scope,authorization_date=row.authorization_date,effective_date=row.effective_date,
            legacy_columns_exact=True,real_future_document_and_review_prefix_exact=True,completed_repurchases_certified=False))
    assert calls==153 and legacy_calls==17 and actual_historical==0 and current==14 and old==3,(calls,current,old)
    save('native_cases.json',tests)
    # Native document ingestion of exact public source code, split only to fit
    # the documented reader limit. Not an assertion of executing LEAN or buying data.
    reading=[];out=HERE/'references/native_reading';out.mkdir()
    for name in read(HERE/'source_pin.json')['files']:
        p=HERE/'references'/name.replace('/','__');text=p.read_text(encoding='utf-8-sig')
        for offset in range(0,len(text),10000):
            copy=out/(p.name+f'.{offset:05d}.txt');copy.write_text('Original SHA256 '+sha(p)+f';character offset {offset}\n'+text[offset:offset+10000])
            response=json.loads(DocReaderTool().execute(file_path=str(copy)))
            reading.append(dict(source=str(p),source_sha256=sha(p),start=offset,end=min(len(text),offset+10000),response=response))
            save('native_source_reading.json',reading);assert response['status']=='ok'and not response['truncated']
    for p,h in {**source_deps,**owner_hashes}.items():assert sha(p)==h,p
    save('native_results.json',dict(status='verified_reviewed_issuer_input_only',original_source_replays=17,
        native_repurchase_public_calls=calls,native_legacy_public_calls=legacy_calls,
        actual_historical_review_admissions=actual_historical,counterfactual_current_authorization_disclosures=current,
        counterfactual_existing_program_updates=old,terms_and_relation_boundaries_verified=True,
        full_source_inventory_rows=6229,literal_candidate_documents=286,reviewed_documents=17,remaining_literal_candidates=269,
        scope_complete=False,completed_repurchases_certified=False,security_class_purchase_certified=False,
        new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,
        goal_complete=False,orders=0,services_changed=False))
    print('NATIVE_REPURCHASE_VERIFIED',calls,'typed calls',legacy_calls,'legacy calls',current,'current',old,'historical')
if __name__=='__main__':main()
