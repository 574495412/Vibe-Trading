"""Independent source/clock/storage audit. No price reads or account simulation."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import gzip
import hashlib
import json
import re
import sqlite3

HERE=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def source_bytes(path):
    receipt=read(path);raw=Path(receipt['path'])
    assert not raw.exists(),'New closed sources should be losslessly archived'
    archive=raw.with_name(raw.name+'.gz');storage=read(raw.with_name(raw.name+'.storage.json'))
    assert storage['logical_path']==str(raw) and storage['archive_path']==str(archive)
    assert sha(archive)==storage['archive_sha256']
    encoded=archive.read_bytes()
    with gzip.open(archive,'rb') as stream:body=stream.read(receipt['bytes']+1)
    assert len(body)==receipt['bytes'] and hashlib.sha256(body).hexdigest()==receipt['captured_bytes_sha256']
    assert storage['source_sha256']==receipt['captured_bytes_sha256'] and storage['encoding']=='gzip'
    return receipt,body


def main():
    assert not (HERE/'evidence_manifest.json').exists(),'Preserve completed evidence'
    terminal=read(HERE/'runtime/terminal.json')
    assert terminal['status'] in {'complete','stopped'}
    for path,expected in read(HERE/'implementation_freeze.json')['owner_hashes'].items():assert sha(path)==expected,path
    for path,expected in read(HERE/'input_dependencies.json').items():assert sha(path)==expected,path
    manifest=read(HERE/'manifest.json');events=manifest['events']
    parent=HERE.parent/'policy_news_corpus_native_20261113_v1/inventory.json.gz'
    inventory=json.loads(gzip.decompress(parent.read_bytes()))
    expected={(x['cik'],r['accession']):dict(r,symbols=x['symbols']) for x in inventory for r in x['candidates']
              if '2023-10-01'<=r['filing_date']<='2023-12-31'}
    assert {(e['cik'],e['accession']):e for e in events}==expected
    counts=Counter();reasons=Counter();http=Counter();reuse=0;raw_bytes=0;encoded_bytes=0
    admitted=0;coearnings=0;metadata_unknown=0;hit_docs=[];category_docs=Counter();hit_count=0;metadata_comments=0
    for event in events:
        directory=HERE/'runtime/corpus'/(event['cik']+'__'+event['accession'])
        if not directory.exists():continue
        result=read(directory/'result.json');assert result['event']==event
        counts[result['status']]+=1
        if 'reason'in result:reasons[result['reason']]+=1
        if not event['ready_for_source_review']:
            metadata_unknown+=1;assert not list(directory.glob('*.receipt.json'))
        sources={}
        for path in sorted(directory.glob('*.receipt.json')):
            receipt,body=source_bytes(path)
            assert receipt['url']==(event['source_url'] if path.name.startswith('primary') else
                   event['source_url'].rsplit('/',1)[0]+'/'+event['accession']+'-index-headers.html')
            if receipt['new_HTTP']:http[receipt['status_code']]+=1
            else:reuse+=1
            raw_bytes+=len(body)
            logical=Path(receipt['path']);encoded_bytes+=logical.with_name(logical.name+'.gz').stat().st_size
            sources[path.name.split('.')[0]]=(receipt,body)
            if receipt['status_code'] in (403,429):assert terminal['status']=='stopped'
        if result['status']!='primary_source_ready_for_semantic_review':
            assert not (directory/'admission.json').exists();continue
        admitted+=1;coearnings+=event['co_earnings']
        assert event['ready_for_source_review']
        for receipt,body in sources.values():
            assert receipt['status_code']==200 and receipt['complete'] and receipt['url']==receipt['returned_url']
            assert receipt['document_sha256']==hashlib.sha256(body).hexdigest()
        proof=read(directory/'admission.json');review=read(directory/'review_hits.json')
        header=sources['header'][1].decode('utf-8',errors='strict')
        # Independent machine metadata rather than the native visible-header parser.
        comments=[c for c in re.findall(r'<!--(.*?)-->',header,re.S) if '<SEC-HEADER>'in c]
        assert len(comments)==1;machine=comments[0];metadata_comments+=1
        def one(tag,source=machine):
            values=re.findall(r'^<'+tag+r'>([^\r\n]+)',source,re.M)
            assert len(values)==1,(tag,event['accession'])
            return values[0].strip()
        assert one('ACCESSION-NUMBER')==event['accession'] and one('TYPE')=='8-K'
        filers=re.findall(r'^<FILER>\s*(.*?)^</FILER>',machine,re.M|re.S)
        assert len(filers)==1
        assert one('CIK',filers[0]).zfill(10)==event['cik'] and one('FILING-DATE')==event['filing_date'].replace('-','')
        assert '8.01'in re.findall(r'^<ITEMS>([^\r\n]+)',machine,re.M)
        accepted=datetime.strptime(one('ACCEPTANCE-DATETIME'),'%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
        utc=accepted.astimezone(ZoneInfo('UTC'))
        assert datetime.fromisoformat(event['published_at'])==utc
        assert datetime.fromisoformat(event['modeled_available_at'])==utc+timedelta(hours=1)
        assert datetime.fromisoformat(proof['published_at'])==utc
        assert datetime.fromisoformat(proof['modeled_available_at'])==utc+timedelta(hours=1)
        assert proof['document_sha256']==sources['primary'][0]['document_sha256']
        assert proof['header_sha256']==sources['header'][0]['document_sha256']
        assert proof['policy_association_admitted'] is False and proof['historical_first_seen_certified'] is False
        assert review['policy_association_admitted'] is False and review['sentiment_assigned'] is False
        assert review['keyword_hit_count']==len(review['hits'])
        text=proof['visible_text']
        for hit in review['hits']:
            assert text[hit['start']:hit['end']]==hit['evidence']
            assert hit['context']==text[max(0,hit['start']-180):hit['end']+360]
        hit_count+=len(review['hits'])
        categories=sorted({h['category']for h in review['hits']});category_docs.update(categories)
        if categories:hit_docs.append(dict(cik=event['cik'],accession=event['accession'],symbols=event['symbols'],
                                          co_earnings=event['co_earnings'],categories=categories,hits=review['hits'],
                                          source_url=event['source_url'],document_sha256=proof['document_sha256']))
    assert sum(counts.values())==terminal['attempted'] and dict(counts)==terminal['counts']
    assert dict(reasons)==terminal['reasons']
    assert terminal['unattempted']==len(events)-sum(counts.values())
    # Re-read actual prior native benches and immutable output hashes; no new runs.
    prior_path=HERE.parent/'macro_news_participation_native_20261113_v3/verification.json'
    prior=read(prior_path)
    for path,expected in prior['source_file_hashes'].items():assert sha(path)==expected,path
    benches=0;unknowns=0
    for account in prior['accounts']:
        run=Path(account['run_dir']);assert read(run/'state.json')['status']=='success'
        assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='recorded'
        with sqlite3.connect((run.parents[1]/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
            db.row_factory=sqlite3.Row
            assert [dict(r)for r in db.execute('SELECT * FROM bench_history WHERE artifact_id=?',(account['artifact_id'],))]==[account['actual_initial_bench']]
            assert db.execute('SELECT status FROM artifacts WHERE id=?',(account['artifact_id'],)).fetchone()[0]=='disabled'
        benches+=1
    for account in prior['unknown_accounts']:
        run=Path(account['run_dir']);assert read(run/'state.json')['status']in{'failed','failure'}
        assert read(run/'backtest_tool_receipt.json')['bench_record']['status']=='skipped'
        with sqlite3.connect((run.parents[1]/'strategy_store.db').as_uri()+'?mode=ro',uri=True)as db:
            assert db.execute('SELECT COUNT(*) FROM bench_history WHERE artifact_id=?',(account['artifact_id'],)).fetchone()[0]==0
        unknowns+=1
    report=dict(stage='source_capture_and_literal_review_queue_verified',
                quarter_candidates=len(events),metadata_ready=sum(e['ready_for_source_review']for e in events),
                attempted=sum(counts.values()),unattempted=terminal['unattempted'],counts=dict(counts),reasons=dict(reasons),
                original_source_ready=admitted,coearnings_among_source_ready=coearnings,metadata_unknown_checked=metadata_unknown,
                independently_checked_machine_headers=metadata_comments,new_HTTP_status_counts=dict(http),reused_successful_sources=reuse,
                captured_or_reused_source_bytes=raw_bytes,stored_gzip_bytes=encoded_bytes,
                literal_hit_documents=len(hit_docs),literal_hits=hit_count,documents_by_keyword_category=dict(category_docs),
                new_policy_associations=0,new_factor_analysis_calls=0,new_accounts=0,new_benches=0,
                prior_immutable_source_files_verified=len(prior['source_file_hashes']),prior_actual_benches_read=benches,
                prior_UNKNOWN_accounts_retained=unknowns,semantic_corpus_complete=False,complete_account_window_corpus=False,
                continuous_news_coverage=False,historical_first_seen_certified=False,stock_prices_read=False,
                independent_oos=False,calendar_cagr=None,max_drawdown=None,goal_complete=False)
    save(HERE/'review_queue.json',hit_docs)
    save(HERE/'independent_verification.json',report)
    save(HERE/'prior_evidence_readback.json',dict(source=str(prior_path),sha256=sha(prior_path),
                                               source_files=len(prior['source_file_hashes']),actual_benches=benches,unknowns=unknowns,
                                               new_runs=0,new_benches=0))
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
