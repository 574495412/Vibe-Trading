"""Public NLI provenance before weights, economic hypotheses or inference."""
from datetime import datetime,timezone
import urllib.request
from common import HERE,read,save,sha


def main():
    assert not (HERE/'source_capture_plan.json').exists()
    jobs={'model_info.json':'https://huggingface.co/api/models/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli?blobs=true',
        'model_commits.json':'https://huggingface.co/api/models/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/commits/main'}
    save(HERE/'source_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),model='MoritzLaurer/mDeBERTa-v3-base-mnli-xnli',
        jobs=jobs,max_bytes_each=2**20,retries=0,weights_requested=False,
        admission='Need exact pre2023Mar31 weights/config/tokenizer revision and training/provenance before states;unknown notbackdated',
        no_retune_or_pick_model_on_portfolio_outcomes=True))
    receipts=[]
    for name,url in jobs.items():
        try:
            with urllib.request.urlopen(url,timeout=40)as response:
                body=response.read(2**20+1);assert len(body)<=2**20
                path=HERE/'references'/name;path.write_bytes(body);read(path)
                receipts.append(dict(url=url,status=response.status,final_url=response.url,path=str(path),sha256=sha(path),
                    bytes=len(body),headers=dict(response.headers),at=datetime.now(timezone.utc).isoformat(),retries=0))
        except Exception as exc:
            receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'metadata_receipts.json',receipts);raise
        save(HERE/'metadata_receipts.json',receipts)
    print('NLI_METADATA',len(receipts),flush=True)


if __name__=='__main__':main()
