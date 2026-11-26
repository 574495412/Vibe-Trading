import numpy as np
import pandas as pd
import pytest

from backtest.loaders.chart_image_inputs import render_chart_20


def fixture():
    index=pd.date_range('2023-01-02',periods=39,freq='B')
    frame=pd.DataFrame(dict(open=2.,high=3.,low=1.,close=2.,volume=100.),index=index)
    return frame,index,pd.Series(False,index=index)


def test_scalar_flat_ohlc_coordinates_and_volume_section():
    frame,index,events=fixture();out=render_chart_20(frame,index,events);image=out['image']
    assert image.shape==(64,60) and image.dtype==np.uint8
    assert image[25,0]==image[25,2]==255 and (image[:51,1]==255).all()
    assert not image[51].any() and (image[52:,1]==255).all() and not image[52:,0].any()
    assert not out['author_encoder_bitwise_certified']


def test_common_price_and_volume_scaling_preserve_geometry():
    frame,index,events=fixture();frame['close']=np.linspace(1.8,2.2,39)
    a=render_chart_20(frame,index,events)['image'];changed=frame.copy();changed.iloc[:,:4]*=10;changed.volume*=7
    np.testing.assert_array_equal(a,render_chart_20(changed,index,events)['image'])


@pytest.mark.parametrize('kind',['missing','event','zero_volume','ohlc'])
def test_unknown_windows_are_not_zero_images_or_filled(kind):
    frame,index,events=fixture()
    if kind=='missing':frame.iloc[0,0]=np.nan
    if kind=='event':events.iloc[0]=True
    if kind=='zero_volume':frame.volume=0.
    if kind=='ohlc':frame.iloc[-1,0]=4.
    out=render_chart_20(frame,index,events)
    assert out['image'] is None and out['reason']


def test_calendar_holes_and_unknown_event_status_fail():
    frame,index,events=fixture()
    with pytest.raises(ValueError,match='alignment'):render_chart_20(frame.iloc[1:],index,events)
    events=events.astype(object);events.iloc[0]=None
    with pytest.raises(ValueError,match='mask'):render_chart_20(frame,index,events)
