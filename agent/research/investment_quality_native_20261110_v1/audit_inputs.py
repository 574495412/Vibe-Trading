"""Reconcile native admitted ratios with the earlier independent input audit."""
from pathlib import Path
import math
import pandas as pd
from common import HERE, read, save, sha


def main():
    root = HERE.parent / 'broad_factor_inputs_20261105_v1'
    plan = read(root / 'protocol.json')
    legacy = read(root / 'features.json')
    growth = pd.read_csv(HERE / 'runtime/inputs_v1/US/fund_asset_growth.csv', index_col=0, parse_dates=True, float_precision='round_trip')
    gross = pd.read_csv(HERE / 'runtime/inputs_v1/US/fund_gross_profitability.csv', index_col=0, parse_dates=True, float_precision='round_trip')
    counts = {'growth_values_checked': 0, 'reported_gross_values_checked': 0,
              'new_gross_values_from_same_filing': 0, 'stricter_growth_unknowns': 0, 'stricter_gross_unknowns': 0}
    error = 0.
    for day, rows in legacy.items():
        if pd.Timestamp(day) not in growth.index:
            continue
        for cik, members in plan['issuer_members'].items():
            if len(members) != 1 or plan['issuer_sectors'][cik] == 'Financials':
                continue
            symbol = members[0] + '.US'
            if symbol not in growth:
                continue
            old = rows[cik]['values']
            new_i, new_g = growth.loc[day, symbol], gross.loc[day, symbol]
            if old['I'] is not None and pd.notna(new_i):
                error = max(error, abs(new_i + old['I']))
                counts['growth_values_checked'] += 1
            elif old['I'] is not None:
                counts['stricter_growth_unknowns'] += 1
            elif pd.notna(new_i):
                raise AssertionError(('Unexpected extra growth admission', day, cik))
            if old['G'] is not None and pd.notna(new_g):
                error = max(error, abs(new_g - old['G']))
                counts['reported_gross_values_checked'] += 1
            elif old['G'] is None and pd.notna(new_g):
                counts['new_gross_values_from_same_filing'] += 1
            elif old['G'] is not None:
                counts['stricter_gross_unknowns'] += 1
    assert error < 1e-10 and counts['growth_values_checked'] > 10000
    prep = read(HERE / 'runtime/inputs_v1/prepared.json')
    rules = read(HERE / 'protocol.json')['markets']['US']
    cfg = read(prep['markets']['US']['base_config'])
    for horizon, calendar in prep['markets']['US']['calendars'].items():
        assert cfg['start_date'] <= calendar['decisions'][0] < cfg['evaluation_start_date'] == rules['start'] == calendar['executions'][0]
    result = {**counts, 'maximum_ratio_error': error, 'native_signal_clock_contract': True,
              'legacy_account_returns_used': False, 'purpose': 'Input-only arithmetic reconciliation, not independent trading returns',
              'sources': {str(p): sha(p) for p in [root / 'features.json', root / 'protocol.json', Path(__file__)]}}
    save(HERE / 'runtime/input_audit.json', result)
    print(result, flush=True)


if __name__ == '__main__':
    main()
