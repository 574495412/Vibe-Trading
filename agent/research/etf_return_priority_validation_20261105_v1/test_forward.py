"""Behavior and real-data parity tests for the separate forward adapter."""
import copy
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from . import forward_sources as sources
from .forward import session_events, completed_sessions, last_session
from .prepare_paper import build_calendar
from .register import SOURCE, read
from ..factor_etf_combinations_20261105_v1.run import calendar as historical_calendar
from ..cross_market_promotion_20261104.paper_ledger import Ledger, D
from ..cross_market_promotion_20261104.paper_store import Store


def policy(created='2026-11-05T14:00:00+00:00'):
    return {'id': 'test_only', 'mode': 'research_validation_paper', 'market': 'US', 'currency': 'USD',
            'symbols': sources.SYMBOLS, 'initial_cash': '100000', 'max_target_gross': '1',
            'fee_bps': 30, 'slippage_bps': 10, 'minimum_fee': 1, 'created_at': created,
            'orders_enabled': False}


def received(cal, day):
    return (datetime.fromisoformat(cal[day]['close']) + timedelta(minutes=6)).isoformat()


def pack(cal, day, previous, price='100', volume='1000000', dividends=None):
    bar = {'open': price, 'high': price, 'low': price, 'close': price, 'volume': volume}
    return {'session': day, 'previous_session': previous, 'captured_at_utc': received(cal, day),
            'bars': {s: {previous: dict(bar), day: dict(bar)} for s in sources.SYMBOLS},
            'dividends': dividends or {s: {} for s in sources.SYMBOLS}}


def events(ledger, p, cal, weights=None, at=None):
    return session_events(ledger, p, cal, at or p['captured_at_utc'], 'TEST_FIXTURE_NOT_FORWARD_SOURCE',
                          'f' * 64, weights or {'QUAL': '.5', 'MTUM': '.5'}, '2026-11-30')


def apply(ledger, batch):
    for event in batch:
        ledger.apply(event)


def test_calendar_bank_holidays_early_close_and_incomplete_session():
    cal = build_calendar()
    assert cal['2026-11-10']['settlement_session'] == '2026-11-12'
    assert cal['2027-10-08']['settlement_session'] == '2027-10-12'
    assert cal['2026-11-27']['close'] == '2026-11-27T18:00:00+00:00'
    assert not completed_sessions(cal, '2026-11-05T21:04:59+00:00')
    assert completed_sessions(cal, '2026-11-05T21:05:00+00:00') == ['2026-11-05']


def test_first_month_end_target_partial_cash_fill_restart_and_atomic_retry(tmp_path):
    cal = build_calendar(); directory = tmp_path / 'account'
    with Store(directory, policy()) as store:
        p = pack(cal, '2026-11-30', '2026-11-27')
        batch = events(store.ledger, p, cal)
        store.apply_many(batch)
        assert not store.ledger.fills and len(store.ledger.book.open_orders()) == 2
        assert all(s['execute_at'] == cal['2026-12-01']['open'] for s in store.ledger.schedules.values())
        head = store.ledger.head
    with Store(directory) as store:
        assert store.ledger.head == head
        p = pack(cal, '2026-12-01', '2026-11-30')
        batch = events(store.ledger, p, cal)
        store.apply_many(batch)
        assert store.ledger.positions['MTUM'] == 500
        assert store.ledger.positions['QUAL'] == 496
        assert store.ledger.cash == D('1.301200')
        assert len(store.ledger.fills) == 2 and not store.ledger.book.open_orders()
        snapshot, records = store.ledger.snapshot(), store.record_count
    with Store(directory) as store:
        assert store.ledger.snapshot() == snapshot
        store.apply_many(batch)
        assert store.ledger.snapshot() == snapshot and store.record_count == records
        conflicting = copy.deepcopy(batch); conflicting[0]['quantity'] = '499'
        with pytest.raises(ValueError, match='reused'):
            store.apply_many(conflicting)
        assert store.ledger.snapshot() == snapshot


