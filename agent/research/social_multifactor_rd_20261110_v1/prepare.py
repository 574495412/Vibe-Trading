"""Prepare cached native Registry/combination inputs; no portfolio simulator."""
import importlib.util
import json
from pathlib import Path
import sys
import subprocess

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from scipy.stats import spearmanr
import yaml

from common import HERE, ROOT, read, save, sha

sys.path.insert(0, str(ROOT / 'agent'))
from src.factors.registry import Registry
from src.factors.horizon_research import decision_calendar
from src.quantlib.combination import combine_factors
from src.tools.factor_analysis_tool import FactorAnalysisTool

spec = importlib.util.spec_from_file_location('supplemented_daily_inputs', HERE.parent / 'github_candidates_data_20261110_v2/prepare.py')
inputs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inputs)
# The imported owner uses its own frozen source location, never this campaign's.
inputs.HERE = HERE.parent / 'github_candidates_data_20261110_v2'


def compute_scores(panel, eligible, registry, protocol):
    components = {n: registry.compute(n, panel) for n in protocol['factor_ids']}
    common = eligible.copy()
    for value in components.values():
        common &= value.notna()
    components = {n: f.where(common) for n, f in components.items()}
    ranks = {n: f.rank(axis=1, pct=True, method='average') for n, f in components.items()}
    scores = {p: combine_factors({n: ranks[n] for n in names}, method='equal', standardize=False).composite.where(common)
              for p, names in protocol['components'].items()}
    return components, scores, common


