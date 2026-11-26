"""Local AppendixD1 lexical FOMC inputs;no stock alpha or account returns.

The published lists/formula are retained. Clause splitting, token prefixes and
occurrence pairing are explicitly local adaptations,not the authors' code.
"""
from collections import Counter
from fractions import Fraction
import re
import unicodedata

import numpy as np
import pandas as pd
import exchange_calendars as xcals

from backtest.loaders.historical_events import _utc

PANELS = {
    'A1': ('inflation expectation','interest rate','bank rate','fund rate','price','economic activity','inflation','employment'),
    'A2': ('anchor','cut','subdue','declin','decrease','reduc','low','drop','fall','fell','decelarat','slow','pause','pausing','stable','non-accelerating','downward','tighten'),
    'B1': ('unemployment','growth','exchange rate','productivity','deficit','demand','job market','monetary policy'),
    'B2': ('ease','easing','rise','rising','increase','expand','improv','strong','upward','raise','high','rapid'),
    'C': ("weren't",'were not',"wasn't",'was not','did not',"didn't",'do not',"don't",'will not',"won't"),
}


def _normalize(text):
    return unicodedata.normalize('NFKC', text).lower().replace('\u2019', "'").replace('\u2018', "'").translate(str.maketrans({c:' ' for c in '-\u2010\u2011\u2012\u2013\u2014\u2212'}))


def _tokens(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", _normalize(text))


def _matches(tokens, panel):
    candidates = []
    for term in PANELS[panel]:
        words = _tokens(term)
        for start in range(len(tokens) - len(words) + 1):
            observed = tokens[start:start+len(words)]
            equal = observed == words if panel == 'C' else all(a.startswith(b) for a,b in zip(observed, words))
            if equal:
                candidates.append((start, start+len(words), term))
    used, selected = set(), []
    for start,end,term in sorted(candidates,key=lambda x:(-(x[1]-x[0]),x[0],x[2])):
        span = set(range(start,end))
        if not span & used:
            used |= span
            selected.append(dict(start=start,end=end,term=term))
    return sorted(selected,key=lambda x:(x['start'],x['end'],x['term']))


def lexical_statement_tone(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError('Nonempty original statement text required')
    dovish, hawkish, details = 0, 0, []
    for part in re.split(r'[.,!?;:\n]+', _normalize(text)):
        tokens = _tokens(part)
        if not tokens:
            continue
        matches = {name:_matches(tokens,name) for name in PANELS}
        n = {name:len(values) for name,values in matches.items()}
        dove = n['A1']*n['A2'] + n['B1']*n['B2']
        hawk = n['A1']*n['B2'] + n['B1']*n['A2']
        if n['C']:
            dove,hawk = hawk,dove
        dovish += dove
        hawkish += hawk
        details.append(dict(part=part.strip(),tokens=tokens,matches=matches,
                            negated=bool(n['C']),dovish=dove,hawkish=hawk))
    total = dovish+hawkish
    return dict(dovish=dovish,hawkish=hawkish,pair_count=total,
        tone=float(Fraction(dovish-hawkish,total)) if total else np.nan,
        status='known' if total else 'unknown_no_dictionary_pairs',parts=details)


def released_statement_tones(documents):
    needed = {'event_id','text','published_at','available_at','source_url','content_sha256'}
    if (not isinstance(documents,pd.DataFrame) or documents.empty or not needed <= set(documents)
            or documents.event_id.duplicated().any()):
        raise ValueError('Unique sourced statement documents required')
    frame = documents.copy()
    for field in ['published_at','available_at']:
        frame[field] = _utc(frame[field],field)
    if ((frame.available_at < frame.published_at).any() or not frame.available_at.is_monotonic_increasing
            or frame.available_at.duplicated().any()):
        raise ValueError('Strictly ordered publication/availability required')
    rows,proofs = [],{}
    for row in frame.to_dict('records'):
        if (not isinstance(row['content_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',row['content_sha256'])
                or not isinstance(row['source_url'],str) or not row['source_url'].startswith('https://www.federalreserve.gov/')):
            raise ValueError('Original Fed source URL and SHA required')
        result = lexical_statement_tone(row['text'])
        proofs[row['event_id']] = result.pop('parts')
        rows.append({**{k:row[k] for k in needed if k!='text'},**result})
    return dict(events=pd.DataFrame(rows),proofs=proofs)


def monthly_tone_shift_states(documents,decisions,*,max_age_days=90):
    if (not isinstance(decisions,pd.DatetimeIndex) or decisions.empty or decisions.tz is not None
            or not decisions.is_unique or not decisions.is_monotonic_increasing
            or not decisions.equals(decisions.normalize()) or isinstance(max_age_days,bool)
            or not isinstance(max_age_days,int) or max_age_days<1):
        raise ValueError('Explicit month-end decisions and positive age bound required')
    events = released_statement_tones(documents)['events']
    first,last = decisions[0].to_period('M').start_time,decisions[-1].to_period('M').end_time.normalize()
    cal = xcals.get_calendar('XNYS',start=first-pd.Timedelta(days=7),end=last+pd.Timedelta(days=7))
    sessions = cal.sessions_in_range(first,last)
    ends = pd.Series(sessions,index=sessions).groupby(sessions.to_period('M')).max()
    if not decisions.isin(pd.DatetimeIndex(ends)).all():
        raise ValueError('Actual XNYS month-end sessions required')
    rows = []
    for decision in decisions:
        clock = cal.session_close(decision)
        known = events[(events.available_at<=clock)&(events.published_at<=clock)]
        out = dict(decision=decision,decision_at=clock,event_id=None,previous_event_id=None,
            tone=np.nan,previous_tone=np.nan,shift=np.nan,state_known=False,risk_high=None,
            status='unknown_no_statement')
        if len(known):
            latest = known.iloc[-1]
            out.update(event_id=latest.event_id,tone=latest.tone)
            if (clock-latest.published_at)>pd.Timedelta(days=max_age_days):
                out['status']='unknown_stale_latest_statement'
            elif len(known)<2:
                out['status']='unknown_no_previous_statement'
            else:
                previous = known.iloc[-2]
                out.update(previous_event_id=previous.event_id,previous_tone=previous.tone)
                if latest.status!='known' or previous.status!='known':
                    out['status']='unknown_latest_or_immediate_previous_pairs'
                else:
                    current = Fraction(int(latest.dovish)-int(latest.hawkish),int(latest.pair_count))
                    prior = Fraction(int(previous.dovish)-int(previous.hawkish),int(previous.pair_count))
                    difference = current-prior
                    out.update(shift=float(difference),state_known=True,risk_high=bool(difference<0),status='known')
        rows.append(out)
    result = pd.DataFrame(rows)
    result['risk_high'] = result['risk_high'].astype('boolean')
    return result
