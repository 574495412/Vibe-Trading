"""Focused causal regression tests; invented data, no economic evidence."""
from dataclasses import fields
import numpy as np
import pandas as pd
import pytest
import shutil
import sys
from research.high_quality_factors.asof_raw_close import RawCloseSelection, select_raw_close_asof, audit_raw_close_asof
from research.high_quality_factors.asof_versioned_close_runner import (run_versioned_close_fixture,
    summarize_versioned_close_run, export_versioned_close_run, verify_versioned_close_export)
from research.high_quality_factors.cash_replay import CorporateAction, replay_cash_account
from research.high_quality_factors.strategy_audit import audit_orders_from_scores
from research.high_quality_factors.test_research_runner import generated_inputs
from research.high_quality_factors.asof_research_runner import run_asof_fixture, summarize_asof_run
from research.high_quality_factors.asof_account_export import export_asof_run, verify_asof_export
from research.high_quality_factors.asof_zero_fee_export import verify_zero_fee_export
from research.high_quality_factors.input_bundle import _file_spec, _json_bytes, _load_json
from research.high_quality_factors.research_runner import _json_hash


def _versions(rows):
    frame = pd.DataFrame(rows, columns=['id', 'price_date', 'known_at', 'revision_id', 'state', 'raw_close'])
    for name in ('price_date', 'known_at'):
        frame[name] = pd.to_datetime(frame[name], utc=True)
    frame['raw_close'] = frame.raw_close.astype(float)
    return frame


def test_late_correction_changes_unversioned_order_but_not_asof_choice():
    idx = pd.DatetimeIndex(['2020-01-31 16:00', '2020-02-03 16:00'], tz='America/New_York')
    ids = pd.Index(['A', 'B'])
    original = _versions([(name, day, day, 'original', 'value', 100.) for day in idx for name in ids])
    later = _versions([('A', idx[0], idx[0] + pd.Timedelta(days=1), 'correction', 'value', 200.)])
    selected = select_raw_close_asof(pd.concat([original, later], ignore_index=True), idx, ids)
    assert selected.closes.at[idx[0], 'A'] == 100.
    assert audit_raw_close_asof(pd.concat([original, later], ignore_index=True), idx, ids, selected)['selection_conformance'] == 'pass'
    opens = pd.DataFrame(100., index=idx, columns=ids)
    eligible = pd.DataFrame(True, index=idx, columns=ids)
    known = pd.DataFrame({name: idx for name in ids}, index=idx)
    scores = pd.DataFrame([[1., -1.], [np.nan, np.nan]], index=idx, columns=ids)
    actions = pd.DataFrame(columns=[f.name for f in fields(CorporateAction)])
    def order(closes):
        replay = replay_cash_account(opens, closes, scores, eligible, [idx[0]],
                                     confirmed_no_corporate_actions_or_delistings=True)
        audit = audit_orders_from_scores(opens, closes, eligible, known, scores, replay.daily,
                                          replay.positions, replay.orders, replay.selections, replay.events,
                                          actions, stock_receivables=replay.stock_receivables)
        assert audit['order_conformance_given_scores'] == 'pass'
        return replay.orders.iloc[0].requested_shares
    corrected = selected.closes.copy()
    corrected.at[idx[0], 'A'] = 200.
    assert order(selected.closes) == 10000.
    assert order(corrected) == 5000.


def test_conflicts_withdrawals_missing_and_early_close_fail_closed():
    day = pd.Timestamp('2024-11-29 13:00', tz='America/New_York')
    idx, ids = pd.DatetimeIndex([day]), pd.Index(['A', 'B', 'C', 'D', 'E'])
    versions = _versions([('A', day, day, 'a', 'value', 10.),
                          ('A', day, day + pd.Timedelta(seconds=1), 'late', 'value', 20.),
                          ('B', day, day, 'b1', 'value', 3.), ('B', day, day, 'b2', 'value', 3.),
                          ('C', day, day, 'c', 'withdrawn', None),
                          ('D', day, day + pd.Timedelta(seconds=1), 'd', 'value', 9.)])
    result = select_raw_close_asof(versions, idx, ids)
    assert result.closes.at[day, 'A'] == 10.
    assert result.closes.loc[day, ['B', 'C', 'D', 'E']].isna().all()
    assert result.trace.set_index('id').reason.to_dict() == {'A': 'ok', 'B': 'latest_timestamp_conflict',
                                                             'C': 'withdrawn', 'D': 'no_known_version', 'E': 'no_known_version'}
    audit = audit_raw_close_asof(versions, idx, ids, result)
    assert audit['cells_checked'] == 5 and audit['publication_times'] == 'unverified'
    result.closes.at[day, 'A'] = 20.
    with pytest.raises(ValueError, match='audit mismatch'):
        audit_raw_close_asof(versions, idx, ids, result)
    early = versions.copy()
    early.loc[0, 'known_at'] -= pd.Timedelta(seconds=1)
    with pytest.raises(ValueError, match='before session close'):
        select_raw_close_asof(early, idx, ids)