def test_no_backdated_targets_and_no_partial_mutation_on_missing_fill_input():
    cal = build_calendar(); ledger = Ledger(policy())
    p = pack(cal, '2026-11-30', '2026-11-27')
    late = events(ledger, p, cal, at='2026-12-01T15:00:00+00:00')
    assert not any(e['kind'] == 'target' for e in late)
    assert late[-1]['decision_status'] == 'MISSED_DECISION_NO_BACKFILLED_TARGET'
    apply(ledger, events(ledger, p, cal))
    snapshot = ledger.snapshot()
    current = pack(cal, '2026-12-01', '2026-11-30')
    del current['bars']['QUAL']['2026-11-30']
    with pytest.raises(ValueError, match='Prior volume'):
        events(ledger, current, cal)
    assert ledger.snapshot() == snapshot
    with pytest.raises(ValueError, match='LATE_EXPOSED'):
        events(ledger, pack(cal, '2026-12-01', '2026-11-30'), cal, at='2026-12-02T15:00:00+00:00')
    with pytest.raises(ValueError, match='MISSED_SESSION_WITH_EXPOSURE'):
        events(ledger, pack(cal, '2026-12-02', '2026-12-01'), cal)
    assert ledger.snapshot() == snapshot


def test_dividend_ownership_payment_and_revision_are_not_silently_rewritten():
    cal = build_calendar(); ledger = Ledger(policy())
    apply(ledger, events(ledger, pack(cal, '2026-11-30', '2026-11-27'), cal))
    apply(ledger, events(ledger, pack(cal, '2026-12-01', '2026-11-30'), cal))
    divs = {s: {} for s in sources.SYMBOLS}
    divs['QUAL']['2026-12-02'] = {'ex_date': '2026-12-02', 'pay_date': '2026-12-03', 'amount': '2'}
    opening_cash = ledger.cash
    apply(ledger, events(ledger, pack(cal, '2026-12-02', '2026-12-01', dividends=divs), cal))
    assert ledger.cash == opening_cash
    assert sum(r['amount'] for r in ledger.receivables.values()) == D('694.4')
    apply(ledger, events(ledger, pack(cal, '2026-12-03', '2026-12-02', dividends=divs), cal))
    assert ledger.cash == opening_cash + D('694.4') and not ledger.receivables
    divs['QUAL']['2026-12-02']['amount'] = '8'
    with pytest.raises(ValueError, match='dividend revised'):
        events(ledger, pack(cal, '2026-12-04', '2026-12-03', dividends=divs), cal)


def test_unit_mismatch_and_unknown_split_rejected(monkeypatch, tmp_path):
    day, prev = '2026-11-05', '2026-11-04'
    issuer = {s: {'dividends': [], 'nav': {day: '25'}} for s in sources.SYMBOLS}
    bars = {day: {'open': '100', 'high': '100', 'low': '100', 'close': '100', 'volume': '1000'}}
    action = {'splits': {}, 'dividends': {}}
    monkeypatch.setattr(sources, 'issuer_data', lambda _: issuer)
    monkeypatch.setattr(sources, 'quote_data', lambda *_: (bars, action))
    with pytest.raises(ValueError, match='unit mismatch'):
        sources.normalize(tmp_path, day, prev, '2026-11-05T21:10:00+00:00')
    bars[day]['close'] = '25'
    normalized = sources.normalize(tmp_path, day, prev, '2026-11-05T21:10:00+00:00')
    assert normalized['unit_checks']['QUAL']['close_to_issuer_NAV'] == '1'
    action['splits']['2026-12-01'] = {'numerator': 2, 'denominator': 1}
    with pytest.raises(ValueError, match='Unadapted split'):
        sources.normalize(tmp_path, day, prev, '2026-11-05T21:10:00+00:00')


def test_parsers_accept_pinned_real_issuer_and_quote_sources(tmp_path):
    for symbol in ['QUAL', 'MTUM']:
        (tmp_path / (symbol + '_issuer.xls')).symlink_to(SOURCE / 'capture' / (symbol + '_issuer.xls'))
    (tmp_path / 'SPY_issuer.xlsx').symlink_to(SOURCE / 'capture_extra/SPY_issuer.xlsx')
    (tmp_path / 'QQQ_issuer.json').symlink_to(SOURCE / 'capture_extra/QQQ_distributions.json')
    funds = sources.issuer_data(tmp_path)
    assert len(funds['QUAL']['dividends']) >= 50
    for symbol in sources.SYMBOLS:
        bars, actions = sources.quote_data(SOURCE / 'capture' / (symbol + '_yahoo.json'), symbol, '2026-09-30')
        assert '2026-09-30' in bars
        assert all(day <= '2026-09-30' for day in bars)


