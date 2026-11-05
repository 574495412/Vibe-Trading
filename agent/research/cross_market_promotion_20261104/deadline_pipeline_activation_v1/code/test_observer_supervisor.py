"""Collectors are observations; scheduling and failures must remain honest."""
from datetime import datetime, timedelta, timezone
import json
import sys

import pytest

from research.cross_market_promotion_20261104.observer_supervisor import is_due, load_config, run_job, should_run, defer_for_deadline, poll_delay


def test_success_and_failure_have_distinct_retry_intervals():
    now = datetime(2026, 11, 4, tzinfo=timezone.utc)
    job = {"interval_seconds": 86400}
    old = {"finished_at_utc": (now - timedelta(minutes=20)).isoformat(), "success": True}
    assert not is_due(job, old, now)
    assert is_due(job, {**old, "success": False}, now)
    assert is_due(job, None, now)


def test_failed_collector_does_not_become_success(tmp_path):
    job = {"id": "failure", "argv": [sys.executable, "-c", "raise SystemExit(7)"],
           "cwd": str(tmp_path), "timeout_seconds": 5}
    result = run_job(job, tmp_path)
    assert result["success"] is False and result["exit_code"] == 7
    assert result["log_sha256"]
    assert "not factor or strategy validation" in result["meaning"]


def test_timeout_is_not_a_success(tmp_path):
    job = {"id": "timeout", "argv": [sys.executable, "-c", "import time; time.sleep(10)"],
           "cwd": str(tmp_path), "timeout_seconds": 0.05}
    result = run_job(job, tmp_path)
    assert result["success"] is False and result["error"] == "collector_timeout"


def test_configuration_rejects_execution_mode(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"mode": "paper", "orders_enabled": True, "jobs": []}))
    with pytest.raises(ValueError, match="order-disabled"):
        load_config(path)


def test_daily_utc_schedule_has_no_late_backfill_or_duplicate():
    job = {"utc_times": ["00:05:00"], "start_grace_seconds": 45}
    now = datetime(2026, 11, 9, 0, 5, 10, tzinfo=timezone.utc)
    assert is_due(job, None, now)
    assert not is_due(job, None, now - timedelta(seconds=11))
    assert not is_due(job, None, now + timedelta(seconds=36))
    previous = {"started_at_utc": now.isoformat(), "success": True}
    assert not is_due(job, previous, now + timedelta(seconds=20))
    assert is_due(job, previous, now + timedelta(days=1))


def test_new_capture_triggers_paper_consumer_before_normal_poll_deadline():
    now=datetime(2026,11,9,0,5,20,tzinfo=timezone.utc)
    job={'interval_seconds':300,'after_jobs':['crypto','us','hk']}
    previous={'success':True,'finished_at_utc':(now-timedelta(seconds=30)).isoformat()}
    assert not should_run(job,previous,now,set())
    assert should_run(job,previous,now,{'crypto'})


CRITICAL={'id':'crypto','utc_times':['00:05:00'],'deadline_window_seconds':60,'timeout_seconds':50}
PAPER={'id':'paper','timeout_seconds':90,'after_jobs':['crypto']}


def test_long_interval_job_cannot_block_the_next_forecast_window():
    now=datetime(2026,11,9,0,4,40,tzinfo=timezone.utc)
    assert defer_for_deadline(PAPER,[CRITICAL,PAPER],now,set())
    assert not defer_for_deadline(PAPER,[CRITICAL,PAPER],now-timedelta(minutes=3),set())
    assert not defer_for_deadline(PAPER,[CRITICAL,PAPER],now+timedelta(minutes=2),set())


def test_capture_dependency_chain_runs_immediately_inside_reserved_window():
    now=datetime(2026,11,9,0,5,25,tzinfo=timezone.utc)
    assert not defer_for_deadline(CRITICAL,[CRITICAL,PAPER],now,set())
    assert not defer_for_deadline(PAPER,[CRITICAL,PAPER],now,{'crypto'})
    benchmark={'id':'benchmark','timeout_seconds':90,'after_jobs':['paper']}
    assert not defer_for_deadline(benchmark,[CRITICAL,PAPER,benchmark],now,{'crypto','paper'})
    assert defer_for_deadline(benchmark,[CRITICAL,PAPER,benchmark],now,{'paper'})


def test_reservation_crosses_utc_midnight():
    job={'id':'long','timeout_seconds':600}
    assert defer_for_deadline(job,[CRITICAL,job],datetime(2026,11,8,23,59,tzinfo=timezone.utc),set())


def test_poll_wakes_at_slot_without_changing_registered_grace():
    now=datetime(2026,11,9,0,4,58,tzinfo=timezone.utc)
    assert poll_delay([CRITICAL],now)==2
    assert poll_delay([CRITICAL],now-timedelta(seconds=40))==30
    assert poll_delay([CRITICAL],now+timedelta(seconds=2))==30
    assert not is_due({**CRITICAL,'start_grace_seconds':45},None,now+timedelta(seconds=48))


def test_dependency_order_must_support_same_cycle_dispatch(tmp_path):
    base={'argv':[sys.executable,'-V'],'cwd':str(tmp_path),'interval_seconds':300,'timeout_seconds':5}
    path=tmp_path/'config.json'
    path.write_text(json.dumps({'mode':'research_validation_only','orders_enabled':False,
                               'jobs':[{**base,'id':'consumer','after_jobs':['producer']},{**base,'id':'producer'}]}))
    with pytest.raises(ValueError,match='preceding'):load_config(path)


def test_deadline_without_a_schedule_is_rejected(tmp_path):
    path=tmp_path/'config.json'
    path.write_text(json.dumps({'mode':'research_validation_only','orders_enabled':False,'jobs':[
        {'id':'bad','argv':[sys.executable,'-V'],'cwd':str(tmp_path),'interval_seconds':300,'timeout_seconds':5,'deadline_window_seconds':60}]}))
    with pytest.raises(ValueError,match='deadline window'):load_config(path)
