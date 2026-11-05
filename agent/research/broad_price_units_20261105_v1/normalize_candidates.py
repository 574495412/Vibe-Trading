"""Generate nominal-price candidates without equity/action/cash admission."""
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import math
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from .inventory import HERE, read, save, sha
from .price_units import PriceBasis, VendorPriceAdjustment, restore_ohlc_under_supplied_history

FIELDS = ['historical_symbol', 'package_label', 'date', 'provider_source', 'price_basis',
          'quote_basis_date', 'unit_factor_numerator', 'unit_factor_denominator',
          'provider_open', 'provider_high', 'provider_low', 'provider_close',
          'nominal_candidate_open', 'nominal_candidate_high', 'nominal_candidate_low', 'nominal_candidate_close',
          'error']


def run():
    inventory = read(HERE / 'unit_inventory.json')
    subset = Path(inventory['release_subset_file'])
    if sha(subset) != inventory['release_subset_sha256']:
        raise ValueError('Candidate subset changed')
    receipt_path = HERE.parent / 'high_quality_factors/public_backfill_20261104/JOHNBRICK_DOWNLOAD_RECEIPT.json'
    asset = next(r for r in read(receipt_path)['assets'] if r['name'] == 'prices.parquet')
    basis_date = date.fromisoformat(asset['upstream_updated_at'][:10])
    frame = pd.read_parquet(subset)
    grouped = {label: group.sort_values('date') for label, group in frame.groupby('ticker', sort=False)}
    histories = {}
    for symbol, member in inventory['members'].items():
        group = grouped[member['package_label']]
        events = []
        for row in group.itertuples(index=False):
            if not pd.notna(row.stock_splits) or row.stock_splits in (0, 1):
                continue
            if not math.isfinite(row.stock_splits) or row.stock_splits <= 0:
                raise ValueError('Invalid provider adjustment')
            # Preserve the field as published; no legal fraction is inferred.
            factor = Fraction(Decimal(str(row.stock_splits)))
            events.append({'date': row.date.date().isoformat(), 'numerator': factor.numerator,
                'denominator': factor.denominator, 'observed_field': str(row.stock_splits),
                'source': f'{inventory["release_subset_sha256"]}:{member["package_label"]}:{row.date.date().isoformat()}'})
        histories[symbol] = events
    save(HERE / 'normalization_plan.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'quote_basis_date': basis_date.isoformat(),
        'basis_date_source': 'Pinned release asset upstream_updated_at; a research assumption, not verified vendor rebuild provenance.',
        'source_kind_assumptions': {'yahoo': PriceBasis.ADJUSTED_BY_EVENT_FACTORS.value,
            'tiingo': PriceBasis.NOMINAL.value, 'tiingo-patch': PriceBasis.NOMINAL.value},
        'adjustment_histories_as_published': histories,
        'provider_split_field_is_not_a_legal_share_ratio': True,
        'adjusted_close_not_used': True, 'volume_and_dividend_units_not_converted': True,
        'inputs': {str(subset): sha(subset), str(HERE / 'unit_inventory.json'): sha(HERE / 'unit_inventory.json'),
            str(receipt_path): sha(receipt_path)},
        'code_sha256': sha(__file__), 'normalizer_sha256': sha(HERE / 'price_units.py'),
        'strategy_returns_computed': False, 'execution_admitted': False, 'orders_enabled': False})
    path = HERE / 'nominal_price_candidates.parquet'
    if path.exists():
        raise FileExistsError(path)
    schema = pa.schema([(name, pa.string()) for name in FIELDS])
    counts = Counter()
    by_symbol = {}
    with pq.ParquetWriter(path, schema) as writer:
        for symbol, member in inventory['members'].items():
            label = member['package_label']
            group = grouped[label]
            events = [VendorPriceAdjustment(date.fromisoformat(e['date']),
                Fraction(e['numerator'], e['denominator']), e['source']) for e in histories[symbol]]
            rows, local = [], Counter()
            for original in group.to_dict('records'):
                day = original['date'].date()
                source = original['source']
                basis = {'yahoo': PriceBasis.ADJUSTED_BY_EVENT_FACTORS,
                         'tiingo': PriceBasis.NOMINAL, 'tiingo-patch': PriceBasis.NOMINAL}.get(source, PriceBasis.UNKNOWN)
                row = {name: None for name in FIELDS}
                row.update({'historical_symbol': symbol, 'package_label': label, 'date': day.isoformat(),
                    'provider_source': source, 'price_basis': basis.value, 'quote_basis_date': basis_date.isoformat()})
                for field in ['open', 'high', 'low', 'close']:
                    row['provider_' + field] = str(original[field]) if pd.notna(original[field]) else None
                try:
                    quoted = {field: Decimal(str(original[field])) for field in ['open', 'high', 'low', 'close']}
                    restored = restore_ohlc_under_supplied_history(quoted, bar_date=day,
                        quote_basis_date=basis_date, basis=basis, adjustments=events)
                    row['unit_factor_numerator'] = str(restored.multiplier.numerator)
                    row['unit_factor_denominator'] = str(restored.multiplier.denominator)
                    for field, value in restored.prices.items():
                        row['nominal_candidate_' + field] = str(value)
                    local['valid_price_candidates'] += 1
                    local['factor_not_one'] += int(restored.multiplier != 1)
                except (ValueError, TypeError, ArithmeticError) as exc:
                    row['error'] = f'{type(exc).__name__}: {exc}'
                    local['invalid_or_unknown_price_rows'] += 1
                rows.append(row)
            writer.write_table(pa.Table.from_pylist(rows, schema=schema))
            local['rows'] += len(rows)
            by_symbol[symbol] = dict(local)
            counts.update(local)
    save(HERE / 'normalization_summary.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PRICE_UNIT_CANDIDATES_UNDER_PUBLISHER_HISTORY_NOT_EXECUTION_ADMISSION',
        'counts': dict(counts), 'members': by_symbol, 'file': str(path), 'sha256': sha(path),
        'plan_sha256': sha(HERE / 'normalization_plan.json'), 'orders_enabled': False,
        'no_security_removed': True, 'shareholder_entitlements_not_inferred': True,
        'volume_dividends_cash_delivery_and_tradability_not_verified': True})
    print(dict(counts))


if __name__ == '__main__':
    run()
