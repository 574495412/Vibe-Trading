"""Independent arithmetic for a pinned VCP source's completed-close inputs.

Source reference phuazz/vcp-screener9acb048,not imported here. No account or
order simulation. Unknown windows are admitted by the caller,not filled here.
"""
import math
import numpy as np


def vcp_pattern(high,low,close,volume):
    """Source130bar ZigZag/contraction/volume rules,known at window end only."""
    h,l,c,v=[np.asarray(a,dtype=float) for a in [high,low,close,volume]]
    if (any(a.shape!=(130,) for a in [h,l,c,v]) or not all(np.isfinite(a).all() for a in [h,l,c,v])
            or np.any(h<l) or np.any(l<=0) or np.any(c<=0) or np.any(v<0)):
        raise ValueError('Complete valid130bar VCP window required')
    points=[];direction=0;high_at=low_at=0;high_value=h[0];low_value=l[0]
    for t in range(1,130):
        if direction>=0:
            if h[t]>=high_value:high_value=h[t];high_at=t
            elif l[t]<=high_value*.95:
                points.append((high_at,float(high_value),'H'));direction=-1;low_at=t;low_value=l[t]
        else:
            if l[t]<=low_value:low_value=l[t];low_at=t
            elif h[t]>=low_value*1.05:
                points.append((low_at,float(low_value),'L'));direction=1;high_at=t;high_value=h[t]
    highs=[p for p in points if p[2]=='H']
    if highs:
        anchor=max(highs,key=lambda p:p[1])[0];points=[p for p in points if p[0]>=anchor]
    depths=[(a[1]-b[1])/a[1] for a,b in zip(points,points[1:]) if a[2]=='H' and b[2]=='L']
    final_range=float((h[-10:].max()-l[-10:].min())/h[-10:].max())
    dry=float(v[-10:].mean()/v.mean()) if v.mean()>0 else float('inf')
    accumulation=0
    for t in range(10,130):
        if c[t]<=c[t-1]:continue
        # Preserve the source's base-start wrap convention: all values are
        # within the already completed window;do not backdate this feature.
        downs=[v[j] for j in range(t-10,t) if c[j]<c[j-1]]
        pocket=bool(downs) and v[t]>max(downs)
        rally=t>=49 and v[t]>1.5*v[t-49:t+1].mean()
        if pocket or rally:accumulation+=1
    last_high=next((p for p in reversed(points) if p[2]=='H'),None)
    last_low=next((p for p in reversed(points) if p[2]=='L'),None)
    valid=(2<=len(depths)<=6 and all(b<=a*1.10 for a,b in zip(depths,depths[1:]))
           and depths[0]<=.35 and depths[-1]<=.10 and final_range<=.10 and dry<=.8
           and accumulation>=1)
    return dict(valid=bool(valid),pivot=last_high[1] if last_high else np.nan,
                stop=last_low[1] if last_low else np.nan,tightness=final_range,
                dryness=dry,accumulations=accumulation,depths=depths)


def vcp_composite_order(candidates):
    """Source rank-sum over declared completed-bar values;stable ticker ties."""
    values=sorted(candidates,key=lambda x:x['symbol'])
    total=[0]*len(values)
    for field,descending in [('rs',True),('tightness',False),('dryness',False)]:
        ordered=sorted(range(len(values)),key=lambda i:values[i][field],reverse=descending)
        for rank,i in enumerate(ordered):total[i]+=rank
    return [values[i] for i in sorted(range(len(values)),key=lambda i:total[i])]


