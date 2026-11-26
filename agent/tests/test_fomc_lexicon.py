import numpy as np
import pandas as pd
import pytest

from backtest.loaders.fomc_lexicon import lexical_statement_tone, monthly_tone_shift_states


@pytest.mark.parametrize('text,dove,hawk',[
    ('inflation falls',1,0),('inflation rises',0,1),
    ('unemployment rises',1,0),('unemployment falls',0,1),
    ("inflation won't rise",1,0),('inflation will not fall',0,1),
    ('inflation expectations are anchored',1,0),
    ('prices declined and employment declined',4,0),
    ('prices declined,employment increased',1,1),
    ('appreciation declined',0,0),('inflation decreased;prices increased',1,1),
    ('inflation is not rising',0,1), # Bare not is absent from the literal sourcePanelC.
    ('growth is strong',1,0), # Literal source mapping,not an intuitive polarity repair.
    ('inflation decelerates',0,0), # Source spells this stem decelarat;no repair.
])
def test_frozen_source_panels_and_local_pair_contract(text,dove,hawk):
    result=lexical_statement_tone(text)
    assert result['dovish']==dove and result['hawkish']==hawk
    if dove+hawk:
        assert result['tone']==pytest.approx((dove-hawk)/(dove+hawk))
    else:
        assert np.isnan(result['tone']) and result['status']=='unknown_no_dictionary_pairs'


def docs():
    return pd.DataFrame([dict(event_id=str(i),text=text,
        published_at=stamp,available_at=(pd.Timestamp(stamp)+pd.Timedelta(hours=1)).isoformat(),
        source_url='https://www.federalreserve.gov/source'+str(i),content_sha256=str(i)*64)
        for i,(stamp,text) in enumerate([
            ('2024-01-10T19:00:00Z','inflation fell'),
            ('2024-02-14T19:00:00Z','inflation rose high'),
            ('2024-03-13T18:00:00Z','no matched nouns here')],1)])


def test_latest_unknown_does_not_resurrect_old_known_tone_and_future_prefix_exact():
    source=docs();dates=pd.to_datetime(['2024-02-29','2024-03-28'])
    result=monthly_tone_shift_states(source,dates)
    # rose is not a listed stem,high is;hawkish shift relative to firstdovish.
    assert bool(result.iloc[0].state_known) and bool(result.iloc[0].risk_high)
    assert not bool(result.iloc[1].state_known) and result.iloc[1].event_id=='3'
    assert result.iloc[1].previous_event_id=='2'
    prefix=monthly_tone_shift_states(source.iloc[:2],dates[:1])
    pd.testing.assert_frame_equal(prefix,result.iloc[:1])
    changed=source.copy();changed.loc[2,'text']='inflation grows high'
    pd.testing.assert_frame_equal(prefix,monthly_tone_shift_states(changed,dates[:1]))


def test_source_clocks_age_and_actual_month_end_contract():
    source=docs()
    with pytest.raises(ValueError):monthly_tone_shift_states(source,pd.to_datetime(['2024-02-28']))
    with pytest.raises(ValueError):monthly_tone_shift_states(source.iloc[::-1],pd.to_datetime(['2024-02-29']))
    with pytest.raises(ValueError):monthly_tone_shift_states(source,pd.to_datetime(['2024-02-29']),max_age_days=True)
    assert monthly_tone_shift_states(source.iloc[:2],pd.to_datetime(['2024-06-28'])).iloc[0].status=='unknown_stale_latest_statement'
    for bad in ['',None,True]:
        with pytest.raises(ValueError):lexical_statement_tone(bad)
