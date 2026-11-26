"""Independent original source, actual close state and frozen gate readback."""
from pathlib import Path
import pandas as pd
import exchange_calendars as xcals
from common import HERE,read,save,sha


def main():
    protocol=read(HERE/'protocol.json');summary=read(HERE/'screen_summary.json')
    docs=read(HERE/'runtime/documents.json');classes=read(HERE/'runtime/classifications.json')
    states=pd.read_csv(HERE/'runtime/inputs_recent/policy_states.csv',dtype=str,keep_default_na=False)
    cal=xcals.get_calendar('XNYS',start='2023-03-01',end='2026-09-30')
    oldclock=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
    for doc in docs:
        assert sha(doc['source_path'])==doc['content_sha256']
        assert pd.Timestamp(doc['available_at'])>=pd.Timestamp(doc['published_at'])+pd.Timedelta(hours=1)
    counts=dict(hawkish=0,dovish=0,neutral=0,unknown=0);gap_sets=0
    for row in states.to_dict('records'):
        clock=cal.session_close(pd.Timestamp(row['decision']))
        assert pd.Timestamp(row['decision_at'])==clock
        def available(t):
            return [d for d in docs if pd.Timestamp(d['published_at'])<=t and pd.Timestamp(d['available_at'])<=t]
        known=available(clock)
        # The original formation convention is close+5m. Certify event-set
        # equality only for this data, not equality of the two clocks.
        original_clock=pd.Timestamp(oldclock[row['decision'][:10]]['asof'])
        assert original_clock==clock+pd.Timedelta(minutes=5)
        assert [d['event_id']for d in known]==[d['event_id']for d in available(original_clock)]
        gap_sets+=1
        latest=max(known,key=lambda d:pd.Timestamp(d['available_at']))
        assert row['event_id']==latest['event_id']
        assert clock-pd.Timestamp(latest['published_at'])<=pd.Timedelta(days=90)
        assert clock>=pd.Timestamp(protocol['model']['revision_at'])+pd.Timedelta(hours=1)
        scores=classes[latest['event_id']]['scores']
        stance=max(['hawkish','dovish','neutral'],key=scores.__getitem__)
        assert row['stance']==stance and row['state_known']=='True'
        counts[stance]+=1
    assert counts==dict(hawkish=38,dovish=0,neutral=4,unknown=0)
    gate=protocol['minimum_support']
    passed=len(states)-counts['unknown']>=gate['known_decisions_gte']and counts['hawkish']>=gate['hawkish_decisions_gte']and counts['dovish']>=gate['dovish_decisions_gte']
    assert passed==summary['support_gate_passed']==False
    baseline=read(HERE.parent/'vix_term_structure_native_20261115_v1/original_baseline_readback.json')['original14financial_files_exact']
    for path,digest in baseline.items():assert sha(path)==digest,path
    assert len(baseline)==14
    assert not(HERE/'runtime/accounts_v1').exists()
    save(HERE/'independent_state_verification.json',dict(original_source_bytes_checked=len(docs),
        actual_close_states_checked=len(states),counts=counts,support_gate_passed=passed,
        actual_close_vs_original_plus5m_admitted_event_sets_equal=gap_sets,original_clocks_read=True,
        original14financial_files_exact=baseline,new_accounts=0,new_benches=0))
    print('VERIFIED_STATES',len(states),counts,flush=True)


if __name__=='__main__':main()
