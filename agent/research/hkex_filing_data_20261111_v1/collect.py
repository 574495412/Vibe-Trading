"""Archive admitted public search metadata through the local native loader."""
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'agent'))
from backtest.loaders.hkex_filings import HKEXFilingsClient

HERE = Path(__file__).resolve().parent


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    protocol = json.loads((HERE / 'protocol.json').read_text())
    out = HERE / 'runtime/collection_v1'; out.mkdir(parents=True, exist_ok=False)
    native = ROOT / 'agent/backtest/loaders/hkex_filings.py'
    archive = out / 'hkex_filings.py'; archive.write_bytes(native.read_bytes())
    summary = {'protocol_sha256': sha(HERE / 'protocol.json'), 'loader_sha256': sha(native),
               'loader_archive': str(archive), 'started_at': datetime.now(timezone.utc).isoformat(),
               'windows': [], 'status': 'collecting', 'historical_vintage_certified': False,
               'historical_revision_clocks_certified': False, 'factor_returns_computed': False}
    client = HKEXFilingsClient(interval_seconds=1.)
    try:
        for symbol in protocol['members']:
            identity = client.identity(symbol, out / symbol / 'identity')
            for year in range(2018, 2027):
                start = date(year, 1, 1)
                end = date(year, 12, 31) if year < 2026 else date(2026, 9, 30)
                target = out / symbol / str(year)
                rows = client.window(identity, start, end, target)
                entry = {'symbol': symbol, 'year': year, 'start': str(start), 'end': str(end),
                         'records': len(rows), 'manifest': str(target / 'manifest.json'),
                         'manifest_sha256': sha(target / 'manifest.json'),
                         'records_path': str(target / 'records.json'),
                         'records_sha256': sha(target / 'records.json')}
                summary['windows'].append(entry)
                save(out / 'collection.json', summary)
                print(symbol, year, len(rows), 'complete', flush=True)
        summary.update(status='complete_current_search_metadata', windows_complete=len(summary['windows']),
                       records=sum(x['records'] for x in summary['windows']))
    except Exception as exc:
        summary.update(status='incomplete', error_type=type(exc).__name__, reason=str(exc)[:300])
        raise
    finally:
        summary['finished_at'] = datetime.now(timezone.utc).isoformat()
        save(out / 'collection.json', summary)
        client.close()
    save(HERE / 'collection_summary.json', summary)


if __name__ == '__main__':
    main()
