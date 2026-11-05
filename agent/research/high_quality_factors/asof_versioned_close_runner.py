"""Version-aware raw-close wrapper around the unadmitted account fixture.

All file and normalized hashes are local integrity checks, not timestamps,
signatures, licenses, market-source authentication or admission evidence.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import os
import pandas as pd

from research.high_quality_factors.asof_raw_close import RawCloseSelection, select_raw_close_asof, audit_raw_close_asof
from research.high_quality_factors.asof_research_runner import run_asof_fixture, summarize_asof_run
from research.high_quality_factors.asof_zero_fee_comparison import run_zero_fee_comparison, summarize_zero_fee_comparison
from research.high_quality_factors.asof_account_export import export_asof_run, verify_asof_export
from research.high_quality_factors.asof_zero_fee_export import export_zero_fee_comparison, verify_zero_fee_export
from research.high_quality_factors.asof_input_bundle import write_asof_bundle, read_asof_bundle
from research.high_quality_factors.input_bundle import _file_bytes, _file_spec, _json_bytes, _load_json, _write_new, _read_parquet_checked
from research.high_quality_factors.research_runner import _frame_hash, _json_hash


@dataclass
class VersionedCloseRun:
    versions: pd.DataFrame
    selection: RawCloseSelection
    audit: dict
    net: object
    zero_fee: object
    hashes: dict
    source_hashes: dict
    receipt_sha256: str


def _source_hashes():
    directory = Path(__file__).resolve().parent
    return {name: sha256((directory / name).read_bytes()).hexdigest()
            for name in ('asof_raw_close.py', 'asof_versioned_close_runner.py', 'ASOF_RAW_CLOSE.md')}


def _receipt_parts(value):
    net = summarize_asof_run(value.net)
    zero = summarize_zero_fee_comparison(value.zero_fee)
    if value.zero_fee.net_run is not value.net:
        raise ValueError('zero-fee scenario must reference the same net run')
    selected_hash = _frame_hash(value.selection.closes)
    if value.net.input_sha256['raw_close'] != selected_hash:
        raise ValueError('net and zero-fee must use the selected close panel')
    return {'status': 'UNKNOWN', 'evidence': 'VERSION_SELECTION_ONLY_NOT_ADMITTED',
            'versions_sha256': _frame_hash(value.versions), 'selected_sha256': selected_hash,
            'trace_sha256': _frame_hash(value.selection.trace), 'audit_sha256': _json_hash(value.audit),
            'net_receipt_sha256': _json_hash(net), 'zero_receipt_sha256': _json_hash(zero),
            'source_sha256': _source_hashes(),
            'limitations': 'Source completeness, publication times, identity, rights, fills and returns remain unverified.'}


def summarize_versioned_close_run(value):
    if not isinstance(value, VersionedCloseRun):
        raise ValueError('expected VersionedCloseRun')
    independent = audit_raw_close_asof(value.versions, value.selection.closes.index,
                                      value.selection.closes.columns, value.selection)
    if independent != value.audit:
        raise ValueError('raw close selection audit changed')
    parts = _receipt_parts(value)
    if parts != value.hashes or _source_hashes() != value.source_hashes or _json_hash(parts) != value.receipt_sha256:
        raise ValueError('versioned-close inputs, outputs or code changed')
    return {**parts, 'receipt_sha256': value.receipt_sha256, 'close_audit': value.audit}


def run_versioned_close_fixture(raw_open, raw_close_versions, adjusted_versions, membership,
                                membership_known_at, session_open_at, *, corporate_actions,
                                trade_status, trade_status_known_at):
    """Run both cost scenarios from the same as-of raw-close selection.

    This does not admit any input. Missing marks required by either account fail
    closed through the underlying cash replay. Version timestamps are asserted.
    """
    if not isinstance(raw_open, pd.DataFrame) or not isinstance(raw_open.index, pd.DatetimeIndex):
        raise ValueError('raw open must define the session calendar and IDs')
    sources = _source_hashes()
    versions_hash = _frame_hash(raw_close_versions)
    selection = select_raw_close_asof(raw_close_versions, raw_open.index, raw_open.columns)
    audit = audit_raw_close_asof(raw_close_versions, raw_open.index, raw_open.columns, selection)
    selected_hash, trace_hash = _frame_hash(selection.closes), _frame_hash(selection.trace)
    if not isinstance(session_open_at, pd.Series):
        raise ValueError('session opens must be a series')
    # Match the existing bundle's explicit series name; no values are changed.
    opening = session_open_at.rename('session_open_at')
    net = run_asof_fixture(raw_open, selection.closes, adjusted_versions, membership,
                           membership_known_at, opening, corporate_actions=corporate_actions,
                           trade_status=trade_status, trade_status_known_at=trade_status_known_at)
    zero = run_zero_fee_comparison(net)
    if (versions_hash != _frame_hash(raw_close_versions) or selected_hash != _frame_hash(selection.closes)
            or trace_hash != _frame_hash(selection.trace) or sources != _source_hashes()):
        raise RuntimeError('versioned-close input or code changed during replay')
    result = VersionedCloseRun(raw_close_versions, selection, audit, net, zero, {}, sources, '')
    result.hashes = _receipt_parts(result)
    result.receipt_sha256 = _json_hash(result.hashes)
    return result


_FILES = ('raw_close_versions.parquet', 'selected_raw_close.parquet', 'raw_close_trace.parquet',
          'close_audit.json', 'receipt.json')


def export_versioned_close_run(value, destination, *, kind, origin, sources):
    """Write complete local descriptive artifacts to a new directory only."""
    before = summarize_versioned_close_run(value)
    root = Path(destination)
    os.mkdir(root, mode=0o700)
    for filename, frame in (('raw_close_versions.parquet', value.versions),
                            ('selected_raw_close.parquet', value.selection.closes),
                            ('raw_close_trace.parquet', value.selection.trace)):
        with (root / filename).open('xb') as f:
            frame.to_parquet(f, engine='pyarrow', index=None)
            f.flush()
            os.fsync(f.fileno())
        if _frame_hash(pd.read_parquet(root / filename)) != _frame_hash(frame):
            raise ValueError('raw-close export normalized frame mismatch')
    _write_new(root / 'close_audit.json', _json_bytes(value.audit))
    _write_new(root / 'receipt.json', _json_bytes(before))
    # The established bundle binds all normalized account inputs and explicit
    # source bytes; original-to-normalized transformation is not certified.
    write_asof_bundle(root / 'input', value.net.input_frames, value.net.actions,
                      kind=kind, origin=origin, sources=sources)
    export_asof_run(value.net, root / 'net', source_bundle=root / 'input')
    export_zero_fee_comparison(value.zero_fee, root / 'zero_fee', source_bundle=root / 'input')
    if summarize_versioned_close_run(value) != before:
        raise ValueError('versioned-close run changed during export')
    files = {name: _file_spec(root / name) for name in _FILES}
    files['input/manifest.json'] = _file_spec(root / 'input' / 'manifest.json')
    files['net/manifest.json'] = _file_spec(root / 'net' / 'manifest.json')
    files['zero_fee/manifest.json'] = _file_spec(root / 'zero_fee' / 'manifest.json')
    manifest = {'status': 'COMPLETE_VERSIONED_CLOSE_NOT_ADMITTED', 'format_version': 1,
                'files': files, 'receipt_sha256': _json_hash(before),
                'limitations': 'Local bytes only; source data and economic outcome not admitted.'}
    _write_new(root / 'manifest.json', _json_bytes(manifest))
    return manifest


def verify_versioned_close_export(destination):
    """Recheck saved bytes, both nested exports and the raw-close selection."""
    root = Path(destination)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('export must be a non-symlink directory')
    original_manifest = _file_bytes(root / 'manifest.json')
    manifest = _load_json(original_manifest)
    expected = set(_FILES) | {'input/manifest.json', 'net/manifest.json', 'zero_fee/manifest.json'}
    if (not isinstance(manifest, dict) or set(manifest) != {'status', 'format_version', 'files', 'receipt_sha256', 'limitations'}
            or manifest['status'] != 'COMPLETE_VERSIONED_CLOSE_NOT_ADMITTED' or manifest['format_version'] != 1
            or manifest['limitations'] != 'Local bytes only; source data and economic outcome not admitted.'
            or not isinstance(manifest['files'], dict) or set(manifest['files']) != expected
            or {p.name for p in root.iterdir()} != set(_FILES) | {'input', 'net', 'zero_fee', 'manifest.json'}):
        raise ValueError('invalid versioned-close export manifest')
    for name, spec in manifest['files'].items():
        if _file_spec(root / name) != spec:
            raise ValueError('versioned-close export bytes changed')
    frames, actions, input_manifest, _ = read_asof_bundle(root / 'input')
    verify_asof_export(root / 'net', source_bundle=root / 'input')
    verify_zero_fee_export(root / 'zero_fee', source_bundle=root / 'input')
    versions = _read_parquet_checked(root / 'raw_close_versions.parquet', manifest['files']['raw_close_versions.parquet'])
    closes = _read_parquet_checked(root / 'selected_raw_close.parquet', manifest['files']['selected_raw_close.parquet'])
    trace = _read_parquet_checked(root / 'raw_close_trace.parquet', manifest['files']['raw_close_trace.parquet'])
    audit = _load_json(_file_bytes(root / 'close_audit.json'))
    receipt = _load_json(_file_bytes(root / 'receipt.json'))
    net = _load_json(_file_bytes(root / 'net' / 'research_receipt.json'))
    zero = _load_json(_file_bytes(root / 'zero_fee' / 'comparison_receipt.json'))
    if (receipt.get('status') != 'UNKNOWN' or receipt.get('evidence') != 'VERSION_SELECTION_ONLY_NOT_ADMITTED'
            or _json_hash(receipt) != manifest['receipt_sha256']
            or _json_hash({k: v for k, v in receipt.items() if k not in ('receipt_sha256', 'close_audit')}) != receipt.get('receipt_sha256')
            or receipt.get('close_audit') != audit or receipt.get('audit_sha256') != _json_hash(audit)
            or receipt.get('versions_sha256') != _frame_hash(versions)
            or receipt.get('selected_sha256') != _frame_hash(closes)
            or receipt.get('trace_sha256') != _frame_hash(trace)
            or receipt.get('net_receipt_sha256') != _json_hash(net)
            or receipt.get('zero_receipt_sha256') != _json_hash(zero)
            or zero.get('net_receipt_sha256') != _json_hash(net)
            or zero.get('net_metadata_sha256') != net.get('metadata_sha256')
            or zero.get('net_input_sha256') != net.get('input_sha256')
            or zero.get('net_output_sha256') != net.get('output_sha256')
            or zero.get('net_code_sha256') != net.get('code_sha256')
            or input_manifest.get('normalized_input_sha256') != net.get('input_sha256')
            or _frame_hash(frames['raw_close']) != _frame_hash(closes)
            or net['input_sha256']['raw_close'] != _frame_hash(closes)
            or zero['net_input_sha256']['raw_close'] != _frame_hash(closes)):
        raise ValueError('versioned-close receipt binding mismatch')
    if audit_raw_close_asof(versions, closes.index, closes.columns, RawCloseSelection(closes, trace)) != audit:
        raise ValueError('versioned-close audit mismatch')
    if _file_bytes(root / 'manifest.json') != original_manifest or any(
            _file_spec(root / name) != spec for name, spec in manifest['files'].items()):
        raise ValueError('versioned-close export changed during verification')
    return {'status': 'VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED', 'raw_close_cells': len(trace)}
