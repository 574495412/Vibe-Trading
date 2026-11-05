"""Capture official current-issuer leads for documented successor chains."""
from datetime import datetime, timezone
import time
import requests
from .source_package import HERE, read, save, sha


def run():
    official = HERE.parent / 'broad_universe_source_audit_20261105_v1/official_capture/company_tickers.json'
    wanted = {'BLK', 'XOM', 'SKYD', 'ECHO'}
    leads = {r['ticker']: r for r in read(official).values() if r['ticker'] in wanted}
    if set(leads) != wanted:
        raise ValueError('Official successor lead set differs')
    plan = {'created_at_utc': datetime.now(timezone.utc).isoformat(), 'leads': leads,
        'official_mapping_sha256': sha(official), 'code_sha256': sha(__file__),
        'past_issuer_identity_not_inferred_from_current_mapping': True,
        'factor_values_calculated': False, 'orders_enabled': False}
    save(HERE / 'successor_capture_plan.json', plan)
    folder = HERE / 'successor_raw'
    folder.mkdir(exist_ok=False)
    results = []
    for symbol, lead in sorted(leads.items()):
        cik = str(lead['cik_str']).zfill(10)
        issuer_folder = folder / cik
        issuer_folder.mkdir()
        for kind, url in (
            ('submissions', f'https://data.sec.gov/submissions/CIK{cik}.json'),
            ('companyfacts', f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json'),
        ):
            time.sleep(.4)
            response = requests.get(url, headers={'User-Agent': 'Vibe-Trading public research research@example.com'}, timeout=(15, 45))
            path = issuer_folder / (kind + '.json')
            with path.open('xb') as f:
                f.write(response.content)
            parsed_cik = None
            if response.status_code == 200:
                parsed_cik = str(response.json()['cik']).zfill(10)
            receipt = {'symbol_lead': symbol, 'expected_cik': cik, 'response_cik': parsed_cik,
                'url': url, 'http_status': response.status_code, 'file': str(path), 'sha256': sha(path),
                'captured_at_utc': datetime.now(timezone.utc).isoformat(),
                'status': 'CAPTURED_IDENTITY_MATCH' if response.status_code == 200 and parsed_cik == cik else 'FAILED'}
            save(path.with_suffix('.json.receipt.json'), receipt)
            results.append(receipt)
    save(HERE / 'successor_capture.json', {'results': results, 'plan_sha256': sha(HERE / 'successor_capture_plan.json'),
        'financial_history_not_automatically_spliced': True, 'orders_enabled': False})
    print({'captured': sum(r['status'] == 'CAPTURED_IDENTITY_MATCH' for r in results), 'total': len(results)})


if __name__ == '__main__':
    run()
