"""Pin original model cards,code licenses and file metadata without loading weights."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,requests
H=Path(__file__).resolve().parent;out=H/'runtime/model_sources_v2';out.mkdir()
rows=[]
def capture(url,name):
    response=requests.get(url,timeout=30);path=out/name;path.write_bytes(response.content)
    rows.append(dict(url=url,status=response.status_code,path=str(path),sha256=hashlib.sha256(response.content).hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat()))
    assert response.status_code==200,url
    return response
models=[]
for model in ['ProsusAI/finbert','yiyanghkust/finbert-tone']:
    tag='hf_'+model.replace('/','_');a=capture('https://huggingface.co/api/models/'+model,tag+'_metadata.json').json();revision=a['sha']
    card=capture('https://huggingface.co/'+model+'/raw/'+revision+'/README.md',tag+'_README.md').text
    config=capture('https://huggingface.co/'+model+'/resolve/'+revision+'/config.json',tag+'_config.json').json()
    history=capture('https://huggingface.co/api/models/'+model+'/commits/main',tag+'_commits.json').json()
    models.append(dict(model=model,revision=revision,model_card_license=a.get('cardData',{}).get('license'),labels=config.get('id2label'),commit_count=len(history),first_listed_commit=history[-1] if history else None,weights_loaded=False,financial_backtest_used=False))
for repo in ['ProsusAI/finBERT','yya518/FinBERT']:
    tag='github_'+repo.replace('/','_');meta=capture('https://api.github.com/repos/'+repo+'/commits?per_page=1',tag+'_commits.json').json();revision=meta[0]['sha']
    capture('https://raw.githubusercontent.com/'+repo+'/'+revision+'/LICENSE',tag+'_LICENSE')
    capture('https://raw.githubusercontent.com/'+repo+'/'+revision+'/README.md',tag+'_README.md')
(H/'model_source_review.json').write_text(json.dumps(dict(models=models,receipts=rows,code_license_and_weights_license_distinct=True,model_weights_admitted=False,retraining=False,new_sentiment_scores=False),indent=2,ensure_ascii=False)+'\n')
print('PINNED_MODELS',[(m['model'],m['revision'],m['model_card_license']) for m in models],flush=True)
