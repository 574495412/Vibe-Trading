"""Independent archive/decimal decision audit; does not call native state code."""
from datetime import datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo
import csv
import zipfile

import pandas as pd
import exchange_calendars as xcals

from common import HERE, read, save, sha


def main():
    receipt=read(HERE/'download_receipt_v2.json');assert sha(receipt['path'])==receipt['sha256']
    plan=read(HERE/'download_plan.json');vintages=plan['vintage_dates'].split()
    with zipfile.ZipFile(receipt['path']) as z:
        rows=list(csv.DictReader(StringIO(z.read('vintages_starting_'+vintages[0]+'.csv').decode('utf-8-sig'))))
    raw={r['observation_date']:r for r in rows};assert len(raw)==len(rows)==55
    snapshots=pd.read_csv(HERE/'runtime/inputs_recent/sahm_snapshots.csv',index_col=0,float_precision='round_trip')
    checked=0
    for source in rows:
        for vintage in vintages:
            value=source['SAHMREALTIME_'+vintage.replace('-','')]
            actual=snapshots.loc[source['observation_date'],vintage]
            if value in ('','.'):
                assert pd.isna(actual)
            else:
                assert actual==float(Decimal(value))
                assert source['observation_date']<=vintage
            checked+=1
    states=pd.read_csv(HERE/'runtime/inputs_recent/sahm_states.csv',dtype=str,keep_default_na=False)
    calendar=xcals.get_calendar('XNYS',start='2023-03-01',end='2026-09-30')
    proofs=[]
    original=read(HERE.parent/'financial_factor_expansion_20261105_v1/formation/decisions.json')
    for record in states.to_dict('records'):
        day=pd.Timestamp(record['decision']);vintage=(day-pd.Timedelta(days=1)).strftime('%Y-%m-%d')
        ref=(day.to_period('M')-1).strftime('%Y-%m')
        assert record['vintage_date']==vintage and record['reference_period']==ref
        cutoff=pd.Timestamp(calendar.schedule.loc[day,'close'])
        available=pd.Timestamp(datetime.combine(day.date(),time(1),ZoneInfo('America/Chicago')))
        assert pd.Timestamp(record['decision_at'])==cutoff
        assert pd.Timestamp(record['available_at'])==available.tz_convert('UTC') and available<cutoff
        text=raw.get(ref+'-01',{}).get('SAHMREALTIME_'+vintage.replace('-',''),'')
        known=text not in ('','.')
        assert (record['state_known']=='True')==known
        risk=None
        if known:
            exact=Decimal(text);risk=exact>=Decimal('0.50')
            assert Decimal(record['sahm_value'])==exact
            assert (record['risk_high']=='True')==risk
        else:
            assert record['sahm_value']==record['risk_high']==''
        # The inherited original formation clock is +5minutes. Both are later
        # than the same exact archive's modeled availability; no input changes.
        prior=pd.Timestamp(original[record['decision']]['asof'])
        assert prior-cutoff==pd.Timedelta(minutes=5) and available<cutoff<prior
        proofs.append(dict(decision=record['decision'],vintage_date=vintage,
            reference_period=ref,raw_published_value=text or None,state_known=known,risk_high=risk,
            actual_close=cutoff.isoformat(),original_clock=prior.isoformat(),
            vintage_information_set_equal_across_five_minutes=True))
    summary=read(HERE/'screen_summary.json')
    assert sum(r['state_known']for r in proofs)==summary['known_states']==40
    assert sum(r['risk_high']is True for r in proofs)==summary['hot_states']==3
    save(HERE/'independent_source_verification.json',dict(
        source_sha256=receipt['sha256'],archive_decimal_cells_checked=checked,
        independent_monthly_states_checked=len(proofs),decisions=proofs,
        native_loader_or_state_functions_called=0,original_clock_disclosure_preserved=True,
        published_indicator_not_U3_reconstruction=True,goal_complete=False))
    print('INDEPENDENT',checked,'archive cells;',len(proofs),'states;40known/3alarm/2unknown')


if __name__=='__main__':main()
