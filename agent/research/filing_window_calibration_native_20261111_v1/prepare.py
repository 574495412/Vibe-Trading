"""Rebuild the fixed reference with Registry factors and current native inputs."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml
from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / 'agent'))
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    out = HERE / 'runtime/inputs_v1'
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json')
    save(out / 'protocol.json', protocol)
    old = HERE.parent / 'topk_dropout_native_20261106_v1'
    original = old / 'runtime/acceleration_filing_v1'
    (old_row,) = [r for r in read(original / 'accounts.json') if r['cost'] == 'standard' and r['claim'] == 'gross']
    old_run = Path(old_row['run_dir'])
    old_cfg = read(old_run / 'config.json')
    old_prov = read(old_run / 'research_provenance.json')
    hashes = {}
    for name, key in [('config.json', 'config_sha256'), ('data_bridge.yaml', 'bridge_sha256')]:
        assert sha(old_run / name) == old_prov[key]
        hashes[str(old_run / name)] = sha(old_run / name)
    old_inputs = read(original / 'prepared.json')
    for path, digest in old_inputs['factor_inputs'].items():
        assert sha(path) == digest, path
        hashes[path] = digest
    current = HERE.parent / 'social_multifactor_rd_20261110_v1/runtime/inputs_v5'
    current_prep = read(current / 'prepared.json')
    prepared = current_prep['markets']['US']
    hashes[str(current / 'prepared.json')] = sha(current / 'prepared.json')
    for path, digest in {**current_prep['source_and_input_hashes'], **prepared['input_hashes']}.items():
        assert sha(path) == digest, path
        hashes[path] = digest
    assert sha(prepared['base_config']) == prepared['base_config_sha256'] and sha(prepared['bridge']) == prepared['bridge_sha256']
    cfg = read(prepared['base_config'])
    hashes[prepared['base_config']] = sha(prepared['base_config'])
    raw = {s['symbol']: pd.read_csv(s['path'], index_col=0, parse_dates=True)[['open', 'high', 'low', 'close', 'volume']]
           for s in yaml.safe_load(Path(prepared['bridge']).read_text())['sources']}
    # Price and financial-contract parity are checked before new account runs.
    max_price_error, quote_cells = 0., 0
    for source in yaml.safe_load((old_run / 'data_bridge.yaml').read_text())['sources']:
        symbol = source['symbol']
        frame = pd.read_csv(source['path'], index_col=0, parse_dates=True)
        for field in ['open', 'high', 'low', 'close']:
            current_values = raw[symbol][field].reindex(frame.index)
            assert current_values.isna().equals(frame[field].isna()), (symbol, field)
            max_price_error = max(max_price_error, float((current_values - frame[field]).abs().max()))
            quote_cells += int(frame[field].notna().sum())
    assert max_price_error < 1e-9
    allowed_differences = {'codes', 'rebalance_mask', 'artifact_id', 'bench_type', 'us_unknown_cash_claim_value', 'us_corporate_actions'}
    assert all(old_cfg.get(k) == cfg.get(k) for k in (set(cfg) | set(old_cfg)) - allowed_differences)
    changes = []
    for symbol in ['WBA.US', 'AMCR.US']:
        changes.append({'symbol': symbol, 'previous': [e for e in old_cfg['us_corporate_actions'] if e['symbol'] == symbol and e['kind'] != 'dividend'],
                        'current': [e for e in cfg['us_corporate_actions'] if e['symbol'] == symbol and e['kind'] != 'dividend']})
    unrelated_old = [e for e in old_cfg['us_corporate_actions'] if e['symbol'] not in {'WBA.US', 'AMCR.US'}]
    unrelated_current = [e for e in cfg['us_corporate_actions'] if e['symbol'] not in {'WBA.US', 'AMCR.US', 'SPY.US'}]
    assert unrelated_old == unrelated_current
    source_folder = HERE.parent / 'high52_momentum_native_20261106_v1/inputs/US'
    close = pd.read_csv(source_folder / 'total_return.csv', index_col=0, parse_dates=True)
    reference = pd.read_csv(source_folder / 'factors/MOM.csv', index_col=0, parse_dates=True)
    returns = pd.read_csv(source_folder / 'factors/returns.csv', index_col=0, parse_dates=True)
    combined_meta = read(original / 'candidate_inputs.json')['acceleration_filing']
    for path, digest in combined_meta['extra_input_hashes'].items():
        assert sha(path) == digest, path
        hashes[path] = digest
    (spy_path,) = [Path(p) for p in combined_meta['extra_input_hashes'] if p.endswith('/inputs/SPY.US.csv')]
    spy = pd.read_csv(spy_path, index_col=0, parse_dates=True).total_return
    manifest = read(original / 'filing_event_manifest.json')
    calendar = xcals.get_calendar('XNYS')
    event_checks = 0
    for symbol, events in manifest.items():
        for e in events:
            cutoff = calendar.session_close(e['decision'])
            known, ended = pd.Timestamp(e['known_at']), pd.Timestamp(e['window_close_utc'])
            assert cutoff - pd.Timedelta(days=90) <= known <= ended <= cutoff
            sessions = pd.DatetimeIndex(pd.to_datetime(e['sessions']))
            assert len(sessions) == 4 and sessions.is_unique and sessions.is_monotonic_increasing
            assert calendar.session_close(sessions[-1]) == ended
            event_checks += 1
    spec = importlib.util.spec_from_file_location('original_filing_endpoints', old / 'filing_response.py')
    endpoints = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(endpoints)
    registry = Registry()

    def build(prices, benchmark, event_manifest):
        momentum = registry.compute('core_momentum_252_21', {'close': prices, 'cash_dividend': prices * 0, 'split_ratio': prices * 0 + 1}).reindex_like(reference).where(reference.notna())
        acceleration = registry.compute('core_momentum_acceleration_231_21', {'close': prices}).reindex_like(reference).where(reference.notna())
        filing = registry.compute('core_filing_response_excess_return', endpoints.window_panels(prices, benchmark, reference, event_manifest))
        ranks = {n: f.rank(axis=1, pct=True) for n, f in {'momentum': momentum, 'acceleration': acceleration, 'filing': filing}.items()}
        price = (2 * ranks['momentum'] + ranks['acceleration']) / 3
        filing_blend = combine_factors({'momentum': ranks['momentum'], 'filing': ranks['filing']}, method='equal', standardize=False).composite
        combined = combine_factors({'price': price, 'filing': ranks['filing']}, method='equal', standardize=False).composite
        pd.testing.assert_frame_equal(combined.where(filing.isna()), price.where(filing.isna()))
        return {'momentum': ranks['momentum'], 'acceleration': price, 'filing': filing_blend, 'combined': combined}, {'core_momentum_252_21': momentum, 'core_momentum_acceleration_231_21': acceleration, 'core_filing_response_excess_return': filing}

    scores, components = build(close, spy, manifest)
    np.testing.assert_allclose(components['core_momentum_252_21'], reference, rtol=0, atol=1e-10, equal_nan=True)
    archived = {'acceleration': (old / 'runtime/aggressive_round_v1', 'acceleration_overlay'),
                'filing': (old / 'runtime/factor_round_7_lineage', 'filing_overlay'), 'combined': (original, 'acceleration_filing')}
    reconciled = {}
    for policy, (folder, mode) in archived.items():
        meta = read(folder / 'candidate_inputs.json')[mode]
        assert sha(meta['score_file']) == meta['score_sha256']
        expected = pd.read_csv(meta['score_file'], index_col=0, parse_dates=True, float_precision='round_trip')
        pd.testing.assert_frame_equal(scores[policy], expected)
        reconciled[policy] = {'file': meta['score_file'], 'sha256': meta['score_sha256'], 'exact_scores_equal': True}
        hashes[meta['score_file']] = meta['score_sha256']
    from event_inputs import build_post_manifest
    post_manifest, post_hashes, post_totals = build_post_manifest(reference, out / 'post_event_manifest.json')
    hashes.update(post_hashes)
    hashes[str(out / 'post_event_manifest.json')] = sha(out / 'post_event_manifest.json')
    post_scores, post_components = build(close, spy, post_manifest)
    legacy_scores, legacy_components = scores, components
    def variants(prices, benchmark):
        legacy, comp = build(prices, benchmark, manifest)
        post, post_comp = build(prices, benchmark, post_manifest)
        return ({'legacy_combined': legacy['combined'], 'post_combined': post['combined'], 'acceleration': legacy['acceleration']},
                {'momentum': comp['core_momentum_252_21'], 'acceleration_factor': comp['core_momentum_acceleration_231_21'], 'legacy_filing': comp['core_filing_response_excess_return'], 'post_filing': post_comp['core_filing_response_excess_return']})
    scores, components = variants(close, spy)
    from collections import Counter
    old_distribution = Counter()
    for symbol, events in manifest.items():
        for event in events:
            known = pd.Timestamp(event['known_at'])
            clocks = [calendar.session_close(day) for day in event['sessions']]
            old_distribution[(sum(c < known for c in clocks), sum(c >= known for c in clocks))] += 1
    save(HERE / 'window_contract_audit.json', {
        'legacy_manifest_cells': sum(len(v) for v in manifest.values()),
        'legacy_closes_before_and_at_or_after_known': {str(k): v for k,v in old_distribution.items()},
        'post_manifest': post_totals,
        'legacy_future_leak_claim': False,
        'interpretation': 'Both complete by decision. Legacy surrounds availability; post is four closes after availability, a different signal. SEC acceptance is not the original earnings-announcement timestamp.',
        'same_common_eligibility': True, 'same_prices_labels_and_weights': True})
    modified, modified_spy = close.copy(), spy.copy()
    modified.loc['2025-01-01':] *= 3
    modified_spy.loc['2025-01-01':] *= 2
    alternative, _ = variants(modified, modified_spy)
    for name in scores:
        pd.testing.assert_frame_equal(scores[name].loc[:'2024-12-31'], alternative[name].loc[:'2024-12-31'])
    decisions = reference.index
    executions = list(old_cfg['rebalance_mask'])
    assert len(decisions) == len(executions) == 42
    for d, e in zip(decisions, executions, strict=True):
        assert calendar.next_session(d).strftime('%Y-%m-%d') == e
    assert cfg['start_date'] <= str(decisions[0].date()) < cfg['evaluation_start_date'] == executions[0]
    cutoff = pd.Timestamp('2025-01-01')
    maturities = pd.Series(list(decisions[1:]) + [pd.Timestamp('2026-09-30')], index=decisions)
    splits = {'all': pd.Series(True, index=decisions), 'train': maturities.lt(cutoff), 'replay': pd.Series(decisions >= cutoff, index=decisions)}
    folder = out / 'US'
    folder.mkdir()
    receipts = []
    for split, chosen in splits.items():
        path = folder / 'diagnostics' / split
        path.mkdir(parents=True)
        returns_path = path / 'returns.csv'
        returns.loc[chosen].to_csv(returns_path)
        for name, f in {**components, **scores}.items():
            factor_path = path / (name + '.csv')
            f.where(returns.notna()).loc[chosen].to_csv(factor_path)
            artifact = path / 'artifacts/factor' / name
            result = json.loads(FactorAnalysisTool().execute(factor_csv=str(factor_path), return_csv=str(returns_path), output_dir=str(artifact), n_groups=5))
            if result.get('status') == 'ok':
                consumed = pd.read_csv(factor_path, index_col=0, parse_dates=True)
                outcomes = pd.read_csv(returns_path, index_col=0, parse_dates=True)
                series = pd.read_csv(artifact / 'ic_series.csv', index_col=0, parse_dates=True).iloc[:, 0]
                for date, value in series.items():
                    valid = consumed.loc[date].notna() & outcomes.loc[date].notna()
                    assert abs(value - spearmanr(consumed.loc[date, valid], outcomes.loc[date, valid]).statistic) < 1e-10
            receipts.append({'factor': name, 'split': split, 'label': 'original_monthly', 'result': result,
                             'factor_csv': str(factor_path), 'return_csv': str(returns_path)})
    cfg['rebalance_mask'] = executions
    save(folder / 'base_config.json', cfg)
    fields = [f'score_monthly_{p}' for p in protocol['markets']['US']['policies']] + ['decision_monthly']
    sources = []
    for symbol, frame in raw.items():
        f = frame.copy()
        for policy in protocol['markets']['US']['policies']:
            f[f'score_monthly_{policy}'] = ((1. if symbol == 'SPY.US' else np.nan) if policy == 'benchmark' else scores[policy][symbol].reindex(f.index) if symbol in scores[policy] else np.nan)
        f['decision_monthly'] = f.index.isin(decisions).astype(int)
        path = folder / 'inputs' / (symbol + '.csv')
        path.parent.mkdir(exist_ok=True)
        f.to_csv(path, index_label='date')
        sources.append({'symbol': symbol, 'type': 'csv', 'path': str(path), 'columns': {n: n for n in fields}})
    bridge = folder / 'data_bridge.yaml'
    bridge.write_text(yaml.safe_dump({'sources': sources}))
    info = {'bridge': str(bridge), 'bridge_sha256': sha(bridge), 'base_config': str(folder / 'base_config.json'), 'base_config_sha256': sha(folder / 'base_config.json'),
            'input_hashes': {s['path']: sha(s['path']) for s in sources},
            'calendars': {'monthly': {'decisions': [str(d.date()) for d in decisions], 'executions': executions}}}
    owners = [HERE / 'event_inputs.py', ROOT / 'agent/backtest/loaders/filing_windows.py', Path(__file__), HERE / 'protocol.json', HERE / 'signal_engine.py', old / 'filing_response.py', ROOT / 'agent/src/factors/registry.py', ROOT / 'agent/src/quantlib/combination.py', ROOT / 'agent/src/tools/factor_analysis_tool.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes.update({str(p): sha(p) for p in owners})
    save(out / 'prepared.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'source_and_input_hashes': hashes, 'markets': {'US': info},
                                 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()})
    save(out / 'factor_receipts.json', receipts)
    save(HERE / 'screen_summary.json', {'calls': len(receipts), 'results': receipts, 'original_scores_reconciled': reconciled,
        'event_time_checks': event_checks, 'prefix_causality': True, 'original_price_cells_checked': quote_cells,
        'window_contract_audit': str(HERE / 'window_contract_audit.json'), 'maximum_ohlc_error': max_price_error, 'corporate_action_changes': changes, 'volume_updated': True, 'independent_oos': False})
    print('PREPARED', len(receipts), 'event_clocks', event_checks, 'price_cells', quote_cells, 'score_parity', reconciled, flush=True)


if __name__ == '__main__':
    main()
