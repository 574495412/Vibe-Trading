"""Freeze and capture only official linked USMPD source bytes; no return selection."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import hashlib
import json
import zipfile
import io
from bs4 import BeautifulSoup
from backtest.loaders._http import throttled_get

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PAGE = 'https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/'
def sha(b): return hashlib.sha256(b).hexdigest()
def save(n, v): (HERE/n).write_text(json.dumps(v, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
def main():
    assert not (HERE/'protocol.json').exists()
    save('protocol.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(), stage='before source download or new numerical signals', question='Can official high-frequency policy communication inputs support a causal local native historical event contract?', source=PAGE, measurement='Market-implied intrawindow rate changes, not survey CPI consensus, textual sentiment, or a pre-event forecast', account_contract='Original fixed2022US495/USD10000/2023Apr3-2026Sep30/unlevered whole cash/no cash dividends/original standard and all2x costs', admission=['Exact source bytes and source version', 'Exact instrument, units and event-window endpoints', 'No availability before completed event window plus declared processing delay', 'No current full-sample PCA transformed surprises as historical inputs', 'No current capture clock relabelled as historical dissemination', 'Missing observations remain unknown; source coverage distinct from zero'], source_scope='Latest official vintage; historical first-seen and vintage revision continuity uncertified', predeclared_downloads=['linked USMPD.xlsx', 'linked monetary-policy-surprises.zip'], no_automatic_code_execution=True, new_factor_analysis_calls=0, new_accounts=0, new_benches=0, CAGR=None, max_drawdown=None, goal_complete=False, orders=0, services_changed=False, owner_hashes={str(ROOT/p):sha((ROOT/p).read_bytes()) for p in ['agent/src/skills/macro-analysis/SKILL.md','agent/src/skills/event-driven/SKILL.md','agent/backtest/loaders/historical_events.py','agent/backtest/loaders/_http.py']}))
    out=HERE/'runtime/reference';out.mkdir(parents=True, exist_ok=False)
    receipts=[]
    def capture(url, name, limit):
        started=datetime.now(timezone.utc).isoformat()
        response=throttled_get(url, host_key='frbsf.org', min_interval=1., timeout=45, stream=True)
        chunks=[]; size=0
        for chunk in response.iter_content(65536):
            size+=len(chunk)
            if size>limit: raise ValueError('Source size cap exceeded')
            chunks.append(chunk)
        body=b''.join(chunks); path=out/name
        path.write_bytes(body)
        record=dict(url=url, final_url=response.url, status=response.status_code, content_type=response.headers.get('Content-Type'), started_at=started, captured_at=datetime.now(timezone.utc).isoformat(),path=str(path),bytes=len(body),sha256=sha(body))
        receipts.append(record);save('source_receipts.json',receipts)
        assert response.status_code==200,record
        return body
    page=capture(PAGE,'page.html',2*1024*1024)
    soup=BeautifulSoup(page,'html.parser')
    selected={}
    for a in soup.find_all('a',href=True):
        url=urljoin(PAGE,a['href']);path=urlsplit(url).path
        for name in ['USMPD.xlsx','monetary-policy-surprises.zip']:
            if path.endswith('/'+name):
                assert urlsplit(url).netloc=='www.frbsf.org'
                selected[name]=url
    assert len(selected)==2,selected
    save('source_links.json',selected)
    for name,url in selected.items():
        body=capture(url,name,5*1024*1024)
        assert zipfile.is_zipfile(io.BytesIO(body)),name
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            entries=[dict(name=x.filename,bytes=x.file_size,compressed=x.compress_size)for x in archive.infolist()]
            save(name+'.entries.json',entries)
            if name.endswith('.zip'):
                assert sum(x.file_size for x in archive.infolist())<10*1024*1024
                for info in archive.infolist():
                    if info.is_dir():continue
                    assert not info.filename.startswith('/') and '..' not in Path(info.filename).parts
                    target=out/'surprise_archive'/info.filename;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(info))
    print('OFFICIAL_SOURCE_CAPTURED',len(receipts),flush=True)
if __name__=='__main__':main()
