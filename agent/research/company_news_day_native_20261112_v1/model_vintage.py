"""Compare current and pre-window model file identities without loading weights."""
from pathlib import Path
from datetime import datetime,timezone
import json,requests,hashlib
H=Path(__file__).resolve().parent;out=H/'runtime/model_vintage';out.mkdir()
source=json.loads((H/'model_source_review.json').read_text());receipts=[];results=[]
for m in source['models']:
    model=m['model'];tag=model.replace('/','_');history=json.loads((H/'runtime/model_sources_v2'/('hf_'+tag+'_commits.json')).read_text())
    earlier=[r for r in history if r['date']<'2023-01-01T00:00:00.000Z'];prior=max(earlier,key=lambda r:r['date'])
    variants={}
    for key,revision in [('current',m['revision']),('pre_window',prior['id'])]:
        url='https://huggingface.co/api/models/'+model+'/tree/'+revision+'?recursive=true&expand=false';r=requests.get(url,timeout=30);path=out/(tag+'_'+key+'_tree.json');path.write_bytes(r.content)
        receipts.append(dict(url=url,status=r.status_code,path=str(path),sha256=hashlib.sha256(r.content).hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat()));assert r.status_code==200
        variants[key]={f['path']:f for f in r.json() if f['type']=='file'}
    weights=[]
    for name in ['pytorch_model.bin']:
        before=variants['pre_window'].get(name);after=variants['current'].get(name)
        weights.append(dict(file=name,pre_window_lfs=before.get('lfs') if before else None,current_lfs=after.get('lfs') if after else None,same_lfs_object=bool(before and after and before.get('lfs') and before['lfs'].get('oid')==after.get('lfs',{}).get('oid'))))
    config_files=[]
    for name in ['config.json','vocab.txt','tokenizer_config.json','special_tokens_map.json']:
        before=variants['pre_window'].get(name);after=variants['current'].get(name)
        config_files.append(dict(file=name,pre_window_git_oid=before.get('oid') if before else None,current_git_oid=after.get('oid') if after else None,same_git_object=bool(before and after and before['oid']==after['oid'])))
    results.append(dict(model=model,current_revision=m['revision'],pre_window_revision=prior['id'],pre_window_commit_at=prior['date'],weight_checks=weights,configuration_checks=config_files,weights_loaded=False,model_card_weights_license=m['model_card_license'],current_captured_commit_metadata_not_certified_first_seen=True,model_admitted_for_returns=False))
(H/'model_vintage_result.json').write_text(json.dumps(dict(results=results,receipts=receipts,model_weights_loaded=False,new_financial_predictions=False),indent=2)+'\n')
print(json.dumps(results,indent=2),flush=True)
