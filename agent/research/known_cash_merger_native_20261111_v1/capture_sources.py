"""Read primary public cash-merger sources and native SEC filing indexes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import urlparse
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'agent'))
from backtest.loaders._http import throttled_get
from backtest.loaders import sec_edgar_client as sec


def main():
    out = HERE / 'runtime/sources_v1'; out.mkdir(exist_ok=False)
    urls = {
        'ctlt_8k.html': 'https://www.sec.gov/Archives/edgar/data/1596783/000119312524280922/d902883d8k.htm',
        'ctlt_completion.html': 'https://www.catalent.com/news/novo-holdings-completes-acquisition-of-catalent',
        'ea_8k.html': 'https://www.sec.gov/Archives/edgar/data/712515/000114036126031157/ef20079099_8k.htm',
        'ea_stop.html': 'https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-545',
    }
    receipts = []
    import hashlib
    for name, url in urls.items():
        try:
            is_sec = urlparse(url).hostname == 'www.sec.gov'
            response = throttled_get(url, host_key='sec' if is_sec else 'merger_primary',
                min_interval=max(1., sec._min_interval()) if is_sec else 1.,
                headers={'User-Agent': sec._user_agent()} if is_sec else {}, timeout=30)
            path = out / name; path.write_bytes(response.content)
            receipts.append({'url': url, 'path': str(path), 'status': response.status_code,
                'sha256': hashlib.sha256(response.content).hexdigest(), 'observed_at': datetime.now(timezone.utc).isoformat()})
            print(name, response.status_code, len(response.content), flush=True)
        except Exception as exc:
            receipts.append({'url': url, 'error': type(exc).__name__, 'reason': str(exc)[:160]})
    for cik, accession, name in [('1596783', '0001193125-24-280922', 'ctlt'), ('712515', '0001140361-26-031157', 'ea')]:
        try:
            data = sec.get_submissions(cik); path = out / f'{name}_submissions.json'
            path.write_text(json.dumps(data))
            recent = data['filings']['recent']; matches = []
            for i, acc in enumerate(recent['accessionNumber']):
                if acc == accession: matches.append({k: v[i] for k, v in recent.items() if isinstance(v, list)})
            receipts.append({'cik': cik, 'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                             'matching_filing': matches, 'historical_shards_not_queried': not bool(matches)})
            print(name, 'index match', matches, flush=True)
        except Exception as exc:
            receipts.append({'cik': cik, 'error': type(exc).__name__, 'reason': str(exc)[:160]})
    (HERE / 'sources.json').write_text(json.dumps(receipts, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__': main()
