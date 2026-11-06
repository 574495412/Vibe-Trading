"""Native SignalEngine: expanded sleeves, fixed mix and causal phase switch."""
import numpy as np
import pandas as pd
from src.quantlib.multi_asset_strategies import monthly_trend, asset_momentum, combine_pool
MODE = 'REV'
N = 10
BUDGET = 1.0


class SignalEngine:
    def generate(self, data_map):
        symbols=sorted(data_map)
        idx=pd.DatetimeIndex(sorted(set().union(*(f.index for f in data_map.values()))))
        anchor=max(data_map.values(), key=len)
        months=anchor.index[anchor.month_end.eq(1)]
        decisions=anchor.index[anchor.allocation_decision.eq(1)]
        empty=pd.DataFrame(0.,index=idx,columns=symbols)
        score=pd.DataFrame({s:f.score_rev.reindex(idx) for s,f in data_map.items()})
        chosen=score.rank(axis=1,ascending=False,method='first').le(N)
        chosen &= score.notna().sum(axis=1).ge(N).to_numpy()[:,None]
        sleeves={'REV':chosen.astype(float)*(BUDGET/N)}
        for name,field in [('ORIGINAL','old_original'),('INCUMBENT','old_incumbent')]:
            sleeves[name]=pd.DataFrame({s:f[field].reindex(idx).fillna(0) for s,f in data_map.items()})
        assets={int(f.asset_role.iloc[0]):s for s,f in data_map.items() if f.asset_role.iloc[0]>0}
        for name,role in [('GOLD',2),('BOND',3)]:
            s=assets[role]
            frame=empty.copy()
            frame[s]=monthly_trend(data_map[s].tri,months).reindex(idx).ffill().fillna(0)
            sleeves[name]=frame
        bench=assets[1]
        regime=monthly_trend(data_map[bench].tri,months).reindex(idx).ffill().fillna(0)
        if MODE in sleeves:
            result=sleeves[MODE]
        elif MODE in ['MOM','HIGH']:
            result=sleeves['ORIGINAL']
        elif MODE in ['QQQ','2800']:
            result=empty.copy();result[bench]=1.
        elif MODE in ['EQ3','TREND3','SWITCH3']:
            result=empty.copy()
            if MODE=='EQ3':
                for s in assets.values():result[s]=1/3
            elif MODE=='TREND3':
                result[bench]=regime/3
                result += (sleeves['GOLD']+sleeves['BOND'])/3
            else:
                result[bench]=regime
                result += (sleeves['GOLD']+sleeves['BOND']).mul((1-regime)/2,axis=0)
        elif MODE=='ACM':
            prices=pd.DataFrame({s:data_map[s].tri.reindex(idx) for s in assets.values()})
            a=asset_momentum(prices,months)
            result=empty.copy()
            for s in a:result[s]=a[s].reindex(idx).ffill().fillna(0)
        else:
            result=combine_pool(sleeves,regime,MODE)
        # All strategy targets, including inherited stock sleeves, change only
        # on the predeclared monthly decision calendar.
        result=result.reindex(decisions).reindex(idx).ffill().fillna(0)
        assert np.isfinite(result.to_numpy()).all() and result.ge(0).all().all()
        assert result.sum(axis=1).le(1+1e-9).all()
        return {s:result[s].reindex(f.index).fillna(0) for s,f in data_map.items()}
