"""Native input admission for frozen text scores at original event decisions.

No text-based event reselection or alternative exhibit rescue. It is deliberately
independent of labels, ranks and returns. Inference time is current processing
time; historical source/model clocks are separately checked and not certified.
"""
from __future__ import annotations

import math

import pandas as pd

from backtest.loaders.sec_edgar_client import _pad_cik
from src.quantlib.frozen_finbert import LABELS, REVISION, WEIGHTS_SHA256


MODEL_KNOWN_AT = pd.Timestamp('2022-10-03T20:55:58Z')


def admit_event_tone(original_event: dict, inference: dict | None, *, symbol: str, decision_at: str) -> dict:
    """Return a validated scalar or an explicit unknown; never impute zero."""
    decision = pd.Timestamp(decision_at)
    known = pd.Timestamp(original_event['known_at'])
    completion = pd.Timestamp(original_event['window_close_utc'])
    if any(clock.tzinfo is None for clock in (decision, known, completion)):
        raise ValueError('Timezone-aware original source and decision clocks required')
    if known > decision or completion > decision or completion < known:
        raise ValueError('Source event not completed before decision')
    if known <= MODEL_KNOWN_AT:
        raise ValueError('Frozen model not known before event')
    unknown = dict(score=None, reason='source_unattempted', historical_first_seen_certified=False)
    if inference is None:
        return unknown
    identity = inference['event']
    if (_pad_cik(identity['cik']) != _pad_cik(original_event['issuer_cik'])
            or identity['accession'] != original_event['accession']
            or pd.Timestamp(identity['known_at']) != known
            or symbol not in identity['symbols']
            or original_event['decision'] not in identity['decisions']):
        raise ValueError('Exact selected source event/issuer/decision identity mismatch')
    if inference['status'] == 'unknown':
        if inference.get('score') is not None or not inference.get('reason'):
            raise ValueError('Unknown score must remain null with a reason')
        return dict(unknown, reason=inference['reason'])
    if inference['status'] != 'scored':
        raise ValueError('Unsupported inference state')
    values = inference['inference']
    model = values['model_identity']
    if model['revision'] != REVISION or model['weights_sha256'] != WEIGHTS_SHA256 or model['labels'] != LABELS:
        raise ValueError('Frozen classifier identity mismatch')
    probabilities = values['sentence_probabilities']
    if not 1 <= len(probabilities) <= 64 or values['sentences'] != len(probabilities):
        raise ValueError('Frozen sentence count invalid')
    for row in probabilities:
        if len(row) != 3 or not all(math.isfinite(p) and 0 <= p <= 1 for p in row) or abs(sum(row)-1) >= 1e-5:
            raise ValueError('Classifier probabilities invalid')
    expected = sum(p[0]-p[1] for p in probabilities)/len(probabilities)
    if (not math.isfinite(inference['score']) or abs(inference['score']-expected) > 1e-12
            or abs(values['score']-expected) > 1e-12
            or values['score_definition'] != 'equalmean(Ppositive-Pnegative)'):
        raise ValueError('Frozen score arithmetic mismatch')
    return dict(score=expected, reason=None, historical_first_seen_certified=False,
                known_at=known.isoformat(), completion_at=completion.isoformat(),
                accession=original_event['accession'], issuer_cik=_pad_cik(original_event['issuer_cik']))
