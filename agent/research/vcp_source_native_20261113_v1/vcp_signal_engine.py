"""Source VCP decisions after completed closes, executed by native day orders."""
import math
import pandas as pd
from backtest.loaders.vcp_inputs import vcp_composite_order


class SignalEngine:
    def __init__(self):
        self.pending={}

    def generate(self,data_map):
        return {s:pd.Series(0.,index=f.index) for s,f in data_map.items()}

    def plan_cash_day_orders(self,bars,state,timestamp):
        day=str(timestamp.date());orders=[];open_exits=0
        for symbol,pos in sorted(state['positions'].items()):
            meta=pos['campaign']['metadata'];stop=float(meta['stop'])
            bar=bars[symbol];ma=float(bar.get('vcp_ma200',float('nan')))
            kind='sell_open' if pos['held_bars']>=6 and math.isfinite(ma) and bar['close']<ma else 'sell_stop'
            order=dict(id=f'{day}:{symbol}:{kind}',symbol=symbol,kind=kind,
                       quantity=int(pos['size']),campaign_id=pos['campaign']['id'])
            if kind=='sell_stop':order['price']=stop
            else:open_exits+=1
            orders.append(order)
        triggered=[]
        for symbol in list(self.pending):
            p=self.pending[symbol];p['left']-=1
            b=bars.get(symbol)
            if symbol in state['positions'] or b is None or b.get('vcp_known')!=1:
                self.pending.pop(symbol,None);continue
            scale=float(b['vcp_unit_scale']);pivot=p['pivot_unit']/scale;stop=p['stop_unit']/scale
            if (b.get('vcp_regime')==1 and b['high']>=pivot and b['vcp_volume']>=1.5*b['vcp_avgvol']):
                triggered.append(dict(symbol=symbol,rs=float(b['vcp_rs']),tightness=p['tight'],dryness=p['dry'],
                                      pivot=pivot,stop=stop,setup_decision=p['setup_decision']))
                self.pending.pop(symbol,None)
            elif p['left']<=0:self.pending.pop(symbol,None)
        slots=max(0,8-len(state['positions'])+open_exits)
        scheduled=set()
        for x in vcp_composite_order(triggered)[:slots]:
            symbol=x['symbol'];stop=x['stop'];equity=float(state['equity'])
            if not math.isfinite(stop) or stop<=0:raise ValueError('Unknown source protective stop')
            quantity=math.floor(.25*equity/stop)
            if quantity<1:continue
            orders.append(dict(id=f'{day}:{symbol}:buy_open',symbol=symbol,kind='buy_open',quantity=int(quantity),
                               protective_stop=stop,cash_budget=.25*equity,risk_budget=.0075*equity,
                               metadata=dict(stop=stop,pivot=x['pivot'],setup_decision=x['setup_decision'],
                                             confirmation_decision=day),unit_price_fields=['stop','pivot']))
            scheduled.add(symbol)
        for symbol,b in sorted(bars.items()):
            if symbol in state['positions'] or symbol in self.pending or symbol in scheduled:
                continue
            if b.get('vcp_setup')==1 and b.get('vcp_regime')==1:
                self.pending[symbol]=dict(pivot_unit=float(b['vcp_pivot']),stop_unit=float(b['vcp_stop']),
                                          tight=float(b['vcp_tight']),dry=float(b['vcp_dry']),
                                          setup_decision=day,left=10)
        return orders
