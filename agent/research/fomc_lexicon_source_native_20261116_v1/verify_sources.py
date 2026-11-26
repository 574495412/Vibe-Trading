"""Independent regex dictionary/count/state audit;never invokes native lexicon."""
from fractions import Fraction
import json
from pathlib import Path
import re
import unicodedata

import numpy as np
import pandas as pd
import exchange_calendars as xcals

from common import HERE,read,save,sha


def classify(text,panels):
    normalized=unicodedata.normalize('NFKC',text).lower().replace('\u2019',"'").replace('\u2018',"'")
    normalized=normalized.translate(str.maketrans({c:' 'for c in '-\u2010\u2011\u2012\u2013\u2014\u2212'}))
    totals=[0,0];details=[]
    for part in re.split('[.,!?;:\n]+',normalized):
        words=re.findall(r"[a-z]+(?:'[a-z]+)?",part)
        if not words:continue
        joined=' '.join(words);counts={}
        for name,terms in panels.items():
            found=[]
            for term in terms:
                pieces=re.findall(r"[a-z]+(?:'[a-z]+)?",term.replace('-',' '))
                suffix=''if name=='C'else"[a-z']*"
                pattern=r"(?<![a-z'])"+r' '.join(re.escape(w)+suffix for w in pieces)+r"(?![a-z'])"
                # Lookahead enumerates overlapping candidate occurrences.
                for m in re.finditer('(?=('+pattern+'))',joined):
                    found.append((m.start(1),m.end(1),len(pieces),term))
            occupied=set();selected=[]
            for start,end,width,term in sorted(found,key=lambda x:(-x[2],x[0],x[3])):
                chars=set(range(start,end))
                if not occupied&chars:
                    occupied|=chars;selected.append(term)
            counts[name]=len(selected)
        dove=counts['A1']*counts['A2']+counts['B1']*counts['B2']
        hawk=counts['A1']*counts['B2']+counts['B1']*counts['A2']
        if counts['C']:dove,hawk=hawk,dove
        totals[0]+=dove;totals[1]+=hawk
        details.append(dict(dovish=dove,hawkish=hawk,counts=counts))
    return totals,details


def main():
    protocol=read(HERE/'protocol.json')
    panels={s.split(':',1)[0]:s.split(':',1)[1].split('|') for s in protocol['dictionary']}
    original=pd.read_csv(HERE.parent/'fomc_text_response_native_20261112_v1/runtime/inputs_recent/statement_events.csv')
    native=pd.read_csv(HERE/'runtime/inputs_recent/statement_tones.csv').set_index('event_id')
    proofs=read(HERE/'runtime/inputs_recent/pair_proofs.json')
    reference={};part_checks=0;pair_total=0
    for row in original.to_dict('records'):
        assert sha(row['source_path'])==row['content_sha256']
        totals,parts=classify(row['text'],panels);dove,hawk=totals
        observed=native.loc[row['event_id']]
        assert (dove,hawk,dove+hawk)==(observed.dovish,observed.hawkish,observed.pair_count)
        assert len(parts)==len(proofs[row['event_id']])
        for a,b in zip(parts,proofs[row['event_id']]):
            assert (a['dovish'],a['hawkish'])==(b['dovish'],b['hawkish'])
            assert a['counts']=={name:len(matches)for name,matches in b['matches'].items()}
            part_checks+=1
        ratio=Fraction(dove-hawk,dove+hawk)
        assert float(ratio)==observed.tone
        reference[row['event_id']]=ratio;pair_total+=dove+hawk
    states=pd.read_csv(HERE/'runtime/inputs_recent/tone_shift_states.csv')
    budgets=pd.read_csv(HERE/'runtime/inputs_recent/budget_schedule.csv',float_precision='round_trip')
    cal=xcals.get_calendar('XNYS',start='2023-03-01',end='2026-09-01')
    hot=0;checked=[]
    for state,budget in zip(states.to_dict('records'),budgets.to_dict('records'),strict=True):
        clock=cal.session_close(pd.Timestamp(state['decision']))
        assert clock==pd.Timestamp(state['decision_at'])
        eligible=original[(pd.to_datetime(original.available_at,utc=True)<=clock)&(pd.to_datetime(original.published_at,utc=True)<=clock)].sort_values('available_at')
        current,prior=eligible.iloc[-1],eligible.iloc[-2]
        assert state['event_id']==current.event_id and state['previous_event_id']==prior.event_id
        assert (clock-pd.Timestamp(current.published_at))<=pd.Timedelta(days=90)
        difference=reference[current.event_id]-reference[prior.event_id]
        assert abs(float(difference)-state['shift'])<1e-15
        high=bool(difference<0);assert state['risk_high']==high and state['state_known']
        hot+=high
        assert budget['tone_shift']==(.5 if high else 1.) and budget['full_control']==1.
        checked.append(dict(decision=state['decision'],event=current.event_id,previous=prior.event_id,
                            shift=float(difference),risk_high=high,budget=budget['tone_shift']))
    assert hot==9 and len(states)-hot==33
    originals=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path,digest in originals.items():assert sha(path)==digest
    save(HERE/'independent_source_verification.json',dict(statements=len(original),source_pairs=pair_total,
        parts_verified=part_checks,source_panel_sizes={k:len(v)for k,v in panels.items()},
        exact_rational_tones_verified=38,monthly_states_and_budgets_verified=42,
        original14financial_files_exact=True,independent_regex_not_native_classifier=True,
        decisions=checked,semantic_classifier_certified=False,goal_complete=False))
    print('VERIFIED',len(original),'statements',part_checks,'parts',pair_total,'pairs;42states')


if __name__=='__main__':main()
