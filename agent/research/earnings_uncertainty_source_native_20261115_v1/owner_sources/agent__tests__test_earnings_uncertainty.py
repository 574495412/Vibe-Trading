"""Source-word arithmetic and actual original-event clock/identity boundaries."""
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.earnings_uncertainty import (
    admit_uncertainty, count_uncertainty, earnings_uncertainty_panel, load_lexicon,
)
from src.factors.registry import Registry

SOURCE = Path(__file__).parents[1] / 'research/earnings_uncertainty_source_native_20261115_v1/references/LM2014.cat'


@pytest.fixture
def lexicon():
    if not SOURCE.exists():
        pytest.skip('Requires the explicitly captured local LM2014 source archive')
    return load_lexicon(SOURCE.read_bytes())


@pytest.fixture
def case():
    event = dict(decision='2023-03-31', known_at='2023-03-01T22:00:00Z',
                 window_close_utc='2023-03-06T21:00:00Z', issuer_cik='1800',
                 accession='0001628280-23-001516')
    narrative = json.dumps(dict(sentences=['These results may be uncertain and volatile.'],
                                total_eligible_sentences=1, unknown_reason=None)).encode()
    result = dict(status='text_ready', sentences=1, narrative_sha256=hashlib.sha256(narrative).hexdigest(),
                  event=dict(key='0000001800__0001628280-23-001516', cik='0000001800',
                             accession=event['accession'], known_at=event['known_at'],
                             symbols=['ABT.US'], decisions=['2023-03-31']),
                  admitted_header=dict(cik='1800', accession=event['accession'],
                                       known_at=event['known_at'], acceptance_utc='2023-03-01T21:00:00Z',
                                       exhibit_url='https://www.sec.gov/Archives/edgar/data/1800/000162828023001516/a.htm'))
    return event, result, narrative


def admit(case, lexicon, **changes):
    event, result, body = case
    return admit_uncertainty(event, result, body, lexicon, symbol='ABT.US',
                             decision_at=changes.get('decision_at', '2023-03-31T20:05:00Z'))


def test_exact_source_and_occurrences(lexicon):
    assert len(lexicon.uncertainty) == 297
    r = count_uncertainty(['These results may be uncertain and volatile.'], lexicon)
    words = ['THESE', 'RESULTS', 'MAY', 'BE', 'UNCERTAIN', 'AND', 'VOLATILE']
    assert r['tokens'] == 7
    assert r['uncertain_tokens'] == sum(w in lexicon.uncertainty for w in words)
    assert r['fraction'] == r['uncertain_tokens'] / 7
    twice = count_uncertainty(['Uncertain uncertain uncertain results may be volatile.'], lexicon)
    assert twice['uncertain_tokens'] >= 3


def test_source_mutation_and_missing_text_rejected(lexicon):
    with pytest.raises(ValueError, match='Pinned LM2014'):
        load_lexicon(SOURCE.read_bytes() + b'\n')
    for invalid in ([], ['may'], 'uncertain results are not bad', [None], ['word word word word word'] * 65):
        with pytest.raises(ValueError):
            count_uncertainty(invalid, lexicon)


def test_zero_is_observed_text_not_missing(lexicon, case):
    r = count_uncertainty(['The company announced its annual results.'], lexicon)
    assert r['fraction'] == 0
    event, result, body = case
    assert admit_uncertainty(event, None, None, lexicon, symbol='ABT.US',
                             decision_at='2023-03-31T20:05:00Z')['fraction'] is None
    unknown = dict(event=result['event'], status='unknown', reason='ambiguous_exhibit')
    r = admit_uncertainty(event, unknown, None, lexicon, symbol='ABT.US', decision_at='2023-03-31T20:05:00Z')
    assert r['fraction'] is None and r['reason'] == 'ambiguous_exhibit'


def test_admitted_exact_event(case, lexicon):
    r = admit(case, lexicon)
    assert r['fraction'] >= 0
    assert not r['historical_first_seen_certified']
    assert r['excerpt_truncated'] is False


@pytest.mark.parametrize('field,value', [('accession', 'bad'), ('cik', '2'), ('symbols', ['OTHER.US']),
                                        ('decisions', ['2023-04-28']), ('known_at', '2023-04-03T00:00:00Z')])
def test_issuer_accession_and_decision_mismatches(case, lexicon, field, value):
    event, result, body = copy.deepcopy(case)
    result['event'][field] = value
    with pytest.raises(ValueError, match='identity'):
        admit((event, result, body), lexicon)


@pytest.mark.parametrize('decision', ['2023-03-06T20:59:59Z', '2023-03-31'])
def test_clock_boundaries(case, lexicon, decision):
    with pytest.raises(ValueError):
        admit(case, lexicon, decision_at=decision)


def test_narrative_byte_and_header_clocks(case, lexicon):
    event, result, body = copy.deepcopy(case)
    with pytest.raises(ValueError, match='byte identity'):
        admit((event, result, body + b' '), lexicon)
    result['admitted_header']['acceptance_utc'] = '2023-03-01T22:00:00Z'
    with pytest.raises(ValueError, match='header'):
        admit((event, result, body), lexicon)


def test_registry_values_unknown_and_future_prefix():
    days = pd.date_range('2023-01-31', periods=4, freq='ME')
    f = pd.DataFrame({'A': [0, .25, .5, 1.], 'B': [np.nan, -1., np.inf, 1.1]}, index=days)
    r = Registry()
    raw = r.compute('core_neg_earnings_uncertainty', dict(close=f * 0 + 100, earnings_uncertainty_fraction=f))
    assert raw['A'].tolist() == [0, -.25, -.5, -1.]
    assert raw['B'].isna().all()
    future = f.copy(); future.iloc[2:] = 0
    changed = r.compute('core_neg_earnings_uncertainty', dict(close=future * 0 + 100, earnings_uncertainty_fraction=future))
    pd.testing.assert_frame_equal(raw.iloc[:2], changed.iloc[:2], check_exact=True)


def test_source_excerpt_cap_is_enforced(case, lexicon):
    event, result, body = copy.deepcopy(case)
    doc = json.loads(body);doc['total_eligible_sentences'] = 100
    body = json.dumps(doc).encode();result['narrative_sha256'] = hashlib.sha256(body).hexdigest()
    with pytest.raises(ValueError, match='selection'):
        admit((event, result, body), lexicon)


def test_panel_does_not_use_future_or_unrelated_sources(case, lexicon):
    event, result, body = case
    key = result['event']['key']; clocks = {'2023-03-31': '2023-03-31T20:05:00Z'}
    a = earnings_uncertainty_panel({'ABT.US': [event]}, {key: result}, {key: body}, lexicon,
                                  decision_clocks=clocks, symbols=['ABT.US', 'OTHER.US'])
    b = earnings_uncertainty_panel({'ABT.US': [event]}, {key: result, 'future': {'bad': True}},
                                  {key: body, 'future': b'not even JSON'}, lexicon,
                                  decision_clocks=clocks, symbols=['ABT.US', 'OTHER.US'])
    pd.testing.assert_frame_equal(a['fraction'], b['fraction'], check_exact=True)
    assert pd.isna(a['fraction'].iloc[0, 1])
    with pytest.raises(ValueError, match='Duplicate'):
        earnings_uncertainty_panel({'ABT.US': [event, event]}, {key: result}, {key: body}, lexicon,
                                   decision_clocks=clocks, symbols=['ABT.US'])
