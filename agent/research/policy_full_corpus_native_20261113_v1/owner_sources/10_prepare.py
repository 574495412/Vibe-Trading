"""Freeze the complete existing-index cohort and exact no-retry source catalog."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import gzip
import hashlib
import json
import subprocess

from backtest.loaders.sec_filing_headers import filing_header_url

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,value):Path(path).write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def main():
    assert not(HERE/'protocol.json').exists(),'Preserve frozen full-history experiment'
    parent=HERE.parent/'policy_news_corpus_native_20261113_v1/inventory.json.gz'
    inventory=json.loads(gzip.decompress(parent.read_bytes()))
    events=sorted([dict(r,symbols=x['symbols'])for x in inventory for r in x['candidates']],
                  key=lambda r:(r['filing_date'],r['cik'],r['accession']))
    assert len(events)==6229 and len({(r['cik'],r['accession'])for r in events})==6229
    assert len({r['accession']for r in events})==6228
    assert sum(r['ready_for_source_review']for r in events)==5933
    urls={u for e in events for u in (filing_header_url(e['cik'],e['accession']),e['source_url'])if u}
    deps={str(parent):sha(parent)};catalog={}
    def add(receipt,path,kind):
        if receipt['url']not in urls:return
        deps[str(path)]=sha(path)
        raw=Path(receipt['path'])
        if not raw.is_absolute():raw=ROOT/raw
        for p in [raw,raw.with_name(raw.name+'.gz'),raw.with_name(raw.name+'.storage.json')]:
            if p.exists():deps[str(p)]=sha(p)
        status=receipt.get('status_code',receipt.get('status'))
        digest=receipt.get('document_sha256',receipt.get('sha256'))
        ok=status==200 and receipt['complete'] and receipt['url']==receipt['returned_url'] and bool(digest)
        record=dict(receipt_path=str(path),kind=kind,raw_path=str(raw),url=receipt['url'],status_code=status,
                    complete=receipt['complete'],returned_url=receipt['returned_url'],
                    document_sha256=digest,successful=ok)
        catalog.setdefault(receipt['url'],[]).append(record)
    earnings=HERE.parent/'company_finbert_text_native_20261112_v1/runtime/corpus'
    for path in sorted(earnings.glob('*/header.receipt.json')):add(read(path),path,'native_capture')
    pilot=HERE.parent/'policy_primary_corpus_native_20261113_v1'
    for path in sorted((pilot/'runtime/corpus').glob('*/*.receipt.json')):add(read(path),path,'native_capture')
    cases=HERE.parent/'policy_news_links_native_20261113_v1/capture_receipts.json'
    for receipt in read(cases):add(receipt,cases,'old_case_list')
    sources={}
    for url,attempts in sorted(catalog.items()):
        successes=[a for a in attempts if a['successful']]
        hashes={a['document_sha256']for a in successes}
        if len(hashes)==1:
            # Selection is source custody only, not a text or economic screen.
            sources[url]=dict(state='reuse_successful_source',selected=successes[0],prior_attempts=attempts)
        elif len(hashes)>1:
            sources[url]=dict(state='source_version_conflict_unknown_no_retry',prior_attempts=attempts)
        else:
            sources[url]=dict(state='known_unsuccessful_source_unknown_no_retry',prior_attempts=attempts)
    save(HERE/'manifest.json',dict(events=events,sources=sources))
    protocol=dict(study=HERE.name,stage='complete_existing_index_source_capture_before_semantics_or_economics',
        created_at=datetime.now(timezone.utc).isoformat(),
        source_bounds=['2022-01-01','2026-09-30'],issuer_count=495,candidate_count=6229,
        metadata_ready=5933,metadata_unknown=296,
        source_selection='All cached original/uncertain Item8.01 candidates in fixed2022US495,includingcoearnings,amendmentsandclockconflicts;notselectedbypriceorreturn. Extends engineering beyond inspected2023Q4pilot;notindependentOOS.',
        identity='6229issuer-accessionpairs/6228globalaccessions;CIK+accessionownsdocumentidentity. Sharedfilingsmustnotbeoverwrittenorcountedasindependentpublishernews.',
        coverage='All enumerated cached-index candidates,NOT certified complete media orSEC source-class coverage. Parent archive date/count conflicts,unfiledevents,externalexhibits,unknowns andlater semantic review remain explicit.',
        owners=['agent/src/skills/event-driven/SKILL.md','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md'],
        native_capture='sec_earnings_text.capture_text/sharedSECcontactandthrottle>=1second/sequential/bounded2MiB/exactURLs/oneattempt;403or429stops globally;noalternate routesoridentitychanges',
        reuse='Reuse exact successful sourcebytes;retain all priorattempts. Knownunsuccessful/incompleteorversionconflicted URLs are not requestedagain;absencefromcatalogalone permitsonefreshrequest.',
        native_admission='sec_policy_documents allow_exact_coregistrant=True;everyFILERuniquevalidCIK/name,exacttargetCIKmustappearonce;retainallfilers,donotcertifysolecompanysubject. Primaryfilename/form/8.01/filingdate/acceptanceUTC/+1h stillrequired;acceptliteralItem.8.01punctuation.',
        review='Unchanged literal reviewpatterns only;nohitnotnoevent. Noautomatic semanticrelation,score,sectorpropagationormissingzero. Counterparty/sourceupdatesnotindependentalphas.',
        clock='SECacceptance+1h conditionalprocessing;currentarchivecapturesandretrospectivereviewsdonotcertifyhistoricalfirstseenorsemanticprocessing',
        storage=dict(minimum_free_bytes=768*1024**2,maximum_study_bytes=256*1024**2,
                     maximum_response_bytes=2*1024**2,overhead_reserve_bytes=2*1024**2),
        process='OneforegroundresearchprocesswithPID/command/progress/terminal;signalsfinishandclosecurrenteventthenstop;noautomaticresumeorrequestretry',
        target=dict(calendar_net_cagr_min=.5,max_drawdown_max=.25),
        account_contract='Original2023Apr3-2026Sep30/USD10000/fixed2022US495/whole-shareunleveredcash/settlement/originalstandardanddoublecosts/allcashdividendsexcluded',
        economic_stage='No newFA/account/benchuntilcompletefrozenadmittedsemanticinputsandnewhypothesis;preserve34.3956956520882%/19.9772130869556%baselineandallfailures',
        new_dedicated_dividend_action_collection=0,new_market_requests=0,orders=0,services_changed=False,goal_complete=False)
    save(HERE/'protocol.json',protocol);save(HERE/'input_dependencies.json',deps)
    owner_files=['agent/backtest/loaders/sec_policy_documents.py','agent/backtest/loaders/sec_earnings_text.py',
        'agent/backtest/loaders/issuer_policy_news.py','agent/backtest/loaders/issuer_policy_corpus.py',
        'agent/backtest/loaders/sec_filing_headers.py','agent/backtest/loaders/sec_edgar_client.py',
        'agent/backtest/loaders/source_archive.py','agent/backtest/loaders/_http.py',
        'agent/tests/test_sec_policy_documents.py','agent/tests/test_source_archive.py']
    owner_files += [str((HERE/n).relative_to(ROOT))for n in ['prepare.py','capture.py']]
    owner_files += protocol['owners']
    hashes={str(ROOT/f):sha(ROOT/f)for f in owner_files}
    for name in ['manifest.json','protocol.json','input_dependencies.json']:hashes[str(HERE/name)]=sha(HERE/name)
    (HERE/'owner_sources').mkdir()
    for i,path in enumerate(hashes):(HERE/'owner_sources'/f'{i:02}_{Path(path).name}').write_bytes(Path(path).read_bytes())
    save(HERE/'implementation_freeze.json',dict(owner_hashes=hashes,new_financial_outcomes_observed=False,
         git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),local_version='0.1.18',
         implementation_type='local_native_loader_extension_not_upstream_strategy'))
    summary=dict(candidates=len(events),unique_issuer_accession_pairs=6229,unique_global_accessions=6228,metadata_ready=5933,metadata_unknown=296,
                 source_url_catalog_states=dict(Counter(r['state']for r in sources.values())),
                 source_dependency_files=len(deps),quarter_counts=dict(Counter(e['filing_date'][:4]+'Q'+str((int(e['filing_date'][5:7])-1)//3+1)for e in events)),
                 new_FA=0,new_accounts=0,new_benches=0,goal_complete=False)
    save(HERE/'preparation_summary.json',summary)
    print('FROZEN',summary,flush=True)


if __name__=='__main__':main()
