"""Explicit, versioned financial inheritance for individually reviewed amendments.

This is an allowlist of reviewed filings, never a generic 10-K/A fallback.
All proof artifacts are copied into each new capture and bound by SHA256.
"""
from __future__ import annotations
import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stamp(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Resolution timestamp requires timezone')
    return result.astimezone(timezone.utc)


def inside(root, relative):
    path = (Path(root) / relative).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError('Resolution artifact escapes its snapshot')
    return path


def freeze(output, policy_path):
    output = Path(output)
    policy_path = Path(policy_path)
    policy = json.loads(policy_path.read_text())
    target = output / 'reviewed_inputs'
    target.mkdir()
    shutil.copyfile(policy_path, target / 'policy.json')
    shutil.copyfile(Path(__file__), output / 'reviewed_amendments.py')
    files = []
    for name, artifact in policy['artifacts'].items():
        source = Path(artifact['source_path'])
        if sha(source) != artifact['sha256']:
            raise ValueError('Reviewed source changed: ' + name)
        if Path(artifact['snapshot_name']).name != artifact['snapshot_name']:
            raise ValueError('Artifact destination must be a basename')
        destination = target / artifact['snapshot_name']
        if destination.exists():
            raise ValueError('Duplicate resolution artifact destination')
        shutil.copyfile(source, destination)
        files.append({'name': name, 'file': str(destination.relative_to(output)), 'sha256': sha(destination)})
    return {'schema': 'reviewed-financial-amendment-capture.v1',
            'revision_id': policy['revision_id'],
            'policy_file': 'reviewed_inputs/policy.json', 'policy_sha256': sha(target / 'policy.json'),
            'module_file': 'reviewed_amendments.py', 'module_sha256': sha(output / 'reviewed_amendments.py'),
            'artifacts': files}


def load(output, binding, base_policy_sha256):
    output = Path(output)
    for path_key, sha_key in [('policy_file', 'policy_sha256'), ('module_file', 'module_sha256')]:
        if sha(inside(output, binding[path_key])) != binding[sha_key]:
            raise ValueError('Frozen resolution policy/code changed')
    policy = json.loads(inside(output, binding['policy_file']).read_text())
    if policy['schema'] != 'reviewed-financial-amendment-policy.v1' or policy['orders_enabled'] is not False:
        raise ValueError('Invalid research-only resolution policy')
    if policy['base_policy_sha256'] != base_policy_sha256 or policy['revision_id'] != binding['revision_id']:
        raise ValueError('Resolution does not extend this frozen policy')
    artifacts = {}
    for record in binding['artifacts']:
        name = record['name']
        if name in artifacts or name not in policy['artifacts']:
            raise ValueError('Unexpected or duplicate resolution proof')
        path = inside(output, record['file'])
        expected = policy['artifacts'][name]['sha256']
        if record['sha256'] != expected or sha(path) != expected:
            raise ValueError('Frozen resolution evidence changed')
        artifacts[name] = path
    if set(artifacts) != set(policy['artifacts']):
        raise ValueError('Missing resolution evidence')
    for entry in policy['entries']:
        review = json.loads(artifacts[entry['review_artifact']].read_text())
        receipt = json.loads(artifacts[entry['financial_receipt_artifact']].read_text())
        if review['financial_accession'] != entry['financial_accession'] or review['frozen_fundamental_status']['accession'] != entry['amendment_accession']:
            raise ValueError('Review accession mismatch')
        if (review['symbol'] != entry['symbol'] or review['frozen_fundamental_status']['period_end'] != entry['period_end']
                or review['amendment_source'] != entry['amendment_source']
                or review['actual_reviewed_at'] != entry['reviewed_at_utc']
                or receipt['url'] != review['original_receipt']['url']):
            raise ValueError('Review identity, period, source or time mismatch')
        if review['original_fields_usd'] != entry['verified_fields_usd'] or receipt['status'] != 200:
            raise ValueError('Review value/receipt mismatch')
        if sha(artifacts[entry['financial_document_artifact']]) != review['original_receipt']['sha256'] or receipt['sha256'] != review['original_receipt']['sha256']:
            raise ValueError('Original financial document hash mismatch')
        if stamp(review['actual_reviewed_at']) > stamp(policy['registered_at_utc']):
            raise ValueError('Review occurs after policy registration')
    return {'policy': policy, 'binding': binding, 'artifacts': artifacts}


def resolve(base, facts, submissions, asof, rules, annual_selector, package):
    """Preserve unknown unless every reviewed chain and source-value guard holds."""
    policy = package['policy']
    if asof < stamp(policy['registered_at_utc']) or base.get('status') != 'UNKNOWN':
        return base
    if facts is None or submissions is None:
        return base
    cik = str(submissions.get('cik', '')).zfill(10)
    entries = [entry for entry in policy['entries'] if entry['cik'] == cik and entry['amendment_accession'] == base.get('accession')]
    if not entries:
        return base
    if len(entries) != 1:
        raise ValueError('Ambiguous reviewed amendment')
    entry = entries[0]
    if str(facts.get('cik', '')).zfill(10) != cik or base.get('filing_form') != '10-K/A' or base.get('period_end') != entry['period_end']:
        return base
    if not base.get('reason', '').startswith('latest_annual_missing_or_conflicting_'):
        return base
    columns = submissions['filings']['recent']
    if len({len(values) for values in columns.values()}) != 1:
        raise ValueError('Malformed filing chain')
    rows = [dict(zip(columns, values)) for values in zip(*columns.values())]
    annual = []
    for row in rows:
        if row.get('reportDate') != entry['period_end'] or row['form'] not in rules['annual_forms']:
            continue
        available = stamp(row['acceptanceDateTime']) + timedelta(hours=rules['availability_delay_hours'])
        if available <= asof:
            annual.append((available, row['accessionNumber'], row))
    annual.sort(key=lambda item: (item[0], item[1]))
    if [row[1] for row in annual] != [entry['financial_accession'], entry['amendment_accession']]:
        return base  # An intervening or later same-year filing requires a new review.
    if annual[0][2]['form'] != '10-K' or annual[1][2]['form'] != '10-K/A':
        return base
    gaap = facts.get('facts', {}).get(rules['taxonomy'], {})
    for field in ['cfo', 'income', 'assets']:
        if any(row.get('accn') == entry['amendment_accession']
               for values in gaap.get(rules[field + '_tag'], {}).get('units', {}).values() for row in values):
            return base  # Reviewed amendment had no such facts; any change blocks inheritance.
    selected = copy.deepcopy(submissions)
    selected['filings']['recent'] = {key: [annual[0][2][key]] for key in columns}
    financial = annual_selector(facts, selected, asof, rules)
    if financial.get('status') != 'AVAILABLE' or financial['accession'] != entry['financial_accession']:
        return base  # Freshness stays anchored to the original financial filing.
    if financial['annual_start'] != entry['annual_start'] or any(
        Decimal(financial['facts_usd'][key]) != Decimal(entry['verified_fields_usd'][key]) for key in ['cfo', 'income', 'assets']
    ):
        return base
    return {**financial, 'raw_filing_values_independently_verified': True,
            'resolution_available_at_utc': policy['registered_at_utc'],
            'input_resolution': {'revision_id': policy['revision_id'],
                'policy_sha256': package['binding']['policy_sha256'],
                'latest_annual_accession': entry['amendment_accession'],
                'latest_annual_filing_available_at_utc': base['filing_available_at_utc'],
                'financial_accession': entry['financial_accession'],
                'reviewed_at_utc': entry['reviewed_at_utc'],
                'registered_at_utc': policy['registered_at_utc'],
                'rule': 'EXACT_REVIEWED_NONFINANCIAL_AMENDMENT_ONLY',
                'amendment_review_source': entry['amendment_source'],
                'amendment_original_bytes_locally_available': False,
                'evidence_limit': 'Manual primary-SEC explanatory-note review; original financial iXBRL and verified values are locally frozen. No generic amendment classifier or historical-vintage claim.'}}
