"""Pin QC's public intentions/transactions source contract, never execute Lean."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from backtest.loaders._http import throttled_get
HERE=Path(__file__).resolve().parent
REPO='QuantConnect/Lean.DataSource.SmartInsiderIntentionsTransactions'
def main():
    out=HERE/'references';out.mkdir(exist_ok=False);receipts=[]
    def get(url,name):
        r=throttled_get(url,host_key='repurchase_source_reference',min_interval=1.,timeout=30,stream=True)
        data=[];length=0
        for chunk in r.iter_content(65536):
            length+=len(chunk)
            if length>2*1024**2:raise ValueError('Bounded source reference required')
            data.append(chunk)
        body=b''.join(data);p=out/name;p.write_bytes(body)
        receipts.append(dict(url=url,final_url=r.url,status=r.status_code,path=str(p),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),captured_at=datetime.now(timezone.utc).isoformat()))
        (HERE/'reference_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n');assert r.status_code==200
        return body
    repo=json.loads(get('https://api.github.com/repos/'+REPO,'repository.json'));branch=repo['default_branch']
    commit=json.loads(get('https://api.github.com/repos/'+REPO+'/commits/'+branch,'commit.json'))['sha']
    tree=json.loads(get('https://api.github.com/repos/'+REPO+'/git/trees/'+commit+'?recursive=1','tree.json'))
    assert not tree['truncated']
    chosen=[e['path']for e in tree['tree']if e['type']=='blob'and(e['path'].lower()in['readme.md','license']or Path(e['path']).name in ['SmartInsiderIntention.cs','SmartInsiderTransaction.cs','SmartInsiderIntentionUniverse.cs','SmartInsiderTransactionUniverse.cs'])]
    assert any(Path(p).name=='SmartInsiderIntention.cs'for p in chosen)
    for path in chosen:get(f'https://raw.githubusercontent.com/{REPO}/{commit}/{path}',path.replace('/','__'))
    get('https://www.quantconnect.com/docs/v2/writing-algorithms/datasets/smart-insider/corporate-buybacks','QC_corporate_buybacks.html')
    (HERE/'source_pin.json').write_text(json.dumps(dict(repository=REPO,commit=commit,files=chosen,license=repo.get('license'),source_code_executed=False,SmartInsider_data_downloaded=False,local_SEC_not_vendor_replication=True),indent=2)+'\n')
    print('SOURCE_PINNED',commit,len(chosen),flush=True)
if __name__=='__main__':main()
