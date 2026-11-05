"""Incremental data-only capture; reuse immutable prior publisher receipts."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from types import FunctionType
from .register import HERE, PRIOR, read, save, sha
from ..broad_cash_combinations_20261105_v1 import capture_dividends as base


def run():
    folder = HERE / 'nasdaq_capture'; folder.mkdir(exist_ok=False)
    links = {}
    for source in (PRIOR / 'nasdaq_capture').glob('*.json'):
        if source.name in ['plan.json', 'summary.json']:
            continue
        (folder / source.name).symlink_to(source.resolve())
        links[str(folder / source.name)] = {'target': str(source.resolve()), 'sha256': sha(source)}
    web = HERE / 'stockanalysis_web'; web.mkdir(exist_ok=False)
    for source in (PRIOR / 'stockanalysis_web').glob('*.json'):
        (web / source.name).symlink_to(source.resolve())
    req = read(HERE / 'execution_requirements.json')
    symbols = sorted(set(req['new_symbols_vs_cash_screen']) | {v for k, v in base.ALIASES.items() if k in req['new_symbols_vs_cash_screen']})
    jobs = [(s, endpoint, 'stocks') for s in symbols for endpoint in ['info', 'dividends'] if not (folder / (s + '_' + endpoint + '.receipt.json')).exists()]
    save(folder / 'plan.json', {'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
        'jobs': jobs, 'linked_prior_files': links, 'requirements_sha256': sha(HERE / 'execution_requirements.json'),
        'capture_code_sha256': sha(base.__file__), 'external_code_executed': False, 'orders_enabled': False})
    namespace = base.capture.__globals__.copy(); namespace['HERE'] = HERE
    capture = FunctionType(base.capture.__code__, namespace)
    results = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for task in as_completed([executor.submit(capture, job) for job in jobs]):
            results.append(task.result())
            if len(results) % 100 == 0:
                print({'completed': len(results), 'total': len(jobs)}, flush=True)
    save(folder / 'summary.json', {'responses': sorted(results, key=lambda r: (r['symbol'], r['endpoint'])),
        'new_response_count': len(results), 'previous_sources_linked_not_modified': len(links), 'orders_enabled': False})
    print({'new_responses': len(results), 'http200': sum(x.get('status') == 200 for x in results)})


if __name__ == '__main__':
    run()