def test_transport_release_requires_bound_policy_and_both_source_versions(monkeypatch, tmp_path):
    import json
    from . import forward
    current = tmp_path / 'adapter.py'; current.write_text('original')
    original_hash = sources.sha(current)
    archive = tmp_path / 'old_adapter.py'; archive.write_text('original')
    protocol = tmp_path / 'paper_protocol.json'
    protocol.write_text(json.dumps({'source_hashes': {str(current): original_hash}}))
    monkeypatch.setattr(forward, 'HERE', tmp_path)
    current.write_text('header repair')
    with pytest.raises(ValueError, match='Pinned forward source changed'):
        forward.runtime_plan()
    release = {'paper_protocol_sha256': sources.sha(protocol),
               'prior_source_hashes': {str(current): original_hash},
               'archived_previous_sources': {str(archive): original_hash},
               'replacement_hashes': {str(current): sources.sha(current)},
               'economic_or_account_policy_changed': False}
    path = tmp_path / 'paper_transport_release_v2.json'; path.write_text(json.dumps(release))
    assert forward.runtime_plan()[1] == sources.sha(path)
    release['economic_or_account_policy_changed'] = True; path.write_text(json.dumps(release))
    with pytest.raises(ValueError, match='cannot change economic'):
        forward.runtime_plan()
    release['economic_or_account_policy_changed'] = False; path.write_text(json.dumps(release))
    archive.write_text('rewritten old history')
    with pytest.raises(ValueError, match='archive changed'):
        forward.runtime_plan()


def test_forward_event_adapter_matches_first_historical_month_for_all_five_accounts():
    """Real frozen-data test only; outputs never enter the new forward stores."""
    schedule = historical_calendar().loc['2014-12-31':'2015-02-05']
    original_clocks = read(SOURCE / 'execution/clocks.json')
    days = [str(d.date()) for d in schedule.index]
    cal = {day: {'open': schedule.loc[pd.Timestamp(day), 'open'].isoformat(),
                 'close': schedule.loc[pd.Timestamp(day), 'close'].isoformat(),
                 'settlement_session': original_clocks['settlements'].get(day, '2015-01-06')}
           for day in days}
    data = read(SOURCE / 'data.json')
    configs = {'quality_momentum': {'QUAL': '.5', 'MTUM': '.5'},
               **{s + '_monthly': {s: '1'} for s in sources.SYMBOLS}}
    for name, weights in configs.items():
        ledger = Ledger(policy('2014-12-30T21:00:00+00:00'))
        expected = {r['date']: r for r in read(SOURCE / 'execution' / ('base__' + name) / 'account.json')['curve']}
        for i, day in enumerate(days[:-2]):
            previous = days[i - 1] if i else '2014-12-30'
            p = {'session': day, 'previous_session': previous, 'captured_at_utc': received(cal, day),
                 'bars': {s: {d: data['prices'][s][d] for d in [previous, day]} for s in sources.SYMBOLS},
                 'dividends': {s: data['dividends'][s] for s in sources.SYMBOLS}}
            # Source history stores amount/pay_date, the keys used by the adapter.
            batch = session_events(ledger, p, cal, received(cal, day), 'HISTORICAL_TEST_ONLY', 'e' * 64,
                                   weights, '2014-12-31')
            apply(ledger, batch)
            if day not in expected:
                continue
            row = expected[day]
            assert ledger.positions == {s: row['positions'][s] for s in sources.SYMBOLS}, (name, day)
            assert abs(ledger.cash - D(row['cash'])) < D('1e-20'), (name, day)
            assert abs(ledger.equity() - D(row['nav'])) < D('1e-20'), (name, day)
            assert abs(sum((r['amount'] for r in ledger.receivables.values()), D(0)) -
                       sum((D(r['amount']) for r in row['receivables'].values()), D(0))) < D('1e-20')
        assert last_session(ledger) == '2015-02-03'
