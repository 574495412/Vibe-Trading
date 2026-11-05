"""Native transactional behavior, persisted restart and historical cash clocks."""
import json
import pytest
from .native_replay import QuietLedger, affordable, D
from .register import SOURCE, read
from ..cross_market_promotion_20261104.paper_ledger import Ledger
from ..cross_market_promotion_20261104.paper_store import Store
from ..cross_market_promotion_20261104.test_paper_ledger import POLICY, target, fill, event


def test_snapshot_suppression_preserves_native_transactions_and_retry_semantics():
    normal, accelerated = Ledger(POLICY), QuietLedger(POLICY)
    events = [target(), fill(quantity='100'), fill(id='second', quantity='200')]
    for incoming in events:
        normal.apply(incoming); accelerated.apply(incoming)
        assert normal.snapshot() == accelerated.snapshot()
    before = accelerated.snapshot()
    with pytest.raises(ValueError): accelerated.apply(fill(id='overfill', quantity='200'))
    assert accelerated.snapshot() == before
    accelerated.apply(events[-1])
    assert accelerated.snapshot() == before
    restored = QuietLedger.restore(POLICY, json.loads(json.dumps(accelerated.events)), json.loads(json.dumps(before)))
    assert restored.snapshot() == before


def test_native_store_disk_restart_and_duplicate_event_do_not_repeat_trade(tmp_path):
    directory = tmp_path / 'separate-account'
    with Store(directory, POLICY) as store:
        store.apply(target())
        original_head = store.ledger.head
    with Store(directory) as store:
        assert store.ledger.head == original_head
        store.apply(fill())
        state, count = store.ledger.snapshot(), store.record_count
    with Store(directory) as store:
        assert store.ledger.snapshot() == state
        store.apply(fill())
        assert store.ledger.snapshot() == state and store.record_count == count


def test_cash_limit_includes_minimum_fee_and_sale_cannot_spend_its_own_proceeds():
    assert affordable(100, D(10), D(100), D('.003'), D(1), True) == 9
    assert affordable(100, D(10), D('.99'), D('.003'), D(1), False) == 0
    assert affordable(100, D(10), D(2), D('.003'), D(1), False) == 66


def test_frozen_historical_settlement_handles_regime_changes_and_bank_holiday():
    clock = read(SOURCE / 'execution/clocks.json')['settlements']
    assert clock['2017-09-01'] == '2017-09-07'  # T+3; Labor Day excluded.
    assert clock['2017-09-05'] == '2017-09-07'  # First T+2 trade date.
    assert clock['2024-05-24'] == '2024-05-29'  # T+2; Memorial Day excluded.
    assert clock['2024-05-28'] == '2024-05-29'  # First T+1 trade date.
