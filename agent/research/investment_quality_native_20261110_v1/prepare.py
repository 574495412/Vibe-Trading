"""Native filing inputs, Registry factors and fixed combinations; no account math."""
from collections import Counter
import importlib.util
import importlib.metadata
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
from backtest.loaders.annual_filing_inputs import annual_snapshot_panel
from src.factors.registry import Registry
from src.factors.horizon_research import decision_calendar, forward_labels
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool


def main():
    out = HERE / 'runtime/inputs_v1'
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json')
    save(out / 'protocol.json', protocol)
    registry = Registry()
    rules = protocol['markets']['US']
    prior = HERE.parent / 'social_multifactor_rd_20261110_v1/runtime/inputs_v5'
    prior_prep = read(prior / 'prepared.json')
    p = prior_prep['markets']['US']
    hashes = {str(prior / 'prepared.json'): sha(prior / 'prepared.json')}
    for path, digest in {**prior_prep['source_and_input_hashes'], **p['input_hashes']}.items():
        assert sha(path) == digest, path
        hashes[path] = digest
    assert sha(p['base_config']) == p['base_config_sha256'] and sha(p['bridge']) == p['bridge_sha256']
    config = read(p['base_config'])
    hashes[p['base_config']] = sha(p['base_config'])
    hashes[p['bridge']] = sha(p['bridge'])
    raw = {s['symbol']: pd.read_csv(s['path'], index_col=0, parse_dates=True)[['open', 'high', 'low', 'close', 'volume']]
           for s in yaml.safe_load(Path(p['bridge']).read_text())['sources']}
    old = HERE.parent / 'high52_momentum_native_20261106_v1/inputs/US'
    close = pd.read_csv(old / 'total_return.csv', index_col=0, parse_dates=True)
    eligible = pd.read_csv(old / 'eligible.csv', index_col=0, parse_dates=True).reindex(close.index, method='ffill').reindex(columns=close.columns).fillna(False).astype(bool)
    for path in (old / 'total_return.csv', old / 'eligible.csv'):
        assert str(path) in hashes and sha(path) == hashes[str(path)]
    cal = xcals.get_calendar('XNYS')
    clocks = pd.Series(pd.DatetimeIndex([cal.session_close(d) + pd.Timedelta(minutes=5) for d in close.index]), index=close.index)
    accounting = HERE.parent / 'broad_factor_inputs_20261105_v1'
    plan = read(accounting / 'protocol.json')
    for path, digest in plan['sources'].items():
        assert sha(path) == digest, path
        hashes[path] = digest
    clock_path = HERE.parent / 'financial_factor_expansion_20261105_v1/formation/decisions.json'
    snapshot_clocks = {day: row['asof'] for day, row in read(clock_path).items()}
    hashes[str(accounting / 'protocol.json')] = sha(accounting / 'protocol.json')
    frames = {name: pd.DataFrame(np.nan, index=close.index, columns=close.columns) for name in ('fund:asset_growth', 'fund:gross_profitability')}
    counters, excludes, metadata = Counter(), Counter(), []
    source_root = HERE.parent / 'broad_universe_source_audit_20261105_v1'
    for cik, members in plan['issuer_members'].items():
        symbols = [s + '.US' for s in members if s + '.US' in close]
        if not symbols:
            continue
        if len(members) != 1:
            excludes['multiple_share_classes'] += len(symbols)
            continue
        if plan['issuer_sectors'][cik] == 'Financials':
            excludes['fixed_sector_financials'] += len(symbols)
            continue
        source = read(source_root / 'financial_coverage' / (cik + '.json'))
        for path, digest in source['sources'].items():
            assert sha(path) == digest, path
            hashes[path] = digest
        (fact_path,) = [path for path in source['sources'] if path.endswith('/companyfacts.json')]
        panel = annual_snapshot_panel(source, snapshot_clocks=snapshot_clocks, decision_clocks=clocks,
                                      companyfacts=read(fact_path), max_age_days=550, max_snapshot_age_days=45)
        for symbol in symbols:
            for name in frames:
                frames[name][symbol] = panel[name]
        in_window = panel.loc[rules['start']:rules['end']]
        counters.update(in_window['gross_profit_source'].value_counts().to_dict())
        metadata.append({'cik': cik, 'symbols': symbols,
                         'growth_known_sessions': int(in_window['fund:asset_growth'].notna().sum()),
                         'gross_known_sessions': int(in_window['fund:gross_profitability'].notna().sum())})
    panel = {'close': close, 'cash_dividend': close * 0, 'split_ratio': close * 0 + 1, **frames}
    components = {n: registry.compute(n, panel) for n in protocol['factor_ids']}
    common = eligible.copy()
    for f in components.values():
        common &= f.notna()
    components = {n: f.where(common) for n, f in components.items()}
    ranks = {n: f.rank(axis=1, pct=True, method='average') for n, f in components.items()}
    scores = {p: combine_factors({n: ranks[n] for n in names}, method='equal', standardize=False).composite.where(common)
              for p, names in protocol['components'].items()}
    # Input arithmetic checks use the already admitted native raw ratios.
    expected = -frames['fund:asset_growth'].sub(frames['fund:asset_growth'].mean(axis=1), axis=0).div(frames['fund:asset_growth'].std(axis=1, ddof=1), axis=0)
    assert float((components['fund_asset_growth'] - expected.where(common)).abs().max().max()) < 1e-9
    cutoff = pd.Timestamp(rules['replay_split'])
    altered = {name: f.copy() for name, f in panel.items()}
    for name in ('close', *frames):
        altered[name].loc[cutoff:] *= 7
    for name in components:
        future = registry.compute(name, altered).where(common)
        pd.testing.assert_frame_equal(components[name].loc[close.index < cutoff], future.loc[close.index < cutoff])
    folder = out / 'US'
    folder.mkdir()
    for name, frame in frames.items():
        frame.to_csv(folder / (name.replace(':', '_') + '.csv'))
    save(folder / 'filing_coverage.json', {'issuers': metadata, 'gross_profit_paths_by_issuer_session': dict(counters),
                                        'excluded_before_economics': dict(excludes), 'native_adapter': 'backtest.loaders.annual_filing_inputs',
                                        'snapshot_clock_path': str(clock_path), 'historical_api_vintage_certified': False})
    receipts = []
    for horizon in protocol['horizons']:
        decisions, _ = decision_calendar(close.index, rules['start'], horizon)
        positions = close.index.get_indexer(decisions)
        sample = close.index[positions[positions + horizon < len(close)]]
        sample = sample[sample <= rules['end']]
        labels = forward_labels(close, horizon, config['us_corporate_actions']).reindex(sample).where(common.reindex(sample))
        ends = pd.Series(close.index, index=close.index).shift(-horizon).reindex(sample)
        splits = {'all': pd.Series(True, index=sample), 'train': ends.lt(cutoff), 'replay': pd.Series(sample >= cutoff, index=sample)}
        for split, chosen in splits.items():
            path = folder / f'diagnostics/{horizon}/{split}'
            path.mkdir(parents=True)
            returns_path = path / 'returns.csv'
            labels.loc[chosen].to_csv(returns_path)
            for name, frame in {**components, **scores}.items():
                feature_path = path / (name + '.csv')
                frame.reindex(sample).where(labels.notna()).loc[chosen].to_csv(feature_path)
                artifact = path / 'artifacts' / name
                result = json.loads(FactorAnalysisTool().execute(factor_csv=str(feature_path), return_csv=str(returns_path), output_dir=str(artifact), n_groups=5))
                error = 0.
                if result.get('status') == 'ok':
                    values = pd.read_csv(feature_path, index_col=0, parse_dates=True)
                    actual_returns = pd.read_csv(returns_path, index_col=0, parse_dates=True)
                    series = pd.read_csv(artifact / 'ic_series.csv', index_col=0, parse_dates=True).iloc[:, 0]
                    for date, value in series.items():
                        valid = values.loc[date].notna() & actual_returns.loc[date].notna()
                        error = max(error, abs(float(value) - float(spearmanr(values.loc[date, valid], actual_returns.loc[date, valid]).statistic)))
                    assert error < 1e-10
                passed = (result.get('status') == 'ok' and result.get('ic_count', 0) >= 12 and result['ic_mean'] > .03 and result['ir'] > .5 and result['ic_positive_ratio'] > .55)
                receipts.append({'market': 'US', 'factor': name, 'horizon': horizon, 'split': split, 'result': result,
                                 'descriptive_gate': bool(passed), 'independent_ic_max_error': error,
                                 'factor_csv': str(feature_path), 'returns_csv': str(returns_path), 'factor_sha256': sha(feature_path), 'return_sha256': sha(returns_path)})
    calendars = {}
    for horizon in protocol['native_account_horizons']:
        d, e = decision_calendar(close.index, rules['start'], horizon)
        d = d[d <= rules['end']]; e = e[:len(d)]
        assert str(d[0].date()) < rules['start'] == str(e[0].date())
        calendars[str(horizon)] = {'decisions': [str(x.date()) for x in d], 'executions': [str(x.date()) for x in e]}
    config.update(start_date=calendars['21']['decisions'][0], evaluation_start_date=rules['start'], end_date=rules['end'])
    assert not config.get('warmup_bars')
    fields = [f'score_{h}_{p}' for h in protocol['native_account_horizons'] for p in rules['policies']] + [f'decision_{h}' for h in protocol['native_account_horizons']]
    sources = []
    for symbol, original in raw.items():
        f = original.copy()
        for horizon in protocol['native_account_horizons']:
            for policy in rules['policies']:
                f[f'score_{horizon}_{policy}'] = ((1. if symbol == 'SPY.US' else np.nan) if policy == 'benchmark'
                    else scores[policy][symbol].reindex(f.index) if symbol in close else np.nan)
            f[f'decision_{horizon}'] = f.index.isin(pd.to_datetime(calendars[str(horizon)]['decisions'])).astype(int)
        path = folder / 'inputs' / (symbol + '.csv')
        path.parent.mkdir(exist_ok=True)
        f.to_csv(path, index_label='date')
        sources.append({'symbol': symbol, 'type': 'csv', 'path': str(path), 'columns': {n: n for n in fields}})
    bridge = folder / 'data_bridge.yaml'
    bridge.write_text(yaml.safe_dump({'sources': sources}))
    save(folder / 'base_config.json', config)
    prepared = {'bridge': str(bridge), 'bridge_sha256': sha(bridge), 'base_config': str(folder / 'base_config.json'),
                'base_config_sha256': sha(folder / 'base_config.json'), 'input_hashes': {s['path']: sha(s['path']) for s in sources}, 'calendars': calendars}
    owners = [Path(__file__), HERE / 'common.py', HERE / 'protocol.json', ROOT / 'agent/backtest/loaders/annual_filing_inputs.py',
              ROOT / 'agent/backtest/loaders/_fundamental_schema.py', ROOT / 'agent/src/factors/registry.py', ROOT / 'agent/src/factors/base.py',
              ROOT / 'agent/src/factors/horizon_research.py', ROOT / 'agent/src/quantlib/combination.py', ROOT / 'agent/src/tools/factor_analysis_tool.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes.update({str(p): sha(p) for p in owners})
    save(out / 'factor_receipts.json', receipts)
    save(out / 'prepared.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'source_and_input_hashes': hashes, 'markets': {'US': prepared},
                                 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(), 'exchange_calendars': importlib.metadata.version('exchange_calendars')})
    coverage = common.loc[rules['start']:rules['end']].sum(axis=1)
    correlations = {a + ':' + b: float(components[a].loc[rules['start']:].corrwith(components[b].loc[rules['start']:], axis=1, method='spearman').mean()) for a in components for b in components if a < b}
    save(HERE / 'screen_summary.json', {'prepared': str(out), 'calls': len(receipts), 'results': receipts,
        'data_quality': {'assets': len(close.columns), 'eligible_min': int(coverage.min()), 'eligible_median': float(coverage.median()), 'eligible_max': int(coverage.max()),
                         'gross_profit_paths_by_issuer_session': dict(counters), 'rank_correlations': correlations,
                         'chronology': 'Native monthly whole-snapshot expansion at XNYS close+5min; accepted+1h source clock; no unseen intermediate filings inferred'},
        'prefix_causality': True, 'independent_oos': False})
    print('PREPARED', len(receipts), 'eligible', int(coverage.min()), float(coverage.median()), int(coverage.max()), 'gross_paths', dict(counters), flush=True)


if __name__ == '__main__':
    main()
