from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.earnings_tone_change import admit_tone_change_inputs
from src.factors.registry import Registry
from src.quantlib.frozen_finbert import LABELS, REVISION, WEIGHTS_SHA256


def fixture():
    previous = dict(issuer_cik='320193', accession='0000320193-23-000005',
                    known_at='2023-02-02T22:30:33Z', window_close_utc='2023-02-06T21:00:00Z',
                    decision='2023-02-28')
    inference = dict(event=dict(cik='0000320193',accession=previous['accession'],
                     known_at=previous['known_at'],symbols=['AAPL.US'],decisions=['2023-02-28']),
                     status='scored',score=.2,inference=dict(score=.2,sentences=1,
                     sentence_probabilities=[[.5,.3,.2]],score_definition='equalmean(Ppositive-Pnegative)',
                     model_identity=dict(revision=REVISION,weights_sha256=WEIGHTS_SHA256,labels=LABELS)))
    current, current_inference = deepcopy(previous), deepcopy(inference)
    current.update(accession='0000320193-23-000040', known_at='2023-05-04T21:00:00Z',
                   window_close_utc='2023-05-10T20:00:00Z', decision='2023-05-31')
    current_inference['event'].update(accession=current['accession'],known_at=current['known_at'],decisions=['2023-05-31'])
    pairing=dict(status='paired', predecessor=dict(cik='0000320193',accession=previous['accession'],known_at=previous['known_at']))
    return current, current_inference, previous, inference, pairing


def admit(args):
    return admit_tone_change_inputs(*args,symbol='AAPL.US',decision_at='2023-05-31T20:00:00Z')


def test_both_original_scores_admitted_without_factor_math_in_loader():
    result=admit(fixture())
    assert result['reason'] is None and abs(result['current_tone']-.2)<1e-12
    assert result['current_tone']==result['previous_tone']
    assert 'score' not in result and not result['quarterly_identity_certified']


def test_unknown_predecessor_does_not_become_zero_or_an_older_score():
    args=list(fixture());args[3]=dict(event=args[3]['event'],status='unknown',score=None,reason='missing_exhibit')
    result=admit(args)
    assert result['current_tone'] is result['previous_tone'] is None
    assert result['reason']=='predecessor:missing_exhibit'
    args=list(fixture());args[4]=dict(status='unknown',reason='source_coverage_unknown')
    assert admit(args)['reason']=='sequence:source_coverage_unknown'


def test_future_selection_and_wrong_predecessor_rejected():
    args=list(fixture());args[2]['decision']='2023-06-30'
    assert admit(args)['reason']=='predecessor_first_selected_in_future'
    args=list(fixture());args[4]['predecessor']['accession']='0000320193-23-000041'
    with pytest.raises(ValueError,match='identity'):admit(args)


def test_registry_difference_bounds_missingness_and_prefix_causality():
    index=pd.date_range('2023-01-31',periods=4,freq='ME')
    current=pd.DataFrame({'A':[1.,-.5,.6,.2],'B':[.5,np.nan,0.,1.1]},index=index)
    previous=pd.DataFrame({'A':[-1.,-.8,.1,.2],'B':[.1,.3,np.nan,0.]},index=index)
    panel={'close':current*0+100,'current_earnings_tone':current,'previous_earnings_tone':previous}
    # Closing-price availability is an independent Registry mask.
    panel['close']=pd.DataFrame(100.,index=index,columns=current.columns)
    result=Registry().compute('core_earnings_tone_change',panel)
    assert result.iloc[0,0]==2 and result.iloc[1,0]==pytest.approx(.3)
    assert result.iloc[3,0]==0 and result['B'].iloc[1:].isna().all()
    changed={k:v.copy() for k,v in panel.items()};changed['current_earnings_tone'].iloc[2:]=-.7
    pd.testing.assert_frame_equal(Registry().compute('core_earnings_tone_change',changed).iloc[:2],result.iloc[:2])
