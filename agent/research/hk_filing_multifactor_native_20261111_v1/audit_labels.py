"""Independent arithmetic for actual serialized variable-month diagnostic labels."""
import importlib.util
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from common import HERE, ROOT, read, save, sha


def main():
    folder = HERE / 'runtime/inputs_v4'
    cfg = read(folder / 'base_config.json')
    sources = yaml.safe_load((folder / 'data_bridge.yaml').read_text())['sources']
    data = {s['symbol']: pd.read_csv(s['path'], index_col=0, parse_dates=True) for s in sources}
    months = read(folder / 'monthly_labels.json')
    spec = importlib.util.spec_from_file_location('independent_dividend_math', HERE / 'audit_cash.py')
    audit = importlib.util.module_from_spec(spec); spec.loader.exec_module(audit)
    symbols = sorted(set(data) - {'2800.HK'})
    expected = pd.DataFrame(np.nan, index=pd.DatetimeIndex([r['decision'] for r in months]), columns=symbols)
    censored = []
    for row in months:
        start, end = row['decision'], row['end']
        for symbol in symbols:
            events = [e for e in cfg['hk_corporate_actions'] if e['symbol'] == symbol and start < e['date'] <= end]
            if any(e['kind'] != 'dividend' for e in events):
                censored.append({'decision': start, 'symbol': symbol}); continue
            assert len(data[symbol].loc[start:end]) - 1 == row['sessions']
            earned = sum(audit.source_mark(e, end, cfg['hk_dividend_fx_observations'])[0] for e in events)
            expected.at[pd.Timestamp(start), symbol] = (data[symbol].at[pd.Timestamp(end), 'close'] + earned) / data[symbol].at[pd.Timestamp(start), 'close'] - 1
    consumed, unique, error = 0, set(), 0.
    receipts = []
    for row in read(folder / 'factor_receipts.json'):
        path = Path(row['return_csv']); feature = pd.read_csv(row['factor_csv'], index_col=0, parse_dates=True)
        outcome = pd.read_csv(path, index_col=0, parse_dates=True)
        assert sha(path) == row['return_sha256'] and sha(row['factor_csv']) == row['factor_sha256']
        for day in outcome.index:
            for symbol in outcome:
                actual = outcome.at[day, symbol]
                direct = expected.at[day, symbol]
                assert pd.isna(actual) == (pd.isna(direct) or pd.isna(feature.at[day, symbol]))
                if pd.notna(actual):
                    difference = abs(actual - direct); assert difference < 1e-12
                    error = max(error, difference); consumed += 1; unique.add((day, symbol))
        receipts.append({'return_csv': str(path), 'sha256': sha(path), 'rows': len(outcome)})
    save(HERE / 'label_audit.json', {'actual_serialized_inputs': len(receipts), 'label_cells_checked_including_repeats': consumed,
        'unique_consumed_label_cells': len(unique), 'potential_cells': expected.size, 'unknown_action_cells': censored,
        'maximum_arithmetic_error': error, 'variable_session_monthly_intervals': len(months),
        'horizons': sorted(set(r['sessions'] for r in months)), 'account_returns_computed': False,
        'source_hashes': {str(p): sha(p) for p in [Path(__file__), HERE / 'audit_cash.py', folder / 'base_config.json', folder / 'monthly_labels.json']},
        'inputs': receipts})
    print('LABEL_AUDIT_PASSED', consumed, 'serialized cells;', len(unique), 'unique; error', error, flush=True)


if __name__ == '__main__':
    main()