def test_full_versioned_path_binds_net_zero_and_export(generated_inputs, tmp_path, monkeypatch):
    raw_open, raw_close, adjusted, membership, known, opening, actions, *_ = generated_inputs
    trade_status, trade_known = generated_inputs[-2:]
    def long_prices(frame, price_field):
        out = frame.rename_axis(index='price_date', columns='id').stack().rename(price_field).reset_index()
        out['known_at'], out['revision_id'], out['state'] = out.price_date, 'original', 'value'
        return out
    versions = long_prices(raw_close, 'raw_close')
    adjusted_versions = long_prices(adjusted, 'adjusted_close')
    # Later published correction must not rewrite the historic mark or order.
    day = raw_close.index[300]
    extra = _versions([('A', day, day + pd.Timedelta(days=1), 'late', 'value', raw_close.at[day, 'A'] * 2)])
    versions = pd.concat([versions, extra], ignore_index=True)
    run = run_versioned_close_fixture(raw_open, versions, adjusted_versions, membership, known, opening,
                                      corporate_actions=actions, trade_status=trade_status,
                                      trade_status_known_at=trade_known)
    receipt = summarize_versioned_close_run(run)
    assert receipt['status'] == 'UNKNOWN'
    assert run.selection.closes.at[day, 'A'] == raw_close.at[day, 'A']
    assert run.net.input_frames['raw_close'].equals(run.selection.closes)
    assert run.zero_fee.net_run is run.net
    target = tmp_path / 'export'
    source = tmp_path / 'invented.bin'
    source.write_bytes(b'invented fixture, not a market source')
    export_versioned_close_run(run, target, kind='synthetic', sources=[source],
                               origin={'description': 'invented fixture', 'version': 'test',
                                       'license_status': 'test only', 'uri': 'fixture:test'})
    assert verify_versioned_close_export(target)['status'] == 'VERIFIED_LOCAL_BYTES_ONLY_NOT_ADMITTED'

    # Construct a second internally valid net run with identical inputs but a
    # different runtime receipt. A zero-fee export referring to the first net
    # cannot be paired with it even when the top-level manifest is rehashed.
    inputs = run.net.input_frames
    with monkeypatch.context() as changed:
        changed.setattr(sys, 'version', '3.11.14-other-fixture')
        alternative = run_asof_fixture(inputs['raw_open'], inputs['raw_close'], inputs['versions'],
                                       inputs['membership'], inputs['membership_known_at'], inputs['session_open_at'],
                                       corporate_actions=actions, trade_status=inputs['trade_status'],
                                       trade_status_known_at=inputs['trade_status_known_at'])
    assert alternative.input_sha256 == run.net.input_sha256
    assert _json_hash(summarize_asof_run(alternative)) != _json_hash(summarize_asof_run(run.net))
    mixed = tmp_path / 'mixed'
    shutil.copytree(target, mixed)
    shutil.rmtree(mixed / 'net')
    export_asof_run(alternative, mixed / 'net', source_bundle=mixed / 'input')
    verify_asof_export(mixed / 'net', source_bundle=mixed / 'input')
    verify_zero_fee_export(mixed / 'zero_fee', source_bundle=mixed / 'input')
    mixed_receipt = _load_json((mixed / 'receipt.json').read_bytes())
    mixed_receipt['net_receipt_sha256'] = _json_hash(summarize_asof_run(alternative))
    mixed_receipt['receipt_sha256'] = _json_hash({k: v for k, v in mixed_receipt.items()
                                                  if k not in ('receipt_sha256', 'close_audit')})
    (mixed / 'receipt.json').write_bytes(_json_bytes(mixed_receipt))
    manifest = _load_json((mixed / 'manifest.json').read_bytes())
    manifest['receipt_sha256'] = _json_hash(mixed_receipt)
    manifest['files']['receipt.json'] = _file_spec(mixed / 'receipt.json')
    manifest['files']['net/manifest.json'] = _file_spec(mixed / 'net' / 'manifest.json')
    (mixed / 'manifest.json').write_bytes(_json_bytes(manifest))
    with pytest.raises(ValueError, match='receipt binding mismatch'):
        verify_versioned_close_export(mixed)

    source = target / 'raw_close_versions.parquet'
    source.write_bytes(source.read_bytes() + b'tamper')
    with pytest.raises(ValueError, match='bytes changed'):
        verify_versioned_close_export(target)
