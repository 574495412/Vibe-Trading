"""Offline semantic review tests use invented prices, never market data."""
import pandas as pd
import pytest

from research.high_quality_factors.asof_offline_reaudit import reaudit_versioned_close_export
from research.high_quality_factors.asof_versioned_close_runner import (
    run_versioned_close_fixture, export_versioned_close_run, verify_versioned_close_export,
    _receipt_parts,
)
from research.high_quality_factors.asof_research_runner import _outputs as net_outputs, _metadata as net_metadata, summarize_asof_run
from research.high_quality_factors.asof_zero_fee_comparison import _outputs as zero_outputs, _metadata as zero_metadata
from research.high_quality_factors.research_runner import _json_hash
from research.high_quality_factors.test_research_runner import generated_inputs


def _versions(panel, field):
    rows = panel.rename_axis(index='price_date', columns='id').stack().rename(field).reset_index()
    rows['known_at'], rows['revision_id'], rows['state'] = rows.price_date, 'v1', 'value'
    return rows


def test_export_reaudit_rejects_internally_rehashed_bad_cash(generated_inputs, tmp_path):
    raw_open, raw_close, adjusted, membership, known, opening, actions, *_ = generated_inputs
    status, status_known = generated_inputs[-2:]
    value = run_versioned_close_fixture(raw_open, _versions(raw_close, 'raw_close'),
                                        _versions(adjusted, 'adjusted_close'), membership, known, opening,
                                        corporate_actions=actions, trade_status=status, trade_status_known_at=status_known)
    original = tmp_path / 'original'
    source = tmp_path / 'invented.bin'
    source.write_bytes(b'artificial data; no market origin')
    kwargs = {'kind': 'synthetic', 'sources': [source], 'origin': {'description': 'fixture', 'version': '1',
               'license_status': 'test only', 'uri': 'fixture:test'}}
    export_versioned_close_run(value, original, **kwargs)
    result = reaudit_versioned_close_export(original)
    assert result['status'] == 'UNKNOWN' and result['accounts_checked'] == 4
    assert result['effective_signal_dates'] > 0 and result['trace_rows_checked'] > 0
    assert set(result['account_coverage']) == {'candidate', 'benchmark', 'zero_candidate', 'zero_benchmark'}
    assert result['account_coverage']['zero_candidate']['orders_checked'] > 0
    assert result['zero_comparison_metrics'] == 'recomputed_from_conditional_account_nav'

    # The existing byte verifier checks zero-fee annual results and OOS net
    # results, but cannot compare pre-2022 net results without the net export.
    # Repackage a false 2005 net return with coherent derived differences and
    # hashes; only the new four-account semantic review can detect it.
    early = value.zero_fee.comparison['annual']['2005']
    saved = dict(early)
    assert early['status'] == 'AVAILABLE'
    early['net_candidate'] += 0.25
    early['net_excess'] = early['net_candidate'] - early['net_benchmark']
    early['candidate_zero_minus_net'] = early['zero_fee_candidate'] - early['net_candidate']
    value.zero_fee.output_sha256 = zero_outputs(value.zero_fee)
    value.zero_fee.metadata_sha256 = _json_hash(zero_metadata(value.zero_fee))
    value.hashes = _receipt_parts(value)
    value.receipt_sha256 = _json_hash(value.hashes)
    altered_annual = tmp_path / 'altered_annual'
    export_versioned_close_run(value, altered_annual, **kwargs)
    assert verify_versioned_close_export(altered_annual)['status'] == 'VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED'
    with pytest.raises(ValueError, match='comparison year 2005 mismatch'):
        reaudit_versioned_close_export(altered_annual)
    early.clear()
    early.update(saved)
    value.zero_fee.output_sha256 = zero_outputs(value.zero_fee)
    value.zero_fee.metadata_sha256 = _json_hash(zero_metadata(value.zero_fee))
    value.hashes = _receipt_parts(value)
    value.receipt_sha256 = _json_hash(value.hashes)

    # Recompute every run/export hash after corrupting cash. This is not a
    # trusted signer: hashes are only consistency checks. The existing export
    # verifier still accepts its internally consistent bytes; an independent
    # ledger reconstruction must reject the contradictory cash balance.
    daily = value.net.candidate.daily
    daily.iloc[0, daily.columns.get_loc('cash')] += 100.0
    value.net.output_sha256 = net_outputs(value.net)
    value.net.metadata_sha256 = _json_hash(net_metadata(value.net))
    value.zero_fee.net_receipt_sha256 = _json_hash(summarize_asof_run(value.net))
    value.zero_fee.output_sha256 = zero_outputs(value.zero_fee)
    value.zero_fee.metadata_sha256 = _json_hash(zero_metadata(value.zero_fee))
    value.hashes = _receipt_parts(value)
    value.receipt_sha256 = _json_hash(value.hashes)
    altered = tmp_path / 'altered'
    export_versioned_close_run(value, altered, **kwargs)
    assert verify_versioned_close_export(altered)['status'] == 'VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED'
    with pytest.raises(ValueError, match='ledger mismatch'):
        reaudit_versioned_close_export(altered)

    # Reuse the same run: restore net cash, then falsify only the zero-fee
    # account and rebuild all nested fingerprints. Both scenarios must be
    # semantically checked, not merely present in the export.
    daily.iloc[0, daily.columns.get_loc('cash')] -= 100.0
    value.net.output_sha256 = net_outputs(value.net)
    value.net.metadata_sha256 = _json_hash(net_metadata(value.net))
    zero_daily = value.zero_fee.candidate.daily
    zero_daily.iloc[0, zero_daily.columns.get_loc('cash')] += 100.0
    value.zero_fee.net_receipt_sha256 = _json_hash(summarize_asof_run(value.net))
    value.zero_fee.output_sha256 = zero_outputs(value.zero_fee)
    value.zero_fee.metadata_sha256 = _json_hash(zero_metadata(value.zero_fee))
    value.hashes = _receipt_parts(value)
    value.receipt_sha256 = _json_hash(value.hashes)
    altered_zero = tmp_path / 'altered_zero'
    export_versioned_close_run(value, altered_zero, **kwargs)
    assert verify_versioned_close_export(altered_zero)['status'] == 'VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED'
    with pytest.raises(ValueError, match='ledger mismatch'):
        reaudit_versioned_close_export(altered_zero)
