"""One explicit source-semantic diagnostic,without replacing frozen batch outcomes."""
from pathlib import Path
import hashlib,json,zipfile,io,collections
from datetime import datetime,timezone
from backtest.loaders._http import throttled_get
H=Path(__file__).resolve().parent;out=H/'runtime/diagnostic';out.mkdir()
url='https://data.gdeltproject.org/gdeltv2/20230330200000.gkg.csv.zip'
(H/'diagnostic_plan.json').write_text(json.dumps(dict(frozen_at=datetime.now(timezone.utc).isoformat(),url=url,reason='Native strict parser reported cross-batch identity;inspect actual source semantics',requests=1,replaces_original_capture=False,financial_results=False),indent=2)+'\n')
r=throttled_get(url,host_key='gdelt_research',min_interval=1.,stream=True,timeout=(10,30));body=r.content
assert len(body)<=16000000
(out/'original.zip').write_bytes(body)
a=dict(url=url,status=r.status_code,sha256=hashlib.sha256(body).hexdigest(),bytes=len(body),retrieved_at=datetime.now(timezone.utc).isoformat())
assert r.status_code==200
with zipfile.ZipFile(io.BytesIO(body)) as z:text=z.read(z.namelist()[0]).decode('utf-8')
rows=[line.split('\t') for line in text.splitlines()];widths=collections.Counter(map(len,rows));dates=collections.Counter(x[1] for x in rows if len(x)==27);prefix=collections.Counter(x[0].split('-')[0] for x in rows if len(x)==27);idcounts=collections.Counter(x[0] for x in rows);duplicates=[k for k,v in idcounts.items() if v>1]
a.update(rows=len(rows),width_counts=dict(widths),date_counts=dict(dates),id_prefix_counts=dict(prefix),duplicate_ids=len(duplicates),nonmatching_examples=[dict(record_id=x[0],date=x[1],url=x[4]) for x in rows if len(x)==27 and (x[1]!='20230330200000' or not x[0].startswith('20230330200000-'))][:3])
(H/'source_semantic_diagnostic.json').write_text(json.dumps(a,indent=2)+'\n');print(json.dumps(a,indent=2),flush=True)
