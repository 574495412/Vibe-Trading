"""Freeze EG source/math/causal native integration before actual accounts."""
import ast
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, save, sha
from source_reference import source_weights, independent_window, independent_reference
from src.quantlib.online_allocation import exponentiated_gradient
from backtest.loaders.hrp_inputs import load_hrp_history
from backtest.loaders.online_allocation_inputs import monthly_price_relative_window, funded_reference_weights
from backtest.runner import _load_module_from_file, _validate_signal_engine_class


def main():
    assert not (HERE / 'runtime/accounts_v1').exists() and not (HERE / 'implementation_freeze.json').exists()
    assert '50 passed' in (HERE / 'tests_preflight.log').read_text()
    receipts = read(HERE / 'source_receipts.json')
    assert len(receipts) == 5 and sum(row.get('new_HTTP', False) for row in receipts) == 1
    for receipt in receipts:
        assert sha(receipt['path']) == receipt['sha256']
    docs = read(HERE / 'native_document_readback.json')
    assert len(docs) == 8 and all(row['status'] == 'ok' and not row['truncated'] for row in docs)
    previous = HERE.parent / 'pamr_allocation_native_20261116_v1'
    cache = {}
    manifest = read(previous / 'evidence_manifest.json')
    for path, expected in manifest['files'].items():
        stat = Path(path).stat()
        key = (stat.st_dev, stat.st_ino)
        if key not in cache:
            cache[key] = sha(path)
        assert cache[key] == expected, path
    for name, path in [('online_allocation.py', ROOT / 'agent/src/quantlib/online_allocation.py'),
                       ('online_allocation_inputs.py', ROOT / 'agent/backtest/loaders/online_allocation_inputs.py')]:
        archived = [path for path in (previous / 'owner_sources').iterdir() if path.name.split('_', 1)[-1] == name]
        assert len(archived) == 1
        before, after = ast.parse(archived[0].read_text()), ast.parse(path.read_text())
        assert ast.dump(before) == ast.dump(ast.Module(body=after.body[:len(before.body)], type_ignores=[]))
    errors = []
    for n in [2, 3, 10]:
        for seed in range(4):
            rng = np.random.default_rng(seed)
            prices = pd.DataFrame(np.exp(rng.normal(0, .03, (2, n))) * 100,
                                  columns=[f'S{i}' for i in range(n)])
            b = pd.Series(rng.dirichlet(np.ones(n)), index=prices.columns)
            for eta in [.0, .05]:
                native, _ = exponentiated_gradient(prices.iloc[-1] / prices.iloc[0], b, eta=eta)
                reference = source_weights(prices, b, eta)
                error = float((native - reference).abs().max())
                assert error < 1e-10
                errors.append(error)
    prep = read(HERE / 'runtime/inputs_recent/prepared.json')
    assert prep['protocol_sha256'] == sha(HERE / 'protocol.json')
    for path, expected in prep['source_and_input_hashes'].items():
        assert sha(path) == expected, path
    us = prep['markets']['US']
    price, events = load_hrp_history(us['hrp_price_path'], us['hrp_price_sha256'],
                                    us['hrp_event_path'], us['hrp_event_sha256'])
    names, checks = sorted(price.columns)[:10], []
    for day in ['2023-03-31', '2024-11-29', '2026-08-31']:
        window = monthly_price_relative_window(price, events, names, as_of=day)
        pd.testing.assert_frame_equal(window, independent_window(price, events, names, day), check_exact=True)
        changed = price.copy()
        changed.loc[changed.index > day] *= 17
        later = events.copy()
        later.loc[later.index > day] = True
        pd.testing.assert_frame_equal(window, monthly_price_relative_window(changed, later, names, as_of=day), check_exact=True)
        pd.testing.assert_frame_equal(window, monthly_price_relative_window(price.loc[:day], events.loc[:day], names, as_of=day), check_exact=True)
        held = {name: float(i) for i, name in enumerate(names)}
        opens = {name: float(price.at[pd.Timestamp(day), name]) for name in names}
        b = funded_reference_weights(names, {s: dict(size=q) for s, q in held.items()}, opens)
        np.testing.assert_allclose(b, independent_reference(names, held, opens), atol=1e-14, rtol=0)
        checks.append(dict(decision=day, actual_past_closes=len(window),
                           independent_window_future_and_truncation_exact=True))
    for name in ['signal_engine.py', 'run_native.py', 'evaluate.py', 'target_audit.py']:
        ast.parse((HERE / name).read_text())
    module = _load_module_from_file(HERE / 'signal_engine.py', 'eg_preflight_engine')
    _validate_signal_engine_class(module.SignalEngine)
    files = [ROOT / name for name in ['agent/src/quantlib/online_allocation.py', 'agent/src/quantlib/online_allocation.md',
        'agent/backtest/loaders/online_allocation_inputs.py', 'agent/backtest/loaders/hrp_inputs.py',
        'agent/backtest/engines/base.py', 'agent/backtest/engines/us_cash_account.py',
        'agent/tests/test_eg_allocation.py', 'agent/tests/test_pamr_allocation.py', 'agent/tests/quantlib/test_online_allocation.py',
        'agent/tests/test_online_allocation_inputs.py', 'agent/src/skills/strategy-dev-manager/SKILL.md']]
    files += list(HERE.glob('*.py')) + [HERE / name for name in ['protocol.json', 'source_metadata.json']]
    hashes = {str(path): sha(path) for path in files}
    for i, path in enumerate(files):
        target = HERE / 'owner_sources' / f'{i:02}_{path.name}'
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(path.read_bytes())
    save(HERE / 'implementation_freeze.json', dict(frozen_at=datetime.now(timezone.utc).isoformat(),
        owner_hashes=hashes, new_financial_outcomes_observed=False,
        source_implementation_read_before_accounts=True, source_paper_fulltext_unread=True,
        prior_PAMR_native_module_AST_prefixes_exact=True,
        prior_PAMR_internal_files_exact=len(manifest['files'])))
    save(HERE / 'test_receipt.json', dict(passed=50, log_sha256=sha(HERE / 'tests_preflight.log'),
         source_hashes={str(path): sha(path) for path in files[:10]}, before_actual_accounts=True))
    save(HERE / 'preflight_results.json', dict(source_math_comparisons=len(errors),
        max_weight_error=max(errors), native_DocReader_source_calls=len(docs),
        input_checks=checks, AST_native_validator_passed=True,
        prior_PAMR_AST_prefixes_and_internal_files_exact=True,
        new_FA=0, new_accounts=0, new_benches=0))
    print('PREFLIGHT_EG', len(errors), max(errors), checks, flush=True)


if __name__ == '__main__':
    main()