def vcp_daily_inputs(ohlc, price, volume, blocked, benchmark):
    """Completed daily source rules in causal split units; no execution state.

    Require252 consecutive valid observations since a gap/nonordinary event.
    Volume is nominal shares divided by the price-unit multiplier, preserving
    dollar volume. Pending pivots/stops stay in stable causal price units and
    are converted to current nominal prices only by the supported planner.
    """
    import pandas as pd
    from backtest.loaders.cboe_vix import _calendar
    _calendar(price.index)
    if price.empty or not price.columns.is_unique or set(ohlc) != {'open','high','low','close'}:
        raise ValueError('Four complete aligned OHLC axes required')
    if any(not frame.index.equals(price.index) or not frame.columns.equals(price.columns)
           for frame in [volume,blocked,*ohlc.values()]):
        raise ValueError('Exactly aligned VCP input axes required')
    if blocked.isna().any().any() or not all(pd.api.types.is_bool_dtype(t) for t in blocked.dtypes):
        raise ValueError('Explicit known nonordinary boundaries required')
    if not benchmark.index.equals(price.index):
        raise ValueError('Exactly aligned benchmark sessions required')
    valid = np.isfinite(price) & price.gt(0) & np.isfinite(volume) & volume.ge(0)
    for frame in ohlc.values():
        valid &= np.isfinite(frame) & frame.gt(0)
    tolerance=ohlc['high']*1e-10
    valid &= ohlc['high'].ge(ohlc['low'])
    for key in ['open','close']:
        valid &= ohlc[key].le(ohlc['high']+tolerance) & ohlc[key].ge(ohlc['low']-tolerance)
    close=price.where(valid);ratio=close/ohlc['close']
    high=ohlc['high']*ratio;low=ohlc['low']*ratio;shares=volume/ratio
    count=np.zeros(price.shape[1],dtype=int);support=np.zeros(price.shape,dtype=int)
    for i in range(len(price)):
        count=np.where(valid.iloc[i],np.where(blocked.iloc[i],1,count+1),0)
        support[i]=count
    known=pd.DataFrame(support>=252,index=price.index,columns=price.columns)
    b=benchmark.where(np.isfinite(benchmark)&benchmark.gt(0))
    b_known=b.rolling(200,min_periods=200).count().eq(200)
    regime=(b.gt(b.rolling(200,min_periods=200).mean())&b_known)
    ma50=close.rolling(50,min_periods=50).mean()
    ma150=close.rolling(150,min_periods=150).mean()
    ma200=close.rolling(200,min_periods=200).mean()
    rs=(close/close.shift(126)-1).sub(b/b.shift(126)-1,axis=0).where(known)
    percentile=rs.rank(axis=1,pct=True)*100
    top=close.rolling(252,min_periods=252).max();bottom=close.rolling(252,min_periods=252).min()
    adv=(close*shares).rolling(50,min_periods=50).mean()
    base=(known&close.gt(ma150)&close.gt(ma200)&ma150.gt(ma200)&ma200.gt(ma200.shift(20))
          &ma50.gt(ma150)&close.gt(ma50)&(close/bottom-1).ge(.30)&(top/close-1).le(.25)
          &adv.ge(20_000_000)&percentile.ge(70))
    setup=pd.DataFrame(False,index=price.index,columns=price.columns)
    terms={key:pd.DataFrame(np.nan,index=price.index,columns=price.columns)
           for key in ['pivot','stop','tight','dry']}
    arrays=[frame.to_numpy() for frame in [high,low,close,shares]]
    # Detection can only arm in an allowed completed market regime.
    for i,j in np.argwhere(base.mul(regime,axis=0).to_numpy()):
        pattern=vcp_pattern(*(a[i-129:i+1,j] for a in arrays))
        current=close.iat[i,j]
        if (pattern['valid'] and pattern['pivot']>current
                and pattern['pivot']<=current*1.15 and 0<pattern['stop']<pattern['pivot']):
            setup.iat[i,j]=True
            for field,key in [('pivot','pivot'),('stop','stop'),('tight','tightness'),('dry','dryness')]:
                terms[field].iat[i,j]=pattern[key]
    reg=pd.DataFrame(np.broadcast_to(regime.to_numpy()[:,None],price.shape),index=price.index,columns=price.columns)
    return dict(known=known,setup=setup,**terms,rs=rs,volume=shares,
                avgvol=shares.rolling(50,min_periods=50).mean(),regime=reg,
                ma200=ma200/ratio,unit_scale=ratio)
