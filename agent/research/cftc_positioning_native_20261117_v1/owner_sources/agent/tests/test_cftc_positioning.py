"""Data/clock contracts; synthetic positions are not economic evidence."""
import hashlib
import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.cftc_positioning import (
    FIELDS,POSITION_FIELDS,SPECIAL_FIELDS,SPECIAL_URL,parse_legacy_cftc_archives,
    parse_cftc_special_publications,monthly_cftc_position_states,
)


def source_row(day='2024-05-14',**changes):
    row={FIELDS[k]:v for k,v in dict(market_name='E-MINI S&P 500 - CHICAGO MERCANTILE EXCHANGE',
        report_date=day,market_code='13874A',open_interest='1000',noncommercial_long='300',noncommercial_short='100').items()}
    row.update({FIELDS[k]:v for k,v in changes.items()})
    return row


def receipt(tmp_path,rows,year=2024,member='annual.txt'):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED)as archive:
        archive.writestr(member,pd.DataFrame(rows).to_csv(index=False))
    body=stream.getvalue();p=tmp_path/f'{year}.zip';p.write_bytes(body)
    return dict(year=year,url=f'https://www.cftc.gov/files/dea/history/deacot{year}.zip',
        status=200,complete=True,path=str(p),sha256=hashlib.sha256(body).hexdigest())


def special(table_rows='',prose=''):
    body=('<html><table><tr><th>COT Report Date</th><th>Original Publish Date</th>'
        '<th>New Publish Date</th></tr>'+table_rows+'</table>'+prose+'</html>').encode()
    return parse_cftc_special_publications(body,SPECIAL_URL,hashlib.sha256(body).hexdigest())


def positions(rows):
    base=dict(market_name='E-MINI S&P 500',market_code='13874A',open_interest=1000,
        noncommercial_long=300,noncommercial_short=100,noncommercial_net=200,
        source_status='known',source_url='https://www.cftc.gov/example',content_sha256='a'*64)
    return pd.DataFrame([{**base,**r}for r in rows],columns=POSITION_FIELDS)


def states(rows,decisions=('2024-05-31',),publication=None):
    return monthly_cftc_position_states(positions(rows),
        pd.DataFrame(columns=SPECIAL_FIELDS)if publication is None else publication,pd.to_datetime(decisions))


def test_exact_legacy_contract_units_net_and_future_numeric_exclusion(tmp_path):
    records=[source_row(),source_row('2024-05-21',market_code='13874+',noncommercial_long='900'),
        source_row('2024-06-04',noncommercial_long='corrupt future')]
    r=receipt(tmp_path,records)
    out=parse_legacy_cftc_archives([r],end_date='2024-05-31')
    assert len(out)==1 and out.iloc[0].noncommercial_net==200 and out.iloc[0].source_status=='known'
    assert out.iloc[0].market_code=='13874A'and out.iloc[0].content_sha256==r['sha256']


@pytest.mark.parametrize('field,value',[
    ('noncommercial_long',''),('noncommercial_short','-1'),('noncommercial_long','1.5'),
    ('noncommercial_long','nan'),('noncommercial_long','1001'),('open_interest','0'),
    ('market_name','OTHER CONTRACT'),
])
def test_invalid_positions_stay_unknown_not_dropped(tmp_path,field,value):
    out=parse_legacy_cftc_archives([receipt(tmp_path,[source_row(**{field:value})])],end_date='2024-05-31')
    assert len(out)==1 and pd.isna(out.iloc[0].noncommercial_net)
    assert out.iloc[0].source_status.startswith('unknown_')


def test_archive_hash_report_identity_duplicates_and_schema(tmp_path):
    r=receipt(tmp_path,[source_row()])
    with pytest.raises(ValueError):parse_legacy_cftc_archives([{**r,'sha256':'f'*64}],end_date='2024-05-31')
    with pytest.raises(ValueError):parse_legacy_cftc_archives([{**r,'url':r['url'].replace('deacot','deahistfo')}],end_date='2024-05-31')
    r=receipt(tmp_path,[source_row(),source_row()])
    with pytest.raises(ValueError):parse_legacy_cftc_archives([r],end_date='2024-05-31')
    r=receipt(tmp_path,[source_row()],member='../annual.txt')
    with pytest.raises(ValueError):parse_legacy_cftc_archives([r],end_date='2024-05-31')


def test_2025_schedule_versions_use_maximum_not_earliest_and_2023_actual_binding():
    r='<tr><td>11/10/2025</td><td>11/14/2025</td><td>{}</td></tr>'
    out=special(r.format('12/10/2025')+r.format('12/12/2025'),
        '<p>March 21, 2023: Today staff is issuing the report that was originally scheduled to be published on March 17, 2023.</p>')
    assert len(out)==2
    bydate=out.set_index('report_date')
    assert bydate.loc[pd.Timestamp('2025-11-10'),'publication_date_bound']==pd.Timestamp('2025-12-12')
    assert bydate.loc[pd.Timestamp('2023-03-14'),'publication_date_bound']==pd.Timestamp('2023-03-21')


def test_month_end_earlyclose_and_conservative_same_day_bound_excludes_report():
    result=states([dict(report_date='2024-05-14',noncommercial_net=-100),
        dict(report_date='2024-05-21',noncommercial_net=300)])
    # May21 +10days at16:30NY is after May31's16:00close.
    row=result.iloc[0]
    assert row.report_date==pd.Timestamp('2024-05-14')and row.risk_high and row.state_known
    assert row.decision_at==pd.Timestamp('2024-05-31T20:00:00Z')
    early=states([dict(report_date='2023-11-07')],('2023-11-30',)).iloc[0]
    assert early.status=='unknown_stale_report'
    with pytest.raises(ValueError):states([dict(report_date='2024-05-14')],('2024-05-30',))


def test_latest_missing_or_zero_net_never_falls_back_to_older_direction():
    for source in [dict(noncommercial_net=np.nan,source_status='unknown_source_identity_or_position_counts'),dict(noncommercial_net=0)]:
        row=states([dict(report_date='2024-05-07',noncommercial_net=-9),dict(report_date='2024-05-14',**source)]).iloc[0]
        assert not row.state_known and row.report_date==pd.Timestamp('2024-05-14')
        assert row.status in {'unknown_latest_source_position','neutral_zero_noncommercial_net'}


def test_shutdown_delays_and_missing_exception_binding_are_unknown():
    frame=special('<tr><td>10/14/2025</td><td>10/17/2025</td><td>11/25/2025</td></tr>')
    rows=[dict(report_date='2025-10-14',noncommercial_net=-20)]
    out=states(rows,('2025-10-31','2025-11-28'),frame)
    assert not out.state_known.any()
    assert out.status.tolist()==['unknown_no_published_report','unknown_stale_report']
    unknown=states(rows,('2025-10-31',)).iloc[0]
    assert unknown.status=='unknown_missing_exceptional_publication_bound'


def test_actual_future_mutation_and_prefix_equivalence():
    rows=[dict(report_date='2024-05-14',noncommercial_net=-20),dict(report_date='2024-06-11',noncommercial_net=20)]
    original=states(rows,('2024-05-31','2024-06-28'))
    changed=states([rows[0],{**rows[1],'noncommercial_net':-99999}],('2024-05-31',))
    short=states(rows[:1])
    pd.testing.assert_frame_equal(original.iloc[:1],changed,check_exact=True)
    pd.testing.assert_frame_equal(original.iloc[:1],short,check_exact=True)
