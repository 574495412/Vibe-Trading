"""Native Registry/combination/factor_analysis with same-unit daily open-close inputs."""
import argparse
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

spec = importlib.util.spec_from_file_location('frozen_nominal_and_dividend_inputs', HERE.parent / 'github_candidates_data_20261110_v2/prepare.py')
inputs = importlib.util.module_from_spec(spec); spec.loader.exec_module(inputs)
inputs.HERE = HERE.parent / 'github_candidates_data_20261110_v2'


def compute(panel, intraday_panel, eligible, registry, protocol):
    values = {name: registry.compute(name, intraday_panel if 'intraday' in name else panel) for name in protocol['factor_ids']}
    common = eligible.copy()
    for value in values.values():
        common &= value.notna()
    values = {name: value.where(common) for name, value in values.items()}
    ranks = {name: value.rank(axis=1, pct=True) for name, value in values.items()}
    scores = {policy: combine_factors({name: ranks[name] for name in names}, method='equal', standardize=False).composite.where(common)
              for policy, names in protocol['components'].items()}
    return values, scores, common


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--batch', required=True)
    args = parser.parse_args(); out = HERE / 'runtime' / args.batch; out.mkdir(parents=True, exist_ok=False)
    protocol = read(HERE / 'protocol.json'); save(out / 'protocol.json', protocol)
    registry = Registry(); assert not registry.health()['failed']
    owners = [Path(__file__), HERE / 'protocol.json', HERE / 'signal_engine.py', Path(inputs.__file__),
              ROOT / 'agent/src/factors/registry.py', ROOT / 'agent/src/quantlib/combination.py',
              ROOT / 'agent/src/factors/horizon_research.py', ROOT / 'agent/src/tools/factor_analysis_tool.py',
              ROOT / 'agent/backtest/dividend_features.py']
    owners += [Path(importlib.util.find_spec(registry.get(n).module_path).origin) for n in protocol['factor_ids']]
    hashes = {str(p): sha(p) for p in owners}; prepared, quality, receipts = {}, {}, []
    for market, rules in protocol['markets'].items():
        close, eligible, _, config, raw, source_hashes = inputs.load_inputs(market)
        hashes.update(source_hashes)
        if market == 'US':
            etfs = HERE.parent / 'conservative_native_20261106_v1/runtime/main_v1'
            (control,) = [r for r in read(etfs / 'accounts.json') if r.get('name') == 'SPY' and r.get('cost') == 'standard' and r.get('claim') == 'gross' and r.get('status') == 'ok']
            run = Path(control['run_dir']); provenance = read(run / 'research_provenance.json')
            for name, key in [('config.json', 'config_sha256'), ('data_bridge.yaml', 'bridge_sha256')]:
                assert sha(run / name) == provenance[key]; hashes[str(run / name)] = sha(run / name)
            source_config = read(run / 'config.json')
            (quote,) = [s for s in yaml.safe_load((run / 'data_bridge.yaml').read_text())['sources'] if s['symbol'] == 'SPY.US']
            raw['SPY.US'] = pd.read_csv(quote['path'], index_col=0, parse_dates=True); hashes[quote['path']] = sha(quote['path'])
            config['codes'] = sorted(set(config['codes']) | {'SPY.US'})
            config['us_corporate_actions'] = [e for e in config['us_corporate_actions'] if e['symbol'] != 'SPY.US'] + [e for e in source_config['us_corporate_actions'] if e['symbol'] == 'SPY.US']
            path = HERE.parent / 'broad_price_units_20261105_v1/nominal_price_candidates.parquet'
            columns = ['historical_symbol', 'date', 'provider_open', 'provider_close', *['nominal_candidate_' + n for n in ['open', 'high', 'low', 'close']]]
            table = ds.dataset(path).to_table(columns=columns, filter=ds.field('historical_symbol').isin([s[:-3] for s in close])).to_pandas()
            table['date'] = pd.to_datetime(table['date'])
            assert not table.duplicated(['historical_symbol', 'date']).any()
            for name in columns[2:]: table[name] = pd.to_numeric(table[name], errors='coerce')
            valid = np.isfinite(table[columns[2:]]).all(axis=1) & table[columns[2:]].gt(0).all(axis=1)
            provider_ratio = table.provider_close / table.provider_open
            nominal_ratio = table.nominal_candidate_close / table.nominal_candidate_open
            unit_error = float((provider_ratio[valid] - nominal_ratio[valid]).abs().max())
            assert unit_error < 1e-10
            nominal = {name: table.pivot(index='date', columns='historical_symbol', values='nominal_candidate_' + name).rename(columns=lambda s: s + '.US').reindex(index=close.index, columns=close.columns).rename_axis(columns=None)
                       for name in ['open', 'high', 'low', 'close']}
            hashes[str(path)] = sha(path)
            quote_errors = []
            for symbol in close:
                for name in nominal:
                    difference = (raw[symbol][name] - nominal[name][symbol].reindex(raw[symbol].index)).abs().div(raw[symbol][name])
                    quote_errors.append(float(difference.max()))
            max_quote_error = float(np.nanmax(quote_errors)); assert max_quote_error < 1e-7
        else:
            nominal = {name: pd.DataFrame({s: raw[s][name].reindex(close.index) for s in close}) for name in ['open', 'high', 'low', 'close']}
            unit_error, max_quote_error = None, 0.
        finite = pd.DataFrame(True, index=close.index, columns=close.columns)
        for value in nominal.values(): finite &= np.isfinite(value) & value.gt(0)
        tolerance = nominal['high'].abs() * 1e-10
        good = finite & nominal['high'].ge(nominal['low'])
        for name in ['open', 'close']:
            good &= nominal[name].ge(nominal['low'] - tolerance) & nominal[name].le(nominal['high'] + tolerance)
        intraday_panel = {name: nominal[name].where(good) for name in ['open', 'close']}
        panel = {'close': close, 'cash_dividend': close * 0, 'split_ratio': close * 0 + 1}
        values, scores, common = compute(panel, intraday_panel, eligible, registry, protocol)
        direct = np.expm1(np.log(intraday_panel['close'] / intraday_panel['open']).rolling(231, min_periods=231).sum().shift(21)).where(common)
        delta = (direct - values['core_equity_intraday_momentum_252_21']).abs()
        max_formula_error = float(delta.max().max()); assert max_formula_error < 1e-9
        cutoff = pd.Timestamp(rules['replay_split'])
        changed_price = {k: f.copy() for k, f in panel.items()}; changed_price['close'].loc[cutoff:] *= 3
        changed_day = {k: f.copy() for k, f in intraday_panel.items()}; changed_day['close'].loc[cutoff:] *= 2
        alternate_values, alternate_scores, _ = compute(changed_price, changed_day, eligible, registry, protocol)
        for name, value in {**values, **scores}.items():
            pd.testing.assert_frame_equal(value.loc[value.index < cutoff], {**alternate_values, **alternate_scores}[name].loc[value.index < cutoff])
        correlations = {name: float(values[name].corrwith(values['core_equity_intraday_momentum_252_21'], axis=1, method='spearman').mean())
                        for name in ['core_momentum_252_21', 'core_low_volatility_63']}
        assert all(abs(value) <= .99 for value in correlations.values()), 'New input duplicates an admitted factor; stop before economics'
        folder = out / market; folder.mkdir()
        for horizon in protocol['horizons']:
            decisions, _ = decision_calendar(close.index, rules['start'], horizon)
            offsets = close.index.get_indexer(decisions); sample = close.index[offsets[offsets + horizon < len(close)]]
            sample = sample[sample <= rules['end']]
            labels = inputs.labels(close, horizon, config[market.lower() + '_corporate_actions']).reindex(sample).where(common.reindex(sample))
            ends = pd.Series(close.index, index=close.index).shift(-horizon).reindex(sample)
            splits = {'all': pd.Series(True, index=sample), 'train': ends.lt(cutoff), 'replay': pd.Series(sample >= cutoff, index=sample)}
            for split, mask in splits.items():
                target = folder / f'diagnostics/{horizon}/{split}'; target.mkdir(parents=True)
                return_path = target / 'returns.csv'; labels.loc[mask].to_csv(return_path)
                for name, value in {**values, **scores}.items():
                    feature_path = target / f'{name}.csv'; value.reindex(sample).where(labels.notna()).loc[mask].to_csv(feature_path)
                    artifact = target / 'artifacts' / name
                    result = json.loads(FactorAnalysisTool().execute(factor_csv=str(feature_path), return_csv=str(return_path), output_dir=str(artifact), n_groups=5))
                    max_error = 0.
                    if result.get('status') == 'ok':
                        consumed = pd.read_csv(feature_path, index_col=0, parse_dates=True); outcome = pd.read_csv(return_path, index_col=0, parse_dates=True)
                        series = pd.read_csv(artifact / 'ic_series.csv', index_col=0, parse_dates=True).iloc[:, 0]
                        for day, ic in series.items():
                            keep = consumed.loc[day].notna() & outcome.loc[day].notna()
                            max_error = max(max_error, abs(float(ic) - float(spearmanr(consumed.loc[day, keep], outcome.loc[day, keep]).statistic)))
                        assert max_error < 1e-10
                    gate = result.get('status') == 'ok' and result.get('ic_count', 0) >= 12 and result['ic_mean'] > .03 and result['ir'] > .5 and result['ic_positive_ratio'] > .55
                    receipts.append({'market': market, 'factor': name, 'horizon': horizon, 'split': split, 'result': result,
                        'descriptive_gate': bool(gate), 'independent_ic_max_error': max_error,
                        'factor_csv': str(feature_path), 'factor_sha256': sha(feature_path), 'return_csv': str(return_path), 'return_sha256': sha(return_path)})
        monthly = pd.DatetimeIndex(pd.Series(close.index, index=close.index).groupby(close.index.to_period('M')).last())
        monthly = monthly[(monthly < pd.Timestamp(rules['end'])) & (monthly >= pd.Timestamp(rules['start']) - pd.Timedelta(days=10))]
        executions = close.index[close.index.get_indexer(monthly) + 1]
        assert len(monthly) == (42 if market == 'US' else 69) and str(executions[0].date()) == rules['start']
        config.update(start_date=str(monthly[0].date()), evaluation_start_date=rules['start'], end_date=rules['end'], rebalance_mask=[str(d.date()) for d in executions])
        config.pop('artifact_id', None); config.pop('bench_type', None)
        sources = []; fields = [f'score_monthly_{p}' for p in rules['policies']] + ['decision_monthly']
        for symbol, original in raw.items():
            frame = original[['open', 'high', 'low', 'close', 'volume']].loc[config['start_date']:config['end_date']].copy()
            for policy in rules['policies']:
                frame[f'score_monthly_{policy}'] = (pd.Series(1., index=monthly) if symbol == rules['benchmark'] else np.nan) if policy == 'benchmark' else scores[policy][symbol].reindex(frame.index) if symbol in close else np.nan
            frame['decision_monthly'] = frame.index.isin(monthly).astype(int)
            path = folder / 'inputs' / f'{symbol}.csv'; path.parent.mkdir(exist_ok=True); frame.to_csv(path, index_label='date')
            sources.append({'symbol': symbol, 'type': 'csv', 'path': str(path), 'columns': {n: n for n in fields}})
        bridge = folder / 'data_bridge.yaml'; bridge.write_text(yaml.safe_dump({'sources': sources})); save(folder / 'base_config.json', config)
        prepared[market] = {'bridge': str(bridge), 'bridge_sha256': sha(bridge), 'base_config': str(folder / 'base_config.json'),
            'base_config_sha256': sha(folder / 'base_config.json'), 'input_hashes': {s['path']: sha(s['path']) for s in sources},
            'calendars': {'monthly': {'decisions': [str(d.date()) for d in monthly], 'executions': [str(d.date()) for d in executions]}}}
        quality[market] = {'stocks': len(close.columns), 'invalid_intraday_ohlc_cells': int((~good).to_numpy().sum()),
            'same_day_provider_nominal_ratio_max_error': unit_error, 'native_nominal_quote_relative_error': max_quote_error,
            'formula_max_error': max_formula_error, 'rank_correlations_with_intraday': correlations,
            'common_eligible_min': int(common.loc[rules['start']:rules['end']].sum(axis=1).min()),
            'common_eligible_median': float(common.loc[rules['start']:rules['end']].sum(axis=1).median()), 'monthly_decisions': len(monthly), 'prefix_causality': True}
        print('PREPARED', market, len(receipts), 'diagnostics;', quality[market], flush=True)
    save(out / 'factor_receipts.json', receipts)
    save(out / 'prepared.json', {'protocol_sha256': sha(HERE / 'protocol.json'), 'source_and_input_hashes': hashes, 'markets': prepared,
        'git_head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()})
    save(HERE / 'screen_summary.json', {'calls': len(receipts), 'data_quality': quality, 'results': receipts, 'independent_oos': False})


if __name__ == '__main__':
    main()
