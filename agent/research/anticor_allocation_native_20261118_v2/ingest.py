"""Reuse the parent's exact sources and thirteen completed document reads.

Zero network requests, zero DocReader calls, zero renders and no source
execution occur here. Parent raw receipts/readback/metadata remain byte exact;
the new metadata explicitly identifies inherited evidence rather than new work.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil


HERE = Path(__file__).resolve().parent
PARENT = HERE.with_name('anticor_allocation_native_20261118_v1')
PROTOCOL_SHA = 'b9d4a76fc8a4b18f739a0cf49fff1bf1436a7c7a5a9d2270da661d749baae1f1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def main():
    assert sha(HERE / 'protocol.json') == PROTOCOL_SHA
    source_root = PARENT / 'references'
    watched = {str(f): sha(f) for f in source_root.rglob('*') if f.is_file()}
    for name in ['native_document_readback.json', 'source_metadata.json', 'source_receipts.json']:
        watched[str(PARENT / name)] = sha(PARENT / name)
    shutil.copytree(source_root, HERE / 'references')
    refs = HERE / 'references'
    for name in ['native_document_readback.json', 'source_metadata.json', 'source_receipts.json']:
        shutil.copyfile(PARENT / name, refs / ('parent_' + name))
        assert sha(PARENT / name) == sha(refs / ('parent_' + name))
    shutil.copyfile(PARENT / 'native_document_readback.json', HERE / 'native_document_readback.json')
    documents = json.loads((HERE / 'native_document_readback.json').read_text())
    assert len(documents) == 13
    assert all(row['result']['status'] == 'ok' and not row['result']['truncated'] for row in documents)
    receipts = []
    for original in json.loads((PARENT / 'source_receipts.json').read_text()):
        target = refs / Path(original['path']).name
        assert sha(target) == original['sha256']
        receipts.append({**original, 'path': str(target),
            'parent_normalized_receipt': original,
            'parent_normalized_receipts_path': str(PARENT / 'source_receipts.json'),
            'parent_normalized_receipts_sha256': sha(PARENT / 'source_receipts.json'),
            'current_study_HTTP_requests': 0,
            'current_transfer': 'byte_exact_parent_copy; no new request'})
    save(HERE / 'source_receipts.json', receipts)
    parent_metadata = json.loads((PARENT / 'source_metadata.json').read_text())
    metadata = {
        'status': 'parent_source_and_native_readback_reused_without_new_calls',
        'completed_at': datetime.now(timezone.utc).isoformat(),
        'protocol_sha256': PROTOCOL_SHA,
        'source_commit': parent_metadata['source_commit'], 'source_files': 5,
        'sources': receipts,
        'parent_study': str(PARENT),
        'parent_protocol_sha256': '953b6403f824f2c14a16221ea01a435d5dcd57f35ad6452db6a12eec5336ea7b',
        'parent_source_metadata_sha256': sha(PARENT / 'source_metadata.json'),
        'parent_native_document_readback_sha256': sha(PARENT / 'native_document_readback.json'),
        'parent_source_receipts_sha256': sha(PARENT / 'source_receipts.json'),
        'parent_metadata_byte_exact_copy': str(refs / 'parent_source_metadata.json'),
        'parent_readback_byte_exact_copy': str(refs / 'parent_native_document_readback.json'),
        'native_readback_byte_exact_parent_copy': True,
        'readback_arguments_refer_to_unchanged_parent_files': True,
        'native_DocReader_calls': 0, 'native_text_calls': 0, 'native_PDF_calls': 0,
        'reused_parent_native_DocReader_calls': 13,
        'reused_parent_text_calls': 5, 'reused_parent_PDF_calls': 8,
        'reused_status_counts': {'ok': 13}, 'reused_truncated_calls': 0,
        'reused_OCR_pages': 0, 'reused_skipped_pages': 0,
        'prior_discovery_fresh_script_GETs': 2, 'earlier_CORN_sources_copied': 3,
        'current_ingestion_HTTP_requests': 0, 'current_render_calls': 0,
        'parent_initial_capture_failure_retained': parent_metadata['prior_initial_capture_failure'],
        'source_license': parent_metadata['source_license'],
        'archived_source_imported_or_executed': False, 'outbound_feedback_messages': 0,
        'source_reference_only_independent_native_mathematics': True,
        'fixed_source_bytes_pre2023_certified': False,
        'source_method': parent_metadata['source_method'], 'paper': parent_metadata['paper'],
        'parent_local_adaptations_retained': parent_metadata['local_adaptations'],
        'v2_native_numeric_extension': {
            'old_source_operation': 'b + incoming - outgoing',
            'new_equivalent_real_arithmetic': 'retained=b for no-outgoing donors else0; newb=retained+incoming',
            'claims_direction_window_and_donor_proportions_unchanged': True,
            'not_bitwise_upstream_conformance': True,
            'no_clipping_normalization_economic_parameter_change': True,
            'parent_v1_failed_native_UNKNOWN_preserved': True},
        'financial_or_SEC_or_market_or_event_requests': 0,
        'new_features_or_accounts_in_this_script': 0,
    }
    save(HERE / 'source_metadata.json', metadata)
    assert all(sha(file) == digest for file, digest in watched.items())
    save(HERE / 'source_reuse_receipt.json', dict(
        status='byte_exact_parent_reuse', parent_files_unchanged=True,
        parent_file_sha256=watched, current_DocReader_calls=0, current_HTTP_requests=0,
        reused_parent_DocReader_calls=13, current_render_calls=0,
        new_protocol_sha256=sha(HERE / 'protocol.json')))
    print('ANTICOR_V2_SOURCE_REUSED', 'parent_DocReader=13', 'new_DocReader=0', 'HTTP=0', flush=True)


if __name__ == '__main__':
    main()
