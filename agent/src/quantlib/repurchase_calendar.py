"""Source-inspired three-local-calendar-day policy for native cash day orders.

No fills,NAV,cash settlement or account simulation is computed here.
"""
import math
import pandas as pd


def notice_deadline(observed_at):
    stamp=pd.Timestamp(observed_at)
    if stamp.tzinfo is None:raise ValueError('Timezone-aware notification close required')
    return (stamp.tz_convert('America/New_York')+pd.DateOffset(days=3)).tz_convert('UTC')


class RepurchaseCalendarPolicy:
    def __init__(self,context):
        if context.get('counterfactual_review_clock')is not True:
            raise ValueError('Research policy requires explicit counterfactual review clocks')
        if context.get('unplaced_uncertainty'):
            raise ValueError('UNKNOWN_REPURCHASE_SOURCE_CLOCK:unplaced original source updates prevent full chronology')
        self.context=context;self.last_notice={};self.seen=set()

    def plan(self,bars,state,timestamp):
        day=str(timestamp.date());close=pd.Timestamp(self.context['decision_closes'][day])
        uncertain={r['symbol']for r in self.context['uncertainty'].get(day,[])}
        positions=state['positions']
        affected=sorted(set(positions)&uncertain)
        if affected:raise ValueError('UNKNOWN_REPURCHASE_SOURCE_DURING_HOLD:'+','.join(affected)+':'+day)
        fresh=[]
        for event in self.context['notices'].get(day,[]):
            key=event['notification_id'];symbol=event['symbol']
            if pd.Timestamp(event['available_at'])>close:
                raise ValueError('Future notification cannot precede its source availability')
            if key in self.seen:continue
            self.seen.add(key)
            if symbol in uncertain:continue
            self.last_notice[symbol]=close
            if symbol not in positions:fresh.append(event)
        orders=[]
        for symbol,pos in sorted(positions.items()):
            observed=self.last_notice.get(symbol)
            if observed is None:observed=pd.Timestamp(pos['campaign']['metadata']['notice_observed_at'])
            if close>=notice_deadline(observed):
                orders.append(dict(id='notice-exit:'+day+':'+symbol,kind='sell_open',symbol=symbol,quantity=int(pos['size']),campaign_id=pos['campaign']['id']))
        eligible=[]
        for event in fresh:
            symbol=event['symbol'];bar=bars.get(symbol,{})
            price=bar.get('close');volume=bar.get('volume')
            if (not isinstance(price,(int,float))or not math.isfinite(price)or price<5
                    or not isinstance(volume,(int,float))or not math.isfinite(volume)or volume<=0):continue
            eligible.append(event)
        budget=float(state['available_cash'])/max(1,len(eligible))
        for event in eligible:
            symbol=event['symbol'];quantity=int(budget/float(bars[symbol]['close']))
            if quantity<1:continue
            orders.append(dict(id='notice-entry:'+event['notification_id'],kind='buy_open',symbol=symbol,quantity=quantity,cash_budget=budget,
                metadata=dict(notice_id=event['notification_id'],notice_observed_at=close.isoformat(),source_available_at=event['available_at'],deadline_at=notice_deadline(close).isoformat())))
        return orders
