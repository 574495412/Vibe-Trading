"""Pinned GitHub source package for candidate-data lineage; never execute it."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
import io
import json
import zipfile
import requests

HERE=Path(__file__).resolve().parent
COMMIT='ff536718ed12efa736b751e66cc8067d4a0d6de8'
NAMES={'README.md','fetch_prices.py','fetch_delisted_tiingo.py','compute_adjusted.py',
       'bridge_membership.py','build_universe.py','series_carves.csv','series_end.csv',
       'series_start.csv','series_splices.csv','tiingo_aliases.csv','price_patches.csv',
       'corporate_action_overrides.csv','dividend_rescale.csv','spinoffs.csv',
       'perma_ids.csv','quarantine_tickers.txt','verified_recoveries.txt'}


def read(p):return json.loads(Path(p).read_text())
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    return h.hexdigest()
def save(p,data):
    with Path(p).open('x') as f:json.dump(data,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n')


def run():
    url=f'https://codeload.github.com/Johnbrick123/sp500-data/zip/{COMMIT}'
    save(HERE/'source_capture_plan.json',{'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'url':url,'commit':COMMIT,'whitelist':sorted(NAMES),'external_code_execution':False,
        'code_sha256':sha(Path(__file__)),'maximum_download_bytes':100_000_000})
    response=requests.get(url,timeout=(15,90));response.raise_for_status();data=response.content
    if len(data)>100_000_000:raise ValueError('Package unexpectedly large')
    archive=HERE/'github_source.zip'
    with archive.open('xb') as f:f.write(data)
    folder=HERE/'github_source';folder.mkdir(exist_ok=False);records={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        prefix=f'sp500-data-{COMMIT}/'
        for name in sorted(NAMES):
            member=prefix+name
            if member not in z.namelist():raise ValueError('Whitelisted source missing: '+name)
            info=z.getinfo(member)
            if info.file_size>20_000_000:raise ValueError('Source file unexpectedly large')
            path=folder/(name+'.txt' if name.endswith('.py') else name)
            with path.open('xb') as f:f.write(z.read(member))
            records[name]={'path':str(path),'sha256':sha(path),'bytes':path.stat().st_size}
    save(HERE/'source_capture.json',{'captured_at_utc':datetime.now(timezone.utc).isoformat(),
        'url':url,'http_status':response.status_code,'archive_sha256':sha(archive),'bytes':len(data),
        'files':records,'external_code_executed':False,'release_built_from_this_commit_verified':False,
        'license':'No license file in pinned root tree; data rights and reuse permission not inferred from public access.',
        'orders_enabled':False})
    print({'package_bytes':len(data),'source_files':len(records),'commit':COMMIT})


if __name__=='__main__':run()
