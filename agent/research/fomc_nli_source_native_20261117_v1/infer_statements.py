"""Frozen document-independent inference; no prices, labels or accounts."""
from datetime import datetime,timezone
from common import HERE,read,save,sha
from src.quantlib.frozen_nli import FrozenPolicyNLI


def main():
    assert read(HERE/'semantic_preflight.json')['passed']
    assert not (HERE/'runtime/classifications.json').exists()
    for path,digest in read(HERE/'inference_freeze.json')['files'].items(): assert sha(path)==digest,path
    docs=read(HERE/'runtime/documents.json')
    save(HERE/'runtime/inference_started.json',dict(at=datetime.now(timezone.utc).isoformat(),documents=38,prices_loaded=False,accounts_started=0))
    model=FrozenPolicyNLI(HERE/'runtime/model')
    results={}
    for row in docs:
        results[row['event_id']]=model.score(row['text'])
        save(HERE/'runtime/classifications_partial.json',results)
        print('STATEMENT',len(results),row['event_id'],results[row['event_id']]['stance'],results[row['event_id']]['tokens'],flush=True)
    assert len(results)==len(docs)==38
    save(HERE/'runtime/classifications.json',results)
    save(HERE/'inference_complete.json',dict(at=datetime.now(timezone.utc).isoformat(),documents=38,source_sha256=sha(HERE/'runtime/documents.json'),classifications_sha256=sha(HERE/'runtime/classifications.json'),model_identity=model.identity))
    print('INFERENCE_COMPLETE',len(results),flush=True)


if __name__=='__main__':main()
