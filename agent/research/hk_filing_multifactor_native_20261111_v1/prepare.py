"""Admitted HK input preparation, native Registry and factor_analysis only."""
from copy import deepcopy
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import yaml

from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / 'agent'))
from backtest.dividend_features import dividend_holding_labels
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def endpoint_panels(prices, benchmark, decisions, members, windows):
    names = ['close', 'event_stock_start', 'event_benchmark_start', 'event_benchmark_end']
    panels = {name: pd.DataFrame(np.nan, index=decisions, columns=members) for name in names}
    for w in windows:
        day, symbol = pd.Timestamp(w['decision']), w['symbol']
        dates = pd.DatetimeIndex(w['sessions'])
        stock, market = prices[symbol].reindex(dates), benchmark.reindex(dates)
        assert np.isfinite(stock).all() and stock.gt(0).all() and np.isfinite(market).all() and market.gt(0).all()
        for name, value in zip(names, [stock.iloc[-1], stock.iloc[0], market.iloc[0], market.iloc[-1]], strict=True):
            panels[name].at[day, symbol] = value
    return panels


def main():
    protocol = read(HERE / 'protocol.json'); rules = protocol['markets']['HK']
    parser = argparse.ArgumentParser(); parser.add_argument('--batch', required=True)
    args = parser.parse_args()
    out = HERE / 'runtime' / args.batch; out.mkdir(parents=True, exist_ok=False)
    save(out / 'protocol.json', protocol)
    data_owner = HERE.parent / 'hkex_filing_data_20261111_v1'
    admission = read(data_owner / 'admission.json')
    hashes = {}
    for path, digest in admission['files'].items():
        assert sha(path) == digest, path
        hashes[path] = digest
    for path in [data_owner / 'admission.json', data_owner / 'NEXT_RESEARCH.md', HERE / 'FROZEN_PLAN.md']:
        hashes[str(path)] = sha(path)
    source = HERE.parent / 'crypto_equity_causal_dividend_features_20261110_v23'
    features = read(source / 'features_prepared.json')
    folder = Path(features['features_path']); members = features['members']
    close = pd.read_csv(folder / 'cash_reinvestment_feature.csv', index_col=0, parse_dates=True)
    segments = pd.read_csv(folder / 'segments.csv', index_col=0, parse_dates=True)
    raw = {s: pd.read_csv(path, index_col=0, parse_dates=True) for s, path in features['native_paths'].items()}
    windows_path = data_owner / 'runtime/admission_v1/price_admitted_windows.json'
    windows = read(windows_path); assert len(windows) == 454
    all_month_ends = pd.DatetimeIndex(pd.Series(close.index, index=close.index).groupby(close.index.to_period('M')).last())
    decisions = all_month_ends[(all_month_ends >= '2020-12-31') & (all_month_ends <= '2026-08-31')]
    executions = close.index[close.index.get_indexer(decisions) + 1]
    assert len(decisions) == len(executions) == 69
    assert str(executions[0].date()) == rules['start'] and executions[-1] <= pd.Timestamp(rules['end'])
    eligible = pd.DataFrame({s: raw[s].active.eq(1) & raw[s].core_member.eq(1) for s in members})
    eligible &= segments[members].eq(segments[members].shift(252)) & segments[members].ge(0)
    eligible = eligible.reindex(decisions)
    registry = Registry(); assert not registry.health()['failed']
    assert 'equity_hk' in registry.get('core_filing_response_excess_return').meta['universe']

    def build(prices):
        stock_prices = prices[members]
        momentum = registry.compute('core_momentum_252_21', {
            'close': stock_prices, 'cash_dividend': stock_prices * 0, 'split_ratio': stock_prices * 0 + 1
        }).reindex(decisions).where(eligible).rename_axis(index=None, columns=None)
        panels = endpoint_panels(prices, prices['2800.HK'], decisions, members, windows)
        filing = registry.compute('core_filing_response_excess_return', panels).where(momentum.notna()).rename_axis(index=None, columns=None)
        ranks = {k: f.rank(axis=1, pct=True) for k, f in {'momentum': momentum, 'filing': filing}.items()}
        blend = combine_factors(ranks, method='equal', standardize=False).composite.where(momentum.notna())
        pd.testing.assert_frame_equal(blend.where(filing.isna()), ranks['momentum'].where(filing.isna()))
        return {'core_momentum_252_21': momentum, 'core_filing_response_excess_return': filing}, {'momentum': ranks['momentum'], 'filing': blend}, panels

    components, scores, panels = build(close)
    alternate_prices = close.copy(); alternate_prices.loc['2024-01-01':, members] *= 3
    alternate_prices.loc['2024-01-01':, '2800.HK'] *= 2
    alternate_components, alternate_scores, _ = build(alternate_prices)
    for name, frame in {**components, **scores}.items():
        expected = {**alternate_components, **alternate_scores}[name]
        pd.testing.assert_frame_equal(frame.loc[:'2023-12-31'], expected.loc[:'2023-12-31'])
    direct = panels['close'].div(panels['event_stock_start']) - panels['event_benchmark_end'].div(panels['event_benchmark_start'])
    pd.testing.assert_frame_equal(direct.where(components['core_momentum_252_21'].notna()).rename_axis(index=None, columns=None), components['core_filing_response_excess_return'])
    correlation = components['core_momentum_252_21'].corrwith(components['core_filing_response_excess_return'], axis=1, method='spearman').mean()
    assert pd.isna(correlation) or abs(correlation) <= .99, 'Duplicate factor; stop before economics'
    # Authenticate the exact native financial contract and raw inputs. Remove
    # only the old run's linkage; the new lifecycle provides actual IDs.
    previous = HERE.parent / 'social_multifactor_rd_20261110_v1/runtime/inputs_v5'
    prepared = read(previous / 'prepared.json'); hk = prepared['markets']['HK']
    assert sha(hk['base_config']) == hk['base_config_sha256']
    cfg = deepcopy(read(hk['base_config'])); cfg.pop('artifact_id'); cfg.pop('bench_type')
    assert cfg['start_date'] == '2020-12-31' and cfg['evaluation_start_date'] == rules['start']
    assert cfg['end_date'] == rules['end'] and cfg['initial_cash'] == 100000
    assert cfg['hk_all_in_fee_bps'] == 50 and cfg['hk_minimum_fee'] == 15 and cfg['slippage_hk'] == .001
    cfg['rebalance_mask'] = [str(d.date()) for d in executions]
    hashes[hk['base_config']] = hk['base_config_sha256']
    hashes[str(previous / 'prepared.json')] = sha(previous / 'prepared.json')
    # Variable-session adjacent labels use the existing native dividend owner.
    ends = pd.Series(list(decisions[1:]) + [pd.Timestamp(rules['end'])], index=decisions)
    spans = pd.Series(close.index.get_indexer(ends) - close.index.get_indexer(decisions), index=decisions)
    assert spans.gt(0).all() and ends.iloc[:-1].tolist() == decisions[1:].tolist()
    labels = pd.DataFrame(np.nan, index=decisions, columns=members)
    label_censoring = []
    for symbol in members:
        events = [e for e in cfg['hk_corporate_actions'] if e['symbol'] == symbol]
        for horizon in sorted(int(n) for n in spans.unique()):
            result = dividend_holding_labels(raw[symbol], symbol=symbol,
                events=[e for e in events if e['kind'] == 'dividend'],
                non_dividend_events=[e for e in events if e['kind'] != 'dividend'],
                fx_observations=cfg['hk_dividend_fx_observations'], horizon=horizon, max_fx_age_days=14)
            dates = spans.index[spans.eq(horizon)]
            labels.loc[dates, symbol] = result.values.reindex(dates)
            label_censoring.extend(r for r in result.censoring if pd.Timestamp(r['observation_date']) in dates)
    save(out / 'label_censoring.json', label_censoring)
    save(out / 'monthly_labels.json', [{'decision': str(d.date()), 'end': str(ends[d].date()), 'sessions': int(spans[d])} for d in decisions])
    split = pd.Timestamp(rules['replay_split'])
    masks = {'all': pd.Series(True, index=decisions), 'train': ends.lt(split), 'replay': pd.Series(decisions >= split, index=decisions)}
    receipts = []
    for split_name, mask in masks.items():
        target = out / 'diagnostics' / split_name; target.mkdir(parents=True)
        for name, value in {**components, **scores}.items():
            observed = value.loc[mask].where(labels.loc[mask].notna())
            returns = labels.loc[mask].where(observed.notna())
            feature_path, return_path = target / f'{name}.csv', target / f'{name}_returns.csv'
            observed.to_csv(feature_path); returns.to_csv(return_path)
            artifact = target / 'artifacts' / name
            result = json.loads(FactorAnalysisTool().execute(factor_csv=str(feature_path), return_csv=str(return_path), output_dir=str(artifact), n_groups=5))
            max_error = 0.
            if result.get('status') == 'ok':
                consumed = pd.read_csv(feature_path, index_col=0, parse_dates=True)
                outcome = pd.read_csv(return_path, index_col=0, parse_dates=True)
                series = pd.read_csv(artifact / 'ic_series.csv', index_col=0, parse_dates=True).iloc[:, 0]
                for day, ic in series.items():
                    valid = consumed.loc[day].notna() & outcome.loc[day].notna()
                    max_error = max(max_error, abs(float(ic) - float(spearmanr(consumed.loc[day, valid], outcome.loc[day, valid]).statistic)))
                assert max_error < 1e-10
            gate = (result.get('status') == 'ok' and result.get('ic_count', 0) >= 12 and result['ic_mean'] > .03 and result['ir'] > .5 and result['ic_positive_ratio'] > .55)
            receipts.append({'market': 'HK', 'factor': name, 'horizon': 'monthly_variable', 'split': split_name,
                'result': result, 'descriptive_gate': bool(gate), 'independent_ic_max_error': max_error,
                'factor_csv': str(feature_path), 'factor_sha256': sha(feature_path),
                'return_csv': str(return_path), 'return_sha256': sha(return_path)})
    fields = [f'score_monthly_{p}' for p in rules['policies']] + ['decision_monthly']
    sources = []
    for symbol, original in raw.items():
        frame = original[['open', 'high', 'low', 'close', 'volume']].loc[cfg['start_date']:cfg['end_date']].copy()
        for policy in rules['policies']:
            frame[f'score_monthly_{policy}'] = (pd.Series(1., index=decisions) if symbol == rules['benchmark'] else pd.Series(np.nan, index=decisions)) if policy == 'benchmark' else scores[policy][symbol] if symbol in members else np.nan
        frame['decision_monthly'] = frame.index.isin(decisions).astype(int)
        path = out / 'inputs' / f'{symbol}.csv'; path.parent.mkdir(exist_ok=True)
        frame.to_csv(path, index_label='date')
        sources.append({'symbol': symbol, 'type': 'csv', 'path': str(path), 'columns': {n: n for n in fields}})
        # Preserve every source OHLCV cell, including zeros and missing values.
        reread = pd.read_csv(path, index_col=0, parse_dates=True)
        np.testing.assert_allclose(reread[['open', 'high', 'low', 'close', 'volume']], original.loc[frame.index, ['open', 'high', 'low', 'close', 'volume']], rtol=1e-14, atol=1e-9, equal_nan=True)
    bridge = out / 'data_bridge.yaml'; bridge.write_text(yaml.safe_dump({'sources': sources}))
    save(out / 'base_config.json', cfg)
    owners = [Path(__file__), HERE / 'protocol.json', HERE / 'signal_engine.py', ROOT / 'agent/src/factors/registry.py',
              ROOT / 'agent/src/quantlib/combination.py', ROOT / 'agent/src/tools/factor_analysis_tool.py', ROOT / 'agent/backtest/dividend_features.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes.update({str(p): sha(p) for p in owners})
    market = {'bridge': str(bridge), 'bridge_sha256': sha(bridge), 'base_config': str(out / 'base_config.json'),
              'base_config_sha256': sha(out / 'base_config.json'), 'input_hashes': {s['path']: sha(s['path']) for s in sources},
              'calendars': {'monthly': {'decisions': [str(d.date()) for d in decisions], 'executions': [str(d.date()) for d in executions]}}}
    save(out / 'prepared.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'markets': {'HK': market},
        'source_and_input_hashes': hashes, 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()})
    save(out / 'factor_receipts.json', receipts)
    coverage = components['core_filing_response_excess_return'].notna().sum(axis=1)
    save(HERE / 'screen_summary.json', {'calls': len(receipts), 'monthly_decisions': 69, 'stock_count': len(members),
        'price_admitted_event_windows': len(windows), 'eligible_filing_cells': int(coverage.sum()),
        'filing_coverage_per_month_min': int(coverage.min()), 'median': float(coverage.median()), 'max': int(coverage.max()),
        'maturity_horizons_sessions': sorted(int(n) for n in spans.unique()), 'unsupported_label_windows': len(label_censoring),
        'rank_ic_correlation_momentum_filing': None if pd.isna(correlation) else float(correlation),
        'prefix_causality': True, 'results': receipts, 'independent_oos': False})
    print('PREPARED', len(receipts), 'native diagnostics; eligible filing cells', int(coverage.sum()), 'label horizons', sorted(spans.unique()), flush=True)


if __name__ == '__main__':
    main()
