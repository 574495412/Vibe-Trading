import requests,json,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
p=Path(__file__).resolve().parent
repos=json.loads((p/'remote_inventory.json').read_text())
files={
'alpacahq/Momentum-Trading-Example':['README.md','algo.py','requirements.txt'],
'alpacahq/example-hftish':['README.md','tick_taker.py','Pipfile'],
'microsoft/qlib':['LICENSE','qlib/contrib/data/loader.py','qlib/data/ops.py'],
'PacktPublishing/Machine-Learning-for-Algorithmic-Trading-Second-Edition_Original':['LICENSE','09_time_series_models/README.md','09_time_series_models/06_statistical_arbitrage_with_cointegrated_pairs.ipynb','09_time_series_models/07_pairs_trading_backtest.ipynb','10_bayesian_machine_learning/04_rolling_regression.ipynb','24_alpha_factor_library/03_101_formulaic_alphas.ipynb'],
'HKUDS/Vibe-Trading':['pyproject.toml','agent/src/factors/zoo/qlib158/ma20.py','agent/src/skills/factor-research/SKILL.md','agent/src/skills/strategy-dev-manager/SKILL.md']}
jobs=[(r['repo'],r['sha'],f) for r in repos for f in files[r['repo']]]
jobs += [('microsoft/qlib','d5379c520f66a39953bad76234a7019a72796fd0',f) for f in ['LICENSE','qlib/contrib/data/loader.py','qlib/data/ops.py','qlib/data/_libs/rolling.pyx']]
def fetch(job):
 repo,commit,file=job;u=f'https://raw.githubusercontent.com/{repo}/{commit}/{file}'
 target=p/'runtime'/'sources'/repo.replace('/','__')/commit/file
 if target.exists():
  content=target.read_bytes(); return {'repo':repo,'commit':commit,'file':file,'url':u,'status':200,'path':str(target),'sha256':hashlib.sha256(content).hexdigest()}
 try:
  res=requests.get(u,timeout=20)
 except requests.RequestException as exc:
  return {'repo':repo,'commit':commit,'file':file,'url':u,'status':'fetch_failed','error':str(exc)}
 row={'repo':repo,'commit':commit,'file':file,'url':u,'status':res.status_code}
 if res.ok:
  target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(res.content)
  row.update(path=str(target),sha256=hashlib.sha256(res.content).hexdigest())
 return row
rows=list(ThreadPoolExecutor(10).map(fetch,jobs));(p/'source_manifest.json').write_text(json.dumps(rows,indent=2)+'\n')
print(json.dumps([{k:v for k,v in x.items() if k in ['repo','file','commit','status']} for x in rows],indent=2))
