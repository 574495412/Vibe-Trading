"""Inventory units and action candidates across the unchanged historical cohort.

No adjusted-close strategy returns are computed. Agreement with Yahoo-derived
release rows is a same-lineage consistency check, not independent validation.
"""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import csv
import hashlib
import json
import math
import pandas as pd
import pyarrow.dataset as ds
from ..broad_security_lifecycle_20261105_v1.inventory import alias_literals

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent / 'broad_universe_source_audit_20261105_v1'
LIFE = HERE.parent / 'broad_security_lifecycle_20261105_v1'
RELEASE = HERE.parent / 'high_quality_factors/data/public_backfill_20261104/johnbrick/prices.parquet'
CUTOFF = '2026-09-30'


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''):
            h.update(b)
    return h.hexdigest()


def save(p, d):
    with Path(p).open('x') as f:
        json.dump(d, f, indent=2, sort_keys=True, allow_nan=False)
        f.write('\n')


def chart(path):
    result = read(path).get('chart', {}).get('result')
    return result[0] if result and len(result) == 1 else None


def day(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat()


def run():
    anchors = read(AUDIT / 'anchor_security_links_v2.json')['members']
    aliases = alias_literals(LIFE / 'github_source/bridge_membership.py.txt')
    mapping = {s: aliases.get(s, s).replace('.', '-') for s in sorted(anchors)}
    capture = {r['symbol']: r for r in read(AUDIT / 'price_capture_summary.json')['results']}
    supplemental = read(AUDIT / 'alias_price_coverage.json')['members']
    with (LIFE / 'github_source/spinoffs.csv').open() as f:
        spin_rows = list(csv.DictReader(f))
    original_receipt = read(HERE.parent / 'high_quality_factors/public_backfill_20261104/JOHNBRICK_DOWNLOAD_RECEIPT.json')
    expected_sha = next(r['sha256'] for r in original_receipt['assets'] if r['name'] == 'prices.parquet')
    if sha(RELEASE) != expected_sha:
        raise ValueError('Pinned price release changed')
    source_paths = [RELEASE, AUDIT / 'price_coverage.json', AUDIT / 'anchor_security_links_v2.json',
        AUDIT / 'price_capture_summary.json', AUDIT / 'alias_price_coverage.json',
        LIFE / 'github_source/bridge_membership.py.txt', LIFE / 'github_source/spinoffs.csv']
    plan = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'historical_cohort': sorted(anchors), 'label_mapping_leads': mapping,
        'period': ['2020-01-01', '2026-11-05'], 'economic_cutoff': CUTOFF,
        'source_files': {str(p): sha(p) for p in source_paths},
        'code_sha256': sha(__file__), 'package_label_is_not_security_identity': True,
        'wrong_current_PARA_quarantined': True, 'future_actions_are_unit_audit_only': True,
        'new_factor_returns_computed': False, 'orders_enabled': False}
    plan['repair_of_first_attempt'] = {
        'original_plan_sha256': sha(HERE / 'inventory_plan.json'),
        'original_code_sha256': sha(HERE / 'inventory_attempt1.py'),
        'reason': 'Alias capture filenames use historical__current, not historical alone; first attempt stopped before results.',
        'source_selection_and_period_unchanged': True,
    }
    save(HERE / 'inventory_plan_v2.json', plan)
    frame = ds.dataset(RELEASE, format='parquet').to_table(filter=
        ds.field('ticker').isin(list(mapping.values())) &
        (ds.field('date') >= pd.Timestamp(plan['period'][0])) &
        (ds.field('date') <= pd.Timestamp(plan['period'][1]))).to_pandas()
    # Keep exact provider fields; no normalization, prices, splits or dividends are changed.
    subset_path = HERE / 'release_subset.parquet'
    if subset_path.exists():
        if not frame.equals(pd.read_parquet(subset_path)):
            raise ValueError('Previously extracted subset differs from the unchanged source selection')
    else:
        frame.to_parquet(subset_path, index=False)
    groups = {k: v.sort_values('date') for k, v in frame.groupby('ticker', sort=False)}
    action_leads = {}

    def add(symbol, date, provider, details):
        if not plan['period'][0] <= date <= plan['period'][1]:
            return
        key = symbol + '__' + date
        row = action_leads.setdefault(key, {'symbol': symbol, 'date': date, 'sources': [],
            'role': 'POST_CUTOFF_UNITS_ONLY' if date > CUTOFF else
                    'ACCOUNT_WINDOW' if date >= '2022-12-30' else 'WARMUP_WINDOW',
            'legal_kind_verified': False, 'holdings_ratio_verified': False})
        row['sources'].append({'provider': provider, 'details': details})

    inventory = {}
    for symbol, label in mapping.items():
        group = groups.get(label, frame.iloc[:0])
        release_bars = {r['date'].date().isoformat(): r for r in group.to_dict('records')}
        for date, row in release_bars.items():
            factor = row['stock_splits']
            if pd.notna(factor) and factor > 0 and factor != 1:
                add(symbol, date, 'PINNED_RELEASE', {'observed_stock_splits_field': factor,
                    'row_source': row['source'], 'semantic_type_not_inferred': True})
        price_path = AUDIT / 'price_candidates' / (symbol + '.json')
        expected = capture[symbol]['sha256']
        if symbol in supplemental:
            current = supplemental[symbol]['documented_change']['symbol']
            price_path = AUDIT / 'alias_price_candidates' / (symbol + '__' + current + '.json')
            expected = supplemental[symbol]['receipt']['sha256']
        if sha(price_path) != expected:
            raise ValueError('Current price candidate changed: ' + symbol)
        item = chart(price_path) if symbol != 'PARA' else None
        comparisons = []
        overlaps_by_source = Counter()
        if item:
            quote = item['indicators']['quote'][0]
            for i, epoch in enumerate(item.get('timestamp', [])):
                date = day(epoch)
                old = release_bars.get(date)
                if old is None or date > CUTOFF:
                    continue
                newer = quote['close'][i]
                if newer is None or not math.isfinite(newer) or newer <= 0 or not math.isfinite(old['close']) or old['close'] <= 0:
                    continue
                comparisons.append(newer / old['close'])
                overlaps_by_source[old['source']] += 1
            for event in item.get('events', {}).get('splits', {}).values():
                add(symbol, day(event['date']), 'CAPTURED_YAHOO_CHART', event)
        for row in spin_rows:
            if row['ticker'] == label:
                add(symbol, row['ex_date'], 'PUBLISHER_SPINOFF_METADATA_NOT_PRIMARY_LEGAL_EVIDENCE', row)
        ratio = pd.Series(comparisons, dtype=float)
        median = float(ratio.median()) if len(ratio) else None
        inventory[symbol] = {
            'package_label': label, 'candidate_price_file': str(price_path),
            'candidate_price_sha256': expected, 'original_wrong_issuer_quarantined': symbol == 'PARA',
            'release_rows': len(group), 'release_first': str(group.date.min().date()) if len(group) else None,
            'release_last': str(group.date.max().date()) if len(group) else None,
            'source_counts': dict(Counter(group.source)),
            'overlap_rows': len(comparisons), 'overlap_by_release_source': dict(overlaps_by_source),
            'newer_close_over_release_close_median': median,
            'ratio_min': float(ratio.min()) if len(ratio) else None,
            'ratio_max': float(ratio.max()) if len(ratio) else None,
            'max_relative_deviation_from_median': float((ratio / median - 1).abs().max()) if len(ratio) else None,
            'overlap_comparison_is_not_independent_vendor_validation': True,
            'nominal_price_units_verified': False, 'execution_admitted': False,
        }
    save(HERE / 'action_leads.json', {'events': sorted(action_leads.values(), key=lambda r: (r['symbol'], r['date'])),
        'plan_sha256': sha(HERE / 'inventory_plan_v2.json'), 'source_metadata_is_not_legal_proof': True,
        'candidate_count': len(action_leads), 'orders_enabled': False})
    save(HERE / 'unit_inventory.json', {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'members': inventory, 'historical_cohort_count': len(inventory),
        'release_subset_file': str(subset_path), 'release_subset_sha256': sha(subset_path),
        'release_subset_rows': len(frame), 'source_counts': dict(Counter(frame.source)),
        'action_leads_count': len(action_leads), 'plan_sha256': sha(HERE / 'inventory_plan_v2.json'),
        'missing_members_removed': False, 'strategy_returns_computed': False, 'orders_enabled': False})
    print({'historical_members': len(inventory), 'release_rows': len(frame),
        'no_release_rows': [s for s, r in inventory.items() if not r['release_rows']],
        'action_leads': len(action_leads), 'action_roles': dict(Counter(r['role'] for r in action_leads.values())),
        'source_counts': dict(Counter(frame.source))})


if __name__ == '__main__':
    run()
