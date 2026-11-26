"""Supporting attribution ablation, declared after primary results were observed.

No original rule is changed. Native M+lowvol is compared under the identical
three-input eligibility, actual-held selector, dates, fees and corporate actions.
This is not a preregistered new winning candidate or independent OOS.
"""
from copy import deepcopy
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha
sys.path.insert(0, str(ROOT / 'agent'))
from src.factors.registry import Registry
from src.quantlib.combination import combine_factors


def main():
    child = HERE / 'ablation'; child.mkdir(exist_ok=False)
    for name in ['signal_engine.py', 'target_audit.py', 'audit_cash.py', 'run_native.py']:
        (child / name).write_bytes((HERE / name).read_bytes())
    common = (HERE / 'common.py').read_text().replace('ROOT = HERE.parents[2]', 'ROOT = HERE.parents[3]')
    (child / 'common.py').write_text(common)
    protocol = deepcopy(read(HERE / 'protocol.json'))
    protocol.update(version=HERE.name + '_supporting_ablation', frozen_before_factor_and_account_results=False,
        primary_results_observed_before_ablation=True, role='Attribution control only; no new primary candidate or post-selection promotion',
        policies={'defensive2': 'Equal percentile ranks of total-return12-1 momentum and negative63-session volatility, identical primary3-factor eligibility'},
        components={'defensive2': ['core_momentum_252_21', 'core_low_volatility_63']})
    for rules in protocol['markets'].values(): rules['policies'] = ['defensive2']
    save(child / 'protocol.json', protocol)
    prep = deepcopy(read(HERE / 'runtime/inputs_v1/prepared.json'))
    original = deepcopy(prep)
    prep['protocol_sha256'] = sha(child / 'protocol.json')
    out = child / 'runtime/inputs_v1'; out.mkdir(parents=True)
    save(out / 'protocol.json', protocol)
    checks = []
    registry = Registry()
    for market, item in prep['markets'].items():
        source_list = yaml.safe_load(Path(item['bridge']).read_text())['sources']
        data = {s['symbol']: pd.read_csv(s['path'], index_col=0, parse_dates=True) for s in source_list}
        m = pd.DataFrame({s: f['score_monthly_momentum'] for s, f in data.items()})
        if market == 'US':
            path = HERE.parent / 'high52_momentum_native_20261106_v1/inputs/US/total_return.csv'
        else:
            feat = read(HERE.parent / 'crypto_equity_causal_dividend_features_20261110_v23/features_prepared.json')
            path = Path(feat['features_path']) / 'cash_reinvestment_feature.csv'
        close = pd.read_csv(path, index_col=0, parse_dates=True)
        lowvol = registry.compute('core_low_volatility_63', {'close': close}).reindex(index=m.index, columns=m.columns).where(m.notna())
        rank = lowvol.rank(axis=1, pct=True)
        d2 = pd.DataFrame({s: f['score_monthly_day2'] for s, f in data.items()})
        d3 = pd.DataFrame({s: f['score_monthly_day3'] for s, f in data.items()})
        expected = 3 * d3 - 2 * d2
        np.testing.assert_allclose(rank, expected, atol=1e-12, rtol=0, equal_nan=True)
        blend = combine_factors({'momentum': m, 'lowvol': rank}, method='equal', standardize=False).composite
        sources = []
        for source in source_list:
            symbol = source['symbol']; frame = data[symbol].copy()
            frame['score_monthly_defensive2'] = blend[symbol].reindex(frame.index)
            dest = out / market / 'inputs' / f'{symbol}.csv'; dest.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(dest, index_label='date')
            sources.append({**source, 'path': str(dest), 'columns': {**source['columns'], 'score_monthly_defensive2': 'score_monthly_defensive2'}})
        bridge = out / market / 'data_bridge.yaml'; bridge.write_text(yaml.safe_dump({'sources': sources}))
        item.update(bridge=str(bridge), bridge_sha256=sha(bridge), input_hashes={s['path']: sha(s['path']) for s in sources})
        checks.append({'market': market, 'native_lowvol_rank_matches_primary_algebra': True,
                       'same_eligibility_and_contract': True, 'parent_bridge': original['markets'][market]['bridge']})
    prep['source_and_input_hashes'].update({str(p): sha(p) for p in [Path(__file__), child / 'protocol.json', HERE / 'results.json']})
    save(out / 'prepared.json', prep)
    (out / 'factor_receipts.json').hardlink_to(HERE / 'runtime/inputs_v1/factor_receipts.json')
    save(child / 'preparation.json', {'checks': checks, 'new_factor_analysis_calls': 0, 'new_native_accounts_planned': 8,
        'parent_results_seen': True, 'main_candidate_rules_changed': False})
    print('SUPPORTING_ABLATION_PREPARED', checks, flush=True)


if __name__ == '__main__': main()
