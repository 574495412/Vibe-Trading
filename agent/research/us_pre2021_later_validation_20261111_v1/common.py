from pathlib import Path
import json
import hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
STUDIES=HERE.parent
PRIOR=STUDIES/'us_pre2021_multifactor_native_20261111_v1'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def freeze(p,v):
    if Path(p).exists():assert read(p)==v,str(p)
    else:save(p,v)
