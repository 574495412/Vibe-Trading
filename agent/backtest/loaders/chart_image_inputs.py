"""Explicit local raster contract for historical OHLCV chart-model inputs.

This implements the paper's economic representation with declared pixel
conventions, not certified bitwise equivalence to its unavailable encoder.
No account, labels, fitting or future prices are used here.
"""
import numpy as np
import pandas as pd


def _segment(image, x0, y0, x1, y1):
    """Integer Bresenham segment; endpoints are included, one-pixel line."""
    dx, sx = abs(x1-x0), 1 if x0<x1 else -1
    dy, sy = -abs(y1-y0), 1 if y0<y1 else -1
    error = dx+dy
    while True:
        image[y0,x0]=255
        if x0==x1 and y0==y1:
            break
        twice=2*error
        if twice>=dy: error+=dy; x0+=sx
        if twice<=dx: error+=dx; y0+=sy


def render_chart_20(frame, expected_sessions, nonordinary):
    """39 complete sessions supply20 plotted days and20-day moving averages.

    Price rows0..50, separator51, volume52..63; three columns/day. All visible
    prices including MA share min/max bounds; NumPy ties-to-even quantization.
    Windows crossing any supplied nonordinary event remain UNKNOWN. Nominal
    cash-dividend-excluded prices are deliberately not CRSP total-return data.
    """
    index=pd.DatetimeIndex(expected_sessions)
    if len(index)!=39 or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError("Exact39ordered complete exchange sessions required")
    if not frame.index.equals(index) or not nonordinary.index.equals(index):
        raise ValueError("Exact quote/event/calendar alignment required")
    if nonordinary.isna().any() or not pd.api.types.is_bool_dtype(nonordinary.dtype):
        raise ValueError("Explicit known nonordinary-event mask required")
    if nonordinary.any():
        return dict(image=None,reason="window_crosses_nonordinary_event")
    values=frame[["open","high","low","close","volume"]].to_numpy(dtype=float)
    if (not np.isfinite(values).all() or (values[:,:4]<=0).any() or (values[:,4]<0).any()):
        return dict(image=None,reason="incomplete_or_invalid_source_bars")
    op,hi,lo,cl,volume=(values[:,i] for i in range(5))
    if (lo>np.minimum(op,cl)).any() or (hi<np.maximum(op,cl)).any() or (hi<lo).any():
        return dict(image=None,reason="inconsistent_source_ohlc")
    # Common normalization changes no chart geometry. Excluding crossing
    # nonordinary windows avoids mixing split/transfer units in bars or volume.
    scale=cl[-20]
    plotted=values[-20:,:4]/scale
    means=np.array([cl[i-19:i+1].mean()/scale for i in range(19,39)])
    minimum=min(float(plotted.min()),float(means.min()))
    maximum=max(float(plotted.max()),float(means.max()))
    max_volume=float(volume[-20:].max())
    if maximum<=minimum or max_volume<=0:
        return dict(image=None,reason="degenerate_price_or_volume_range")
    coordinates=np.rint((maximum-plotted)/(maximum-minimum)*50).astype(int)
    ma=np.rint((maximum-means)/(maximum-minimum)*50).astype(int)
    heights=np.rint(volume[-20:]/max_volume*12).astype(int)
    image=np.zeros((64,60),dtype=np.uint8)
    for day,(opening,high,low,closing) in enumerate(coordinates):
        x=day*3
        image[opening,x]=255
        image[high:low+1,x+1]=255
        image[closing,x+2]=255
        image[ma[day],x+1]=255
        if day:
            _segment(image,x-2,int(ma[day-1]),x+1,int(ma[day]))
        if heights[day]:image[64-heights[day]:64,x+1]=255
    assert not image[51].any()
    return dict(image=image,reason=None,source_bars=39,plotted_bars=20,
                price_rows=[0,50],volume_rows=[52,63],quantization="numpy_rint_ties_to_even",
                author_encoder_bitwise_certified=False)
