"""Full-history versus truncated-history diagnostic of frozen minute decisions."""
import importlib.util
import sys
import pandas as pd
import numpy as np
from common import HERE, ROOT, PRIOR, read, save, sha

def main():
    spec = importlib.util.spec_from_file_location('frozen_orb', PRIOR / 'orb_signal.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    acquisition = read(HERE / 'acquisition.json')
    frames = {r['symbol']: pd.read_csv(r['path'], index_col=0, parse_dates=True) for r in acquisition['receipts']}
    sys.path.insert(0, str(ROOT / 'agent'))
    from backtest.loaders.base import validate_ohlc
    source_rows = {s: len(f) for s, f in frames.items()}
    frames = {s: validate_ohlc(f) for s, f in frames.items()}
    assert sha(PRIOR / 'orb_signal.py') == read(HERE / 'protocol.json')['signal_sha256']
    reference = module.SignalEngine()
    reference.generate(frames)
    dates = sorted(set(next(iter(frames.values())).index.normalize()))
    cuts = []
    for month in pd.period_range('2025-10', '2026-09', freq='M'):
        day = next(d for d in dates if str(d.date()).startswith(str(month)))
        local = pd.Timestamp(str(day.date()) + ' 10:00', tz='America/New_York')
        cuts.append(local.tz_convert('UTC').tz_localize(None))
    rows = []
    columns = ['previous_close', 'cumulative_volume', 'opening_high', 'macd_12_26', 'macd_40_60', 'macd_13_21', 'm12_previous', 'm12_previous2', 'm40_previous']
    for cut in cuts:
        prefix = module.SignalEngine()
        prefix.generate({s: f.loc[f.index < cut].copy() for s, f in frames.items()})
        for symbol in frames:
            row = prefix.features[symbol].iloc[-1]
            expected = reference.features[symbol].loc[row.name]
            np.testing.assert_allclose(row[columns].astype(float), expected[columns].astype(float), rtol=0, atol=0, equal_nan=True)
        full = module.SignalEngine()
        full.features = reference.features
        opens = {s: float(f.loc[cut, 'open']) for s, f in frames.items() if cut in f.index}
        state = {'positions': {}, 'equity': 10000., 'initial_cash': 10000., 'opens': opens, 'available_cash': 10000.}
        scores = {s: 0. for s in frames}
        assert full.select_rebalance_targets_from_state(scores, state, cut) == prefix.select_rebalance_targets_from_state(scores, state, cut)
        rows.append({'cut': cut.isoformat(), 'symbols': len(frames), 'feature_fields': len(columns), 'exact_feature_and_decision_parity': True})
    save(HERE / 'causality.json', {'signal_sha256': sha(PRIOR / 'orb_signal.py'), 'native_ohlc_rejected_rows': {s: source_rows[s] - len(f) for s, f in frames.items()}, 'checks': rows, 'scope': 'First session at 10:00 ET each month; exact feature and flat-state decision prefix parity after native OHLC validation, not proof of source-vintage completeness or every filled state', 'independent_oos': False})
    print('PREFIX', len(rows), 'cuts', len(rows) * len(frames), 'symbol observations', flush=True)

if __name__ == '__main__':
    main()
