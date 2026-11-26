"""Fixed pre-window revision metadata/card/config before any model inference."""
from datetime import datetime,timezone
import urllib.request
from common import HERE,read,save,sha

REVISION='9086d78af18a62546cf05a768934d291684d6309'


def main():
    assert not (HERE/'specification_capture_plan.json').exists()
    info=read(HERE/'references/model_info.json');assert info['gated']is False and info['private']is False
    history=read(HERE/'references/model_commits.json')
    candidates=[r for r in history if r['date']<'2023-03-31T00:00:00.000Z']
    assert candidates[0]['id']==REVISION
    jobs={'pinned_model_info.json':f'https://huggingface.co/api/models/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/revision/{REVISION}?blobs=true',
        'pinned_README.md':f'https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/resolve/{REVISION}/README.md',
        'pinned_config.json':f'https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/resolve/{REVISION}/config.json'}
    save(HERE/'specification_capture_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),
        revision=REVISION,selection='Latest documented revision strictly before first original2023Mar31decision;not model-return selection',
        revision_record=candidates[0],jobs=jobs,max_bytes_each=2**20,retries=0,weights_requested=False))
    receipts=[]
    for name,url in jobs.items():
        try:
            with urllib.request.urlopen(url,timeout=40)as response:
                body=response.read(2**20+1);assert len(body)<=2**20
                path=HERE/'references'/name;path.write_bytes(body)
                receipts.append(dict(url=url,status=response.status,final_url=response.url,path=str(path),sha256=sha(path),
                    bytes=len(body),at=datetime.now(timezone.utc).isoformat(),retries=0))
        except Exception as exc:
            receipts.append(dict(url=url,error=repr(exc),retries=0));save(HERE/'specification_receipts.json',receipts);raise
        save(HERE/'specification_receipts.json',receipts)
    assert read(HERE/'references/pinned_model_info.json')['sha']==REVISION
    print('PINNED_SPECIFICATIONS',len(receipts),REVISION,flush=True)


if __name__=='__main__':main()
