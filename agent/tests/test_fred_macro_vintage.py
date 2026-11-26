"""Historical snapshot contracts; HTTP fixtures are not live FRED evidence."""
import json
import pytest
from src.tools import fred_macro_tool
from src.tools.fred_macro_tool import FredMacroTool


def setup_snapshot(monkeypatch,rows):
    monkeypatch.setenv('FRED_API_KEY','mock_key_only');captured={}
    def fetch(url,**kwargs):
        captured.update(kwargs['params']);return dict(count=len(rows),observations=rows)
    monkeypatch.setattr(fred_macro_tool,'throttled_get_json',fetch)
    return captured


def row(**kwargs):
    return dict(date='2023-01-01',value='6.4',realtime_start='2023-02-14',realtime_end='2023-03-13',**kwargs)


def test_snapshot_request_pins_both_realtime_bounds_and_retains_metadata(monkeypatch):
    captured=setup_snapshot(monkeypatch,[row()])
    result=json.loads(FredMacroTool().execute(series_id='CPIAUCSL',as_of_date='2023-02-28'))
    assert result['ok']
    assert captured['realtime_start']==captured['realtime_end']==captured['observation_end']=='2023-02-28'
    assert result['data']['vintage_as_of']=='2023-02-28'
    assert result['data']['observations'][0]==dict(date='2023-01-01',value=6.4,realtime_start='2023-02-14',realtime_end='2023-03-13')
    assert result['data']['publication_timestamps_available'] is False


@pytest.mark.parametrize('asof',['2023-02-30','2023-02-28T00:00:00Z','',20230228])
def test_invalid_snapshot_date_never_sends_http(monkeypatch,asof):
    captured=setup_snapshot(monkeypatch,[row()]);result=json.loads(FredMacroTool().execute(series_id='UNRATE',as_of_date=asof))
    assert not result['ok'] and not captured


def test_future_observation_window_rejected_before_http(monkeypatch):
    captured=setup_snapshot(monkeypatch,[row()]);result=json.loads(FredMacroTool().execute(series_id='UNRATE',as_of_date='2023-02-28',end_date='2024-01-01'))
    assert not result['ok'] and not captured


@pytest.mark.parametrize('change',[dict(realtime_start='2023-03-01'),dict(realtime_end='2023-02-01'),dict(date='2024-01-01'),dict(value='Infinity')])
def test_server_future_or_invalid_snapshot_rejected(monkeypatch,change):
    bad={**row(),**change};setup_snapshot(monkeypatch,[bad])
    result=json.loads(FredMacroTool().execute(series_id='UNRATE',as_of_date='2023-02-28'))
    assert not result['ok']


def test_missing_vintage_bounds_are_not_silently_labeled_historical(monkeypatch):
    setup_snapshot(monkeypatch,[dict(date='2023-01-01',value='6.4')])
    result=json.loads(FredMacroTool().execute(series_id='UNRATE',as_of_date='2023-02-28'))
    assert not result['ok']


def test_missing_measurement_remains_explicit_gap(monkeypatch):
    setup_snapshot(monkeypatch,[{**row(),'value':'.'}])
    result=json.loads(FredMacroTool().execute(series_id='UNRATE',as_of_date='2023-02-28'))
    assert result['ok'] and result['data']['observations'][0]['value'] is None
