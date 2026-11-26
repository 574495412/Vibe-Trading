"""Freeze a systematic quarter's source manifest, without prices or returns."""
from pathlib import Path
import datetime
import gzip
import hashlib
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
PARENT=HERE.parent/'policy_news_corpus_native_20261113_v1'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def main():
    assert not (HERE/'protocol.json').exists(), 'Do not overwrite frozen protocol'
    inventory_path=PARENT/'inventory.json.gz'
    inventory=json.loads(gzip.decompress(inventory_path.read_bytes()))
    events=sorted([dict(r,symbols=x['symbols']) for x in inventory for r in x['candidates']
                   if '2023-10-01'<=r['filing_date']<='2023-12-31'],
                  key=lambda r:(r['filing_date'],r['cik'],r['accession']))
    assert len(events)==308 and sum(e['ready_for_source_review'] for e in events)==298
    assert len({(e['cik'],e['accession']) for e in events})==len(events)
    dependencies={str(inventory_path):sha(inventory_path)}
    reuses={}
    old=HERE.parent/'company_finbert_text_native_20261112_v1/runtime/corpus'
    for event in events:
        receipt=old/(event['cik']+'__'+event['accession'])/'header.receipt.json'
        if not receipt.exists():continue
        dependencies[str(receipt)]=sha(receipt)
        r=read(receipt)
        # Preserve known rejected URLs. No new request after a previous denial.
        reuses[event['accession']]={'header_receipt':str(receipt),
                                   'prior_header_denied':r['status_code'] in (403,429)}
        raw=Path(r['path'])
        for p in [raw,raw.with_name(raw.name+'.gz'),raw.with_name(raw.name+'.storage.json')]:
            if p.exists():dependencies[str(p)]=sha(p)
    previous=HERE.parent/'policy_news_links_native_20261113_v1/capture_receipts.json'
    dependencies[str(previous)]=sha(previous)
    for r in read(previous):
        if r['url'].endswith(('-index.html','-index-headers.html')):continue
        p=ROOT/r['path'];assert sha(p)==r['sha256']
        dependencies[str(p)]=sha(p)
        accession=next(e['accession'] for e in events if e['source_url']==r['url'])
        reuses.setdefault(accession,{})['primary_previous_receipt']=r
    protocol=dict(study=HERE.name,stage='source_corpus_before_semantic_review_and_economics',
        created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        workflow_owners=['agent/src/skills/event-driven/SKILL.md','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md'],
        local_native_extension='backtest.loaders.sec_policy_documents',
        cohort='All cached original/uncertain Item8.01 candidates in fixed2022US495,2023Q4,including coearnings. Quarter is source-engineering pilot containing previously inspected NVDA cases,not an independent OOS sample or complete strategy-window corpus.',
        source_bounds=['2023-10-01','2023-12-31'],quarter_candidates=308,metadata_ready=298,metadata_unknown=10,
        source_coverage='Only the parent cached index class. Prior archive metadata date/count gaps remain. Original8K primary only;linked exhibits,media articles andunfiled events not included.',
        selection='Quarter and all495issuer mapping frozen before new text,keyword counts or any price/return read;no selection by trading outcomes.',
        capture='Native sec_earnings_text.capture_text,ordinary exact SEC URL,shared configured contact/throttle>=1s,sequential;oneattempt perURL;403/429stops globally;no retry/alternate route. Reuse exact original successful bytes and preserve prior denied sources.',
        admission='Original header must agree accession,onefilerCIK,8K,8.01,primaryfilename,filingdate,acceptanceUTC andmodeled+1h. Unknown metadata/headers remainunknown;do not request primary when header fails.',
        review='Frozen literal phrases exportcontrol/tariff/sanction/regulator/geopolitics create a manual review queue only. No hit is not noevent;all mentions,boilerplate andqualifiers retained;no automatic direction,semantic admission or sectorpropagation.',
        clock='Original SECacceptance+1h conditional processing,not historical firstseen or historical semanticreview certification.',
        storage=dict(minimum_free_bytes=768*1024**2,maximum_study_bytes=64*1024**2,maximum_response_bytes=2*1024**2),
        target=dict(net_calendar_cagr_min=.5,max_drawdown_max=.25),
        account_contract='Original2023Apr3-2026Sep30/USD10000/fixed2022US495/whole-share unleveredcash/originalfeesandstress/settlement/allcashdividendsexcluded',
        current_stage_economic_counts=dict(FA=0,accounts=0,benches=0),
        preserve='All prior source/economic failures andunknowns;34.3956956520882%/19.9772130869556% originalbaseline unchanged. Nonewdividend/action/marketdata,ordersorservices.')
    save(HERE/'manifest.json',dict(events=events,reuses=reuses))
    save(HERE/'protocol.json',protocol)
    save(HERE/'input_dependencies.json',dependencies)
    owners=['agent/backtest/loaders/sec_policy_documents.py','agent/backtest/loaders/sec_earnings_text.py',
            'agent/backtest/loaders/source_archive.py','agent/backtest/loaders/issuer_policy_news.py',
            'agent/backtest/loaders/sec_filing_headers.py','agent/backtest/loaders/sec_edgar_client.py',
            'agent/backtest/loaders/_http.py','agent/research/'+HERE.name+'/capture.py',
            'agent/research/'+HERE.name+'/prepare.py','agent/tests/test_sec_policy_documents.py',
            'agent/tests/test_source_archive.py']
    owner_hashes={str(ROOT/p):sha(ROOT/p) for p in owners}
    for p in [HERE/'manifest.json',HERE/'protocol.json',HERE/'input_dependencies.json']:owner_hashes[str(p)]=sha(p)
    (HERE/'owner_sources').mkdir()
    for n,(p,digest) in enumerate(owner_hashes.items()):
        (HERE/'owner_sources'/f'{n:02}_{Path(p).name}').write_bytes(Path(p).read_bytes())
    save(HERE/'implementation_freeze.json',dict(owner_hashes=owner_hashes,financial_outcomes_observed=False))
    print('FROZEN308candidates/298ready/10unknown;reuseentries',len(reuses),flush=True)


if __name__=='__main__':main()
