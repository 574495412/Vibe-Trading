from copy import deepcopy

import pytest

from backtest.loaders.earnings_text_panel import admit_event_tone
from src.quantlib.frozen_finbert import LABELS, REVISION, WEIGHTS_SHA256


def example():
    original = dict(issuer_cik='320193', accession='0000320193-23-000005',
                    known_at='2023-02-02T22:30:33Z', window_close_utc='2023-02-06T21:00:00Z',
                    decision='2023-02-28')
    event = dict(cik='0000320193', accession=original['accession'], known_at=original['known_at'],
                 symbols=['AAPL.US'], decisions=['2023-02-28'])
    value = dict(score=.2, sentences=2, sentence_probabilities=[[.5,.2,.3],[.2,.1,.7]],
                 score_definition='equalmean(Ppositive-Pnegative)',
                 model_identity=dict(revision=REVISION, weights_sha256=WEIGHTS_SHA256, labels=LABELS))
    return original, dict(event=event, status='scored', score=.2, inference=value)


def admit(original, inference, **kwargs):
    return admit_event_tone(original, inference, symbol='AAPL.US',
                            decision_at=kwargs.get('decision_at', '2023-02-28T21:00:00Z'))


def test_exact_probabilities_arithmetic_and_unknown_are_distinct():
    original, inference = example()
    assert abs(admit(original, inference)['score']-.2) < 1e-12
    assert admit(original, None)['score'] is None
    unknown = dict(event=inference['event'], status='unknown', score=None, reason='no_exhibit')
    assert admit(original, unknown)['reason'] == 'no_exhibit'
    unknown['score'] = 0
    with pytest.raises(ValueError, match='Unknown score'):
        admit(original, unknown)


@pytest.mark.parametrize('field,value', [('cik','1'), ('accession','0000320193-23-000006'),
    ('known_at','2023-02-02T21:30:33Z'), ('symbols',['MSFT.US']), ('decisions',['2023-03-31'])])
def test_no_issuer_clock_or_event_substitution(field, value):
    original, inference = example()
    inference['event'][field] = value
    with pytest.raises(ValueError, match='identity mismatch'):
        admit(original, inference)


def test_no_future_completion_or_postevent_model():
    original, inference = example()
    with pytest.raises(ValueError, match='completed'):
        admit(original, inference, decision_at='2023-02-03T21:00:00Z')
    original.update(known_at='2022-01-01T00:00:00Z', window_close_utc='2022-01-02T00:00:00Z')
    with pytest.raises(ValueError, match='model not known'):
        admit(original, inference)


def test_changed_probabilities_aggregation_or_model_are_rejected():
    original, inference = example()
    for mutate in (
        lambda x: x['inference']['sentence_probabilities'][0].__setitem__(0, float('nan')),
        lambda x: x['inference'].__setitem__('score', .7),
        lambda x: x['inference']['model_identity'].__setitem__('revision', 'main'),
    ):
        modified = deepcopy(inference)
        mutate(modified)
        with pytest.raises(ValueError):
            admit(original, modified)
