"""Default parity and opt-in source admission on exact sealed pilot bytes."""
from pathlib import Path
from collections import Counter
import hashlib
import json

from backtest.loaders.sec_policy_documents import admit_policy_header,admit_policy_document
from backtest.loaders.source_archive import read_capture_bytes

HERE=Path(__file__).resolve().parent
PILOT=HERE.parent/'policy_primary_corpus_native_20261113_v1'


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    manifest=read(PILOT/'evidence_manifest.json')
    for file,digest in manifest['files'].items():assert sha(file)==digest,file
    counts=Counter();cases=[]
    for directory in sorted((PILOT/'runtime/corpus').iterdir()):
        result=read(directory/'result.json');event=result['event']
        if not event['ready_for_source_review']:continue
        hp=directory/'header.receipt.json'
        if not hp.exists():continue
        hr=read(hp)
        if not(hr['status_code']==200 and hr['complete']and hr['url']==hr['returned_url']):continue
        header=read_capture_bytes(hr)
        proof=admit_policy_header(header,event=event,allow_exact_coregistrant=True)
        counts['optin_header_known']+=1;counts['multi_filer_header_known']+=int(proof['source_has_multiple_filers'])
        bp=directory/'primary.receipt.json'
        if not bp.exists():continue
        br=read(bp)
        if not(br['status_code']==200 and br['complete']and br['url']==br['returned_url']):continue
        body=read_capture_bytes(br)
        current=admit_policy_document(header,body,event=event)
        if(directory/'admission.json').exists():
            assert current==read(directory/'admission.json');counts['old_default_proofs_exact']+=1
        else:
            counts['new_heading_format_admission']+=1
            cases.append(dict(cik=event['cik'],accession=event['accession'],source_sha256=br['document_sha256'],
                              original_unknown_reason=result['reason']))
    assert counts['old_default_proofs_exact']==256 and counts['multi_filer_header_known']==36
    assert counts['new_heading_format_admission']==1 and counts['optin_header_known']==294
    report=dict(counts=dict(counts),cases=cases,native_owner_sha256=sha(HERE.parents[2]/'agent/backtest/loaders/sec_policy_documents.py'),
                old_sealed_files_verified=len(manifest['files']),old_economic_results_changed=False,
                new_HTTP_requests=0,new_FA=0,new_accounts=0,new_benches=0,goal_complete=False)
    (HERE/'pilot_native_reconciliation_final.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report,flush=True)


if __name__=='__main__':main()
