"""Source System2 features and explicit cash-equity policy;no account simulator."""
import math
import numpy as np
import pandas as pd
import exchange_calendars as xcals


def system2_inputs(ohlc,price,blocked,*,quote_profile='legacy_cent'):
    """Completed-bar channels and WilderN in already admitted causal split units."""
    if quote_profile not in ('legacy_cent','us_common_min_quote_reference'):
        raise ValueError('Explicit supported System2 quote profile required')
    if set(ohlc)!={'open','high','low','close'} or price.empty or not price.index.is_unique or not price.index.is_monotonic_increasing:
        raise ValueError('Ordered source OHLC calendar required')
    if any(not f.index.equals(price.index)or not f.columns.equals(price.columns)for f in [blocked,*ohlc.values()]):raise ValueError('Exact System2 input axes required')
    if blocked.isna().any().any()or not all(pd.api.types.is_bool_dtype(t)for t in blocked.dtypes):raise ValueError('Known nonordinary boundaries required')
    valid=np.isfinite(price)&price.gt(0)
    for f in ohlc.values():valid&=np.isfinite(f)&f.gt(0)
    high,low=ohlc['high'],ohlc['low'];valid&=high.ge(low)
    for k in ['open','close']:valid&=ohlc[k].ge(low-high*1e-10)&ohlc[k].le(high+high*1e-10)
    scale=(price/ohlc['close']).where(valid);high=high*scale;low=low*scale;close=price.where(valid)
    n=pd.DataFrame(np.nan,index=price.index,columns=price.columns);known=valid.copy()*False
    for j in range(price.shape[1]):
        run=0;seed=[];previous=None;value=None
        for i in range(len(price)):
            if not valid.iat[i,j]:run=0;seed=[];previous=None;value=None;continue
            if blocked.iat[i,j]:run=0;seed=[];previous=None;value=None
            run+=1;h,l,c=high.iat[i,j],low.iat[i,j],close.iat[i,j]
            if previous is not None:
                tr=max(h-l,abs(h-previous),abs(previous-l))
                if value is None:
                    seed.append(tr)
                    if len(seed)==20:value=math.fsum(seed)/20
                else:value=(19*value+tr)/20
            previous=c
            if value is not None:n.iat[i,j]=value
            known.iat[i,j]=run>=56 and value is not None and value>0
    upper=high.rolling(55,min_periods=55).max()/scale
    lower=low.rolling(20,min_periods=20).min()/scale
    entry=upper+.01;exit=lower-.01
    if quote_profile=='us_common_min_quote_reference':
        from backtest.loaders.us_quote_reference import USQuoteReference
        for i,day in enumerate(price.index):
            grid=USQuoteReference(day.date())
            for j in range(price.shape[1]):
                entry.iat[i,j]=grid.boundary(float(upper.iat[i,j]),'above')
                exit.iat[i,j]=grid.boundary(float(lower.iat[i,j]),'below')
    strength=close/close.shift(55)-1
    nominal_n=n/scale
    # Each row plans the next session. Only the completed preceding ISO week
    # determines the N sheet used for that next session.
    week_n=nominal_n*np.nan;held=np.full(price.shape[1],np.nan);held_scale=np.full(price.shape[1],np.nan)
    calendar=xcals.get_calendar('XNYS',start=price.index[0]-pd.Timedelta(days=10),end=price.index[-1]+pd.Timedelta(days=20))
    for i,day in enumerate(price.index):
        next_day=calendar.date_to_session(day+pd.Timedelta(days=1),direction='next')
        if day.isocalendar()[:2]!=next_day.isocalendar()[:2]:
            held=nominal_n.iloc[i].where(known.iloc[i]).to_numpy(copy=True);held_scale=scale.iloc[i].to_numpy(copy=True)
        # Preserve sheet in causal units through a split within the week.
        week_n.iloc[i]=held*held_scale/scale.iloc[i].to_numpy()
    return dict(known=known,N=nominal_n,weekly_N=week_n.where(known),entry=entry.where(known),exit=exit.where(known),strength=strength.where(known),scale=scale)


class TurtleSystem2Policy:
    """Prior-close plans only;actual funded state comes from the native owner."""
    def __init__(self):
        self.reference=None;self.notional=None;self.trigger=None;self.year=None
        self.week=None;self.sheet={};self.last_timestamp=None

    def _notional(self,equity,year):
        if not math.isfinite(equity)or equity<=0:raise ValueError('Finite positive native equity required')
        if self.reference is None or year!=self.year:
            self.reference=equity;self.notional=equity;self.trigger=.9*equity;self.year=year
        if equity>=self.reference:
            self.notional=self.reference;self.trigger=.9*self.reference
        elif equity<=.5*self.reference:
            self.notional=0.;self.trigger=.5*self.reference
        else:
            while self.notional>0 and equity<=self.trigger:
                self.notional*=.8;self.trigger-=.1*self.notional

    def plan(self,bars,state,timestamp,next_session):
        if self.last_timestamp is not None and timestamp<=self.last_timestamp:raise ValueError('Ordered unique source planning clocks required')
        self.last_timestamp=timestamp;old=self.notional;self._notional(float(state['equity']),next_session.year)
        week=next_session.isocalendar()[:2]
        # The sheet N is fixed within a week in causal units. Re-express shares
        # in today's nominal units after a split;do not freeze old share counts.
        self.sheet={s:math.floor(.01*self.notional/b['turtle_weekly_N'])for s,b in bars.items()if b.get('turtle_known')==1 and math.isfinite(b.get('turtle_weekly_N',math.nan))and b['turtle_weekly_N']>0}
        self.week=week
        orders=[];candidates=[];day=str(timestamp.date())
        for symbol,pos in sorted(state['positions'].items()):
            b=bars.get(symbol)
            if b is None or b.get('turtle_known')!=1 or not math.isfinite(b.get('turtle_exit',math.nan))or b['turtle_exit']<=0:raise ValueError('UNKNOWN_TURTLE_HELD_SOURCE_INPUT')
            orders.append(dict(id=day+':'+symbol+':exit',kind='unit_exit',symbol=symbol,campaign_id=pos['campaign']['id'],mode='stop',price=float(b['turtle_exit'])))
        for symbol,b in bars.items():
            if b.get('turtle_known')!=1 or self.sheet.get(symbol,0)<1:continue
            n=b.get('turtle_weekly_N',math.nan);strength=b.get('turtle_strength',math.nan)
            if not math.isfinite(n)or n<=0 or not math.isfinite(strength):continue
            held=state['positions'].get(symbol)
            price=held['campaign']['last_fill']+.5*n if held else b.get('turtle_entry',math.nan)
            if not math.isfinite(price)or price<=2*n:continue
            order=dict(id=day+':'+symbol+':ladder',kind='unit_ladder',symbol=symbol,quantity=self.sheet[symbol],price=float(price),step_distance=.5*n,protective_distance=2*n,stop_raise_distance=.5*n,max_units=4,unit_ceiling_mode='live',intraday_ordering='adds_then_stops',metadata=dict(weekly_N=float(n),notional=self.notional,decision=day))
            if held:order['campaign_id']=held['campaign']['id']
            candidates.append((float(strength),symbol,order))
        orders.extend(x[2]for x in sorted(candidates,key=lambda x:(-x[0],x[1])))
        return orders
