"""Independent vector reconstruction from untouched provider rows.

Does not import the normalizer. Verifies supplied-history arithmetic and source
binding across every output row; it does not certify legal share entitlements.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent


def load(p):
    return json.loads(Path(p).read_text())


def digest(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def run():
    inventory = load(HERE / 'unit_inventory.json')
    summary = load(HERE / 'normalization_summary.json')
    plan = load(HERE / 'normalization_plan.json')
    errors = []
    for path, expected in plan['inputs'].items():
        if digest(path) != expected:
            errors.append('INPUT_CHANGED:' + path)
    for name, key in [('normalize_candidates.py', 'code_sha256'), ('price_units.py', 'normalizer_sha256')]:
        if digest(HERE / name) != plan[key]:
            errors.append('CODE_CHANGED:' + name)
    if digest(summary['file']) != summary['sha256'] or digest(HERE / 'normalization_plan.json') != summary['plan_sha256']:
        errors.append('OUTPUT_OR_PLAN_CHANGED')
    original = pd.read_parquet(inventory['release_subset_file'])
    original_groups = {label: frame.sort_values('date').reset_index(drop=True) for label, frame in original.groupby('ticker', sort=False)}
    output = pq.ParquetFile(summary['file'])
    counts = Counter()
    seen = set()
    worst_relative_error = 0.
    for i in range(output.num_row_groups):
        result = output.read_row_group(i).to_pandas()
        symbols = set(result.historical_symbol)
        if len(symbols) != 1:
            errors.append('MIXED_OUTPUT_GROUP')
            continue
        symbol = next(iter(symbols))
        if symbol in seen or symbol not in inventory['members']:
            errors.append('DUPLICATE_OR_UNEXPECTED_SYMBOL:' + symbol)
            continue
        seen.add(symbol)
        label = inventory['members'][symbol]['package_label']
        source = original_groups[label]
        if len(source) != len(result) or not np.array_equal(source.date.dt.strftime('%Y-%m-%d'), result.date):
            errors.append('ROW_ALIGNMENT:' + symbol)
            continue
        if set(result.package_label) != {label} or not np.array_equal(result.provider_source, source.source):
            errors.append('SOURCE_LABEL:' + symbol)
        if result.error.notna().any():
            errors.append('UNEXPECTED_INVALID_PRICE:' + symbol)
        multiplier = np.ones(len(source))
        yahoo = source.source.eq('yahoo').to_numpy()
        for event in source.loc[source.stock_splits.notna() & ~source.stock_splits.isin([0., 1.])].itertuples(index=False):
            if event.date.strftime('%Y-%m-%d') > plan['quote_basis_date']:
                errors.append('EVENT_AFTER_BASIS:' + symbol)
            earlier_yahoo_rows = (source.date < event.date).to_numpy() & yahoo
            multiplier[earlier_yahoo_rows] *= event.stock_splits
        represented_multiplier = result.unit_factor_numerator.astype(float).to_numpy() / result.unit_factor_denominator.astype(float).to_numpy()
        if not np.allclose(multiplier, represented_multiplier, atol=0., rtol=1e-12):
            errors.append('MULTIPLIER:' + symbol)
        for field in ['open', 'high', 'low', 'close']:
            observed = result['nominal_candidate_' + field].astype(float).to_numpy()
            provider = result['provider_' + field].astype(float).to_numpy()
            raw = source[field].to_numpy(dtype=float)
            if not np.array_equal(raw, provider):
                errors.append('PROVIDER_VALUE_CHANGED:' + symbol + ':' + field)
            expected = raw * multiplier
            rel_error = np.abs(observed / expected - 1)
            worst_relative_error = max(worst_relative_error, float(rel_error.max()))
            if not np.all(np.isfinite(observed) & (observed > 0)) or not np.allclose(observed, expected, atol=0., rtol=1e-12):
                errors.append('RESTORED_PRICE:' + symbol + ':' + field)
            counts['price_values_recomputed'] += len(raw)
        changed = int(np.sum(multiplier != 1.))
        if summary['members'][symbol]['rows'] != len(source) or summary['members'][symbol].get('factor_not_one', 0) != changed:
            errors.append('MEMBER_COUNTS:' + symbol)
        counts['rows'] += len(result)
        counts['factor_not_one'] += changed
        counts['securities'] += 1
        counts['zero_volume_provider_rows_not_granted_tradability'] += int(source.volume.eq(0).sum())
    if seen != set(inventory['members']):
        errors.append('HISTORICAL_UNIVERSE_CHANGED')
    if summary['counts']['rows'] != counts['rows'] or summary['counts']['factor_not_one'] != counts['factor_not_one']:
        errors.append('TOTAL_COUNTS')
    evidence = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS_ALL_ROW_PRICE_UNIT_ARITHMETIC_ONLY' if not errors else 'FAIL',
        'counts': dict(counts), 'max_relative_error': worst_relative_error,
        'relative_tolerance': 1e-12, 'errors': errors, 'code_sha256': digest(__file__),
        'sources': {str(HERE / n): digest(HERE / n) for n in
            ['unit_inventory.json', 'normalization_plan.json', 'normalization_summary.json']},
        'nominal_units_independently_confirmed_against_exchange_prints': False,
        'vendor_adjustment_history_completeness_verified': False,
        'legal_entitlements_volume_dividends_cash_and_tradability_verified': False,
        'strategy_returns_computed': False, 'orders_enabled': False}
    with (HERE / 'normalization_verification.json').open('x') as f:
        json.dump(evidence, f, indent=2, sort_keys=True)
        f.write('\n')
    print({k: evidence[k] for k in ['status', 'counts', 'max_relative_error', 'errors']})
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
