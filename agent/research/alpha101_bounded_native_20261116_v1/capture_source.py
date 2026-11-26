"""Pin paper v3 and reuse actual fixed GitHub notebook; no market requests."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,urllib.request
from pypdf import PdfReader

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')

def main():
    ref=HERE/'references';ref.mkdir(exist_ok=False)
    old=json.loads((HERE.parent/'github_candidates_20261110_v1/source_manifest.json').read_text())
    source=next(r for r in old if r.get('file')=='24_alpha_factor_library/03_101_formulaic_alphas.ipynb')
    assert sha(source['path'])==source['sha256']
    notebook=json.loads(Path(source['path']).read_text());selected=[]
    for cell in notebook['cells']:
        body=''.join(cell.get('source',[]))
        if any('def alpha'+name in body for name in['023','024','060'])or any('def '+name+'('in body for name in['rank','scale','ts_argmax','ts_mean','ts_min','ts_lag','ts_delta']):selected.append(body)
    (ref/'fixed_github_definitions.txt').write_text('\n\n'.join(selected)+'\n')
    save(HERE/'github_source_reuse.json',dict(source=source,cells=len(selected),new_HTTP_requests=0,notebook_executed=False))
    url='https://arxiv.org/pdf/1601.00991v3';receipt=dict(url=url,captured_at=datetime.now(timezone.utc).isoformat(),requests=1,retries=0)
    try:
        with urllib.request.urlopen(url,timeout=45)as response:body=response.read();receipt['status']=response.status
    except Exception as error:
        receipt['error']=repr(error);save(HERE/'paper_receipt.json',receipt);raise
    assert body.startswith(b'%PDF')and receipt['status']==200
    target=ref/'101_formulaic_alphas_v3.pdf';target.write_bytes(body)
    receipt.update(path=str(target),sha256=sha(target),bytes=len(body));save(HERE/'paper_receipt.json',receipt)
    reader=PdfReader(target);texts=[page.extract_text()for page in reader.pages]
    (ref/'paper_full.txt').write_text('\n\n'.join('PDFpage'+str(i+1)+'\n'+text for i,text in enumerate(texts)))
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    receipts=[]
    for i,text in enumerate(texts):
        path=ref/('paper_page'+str(i+1)+'.txt');path.write_text(text)
        result=json.loads(DocReaderTool().execute(file_path=str(path)))
        assert result['status']=='ok'and not result['truncated'];receipts.append(result)
    path=ref/'fixed_github_definitions.txt';text=path.read_text();assert len(text)<15000
    result=json.loads(DocReaderTool().execute(file_path=str(path)));assert result['status']=='ok'and not result['truncated'];receipts.append(result)
    save(HERE/'native_document_readback.json',receipts)
    matches={str(i+1):[n for n in ['#23','#24','#60']if n in text.replace(' ','')]for i,text in enumerate(texts)}
    save(HERE/'paper_definition_pages.json',{k:v for k,v in matches.items()if v})
    print('SOURCE_CAPTURED',len(texts),'paperpages',matches,flush=True)

if __name__=='__main__':main()
