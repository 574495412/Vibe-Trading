"""Bounded pinned public model files; no inference, arbitrary code or retries."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,os,shutil,urllib.request

from common import HERE,read,save,sha


def main():
    p=read(HERE/'protocol.json');revision=p['model']['revision']
    assert not (HERE/'model_download_plan.json').exists()
    info=read(HERE/'references/pinned_model_info.json')
    assert info['gated']is False and info['sha']==revision
    names=['README.md','config.json','special_tokens_map.json','tokenizer_config.json','added_tokens.json','spm.model','model.safetensors']
    inventory={r['rfilename']:r for r in info['siblings']}
    assert sum(inventory[n]['size']for n in names)<p['storage']['maximum_new_download_bytes']
    save(HERE/'model_download_plan.json',dict(at=datetime.now(timezone.utc).isoformat(),revision=revision,
        files={n:inventory[n]for n in names},retries=0,no_remote_code=True,public_ungated_only=True,
        maximum_bytes=p['storage']['maximum_new_download_bytes']))
    out=HERE/'runtime/model';out.mkdir(parents=True)
    receipts=[]
    for name in names:
        expected=inventory[name];target=out/name
        assert not target.exists()
        url=f'https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/resolve/{revision}/{name}'
        receipt=dict(name=name,url=url,expected_bytes=expected['size'],retries=0)
        try:
            previous={'README.md':'pinned_README.md','config.json':'pinned_config.json'}.get(name)
            if previous:
                target.write_bytes((HERE/'references'/previous).read_bytes())
                receipt.update(reused_from=str(HERE/'references'/previous),new_HTTP=False)
            else:
                assert shutil.disk_usage(HERE).free>p['storage']['minimum_free_bytes']+expected['size']
                temporary=target.with_suffix(target.suffix+'.part');assert not temporary.exists()
                count=0;last_report=0
                with urllib.request.urlopen(url,timeout=40)as response,temporary.open('wb')as stream:
                    receipt.update(status=response.status,final_url=response.url)
                    while True:
                        chunk=response.read(2**18)
                        if not chunk:break
                        count+=len(chunk)
                        assert count<=expected['size'] and shutil.disk_usage(HERE).free>p['storage']['minimum_free_bytes']
                        stream.write(chunk)
                        if count-last_report>=32*2**20:
                            print('DOWNLOAD',name,count,'/',expected['size'],flush=True);last_report=count
                assert count==expected['size'];os.replace(temporary,target)
            assert target.stat().st_size==expected['size']
            digest=sha(target)
            if 'lfs'in expected:assert digest==expected['lfs']['sha256']
            else:
                body=target.read_bytes();assert hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()==expected['blobId']
            receipt.update(path=str(target),bytes=target.stat().st_size,sha256=digest,
                identity_exact=True,completed_at=datetime.now(timezone.utc).isoformat())
            receipts.append(receipt);save(HERE/'model_download_receipts.json',receipts)
            print('MODEL_FILE',name,receipt['bytes'],flush=True)
        except Exception as exc:
            receipt['error']=repr(exc);receipts.append(receipt);save(HERE/'model_download_receipts.json',receipts);raise
    save(out/'COMPLETE.json',dict(model=p['model']['id'],revision=revision,
        protocol_sha256=sha(HERE/'protocol.json'),files=receipts,no_inference_run=True))
    print('MODEL_COMPLETE',sum(r['bytes']for r in receipts),flush=True)


if __name__=='__main__':main()
