"""Native bridge gates and coverage attribution, without running an account."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest


STUDY = Path(__file__).resolve().parents[1] / 'research/company_finbert_text_native_20261112_v1'
spec = importlib.util.spec_from_file_location('earnings_text_preparation', STUDY / 'prepare.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
driver_spec = importlib.util.spec_from_file_location('earnings_text_advancement', STUDY / 'advance_when_ready.py')
driver = importlib.util.module_from_spec(driver_spec)
driver_spec.loader.exec_module(driver)
score_spec = importlib.util.spec_from_file_location('earnings_text_cache_recovery', STUDY / 'score_corpus.py')
scorer = importlib.util.module_from_spec(score_spec)
score_spec.loader.exec_module(scorer)


def test_constant_text_information_has_exact_neutral_control_path():
    base = pd.DataFrame([[3., 1., 2., np.nan]], columns=list('ABCD'))
    text = pd.DataFrame([[.7, .7, np.nan, .7]], columns=base.columns).where(base.notna())
    scores = prepare.compute_scores(base, text)
    pd.testing.assert_frame_equal(scores['text_blend'], scores['text_neutral'], check_exact=True)
    pd.testing.assert_frame_equal(scores['baseline'], base, check_exact=True)
    assert scores['text_blend'].at[0, 'C'] == base.rank(axis=1, pct=True).at[0, 'C']
    assert np.isnan(scores['text_blend'].at[0, 'D'])


def test_unknown_news_cannot_become_zero_or_change_eligibility():
    base = pd.DataFrame([[3., 1., 2.]], columns=list('ABC'))
    text = base * np.nan
    scores = prepare.compute_scores(base, text)
    for name in ['text_blend', 'text_neutral']:
        pd.testing.assert_frame_equal(scores[name], base.rank(axis=1, pct=True), check_exact=True)


def test_text_values_can_change_combination_while_coverage_control_is_constant():
    base = pd.DataFrame([[3., 1., 2.]], columns=list('ABC'))
    first = pd.DataFrame([[-1., 0., 1.]], columns=base.columns)
    second = pd.DataFrame([[1., 0., -1.]], columns=base.columns)
    a, b = prepare.compute_scores(base, first), prepare.compute_scores(base, second)
    assert not a['text_blend'].equals(b['text_blend'])
    pd.testing.assert_frame_equal(a['text_neutral'], b['text_neutral'], check_exact=True)


def test_runner_protocol_preserves_frozen_account_and_all_six_cases():
    validation = json.loads((STUDY / 'validation_protocol.json').read_text())
    protocol = prepare.execution_protocol(validation)
    rules = protocol['cohorts']['recent']
    assert rules['capital'] == 10000 and rules['start'] == '2023-04-03' and rules['end'] == '2026-09-30'
    assert rules['top_k'] == 10 and protocol['replacement_limit'] == 1
    assert len(rules['policies']) * len(protocol['costs']) * len(protocol['claim_scenarios']) == 6
    assert protocol['policies'] == validation['policies']
    assert protocol['account_contract'] == validation['account_contract']


def test_incomplete_inputs_stop_before_prepared_or_database_access():
    # The real full-cohort inputs are intentionally still running. This test
    # checks the CLI's dependency order without granting an incomplete run.
    terminal = STUDY / 'runtime/capture_terminal.json'
    if terminal.exists() and json.loads(terminal.read_text())['status'] == 'complete':
        pytest.skip('Acquisition already complete; this integration guard applies during acquisition')
    outcome = subprocess.run([sys.executable, str(STUDY / 'run_native.py'),
        '--prepared', 'deliberately_nonexistent', '--batch', 'forbidden_partial_test', '--markets', 'US'],
        capture_output=True, text=True)
    assert outcome.returncode != 0
    assert 'Full frozen source corpus not complete' in outcome.stderr
    assert not (STUDY / 'runtime/forbidden_partial_test').exists()


def test_driver_requires_actual_process_observation_not_running_progress(tmp_path, monkeypatch):
    for name, pid in [('capture', 11), ('inference', 12)]:
        (tmp_path / (name + '_process.json')).write_text(json.dumps(dict(pid=pid)))
        (tmp_path / (name + '_progress.json')).write_text(json.dumps(dict(status='running')))
    ps = Mock(return_value=SimpleNamespace(returncode=1, stdout=''))
    monkeypatch.setattr(driver.subprocess, 'run', ps)
    status, observed = driver.source_state(tmp_path)
    assert status == 'waiting' and ps.call_count == 2
    assert all(j['status'] == 'not_observed' for j in observed.values())


def test_driver_records_specific_current_processes(tmp_path, monkeypatch):
    for name, pid in [('capture', 11), ('inference', 12)]:
        (tmp_path / (name + '_process.json')).write_text(json.dumps(dict(pid=pid)))
    responses = iter([SimpleNamespace(returncode=0, stdout='python capture_corpus.py'),
                      SimpleNamespace(returncode=0, stdout='python score_corpus.py')])
    monkeypatch.setattr(driver.subprocess, 'run', lambda *a, **k: next(responses))
    status, observed = driver.source_state(tmp_path)
    assert status == 'waiting' and observed['capture']['pid'] == 11 and observed['inference']['pid'] == 12
    assert all(j['status'] == 'live' for j in observed.values())


def test_driver_cannot_promote_failed_or_partial_source_terminal(tmp_path, monkeypatch):
    (tmp_path / 'capture_terminal.json').write_text(json.dumps(dict(status='provider_denied_403')))
    ps = Mock(side_effect=AssertionError('Terminal source denial must not request a restart'))
    monkeypatch.setattr(driver.subprocess, 'run', ps)
    status, observed = driver.source_state(tmp_path)
    assert status == 'input_failed' and observed['capture']['status'] == 'provider_denied_403'
    ps.assert_not_called()


def cached_example(tmp_path):
    from src.quantlib.frozen_finbert import file_sha
    event = dict(key='event', known_at='2023-01-01T00:00:00Z')
    narrative = tmp_path / 'narrative.json'
    narrative.write_text(json.dumps(dict(sentences=['A complete original earnings narrative sentence.'])))
    source = dict(event=event, status='text_ready', narrative_path=str(narrative), narrative_sha256=file_sha(narrative))
    path = tmp_path / 'result.json'
    path.write_text(json.dumps(source))
    identity = dict(revision='pinned-test-model')
    result = dict(event=event, status='scored', score=.3, source_result_sha256=file_sha(path),
        narrative_sha256=file_sha(narrative), inference=dict(model_identity=identity,
        sentence_probabilities=[[.5,.2,.3]], sentences=1, score=.3, score_definition='equalmean(Ppositive-Pnegative)'))
    return event,path,identity,result


def test_interrupted_cache_reuses_exact_document_without_rewriting(tmp_path):
    event,path,identity,result = cached_example(tmp_path)
    before = json.dumps(result)
    scorer.validate_cached_result(result,event,path,identity)
    assert json.dumps(result) == before


@pytest.mark.parametrize('kind', ['source','narrative','model','arithmetic','nan'])
def test_interrupted_cache_rejects_changed_source_model_or_numeric_output(tmp_path, kind):
    event,path,identity,result = cached_example(tmp_path)
    if kind == 'source':path.write_text(path.read_text()+' ')
    elif kind == 'narrative':(tmp_path/'narrative.json').write_text('{}')
    elif kind == 'model':result['inference']['model_identity'] = dict(revision='other')
    elif kind == 'arithmetic':result['score'] = .8
    elif kind == 'nan':result['inference']['score'] = float('nan')
    with pytest.raises(ValueError):
        scorer.validate_cached_result(result,event,path,identity)
