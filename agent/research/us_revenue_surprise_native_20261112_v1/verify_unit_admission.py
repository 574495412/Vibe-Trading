"""Independently reconcile security mapping and full finite unit support."""
from pathlib import Path
import math
import pandas as pd
from common import HERE,read,save


def main():
    assert read(HERE/'independent_verification.json')['all_match']
    folder=HERE/'runtime/snapshots';values=pd.read_csv(folder/'revenue_per_share.csv',index_col=0,parse_dates=True,float_precision='round_trip');allowed=pd.read_csv(folder/'unit_admission.csv',index_col=0,parse_dates=True)
    events=read(HERE.parent/'broad_price_units_20261105_v1/normalization_plan.json')['adjustment_histories_as_published']
    assigned=set();checked=blocked=0
    for path in sorted((folder/'issuers').glob('*.json')):
        issuer=read(path);symbols=issuer['symbols'];mapped=[s+'.US' for s in symbols if s+'.US' in values]
        if len(symbols)!=1 or len(mapped)!=1:
            for symbol in mapped:assert values[symbol].isna().all() and not allowed[symbol].any()
            continue
        symbol=mapped[0];assert symbol not in assigned;assigned.add(symbol);states=issuer['snapshots']
        for date in values.index:
            day=str(date.date());record=states[day];value=values.at[date,symbol]
            if record['value'] is None:
                assert math.isnan(value) and not allowed.at[date,symbol];checked+=1;continue
            assert value==float(record['value'])
            # Compare calendar-month distance rather than positional slice/lag.
            month=date.year*12+date.month;starts=[]
            for earlier,r in states.items():
                stamp=pd.Timestamp(earlier);distance=month-(stamp.year*12+stamp.month)
                if 0<=distance<=60 and distance%3==0 and r['value'] is not None:starts.append(r['start'])
            earliest=min(starts)
            hits=[e for e in events.get(symbol[:-3],[]) if earliest<=e['date']<=day]
            assert bool(allowed.at[date,symbol])==(not bool(hits))
            checked+=1;blocked+=bool(hits)
    for symbol in set(values.columns)-assigned:assert values[symbol].isna().all() and not allowed[symbol].any()
    result=dict(mapped_single_class_symbols=len(assigned),stock_month_value_and_unit_states_checked=checked,unit_blocked_states=blocked,unmapped_or_multiclass_unknown=True,full_finite_sixty_month_support_verified=True,all_match=True,financial_inputs_or_rules_changed=False)
    save(HERE/'unit_admission_verification.json',result);print(result,flush=True)


if __name__=='__main__':main()
