import hashlib
import pandas as pd
import pytest
from backtest.loaders.fomc_nli import admit_policy_classifications, monthly_policy_states
from src.quantlib.frozen_nli import REVISION,WEIGHTS_SHA


def inputs():
    text='Original policy text.'
    documents=pd.DataFrame([dict(event_id='a',text=text,text_sha256=hashlib.sha256(text.encode()).hexdigest(),
        content_sha256='a'*64,source_url='https://www.federalreserve.gov/test',published_at='2023-03-22T18:00Z',available_at='2023-03-22T19:00Z')])
    classes={'a':dict(text_sha256=documents.iloc[0].text_sha256,stance='hawkish',scores=dict(hawkish=.7,dovish=.2,neutral=.1),model_identity=dict(revision=REVISION,weights_sha256=WEIGHTS_SHA))}
    return documents,classes


def test_exact_native_admission():
    docs,classes=inputs()
    assert admit_policy_classifications(docs,classes).iloc[0].stance=='hawkish'


@pytest.mark.parametrize('kind',['text','weights','revision','stance','scores','early','provider','extra'])
def test_false_input_binding_rejected(kind):
    docs,classes=inputs()
    if kind=='text': docs.loc[0,'text']='Changed'
    if kind=='weights': classes['a']['model_identity']['weights_sha256']='b'*64
    if kind=='revision': classes['a']['model_identity']['revision']='wrong'
    if kind=='stance': classes['a']['stance']='dovish'
    if kind=='scores': classes['a']['scores']['neutral']=float('nan')
    if kind=='early': docs.loc[0,'available_at']='2023-03-22T18:59Z'
    if kind=='provider': docs.loc[0,'source_url']='https://other.example/'
    if kind=='extra': classes['b']=classes['a']
    with pytest.raises(ValueError): admit_policy_classifications(docs,classes)


def test_actual_close_and_future_prefix_invariance():
    docs,classes=inputs()
    events=admit_policy_classifications(docs,classes)
    later=events.copy();later['event_id']='b';later['published_at']=pd.Timestamp('2023-03-31T20:01Z');later['available_at']=pd.Timestamp('2023-03-31T21:01Z');later['stance']='dovish'
    all_events=pd.concat([events,later],ignore_index=True)
    decision=pd.DatetimeIndex(['2023-03-31'])
    actual=monthly_policy_states(all_events,decision)
    pd.testing.assert_frame_equal(actual,monthly_policy_states(events,decision),check_exact=True)
    assert actual.iloc[0].stance=='hawkish'
    assert actual.iloc[0].decision_at==pd.Timestamp('2023-03-31T20:00Z')


def test_invalid_latest_no_older_rescue_and_stale():
    docs,classes=inputs();events=admit_policy_classifications(docs,classes)
    later=events.copy();later['event_id']='b';later['published_at']=pd.Timestamp('2023-03-30T18:00Z');later['available_at']=pd.Timestamp('2023-03-30T19:00Z');later['stance']='invalid'
    actual=monthly_policy_states(pd.concat([events,later]),pd.DatetimeIndex(['2023-03-31']))
    assert not actual.iloc[0].state_known and actual.iloc[0].event_id=='b'
    assert not monthly_policy_states(events,pd.DatetimeIndex(['2023-06-30'])).iloc[0].state_known


def test_non_month_end_rejected():
    docs,classes=inputs()
    with pytest.raises(ValueError): monthly_policy_states(admit_policy_classifications(docs,classes),pd.DatetimeIndex(['2023-03-30']))