def main():
    out = HERE / 'runtime/inputs_v3'
    out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json')
    save(out / 'protocol.json', protocol)
    registry = Registry()
    assert not registry.health()['failed'], registry.health()
    owners = [Path(__file__), HERE / 'common.py', HERE / 'protocol.json', Path(inputs.__file__),
              ROOT / 'agent/src/factors/registry.py', ROOT / 'agent/src/factors/factor_analysis_core.py',
              ROOT / 'agent/src/tools/factor_analysis_tool.py', ROOT / 'agent/src/quantlib/combination.py',
              ROOT / 'agent/src/factors/horizon_research.py', ROOT / 'agent/backtest/dividend_features.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes = {str(p): sha(p) for p in owners}
    receipts, prepared, quality, checks = [], {}, {}, []
    for market, rules in protocol['markets'].items():
        close, eligible, _, config, raw, source_hashes = inputs.load_inputs(market)
        if market == 'US':
            # The stock-only bridge does not contain the ETF benchmark. Reuse
            # its separately archived native quotes and dividend contract.
            source = HERE.parent / 'conservative_native_20261106_v1/runtime/main_v1'
            (control,) = [r for r in read(source / 'accounts.json') if r.get('name') == 'SPY' and r.get('cost') == 'standard' and r.get('claim') == 'gross' and r.get('status') == 'ok']
            run = Path(control['run_dir'])
            provenance = read(run / 'research_provenance.json')
            for name, key in [('config.json', 'config_sha256'), ('data_bridge.yaml', 'bridge_sha256')]:
                assert sha(run / name) == provenance[key]
                source_hashes[str(run / name)] = sha(run / name)
            source_config = read(run / 'config.json')
            (quote,) = [s for s in yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources'] if s['symbol'] == 'SPY.US']
            raw['SPY.US'] = pd.read_csv(quote['path'], index_col=0, parse_dates=True)
            source_hashes[quote['path']] = sha(quote['path'])
            config['codes'] = sorted(set(config['codes']) | {'SPY.US'})
            config['us_corporate_actions'] = [e for e in config['us_corporate_actions'] if e['symbol'] != 'SPY.US'] + [e for e in source_config['us_corporate_actions'] if e['symbol'] == 'SPY.US']
        hashes.update(source_hashes)
        config.update(start_date=rules['start'], end_date=rules['end'])
        volume = pd.DataFrame({s: raw[s].volume.reindex(close.index) for s in close})
        nominal = pd.DataFrame({s: raw[s].close.reindex(close.index) for s in close})
        quote_unit_error = None
        if market == 'US':
            # Feature prehistory comes from the exact frozen source family,
            # not the shorter execution bridge or a new adjusted-price feed.
            volume_receipt = read(inputs.HERE / 'restored_volume.json')
            volume = pd.read_csv(volume_receipt['panel'], index_col=0, parse_dates=True).reindex(index=close.index, columns=close.columns)
            path = HERE.parent / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
            table = ds.dataset(path).to_table(columns=['historical_symbol', 'date', 'nominal_candidate_close'],
                                             filter=ds.field('historical_symbol').isin([s[:-3] for s in close])).to_pandas()
            table['date'] = pd.to_datetime(table['date'])
            table['value'] = pd.to_numeric(table['nominal_candidate_close'], errors='coerce')
            nominal = table.pivot(index='date', columns='historical_symbol', values='value').rename(columns=lambda s: s + '.US').reindex(index=close.index, columns=close.columns)
            nominal.columns.name = None
            errors = [(raw[s].close - nominal[s].reindex(raw[s].index)).abs().div(raw[s].close).max() for s in close]
            quote_unit_error = float(max(errors))
            assert quote_unit_error < 1e-7, 'Source nominal units disagree with frozen execution quotes'
            hashes[str(path)] = sha(path)
        panel = {'close': close, 'volume': volume, 'nominal_close': nominal,
                 'cash_dividend': close * 0, 'split_ratio': close * 0 + 1}
        components, scores, common = compute_scores(panel, eligible, registry, protocol)
        cutoff = pd.Timestamp(rules['replay_split'])
        changed = {n: f.copy() for n, f in panel.items()}
        for n in ('close', 'volume', 'nominal_close'):
            changed[n].loc[cutoff:] *= 3
        alternate_components, alternate, _ = compute_scores(changed, eligible, registry, protocol)
        for n, f in {**components, **scores}.items():
            pd.testing.assert_frame_equal(f.loc[f.index < cutoff], {**alternate_components, **alternate}[n].loc[f.index < cutoff])
        # Separate arithmetic validates the source formula, not its economics.
        expected = (close.pct_change(fill_method=None).abs() / (nominal.where(nominal.gt(0)) * volume.where(volume.gt(0)))).rolling(22, min_periods=22).mean() * 1e6
        error = float((components['core_equity_amihud_22'] - expected.where(common)).abs().max().max())
        assert error < 1e-9
        folder = out / market
        folder.mkdir()
        events = config[market.lower() + '_corporate_actions']
        for horizon in protocol['horizons']:
            decisions, _ = decision_calendar(close.index, rules['start'], horizon)
            offsets = close.index.get_indexer(decisions)
            sample = close.index[offsets[offsets + horizon < len(close)]]
            sample = sample[sample <= rules['end']]
            labels = inputs.labels(close, horizon, events).reindex(sample).where(common.reindex(sample))
            ends = pd.Series(close.index, index=close.index).shift(-horizon).reindex(sample)
            splits = {'all': pd.Series(True, index=sample), 'train': ends.lt(cutoff), 'replay': pd.Series(sample >= cutoff, index=sample)}
            for split, mask in splits.items():
                target = folder / f'diagnostics/{horizon}/{split}'
                target.mkdir(parents=True)
                returns_path = target / 'returns.csv'
                labels.loc[mask].to_csv(returns_path)
                for name, f in {**components, **scores}.items():
                    feature_path = target / f'{name}.csv'
                    f.reindex(sample).where(labels.notna()).loc[mask].to_csv(feature_path)
                    artifact = target / 'artifacts' / name
                    result = json.loads(FactorAnalysisTool().execute(factor_csv=str(feature_path), return_csv=str(returns_path), output_dir=str(artifact), n_groups=5))
                    max_error = 0.
                    if result.get('status') == 'ok':
                        consumed = pd.read_csv(feature_path, index_col=0, parse_dates=True)
                        outcome = pd.read_csv(returns_path, index_col=0, parse_dates=True)
                        series = pd.read_csv(artifact / 'ic_series.csv', index_col=0, parse_dates=True).iloc[:, 0]
                        for date, ic in series.items():
                            valid = consumed.loc[date].notna() & outcome.loc[date].notna()
                            max_error = max(max_error, abs(float(ic) - float(spearmanr(consumed.loc[date, valid], outcome.loc[date, valid]).statistic)))
                        assert max_error < 1e-10
                    passed = (result.get('status') == 'ok' and result.get('ic_count', 0) >= 12 and result['ic_mean'] > .03
                              and result['ir'] > .5 and result['ic_positive_ratio'] > .55)
                    receipts.append({'market': market, 'factor': name, 'horizon': horizon, 'split': split,
                                     'result': result, 'descriptive_gate': bool(passed), 'independent_ic_max_error': max_error,
                                     'factor_csv': str(feature_path), 'factor_sha256': sha(feature_path),
                                     'returns_csv': str(returns_path), 'return_sha256': sha(returns_path)})
        decisions, executions = decision_calendar(close.index, rules['start'], 21)
        decisions = decisions[decisions <= rules['end']]
        executions = executions[:len(decisions)]
        correlations = {}
        for a in components:
            for b in components:
                if a < b:
                    correlations[a + ':' + b] = float(components[a].reindex(decisions).corrwith(components[b].reindex(decisions), axis=1, method='spearman').mean())
        duplicate = any(abs(v) > .99 for k, v in correlations.items() if 'amihud' in k)
        assert not duplicate, 'New factor duplicates an admitted control; stop before account economics'
        sources = []
        fields = [f'score_21_{p}' for p in rules['policies']] + ['decision_21']
        for symbol, original in raw.items():
            f = original[['open', 'high', 'low', 'close', 'volume']].copy()
            for policy in rules['policies']:
                f[f'score_21_{policy}'] = ((1. if symbol == rules['benchmark'] else np.nan)
                                          if policy == 'benchmark' else scores[policy][symbol].reindex(f.index) if symbol in close else np.nan)
            f['decision_21'] = f.index.isin(decisions).astype(int)
            path = folder / 'inputs' / f'{symbol}.csv'
            path.parent.mkdir(exist_ok=True)
            f.to_csv(path, index_label='date')
            sources.append({'symbol': symbol, 'type': 'csv', 'path': str(path), 'columns': {n: n for n in fields}})
        assert rules['benchmark'] in raw
        bridge = folder / 'data_bridge.yaml'
        bridge.write_text(yaml.safe_dump({'sources': sources}))
        save(folder / 'base_config.json', config)
        prepared[market] = {'bridge': str(bridge), 'bridge_sha256': sha(bridge), 'base_config': str(folder / 'base_config.json'),
                            'base_config_sha256': sha(folder / 'base_config.json'), 'input_hashes': {s['path']: sha(s['path']) for s in sources},
                            'calendars': {'21': {'decisions': [str(d.date()) for d in decisions], 'executions': [str(d.date()) for d in executions]}}}
        coverage = common.loc[rules['start']:rules['end']].sum(axis=1)
        quality[market] = {'assets': len(close.columns), 'feature_first': str(close.index[0].date()), 'feature_last': str(close.index[-1].date()),
                           'account_start': rules['start'], 'account_end': rules['end'], 'sessions': len(coverage),
                           'eligible_assets_min': int(coverage.min()), 'eligible_assets_median': float(coverage.median()), 'eligible_assets_max': int(coverage.max()),
                           'common_mask_all_three': True, 'rank_correlations': correlations, 'amihud_duplicate': duplicate,
                           'maximum_nominal_quote_relative_error': quote_unit_error,
                           'benchmark_available': True, 'window_changed_from_prior_campaign': market == 'HK'}
        checks.append({'market': market, 'source_formula_max_error': error, 'prefix_causality': True})
        save(out / 'factor_receipts.json', receipts)
        print('PREPARED', market, 'diagnostics', len(receipts), 'coverage', quality[market], flush=True)
    save(out / 'prepared.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'source_and_input_hashes': hashes, 'markets': prepared,
                                 'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()})
    save(HERE / 'screen_summary.json', {'prepared': str(out), 'calls': len(receipts), 'data_quality': quality, 'checks': checks,
                                       'results': [{k: v for k, v in r.items() if k not in {'factor_csv', 'returns_csv'}} for r in receipts],
                                       'independent_oos': False})


if __name__ == '__main__':
    main()
