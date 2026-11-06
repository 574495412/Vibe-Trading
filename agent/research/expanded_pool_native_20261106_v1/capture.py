"""Immutable public evidence captures; no external source code execution."""
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from common import HERE, R, save, sha

sources=[
 ('qc_reversal','https://www.quantconnect.com/research/15367/short-term-reversal/p1'),
 ('gold_issuer','https://www.spdrgoldshares.com/hong-kong/2840/'),
 ('gold_lot','https://www1.hkexnews.hk/listedco/listconews/sehk/2025/0530/2025053000485.pdf'),
 ('hk_bond','https://www.assetmanagement.hsbc.com.hk/en/individual-investor/abf-hongkong-dollar-bond'),
 ('hk_bond_kfs','https://www.hkexnews.hk/listedco/listconews/sehk/2018/0515/ltn20180515143_c.pdf'),
]
rows=[]
for name,url in sources:
 suffix='.pdf' if '.pdf' in url else '.html'; p=HERE/'sources'/(name+suffix)
 if not p.exists():
  r=requests.get(url,timeout=45);r.raise_for_status();p.write_bytes(r.content)
 if suffix=='.html':
  soup=BeautifulSoup(p.read_bytes(),'html.parser')
  for n in soup(['script','style']):n.decompose()
  (p.with_suffix('.txt')).write_text(soup.get_text('\n',strip=True))
 rows.append({'id':name,'url':url,'path':str(p),'sha256':sha(p),'captured_at':datetime.now(timezone.utc).isoformat()})
for file in ['faber.pdf','faber_faq.html','QuantConnect__Tutorials/LICENSE','QuantConnect__Tutorials/04 Strategy Library/13 Asset Class Momentum/02 Method.html','QuantConnect__Tutorials/04 Strategy Library/13 Asset Class Momentum/03 Algorithm.html']:
 p=R/'source_strategy_rd_20261106_v1/sources'/file
 rows.append({'id':file,'path':str(p),'sha256':sha(p),'upstream_commit':'4a341890296f7e79e095508f06170c72ccaa629c' if 'QuantConnect' in file else None})
save(HERE/'source_manifest.json',rows)
print('captured',len(rows))
