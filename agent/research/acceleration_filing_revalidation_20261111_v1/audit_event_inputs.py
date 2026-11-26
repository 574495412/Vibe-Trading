"""Rebuild the frozen manifest from authenticated SEC filing-index archives."""
import sys
import pandas as pd
from common import HERE, ROOT, read, save, sha


def main():
    old = HERE.parent / 'topk_dropout_native_20261106_v1'
    # Isolated read-only helper process: the original module's convenience
    # imports must resolve to its own owner, not this campaign's CLI runner.
    sys.path.insert(0, str(ROOT / 'agent'))
    sys.path.insert(0, str(old))
    from filing_response import event_manifest
    reference_path = HERE.parent / 'high52_momentum_native_20261106_v1/inputs/US/factors/MOM.csv'
    reference = pd.read_csv(reference_path, index_col=0, parse_dates=True)
    target = HERE / 'runtime/rebuilt_event_manifest.json'
    rebuilt, sources = event_manifest(HERE.parent, reference, sha, save, target, connect_successors=True)
    original = old / 'runtime/acceleration_filing_v1/filing_event_manifest.json'
    assert rebuilt == read(original)
    archive = HERE.parent / 'quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json'
    # sealed_filings has already authenticated every consumed submission/shard.
    # Retain the manifest's source index, including missing/unconsumed entries,
    # without claiming the archive is a complete vintage of SEC delivery.
    save(HERE / 'runtime/event_input_audit.json', {'manifest_exactly_rebuilt': True,
         'symbols': len(rebuilt), 'admitted_event_cells': sum(len(v) for v in rebuilt.values()),
         'original_manifest_sha256': sha(original), 'rebuilt_manifest_sha256': sha(target),
         'sources': sources, 'source_index_sha256': sha(archive), 'reference_sha256': sha(reference_path),
         'code_sha256': {str(p): sha(p) for p in [old / 'filing_response.py', old / 'preflight_item202.py']},
         'claim': 'Authenticated archived filing indices and same admitted windows; not complete historical API-vintage certification'})
    print('EVENT_MANIFEST_REBUILT', sum(len(v) for v in rebuilt.values()), 'cells', flush=True)


if __name__ == '__main__':
    main()
