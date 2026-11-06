"""Native document-tool receipts for the newly used source material."""
import os,sys,json
from common import HERE,ROOT,R,save
os.environ['VIBE_TRADING_ALLOWED_FILE_ROOTS']=str(R)
sys.path.insert(0,str(ROOT/'agent'))
from src.tools.doc_reader_tool import DocReaderTool
jobs=[(HERE/'sources/qc_reversal.txt',None),(R/'source_strategy_rd_20261106_v1/sources/QuantConnect__Tutorials/04 Strategy Library/13 Asset Class Momentum/02 Method.html',None)]
for page in range(1,4):jobs.append((HERE/'sources/gold_lot.pdf',str(page)))
rows=[]
for path,page in jobs:
 args={'file_path':str(path)}
 if page:args['pages']=page
 result=json.loads(DocReaderTool().execute(**args));rows.append({'arguments':args,'result':result})
save(HERE/'sources/native_document_receipts.json',rows)
print([(x['arguments']['file_path'].split('/')[-1],x['result'].get('status'),x['result'].get('truncated'))for x in rows])
