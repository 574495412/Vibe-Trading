"""Pinned primary paper and mature ranking-library reference; no source execution."""
from datetime import datetime,timezone
import hashlib,json,os
from pathlib import Path

from backtest.loaders._http import throttled_get

HERE=Path(__file__).resolve().parent
COMMIT='62e7923619352c4079b24303b367134486b1c84f'


def main():
    receipts=[]
    sources=[('paper.pdf','https://arxiv.org/pdf/2012.07149v1'),
        ('paper.html','https://arxiv.org/html/2012.07149v1'),
        ('xgb_lambdarank_obj.cc',f'https://raw.githubusercontent.com/dmlc/xgboost/{COMMIT}/src/objective/lambdarank_obj.cc'),
        ('xgb_rank_metric.cc',f'https://raw.githubusercontent.com/dmlc/xgboost/{COMMIT}/src/metric/rank_metric.cc'),
        ('xgb_LICENSE',f'https://raw.githubusercontent.com/dmlc/xgboost/{COMMIT}/LICENSE')]
    for name,url in sources:
        r=throttled_get(url,host_key='arxiv'if'arxiv.org'in url else'github_raw',min_interval=1.,timeout=40)
        body=r.content;path=HERE/'references'/name;path.write_bytes(body)
        receipts.append(dict(url=url,returned_url=r.url,status=r.status_code,path=str(path),bytes=len(body),sha256=hashlib.sha256(body).hexdigest()))
        (HERE/'source_receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
        assert r.status_code==200,(name,r.status_code)
    os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(HERE)
    from src.config.accessor import reset_env_config
    reset_env_config()
    from src.tools.doc_reader_tool import DocReaderTool
    pages=[]
    for number in range(1,13):
        r=json.loads(DocReaderTool().execute(file_path=str(HERE/'references/paper.pdf'),pages=str(number)))
        assert r['status']=='ok'and not r['truncated'],(number,r)
        pages.append(dict(page=number,result=r))
    (HERE/'references/native_paper_pages.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2)+'\n')
    print('PINNED_PRIMARY_PAPER_AND_XGBOOST',datetime.now(timezone.utc).isoformat(),len(pages),flush=True)


if __name__=='__main__':main()
