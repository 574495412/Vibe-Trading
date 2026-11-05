import json
import pytest
from research.cross_market_promotion_20261104.paper_store import Store
from research.cross_market_promotion_20261104.test_paper_ledger import POLICY, target, fill


def test_event_replay_without_checkpoint_and_retry_no_second_fill(tmp_path):
    with Store(tmp_path,POLICY) as store:
        store.apply(target());expected=store.apply(fill())
    with Store(tmp_path) as restored:
        assert restored.ledger.snapshot()==expected
        assert restored.apply(fill())==expected
        assert len(list((tmp_path/'events').glob('*.json')))==2


def test_tampered_financial_input_is_rejected_on_recovery(tmp_path):
    with Store(tmp_path,POLICY) as store:store.apply(target());store.apply(fill())
    path=tmp_path/'events/00000001.json';row=json.loads(path.read_text())
    row['event']['price']='1.9';path.write_text(json.dumps(row))
    with pytest.raises(ValueError,match='replay'): 
        with Store(tmp_path):pass


def test_single_writer_and_frozen_policy(tmp_path):
    with Store(tmp_path,POLICY):
        with pytest.raises(BlockingIOError):
            with Store(tmp_path):pass
    with pytest.raises(ValueError,match='cannot be replaced'):
        with Store(tmp_path,{**POLICY,'initial_cash':'2000'}):pass
