"""Source-explicit lexical uncertainty in original earnings narrative excerpts.

Local research input, not an upstream strategy or a model of expected returns.
Source/clock checks precede word counting; unavailable text never becomes zero.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

import pandas as pd

from backtest.loaders.sec_edgar_client import _pad_cik

COMMIT = '90838a5600a91658d944d2f0e7d6de003818afcc'
LEXICON_SHA256 = '4357736d2a5790a36682af64c24f85c7eb882820598efa1e3297458f4ac8a5b4'
_WORDS_SHA256 = 'bae9de8c240f48e03d598e4285ce88fb321bc89f4d46b5c2d5e22b723dfe6fd8'
KNOWN_AT = pd.Timestamp('2022-08-10T00:00:00Z')
_COUNTS = {'NEGATIVE': 2355, 'POSITIVE': 354, 'UNCERTAINTY': 297,
           'LITIGIOUS': 903, 'CONSTRAINING': 184, 'SUPERFLUOUS': 56,
           'INTERESTING': 68, 'MODAL WORDS STRONG': 15, 'MODAL WORDS WEAK': 0}


@dataclass(frozen=True)
class Lexicon:
    uncertainty: frozenset[str]
    sha256: str
    commit: str

    def __post_init__(self):
        if (self.sha256 != LEXICON_SHA256 or self.commit != COMMIT
                or not isinstance(self.uncertainty, frozenset)
                or hashlib.sha256('\n'.join(sorted(self.uncertainty)).encode()).hexdigest() != _WORDS_SHA256):
            raise ValueError('Exact pinned uncertainty vocabulary required')


def load_lexicon(body: bytes) -> Lexicon:
    """Validate the exact pre-window quanteda LM2014 transcription, all rows.

    Its prose incorrectly lists 68 strong modal terms; the source data have15.
    Uncertainty actually contains297. No updated/reconstructed dictionary used.
    """
    if hashlib.sha256(body).hexdigest() != LEXICON_SHA256:
        raise ValueError('Pinned LM2014 source bytes required')
    groups: dict[str, set[str]] = {}
    section = None
    for line in body.decode('utf-8', errors='strict').splitlines():
        if not line.strip():
            continue
        if not line.startswith((' ', '\t')):
            if line not in _COUNTS or line in groups:
                raise ValueError('Unknown or duplicate dictionary category')
            section = line
            groups[section] = set()
        else:
            match = re.fullmatch(r'\s+([A-Z]+) \(1\)', line)
            if section is None or match is None or match[1] in groups[section]:
                raise ValueError('Invalid or repeated dictionary term')
            groups[section].add(match[1])
    if {name: len(words) for name, words in groups.items()} != _COUNTS:
        raise ValueError('Source dictionary category counts changed')
    return Lexicon(frozenset(groups['UNCERTAINTY']), LEXICON_SHA256, COMMIT)


def count_uncertainty(sentences: list[str], lexicon: Lexicon) -> dict:
    """Count ASCII alphabetic token occurrences, without stemming or negation.

    Denominator includes every selected token, not only dictionary words.
    A valid excerpt with no uncertain terms has zero; absent text is invalid.
    """
    if lexicon.sha256 != LEXICON_SHA256 or lexicon.commit != COMMIT or len(lexicon.uncertainty) != 297:
        raise ValueError('Pinned source lexicon identity required')
    if (not isinstance(sentences, list) or not 1 <= len(sentences) <= 64
            or not all(isinstance(s, str) and len(re.findall(r'[A-Za-z]+', s)) >= 5 for s in sentences)):
        raise ValueError('One to64 eligible original narrative sentences required')
    words = [word.upper() for sentence in sentences for word in re.findall(r'[A-Za-z]+', sentence)]
    uncertain = sum(word in lexicon.uncertainty for word in words)
    return dict(tokens=len(words), uncertain_tokens=uncertain, fraction=uncertain / len(words),
                sentences=len(sentences))


def _clock(value) -> pd.Timestamp:
    clock = pd.Timestamp(value)
    if pd.isna(clock) or clock.tzinfo is None:
        raise ValueError('Timezone-aware source/decision clocks required')
    return clock


def admit_uncertainty(original_event: dict, source_result: dict | None,
                      narrative_body: bytes | None, lexicon: Lexicon, *,
                      symbol: str, decision_at: str) -> dict:
    """Admit only the original issuer/accession/event and exact cached excerpt.

    Does not reselect events, re-clean text, consult model scores or use labels.
    Current receipt identity cannot authenticate historical first-seen delivery.
    """
    decision = _clock(decision_at)
    known = _clock(original_event['known_at'])
    completed = _clock(original_event['window_close_utc'])
    if known <= KNOWN_AT or known > decision or completed < known or completed > decision:
        raise ValueError('Dictionary/source/window not available at decision')
    unknown = dict(fraction=None, reason='source_unavailable', historical_first_seen_certified=False)
    if source_result is None:
        if narrative_body is not None:
            raise ValueError('Orphan narrative without source result')
        return unknown
    identity = source_result['event']
    cik = _pad_cik(original_event['issuer_cik'])
    accession = original_event['accession']
    if (identity['key'] != cik + '__' + accession or _pad_cik(identity['cik']) != cik
            or identity['accession'] != accession or _clock(identity['known_at']) != known
            or symbol not in identity['symbols'] or original_event['decision'] not in identity['decisions']):
        raise ValueError('Original event/issuer/decision identity mismatch')
    if source_result['status'] == 'unknown':
        if narrative_body is not None or not source_result.get('reason'):
            raise ValueError('Unknown source must retain null text and reason')
        return dict(unknown, reason=source_result['reason'])
    if source_result['status'] != 'text_ready':
        raise ValueError('Unsupported source state')
    header = source_result['admitted_header']
    if (_pad_cik(header['cik']) != cik or header['accession'] != accession
            or _clock(header['known_at']) != known
            or _clock(header['acceptance_utc']) + pd.Timedelta(hours=1) != known):
        raise ValueError('Admitted header identity/clock mismatch')
    expected_base = f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-", "")}/'
    if not re.fullmatch(re.escape(expected_base) + r'[A-Za-z0-9_.-]+\.(?:htm|html|txt)', header['exhibit_url'], re.I):
        raise ValueError('Original SEC exhibit URL required')
    if not isinstance(narrative_body, bytes) or hashlib.sha256(narrative_body).hexdigest() != source_result['narrative_sha256']:
        raise ValueError('Original narrative byte identity mismatch')
    text = json.loads(narrative_body)
    if (text['unknown_reason'] is not None or type(text['total_eligible_sentences']) is not int
            or text['total_eligible_sentences'] < len(text['sentences'])
            or len(text['sentences']) != min(text['total_eligible_sentences'], 64)
            or source_result['sentences'] != len(text['sentences'])):
        raise ValueError('Frozen excerpt selection mismatch')
    score = count_uncertainty(text['sentences'], lexicon)
    return dict(score, reason=None, accession=accession, issuer_cik=cik,
                known_at=known.isoformat(), completion_at=completed.isoformat(),
                lexicon_sha256=lexicon.sha256, narrative_sha256=source_result['narrative_sha256'],
                excerpt_truncated=text['total_eligible_sentences'] > 64,
                historical_first_seen_certified=False)


def earnings_uncertainty_panel(original_events: dict, source_results: dict,
                               narratives: dict, lexicon: Lexicon, *,
                               decision_clocks: dict[str, str], symbols: list[str]) -> dict:
    """Form the declared original decision cells, ignoring unrelated later news.

    Decision clocks are supplied by the owning venue-calendar preparation.
    No forward-fill, alternative event selection or historical-source inference.
    """
    if len(symbols) != len(set(symbols)) or not symbols:
        raise ValueError('Unique nonempty symbols required')
    dates = list(decision_clocks)
    index = pd.DatetimeIndex(dates)
    if not index.is_monotonic_increasing or not index.is_unique:
        raise ValueError('Unique ordered decision dates required')
    for day, clock in decision_clocks.items():
        if _clock(clock).tz_convert('America/New_York').strftime('%Y-%m-%d') != day:
            raise ValueError('Decision clock must belong to its source venue day')
    frame = pd.DataFrame(float('nan'), index=index, columns=symbols)
    ledger = []
    for symbol in symbols:
        selected = {}
        for event in original_events.get(symbol, []):
            day = event['decision']
            if day not in decision_clocks:
                continue
            if day in selected:
                raise ValueError('Duplicate original event decision cell')
            selected[day] = event
        for day, clock in decision_clocks.items():
            event = selected.get(day)
            if event is None:
                result = dict(fraction=None, reason='no_original_selected_event', historical_first_seen_certified=False)
            else:
                key = _pad_cik(event['issuer_cik']) + '__' + event['accession']
                result = admit_uncertainty(event, source_results.get(key), narratives.get(key),
                                           lexicon, symbol=symbol, decision_at=clock)
            if result['fraction'] is not None:
                frame.at[pd.Timestamp(day), symbol] = result['fraction']
            ledger.append(dict(symbol=symbol, decision=day, **result))
    return dict(fraction=frame, ledger=ledger)
