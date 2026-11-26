"""Pin official field/schedule documentation and author paper for audit."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from backtest.loaders._http import throttled_get
from common import HERE,save
rows=[];out=HERE/'runtime/source_documents';out.mkdir()
for url,name in [('https://data.gdeltproject.org/documentation/GDELT-Global_Knowledge_Graph_Codebook.pdf','GKG1_codebook.pdf'),('https://www.gdeltproject.org/data.html','GDELT_data.html'),('https://www.insead.edu/sites/insead/files/assets/faculty-personal-site/lily-hua-fang/documents/media-coverage-and-the-cross-section-of-stock-returns.pdf','Fang_Peress_2009.pdf')]:
    response=throttled_get(url,host_key='daily_news_source_docs',min_interval=1.,timeout=(10,30));body=response.content;assert len(body)<5000000
    path=out/name;path.write_bytes(body);rows.append(dict(url=url,status=response.status_code,path=str(path),sha256=hashlib.sha256(body).hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat()));save(HERE/'document_receipts.json',rows)
    print(name,response.status_code,len(body),flush=True)
