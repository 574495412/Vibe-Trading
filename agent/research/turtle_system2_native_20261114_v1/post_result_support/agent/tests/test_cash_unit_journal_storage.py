"""Lossless native unit-journal writer checks,independent of account selection."""
import gzip,json
import pytest
from backtest.engines.base import BaseEngine
from tests.test_cash_unit_orders import wide,ladder,once,unit_run

@pytest.mark.parametrize('compressed',[False,True])
def test_unit_writer_preserves_actual_funded_journal(tmp_path,monkeypatch,compressed):
    _,frames=wide();engine=unit_run(once(ladder()),frames,us_cash_unit_journal_gzip=compressed)
    # Exercise the owning native journal writer;other artifact writing has its
    # own full-engine coverage and is outside this lossless-storage check.
    monkeypatch.setattr(BaseEngine,'_write_artifacts',lambda *args,**kwargs:None)
    (tmp_path/'artifacts').mkdir();engine._write_artifacts(tmp_path)
    if compressed:
        with gzip.open(tmp_path/'artifacts/cash_day_orders.json.gz','rt')as stream:observed=json.load(stream)
        assert not(tmp_path/'artifacts/cash_day_orders.json').exists()
    else:observed=json.loads((tmp_path/'artifacts/cash_day_orders.json').read_text())
    assert observed==engine._day_journal
