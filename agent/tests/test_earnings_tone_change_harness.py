"""Frozen account contract, pair-coverage attribution and parent process gates."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd

STUDY = Path(__file__).resolve().parents[1] / 'research/earnings_tone_change_native_20261113_v1'


def module(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


prepare=module('tone_change_prepare',STUDY/'prepare.py')
driver=module('tone_change_driver',STUDY/'advance_when_ready.py')


def test_pair_unknowns_keep_original_eligibility_and_baseline_rank():
    base=pd.DataFrame([[3.,1.,2.,np.nan]],columns=list('ABCD'))
    change=pd.DataFrame([[.7,.7,np.nan,.8]],columns=base.columns).where(base.notna())
    result=prepare.compute_scores(base,change)
    pd.testing.assert_frame_equal(result['text_blend'],result['text_neutral'],check_exact=True)
    assert result['text_blend'].at[0,'C']==base.rank(axis=1,pct=True).at[0,'C']
    for value in result.values():pd.testing.assert_frame_equal(value.notna(),base.notna())


def test_changed_innovations_change_blend_but_not_neutral_control():
    base=pd.DataFrame([[3.,1.,2.]],columns=list('ABC'))
    change=pd.DataFrame([[-2.,0.,2.]],columns=base.columns)
    a,b=prepare.compute_scores(base,change),prepare.compute_scores(base,-change)
    assert not a['text_blend'].equals(b['text_blend'])
    pd.testing.assert_frame_equal(a['text_neutral'],b['text_neutral'],check_exact=True)


def test_full_account_contract_and_six_real_cases():
    validation=json.loads((STUDY/'validation_protocol.json').read_text())
    protocol=prepare.execution_protocol(validation)
    rules=protocol['cohorts']['recent']
    assert rules['capital']==10000 and rules['start']=='2023-04-03' and rules['end']=='2026-09-30'
    assert protocol['account_contract']==validation['account_contract']
    assert rules['top_k']==10 and protocol['replacement_limit']==1
    assert len(rules['policies'])*len(protocol['costs'])*len(protocol['claim_scenarios'])==6
    assert protocol['factor_ids']==['core_earnings_tone_change']


def test_parent_running_file_without_actual_process_is_not_live(tmp_path,monkeypatch):
    (tmp_path/'runtime').mkdir()
    (tmp_path/'runtime/pipeline_process.json').write_text(json.dumps(dict(pid=87654321)))
    (tmp_path/'runtime/pipeline_progress.json').write_text(json.dumps(dict(status='running')))
    ps=Mock(return_value=SimpleNamespace(returncode=1,stdout=''))
    monkeypatch.setattr(driver.subprocess,'run',ps)
    assert driver.observe_parent(tmp_path)['status']=='not_observed'
    assert ps.call_args.args[0]==['ps','-p','87654321','-o','command=']


def test_parent_terminal_failure_never_requests_restart(tmp_path,monkeypatch):
    (tmp_path/'runtime').mkdir()
    (tmp_path/'runtime/pipeline_terminal.json').write_text(json.dumps(dict(status='failed_prepare.py')))
    ps=Mock(side_effect=AssertionError('A terminal failure is not permission to restart'))
    monkeypatch.setattr(driver.subprocess,'run',ps)
    assert driver.observe_parent(tmp_path)['status']=='stopped'
    ps.assert_not_called()


def test_actual_cli_rejects_missing_parent_before_creating_account_database():
    # The named output is intentionally nonexistent; a mature parent would get
    # only as far as missing prepared data, still before creating this output.
    output=STUDY/'runtime/forbidden_partial_harness'
    assert not output.exists()
    result=subprocess.run([sys.executable,str(STUDY/'run_native.py'),'--prepared','deliberately_absent',
                           '--batch','forbidden_partial_harness','--markets','US'],capture_output=True,text=True)
    assert result.returncode!=0 and not output.exists()
    assert ('Full frozen source corpus not complete' in result.stderr
            or 'Parent frozen native pipeline must finish' in result.stderr
            or 'deliberately_absent' in result.stderr)
