"""Actual native source and reviewed-year reads;default-off old-reader parity."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import hashlib,json,importlib.util
import xml.etree.ElementTree as ET
import pandas as pd
from backtest.loaders.source_archive import read_capture_bytes
from backtest.loaders.sec_policy_documents import admit_policy_document
from backtest.loaders.issuer_repurchase_news import issuer_repurchase_news_at,EFFECT_FIELDS
from backtest.loaders.issuer_event_news import issuer_event_news_at

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'repurchase_news_source_native_20261114_v1'
PREVIOUS=HERE.parent/'repurchase_news_2023_native_20261114_v1'
CORPUS=HERE.parent/'policy_full_corpus_native_20261113_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

def main():
    assert not (HERE/'native_results.json').exists()
    counts={k:sum(int(s.get(k,0))for s in ET.parse(HERE/'required_checks.xml').getroot().iter('testsuite'))for k in ['tests','failures','errors','skipped']}
    assert counts==dict(tests=65,failures=0,errors=0,skipped=0)
    deps=read(HERE/'input_dependencies.json')
    assert read(HERE/'checks_process_receipt.json')['actual_exit_code']==0
    for previous in [PARENT,PREVIOUS]:
        for p,h in read(previous/'evidence_manifest.json')['files'].items():
            if str(p).startswith(str(previous)+'/'):assert sha(p)==h,p
    for p,h in deps.items():assert sha(p)==h,p
    for name in ['required_checks.xml','required_checks.log','checks_process_receipt.json','kimco_additional_reading.json','tmus_additional_reading.json','preparation_rejection.json','preparation_rejection_diagnosis_v2.json','documents.json','relations.json','terms.json','union_documents.json','union_relations.json','union_terms.json','manual_reviews.json','review_summary.json','reading_packets.json']:
        deps[str(HERE/name)]=sha(HERE/name)
    paths=['agent/backtest/loaders/issuer_repurchase_news.py','agent/backtest/loaders/issuer_event_news.py','agent/backtest/loaders/issuer_policy_news.py',
        'agent/backtest/loaders/sec_policy_documents.py','agent/backtest/loaders/source_archive.py','agent/tests/test_repurchase_effectiveness.py',
        'agent/backtest/loaders/issuer_repurchase_news.md','agent/tests/test_issuer_repurchase_news.py','agent/tests/test_issuer_event_news.py','agent/tests/test_issuer_policy_news.py']
    owners={str(ROOT/p):sha(ROOT/p)for p in paths}
    for p in list(HERE.glob('*.py'))+list(HERE.glob('*plan*.json'))+[HERE/'protocol.json',HERE/'native_extension_requirement.json',HERE/'native_owner_before/issuer_repurchase_news.py']:owners[str(p)]=sha(p)
    save('implementation_freeze.json',dict(frozen_at=datetime.now(timezone.utc).isoformat(),before_actual_native_source_projection=True,owner_hashes=owners,input_hashes=deps,JUnit=counts,actual_test_exit_code=0))
    srcmap={(e['cik'],e['accession']):e for e in read(CORPUS/'manifest.json')['events']}
    corpus_files=read(CORPUS/'terminal_evidence_manifest.json')['files']
    keys={(d['content_sha256'],d['symbol'])for d in read(HERE/'union_documents.json')}
    items=[q for q in read(PARENT/'review_queue.json')if len(q['symbols'])==1 and (q['content_sha256'],q['symbols'][0])in keys];assert len(items)==172
    bodies={};proofs=[]
    for item in items:
        directory=Path(item['admission_path']).parent
        for p in directory.iterdir():
            if p.is_file():assert sha(p)==corpus_files[str(p)],p
        event=srcmap[(item['cik'],item['accession'])]
        header=read_capture_bytes(read(directory/'header.receipt.json'));body=read_capture_bytes(read(directory/'primary.receipt.json'))
        proof=admit_policy_document(header,body,event=event,allow_exact_coregistrant=True)
        assert proof==read(item['admission_path']);bodies[proof['document_sha256']]=body
        proofs.append(dict(accession=item['accession'],source_sha256=proof['document_sha256'],original_source_admission_exact=True,source_has_multiple_filers=proof['source_has_multiple_filers'],target_is_sole_document_subject_certified=proof['target_is_sole_document_subject_certified']))
    save('original_source_replay.json',proofs)
    docs=pd.DataFrame(read(HERE/'documents.json'));links=pd.DataFrame(read(HERE/'relations.json'));terms=pd.DataFrame(read(HERE/'terms.json'))
    uniondocs=pd.DataFrame(read(HERE/'union_documents.json'));unionlinks=pd.DataFrame(read(HERE/'union_relations.json'));unionterms=pd.DataFrame(read(HERE/'union_terms.json'))
    def modeled(d,r,t):
        avail=dict(zip(d.event_id,d.available_at));key=dict(zip(r.link_id,r.event_id));r=r.copy();t=t.copy()
        r['known_at']=r.event_id.map(avail);t['terms_known_at']=t.link_id.map(lambda x:avail[key[x]])
        return r,t
    mr,mt=modeled(docs,links,terms);ur,ut=modeled(uniondocs,unionlinks,unionterms)
    calls=legacy_calls=0;cases=[];historical_admitted=0
    for i,doc in docs.iterrows():
        d=docs.iloc[[i]];r=links.iloc[[i]];t=terms.iloc[[i]];r_model=mr.iloc[[i]];t_model=mt.iloc[[i]]
        source_at=pd.Timestamp(doc.available_at);review_at=pd.Timestamp(r.known_at.iloc[0])
        def query(r,t,when,lookback=30):
            nonlocal calls
            calls+=1;return issuer_repurchase_news_at(d,r,t,bodies,symbol=doc.symbol,as_of=when,lookback_days=lookback)
        assert query(r_model,t_model,pd.Timestamp(doc.published_at)-pd.Timedelta(nanoseconds=1)).empty
        assert query(r_model,t_model,source_at-pd.Timedelta(nanoseconds=1)).empty
        historical=query(r,t,source_at);historical_admitted+=int(historical.repurchase_terms_known.sum());assert not historical.repurchase_terms_known.any()
        actual_model=query(r_model,t_model,source_at);row=actual_model.iloc[0];assert row.repurchase_terms_known
        assert row.authorization_state==t.authorization_state.iloc[0]and row.effectiveness_status==t.effectiveness_status.iloc[0]
        assert not query(r,t,review_at-pd.Timedelta(nanoseconds=1),2000).repurchase_terms_known.any()
        assert query(r,t,review_at,2000).repurchase_terms_known.all()
        delay=t_model.copy();delay['terms_known_at']=(source_at+pd.Timedelta(days=1)).isoformat();delayed=query(r_model,delay,source_at)
        assert not delayed.repurchase_terms_known.any()and delayed.effectiveness_status.isna().all()
        legacy=issuer_event_news_at(d,r_model,bodies,symbol=doc.symbol,as_of=source_at);legacy_calls+=1
        pd.testing.assert_frame_equal(actual_model[legacy.columns],legacy,check_exact=True)
        full=issuer_repurchase_news_at(uniondocs,ur,ut,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
        visible=pd.to_datetime(uniondocs.available_at,utc=True).le(source_at);shortd=uniondocs[visible];ids=set(shortd.event_id)
        shortr=ur[ur.event_id.isin(ids)];keys=set(shortr.link_id);shortt=ut[ut.link_id.isin(keys)]
        short=issuer_repurchase_news_at(shortd,shortr,shortt,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
        pd.testing.assert_frame_equal(full,short,check_exact=True)
        # Mutate real future annotation properties,without changing any source
        # or stored review. Earlier observations must remain byte-value exact.
        future_ids=set(uniondocs.loc[~visible,'event_id']);future_links=set(ur.loc[ur.event_id.isin(future_ids),'link_id'])
        changed=ut.copy();mask=changed.link_id.isin(future_links)
        changed.loc[mask,'effectiveness_status']='not_classified';changed.loc[mask,'effectiveness_evidence']=None
        perturbed=issuer_repurchase_news_at(uniondocs,ur,changed,bodies,symbol=doc.symbol,as_of=source_at);calls+=1
        pd.testing.assert_frame_equal(full,perturbed,check_exact=True)
        cases.append(dict(symbol=doc.symbol,accession=read(HERE/'manual_reviews.json')[i]['accession'],source_available_at=source_at.isoformat(),
            actual_review_at=review_at.isoformat(),actual_historical_terms_admitted=False,state=row.authorization_state,instrument_scope=row.instrument_scope,
            effectiveness_status=row.effectiveness_status,real_future_rows=int((~visible).sum()),future_truncation_and_terms_perturbation_exact=True,legacy_columns_exact=True))
    assert calls==550 and legacy_calls==55 and historical_admitted==0
    # Compare all117previous real cases through the retained pre-extension
    # owner and current owner,with/without optional qualifiers.
    spec=importlib.util.spec_from_file_location('retained_repurchase_reader',HERE/'native_owner_before/issuer_repurchase_news.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    od=pd.DataFrame(read(PREVIOUS/'union_documents.json'));or_=pd.DataFrame(read(PREVIOUS/'union_relations.json'));ot=pd.DataFrame(read(PREVIOUS/'union_terms.json'));omr,omt=modeled(od,or_,ot)
    parity=[];old_calls=0
    for i,doc in od.iterrows():
        d=od.iloc[[i]];r=omr.iloc[[i]];t=omt.iloc[[i]];clock=pd.Timestamp(doc.available_at)
        for label,table in [('qualified',t),('legacy',t.drop(columns=list(EFFECT_FIELDS)))]:
            before=old.issuer_repurchase_news_at(d,r,table,bodies,symbol=doc.symbol,as_of=clock);old_calls+=1
            after=issuer_repurchase_news_at(d,r,table,bodies,symbol=doc.symbol,as_of=clock);calls+=1
            pd.testing.assert_frame_equal(before,after,check_exact=True)
        parity.append(dict(symbol=doc.symbol,event_id=doc.event_id,all_old_columns_and_values_exact=True,with_and_without_optional_qualifiers=True))
    assert calls==784 and old_calls==234
    save('native_cases.json',cases);save('retained_old_reader_parity.json',parity)
    for p,h in {**owners,**deps}.items():assert sha(p)==h,p
    states=Counter(r['state']for r in cases)
    save('native_results.json',dict(status='verified_2024_reviewed_input_only',source_original_replays=172,
        native_current_public_calls=calls,retained_old_public_calls=old_calls,legacy_event_public_calls=legacy_calls,
        old_real_cases_exact=117,actual_historical_review_admissions=0,new_reviewed_documents=55,new_states=dict(states),
        total2022through2024reviewed=172,remaining_literal_candidates=114,full_news_coverage=False,
        new_Registry_definitions=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,calendar_CAGR=None,max_drawdown=None,
        goal_complete=False,orders=0,services_changed=False))
    print('NATIVE2024VERIFIED',calls,'current',old_calls,'old',legacy_calls,'legacy',dict(states))
if __name__=='__main__':main()
