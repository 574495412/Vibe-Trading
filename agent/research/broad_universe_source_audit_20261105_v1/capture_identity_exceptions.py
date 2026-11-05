"""Capture primary evidence for specific identity/action exceptions, without prices."""
from datetime import datetime, timezone
from pathlib import Path
import time
import requests
from .identity_leads import HERE, read, save, sha

DOCUMENTS = {
    'PARA_current_issuer': 'https://www.sec.gov/Archives/edgar/data/1826011/000143774926034210/para20261030_8k.htm',
    'ABC_COR_rename': 'https://www.sec.gov/Archives/edgar/data/1140859/000110465923096698/tm2324358d1_8k.htm',
    'FLT_CPAY_rename': 'https://www.sec.gov/Archives/edgar/data/1175454/000162828024010593/flt-20240307.htm',
    'PKI_RVTY_rename': 'https://www.sec.gov/Archives/edgar/data/31791/000115752323000815/a53397725ex99_1.htm',
    'GE_GEHC_spin_announcement': 'https://www.sec.gov/Archives/edgar/data/40545/000119312522295436/d416221dex991.htm',
    'GEHC_spin_information': 'https://www.sec.gov/Archives/edgar/data/1932393/000119312522301053/d432941dex991.htm',
}


def run():
    plan_path = HERE / 'identity_exception_capture_plan.json'
    if not plan_path.exists():
        save(plan_path, {'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'documents': DOCUMENTS, 'code_sha256': sha(Path(__file__)), 'returns_loaded': False})
    plan = read(plan_path)
    if plan['documents'] != DOCUMENTS or plan['code_sha256'] != sha(Path(__file__)):
        raise ValueError('Capture plan changed')
    folder = HERE / 'identity_exception_sources'; folder.mkdir(exist_ok=True)
    receipts = {}
    for name, url in DOCUMENTS.items():
        path = folder / (name + '.html'); receipt_path = folder / (name + '.receipt.json')
        if receipt_path.exists():
            receipt = read(receipt_path)
            if receipt['url'] != url or sha(path) != receipt['sha256']:
                raise ValueError('Saved identity evidence changed')
        else:
            time.sleep(.4)
            response = requests.get(url, headers={'User-Agent': 'Vibe-Trading public research research@example.com'}, timeout=(15, 60))
            with path.open('xb') as f: f.write(response.content)
            receipt = {'url': url, 'http_status': response.status_code, 'sha256': sha(path),
                'captured_at_utc': datetime.now(timezone.utc).isoformat(), 'bytes': path.stat().st_size}
            save(receipt_path, receipt)
        receipts[name] = receipt
    save(HERE / 'identity_exception_capture.json', {'sources': receipts,
        'plan_sha256': sha(plan_path), 'orders_enabled': False})
    print({name: r['http_status'] for name, r in receipts.items()})


if __name__ == '__main__': run()
