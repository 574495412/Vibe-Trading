"""Independently compare the entire subset to the pinned release and captures."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent


def load(p):
    return json.loads(Path(p).read_text())


def digest(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(1048576), b''):
            h.update(b)
    return h.hexdigest()


def run():
    plan = load(HERE / 'inventory_plan_v2.json')
    inventory = load(HERE / 'unit_inventory.json')
    errors = []
    for p, expected in plan['source_files'].items():
        if digest(p) != expected:
            errors.append('SOURCE_CHANGED:' + p)
    source_path = next(p for p in plan['source_files'] if p.endswith('prices.parquet'))
    direct = pq.read_table(source_path, filters=[
        ('ticker', 'in', list(plan['label_mapping_leads'].values())),
        ('date', '>=', pd.Timestamp(plan['period'][0])), ('date', '<=', pd.Timestamp(plan['period'][1])),
    ]).to_pandas().sort_values(['ticker', 'date'], kind='stable').reset_index(drop=True)
    subset = pd.read_parquet(inventory['release_subset_file']).sort_values(['ticker', 'date'], kind='stable').reset_index(drop=True)
    if not direct.equals(subset):
        errors.append('SUBSET_DIFFERS_FROM_ORIGINAL_RELEASE')
    if len(direct) != inventory['release_subset_rows'] or dict(Counter(direct.source)) != inventory['source_counts']:
        errors.append('SUBSET_COUNTS')
    if set(inventory['members']) != set(plan['historical_cohort']):
        errors.append('HISTORICAL_COHORT_CHANGED')
    captures_checked = 0
    for symbol, member in inventory['members'].items():
        if member['package_label'] != plan['label_mapping_leads'][symbol]:
            errors.append('ALIAS_CHANGED:' + symbol)
        if digest(member['candidate_price_file']) != member['candidate_price_sha256']:
            errors.append('CAPTURE_CHANGED:' + symbol)
        captures_checked += 1
        rows = direct[direct.ticker == member['package_label']]
        if len(rows) != member['release_rows'] or dict(Counter(rows.source)) != member['source_counts']:
            errors.append('PER_SECURITY_COUNTS:' + symbol)
    # The original unrelated PARA capture must never enter the comparison.
    para = inventory['members']['PARA']
    if not para['original_wrong_issuer_quarantined'] or para['overlap_rows'] != 0:
        errors.append('PARA_QUARANTINE_BYPASSED')
    report = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'PASS_PINNED_RELEASE_EXTRACTION' if not errors else 'FAIL',
        'source_rows_verified': len(direct), 'source_fields_per_row': len(direct.columns),
        'historical_security_labels': len(inventory['members']), 'captured_charts_hash_checked': captures_checked,
        'errors': errors, 'original_release_sha256': digest(source_path),
        'code_sha256': digest(__file__), 'security_identity_or_vendor_accuracy_verified': False, 'orders_enabled': False}
    with (HERE / 'inventory_verification.json').open('x') as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write('\n')
    print({k: report[k] for k in ['status', 'source_rows_verified', 'source_fields_per_row', 'historical_security_labels', 'errors']})
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    run()
