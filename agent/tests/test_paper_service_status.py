from datetime import datetime, timedelta, timezone
import json

from src.trading.paper_service_status import list_paper_services


def _status(tmp_path, **overrides):
    directory = tmp_path / 'longbridge-paper-10000'
    directory.mkdir(exist_ok=True)
    data = dict(checked_at_utc='2026-11-05T15:00:00+00:00', service_pid=123,
                state='WAIT_MONTH_END', orders_enabled=True, real_orders_enabled=False,
                paper_environment_verified=True, strategy_capital_usd='10000',
                strategy_positions={'QUAL.US':'0','MTUM.US':'0'}, strategy_orders=0,
                strategy_fill_quantity='0', access_token='must-not-leak',
                existing_positions=[{'symbol':'PRIVATE.HK','quantity':'900'}],
                notification={'delivery_accepted':True})
    data.update(overrides)
    (directory/'status.json').write_text(json.dumps(data))
    return directory


def test_status_exposes_only_isolated_strategy_and_verifies_process(tmp_path):
    _status(tmp_path)
    now=datetime(2026,11,5,15,1,tzinfo=timezone.utc)
    rows=list_paper_services(tmp_path,now=now,process_matches=lambda pid,root:pid==123)
    assert rows[0]['alive'] and rows[0]['execution_enabled']
    assert 'must-not-leak' not in json.dumps(rows) and 'PRIVATE.HK' not in json.dumps(rows)
    assert list_paper_services(tmp_path,now=now,process_matches=lambda *args:False)[0]['execution_enabled'] is False


def test_stale_future_or_malformed_snapshot_cannot_look_running(tmp_path):
    directory=_status(tmp_path)
    now=datetime(2026,11,5,15,4,tzinfo=timezone.utc)
    assert not list_paper_services(tmp_path,now=now,process_matches=lambda *args:True)[0]['alive']
    assert not list_paper_services(tmp_path,now=now-timedelta(hours=1),process_matches=lambda *args:True)[0]['alive']
    (directory/'status.json').write_text('{bad json')
    assert list_paper_services(tmp_path)[0]['phase']=='STATUS_UNAVAILABLE'


def test_external_symlink_is_not_followed(tmp_path):
    outside=tmp_path/'outside';outside.mkdir()
    (tmp_path/'longbridge-paper-999').symlink_to(outside,target_is_directory=True)
    assert list_paper_services(tmp_path)==[]


def test_status_http_requires_existing_api_auth(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.api.paper_trade_routes import register_paper_trade_routes
    app=FastAPI();register_paper_trade_routes(app)
    response=TestClient(app,client=('203.0.113.7',50000)).get('/api/paper-broker-services')
    assert response.status_code in (401,403)
