"""Source math and input causality before any new economic outcome."""
import ast
from pathlib import Path
import numpy as np
import pandas as pd
from common import HERE, ROOT, read, sha, save
from source_reference import source_weights, independent_window, reference_moments
from src.quantlib.portfolio import compounded_sample_moments, long_only_frontier
from backtest.loaders.hrp_inputs import load_hrp_history, hrp_price_window
from backtest.runner import _load_module_from_file, _validate_signal_engine_class


def main():
    assert not (HERE/'runtime/accounts_v1').exists()
    captures = read(HERE/'source_receipts.json')
    successful = [r for r in captures if r.get('status') == 200]
    assert len(successful) == 6 and len(captures) == 7
    assert '404' in str(captures[-1])
    for r in successful:
        assert sha(r['path']) == r['sha256']
    completion = read(HERE/'source_completion.json')
    for key in ['additional_capture', 'reused_license']:
        r = completion[key]
        assert r['status'] == 200 and sha(r['path']) == r['sha256']
    documents = read(HERE/'native_document_readback.json')
    assert documents and all(d['status']=='ok' and not d['truncated'] for d in documents)
    errors = []; moment_errors = []
    for n in [2, 3, 10]:
        for seed in range(4):
            rng = np.random.default_rng(seed)
            frame = pd.DataFrame(rng.normal(.0005, .01, (252, n)), columns=[f'S{i}' for i in range(n)])
            mu, cov = compounded_sample_moments(frame)
            rm, rc = reference_moments(frame)
            moment_errors.append(max(float((mu-rm).abs().max()), float((cov-rc).abs().max().max())))
            for objective in ['max_sharpe', 'min_volatility']:
                if objective == 'max_sharpe' and mu.max() <= 0:
                    raise AssertionError('Synthetic comparison needs positive excess mean')
                a, diagnostic = long_only_frontier(cov, mu, objective=objective)
                b = source_weights(frame, objective)
                error = float((a-b).abs().max())
                assert error < 1e-12 and diagnostic['kkt_relative_error'] < 1e-9
                errors.append(error)
    prep = read(HERE/'runtime/inputs_recent/prepared.json')
    assert sha(HERE/'protocol.json') == prep['protocol_sha256']
    for p, h in prep['source_and_input_hashes'].items():
        assert sha(p) == h, p
    us = prep['markets']['US']
    price, events = load_hrp_history(us['hrp_price_path'], us['hrp_price_sha256'], us['hrp_event_path'], us['hrp_event_sha256'])
    names = sorted(price.columns)[:10]; checks = []
    for day in ['2023-03-31', '2024-11-29', '2026-08-31']:
        window = hrp_price_window(price, events, names, as_of=day)
        pd.testing.assert_frame_equal(window, independent_window(price, events, names, day), check_exact=True)
        changed = price.copy(); changed.loc[changed.index > day] *= 7.
        later = events.copy(); later.loc[later.index > day] = True
        pd.testing.assert_frame_equal(window, hrp_price_window(changed, later, names, as_of=day), check_exact=True)
        pd.testing.assert_frame_equal(window, hrp_price_window(price.loc[:day], events.loc[:day], names, as_of=day), check_exact=True)
        checks.append(dict(day=day, observations=len(window), native_scalar_future_prefix_exact=True))
    for name in ['run_native.py', 'evaluate.py', 'target_audit.py']:
        ast.parse((HERE/name).read_text())
    module = _load_module_from_file(HERE/'signal_engine.py', 'frontier_preflight_engine')
    _validate_signal_engine_class(module.SignalEngine)
    files = [ROOT/p for p in ['agent/src/quantlib/portfolio.py', 'agent/src/quantlib/efficient_frontier.md',
        'agent/backtest/loaders/hrp_inputs.py', 'agent/backtest/engines/base.py',
        'agent/backtest/engines/us_cash_account.py', 'agent/tests/quantlib/test_frontier.py',
        'agent/src/skills/strategy-dev-manager/SKILL.md']]
    files += list(HERE.glob('*.py')) + [HERE/'protocol.json', HERE/'source_metadata.json']
    hashes = {str(p): sha(p) for p in files}
    for i, p in enumerate(files):
        target = HERE/'owner_sources'/f'{i:02}_{p.name}'
        target.parent.mkdir(exist_ok=True); target.write_bytes(p.read_bytes())
    save(HERE/'implementation_freeze.json', dict(owner_hashes=hashes, new_financial_outcomes_observed=False))
    save(HERE/'preflight_results.json', dict(source_method_comparisons=len(errors), max_weight_error=max(errors),
        max_moment_error=max(moment_errors), native_DocReader_calls=len(documents), captured_source200=len(successful)+1,
        preserved404=1, reused_MIT_license=True, input_checks=checks, AST_native_validator_passed=True,
        new_FA=0, new_accounts=0, new_benches=0))
    print('PREFLIGHT', len(errors), max(errors), checks, flush=True)


if __name__ == '__main__':
    main()
