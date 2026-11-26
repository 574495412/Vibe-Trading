import pytest
from epoch_inputs import splice_rows


def row(day,price,score=''):
    return dict(date=day,open=price,high=price,low=price,close=price,volume='100',score_monthly_full=score)


def merge(a,b,scores=None,symbol='A.US'):
    return splice_rows(a,b,cutover='2023-01-03',start='2022-12-29',end='2023-01-06',scores=scores or {},decisions={'2022-12-30'},symbol=symbol)


def test_price_ownership_and_later_decision_score_keep_distinct_clocks():
    a=[row('2022-12-29','90.00'),row('2022-12-30','100.00')]
    b=[row('2022-12-30','100.00000762939453','0.9'),row('2023-01-03','101.1234')]
    out=merge(a,b,{'2022-12-30':'0.9'})
    assert out[1]['close']=='100.00' and out[1]['score_monthly_full']=='0.9'
    assert out[2]['open']=='101.1234' and out[2]['score_monthly_full']==''
    assert a[1]['score_monthly_full']=='' # source untouched


def test_no_missing_price_bar_or_prelisting_history_is_created():
    out=merge(None,[row('2023-01-03','20')],{'2022-12-30':'0.8'})
    assert [r['date'] for r in out]==['2023-01-03'] and out[0]['score_monthly_full']==''
    out=merge([row('2022-12-29','10')],None,{'2022-12-30':'0.8'})
    assert [r['date'] for r in out]==['2022-12-29']


def test_existing_unknown_values_and_stock_benchmark_separation_are_preserved():
    a=[row('2022-12-30','nan')]
    assert merge(a,None,{'2022-12-30':''})[0]['close']=='nan'
    assert merge(a,None,symbol='SPY.US')[0]['score_monthly_benchmark']=='1'
    assert merge(a,None)[0]['score_monthly_benchmark']==''


def test_future_row_changes_cannot_revise_earlier_epoch_or_score():
    a=[row('2022-12-30','100')];b=[row('2023-01-03','101')]
    before=merge(a,b,{'2022-12-30':'0.7'});b[0]['close']='99999'
    after=merge(a,b,{'2022-12-30':'0.7'})
    assert before[0]==after[0]


def test_duplicate_or_unsorted_source_dates_are_rejected():
    with pytest.raises(ValueError,match='Unique'):
        merge([row('2022-12-30','10'),row('2022-12-30','11')],None)
    with pytest.raises(ValueError,match='chronological'):
        merge([row('2022-12-30','10'),row('2022-12-29','9')],None)
