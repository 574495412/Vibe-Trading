"""Independent source target checks from actual recorded fills/actions/cash.

No hypothetical fills, trading account or counterfactual return calculation.
"""
from collections import defaultdict
from fractions import Fraction
import json
import math

import pandas as pd
from baseline_target_audit import expected_panel as baseline_expected


def expected_panel(row,prepared,protocol,data,targets,artifacts):
    if row['policy'] in {'baseline','full'}:
        return baseline_expected(row,prepared,protocol,data,targets,artifacts)
    from common import HERE
    members=pd.read_csv(HERE/'runtime/inputs_full_history/source_symbols.csv').symbol.tolist()
    calendar=prepared['calendars']['daily'];decisions=dict(zip(calendar['executions'],calendar['decisions'],strict=True))
    fills=defaultdict(list);actions=defaultdict(list)
    for line in (artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    for a in json.loads((artifacts/'corporate_action_journal.json').read_text()):actions[a['processed_session']].append(a)
    cash={r['date']:r for r in json.loads((artifacts/'cash_account_journal.json').read_text())}
    held=defaultdict(float);pending={};records=[]
    expected=pd.DataFrame(float('nan'),index=targets.index,columns=targets.columns)
    for date in targets.index:
        day=str(date.date())
        for a in actions[day]:
            symbol=a['symbol'];q=held[symbol];assert abs(q-a['held_size'])<1e-7
            if a['kind']=='split':held[symbol]=q*a['ratio']-a.get('fractional_size',0)
            elif a['kind']=='merger':held[symbol]=0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract') or a.get('us_stock_distribution_cil_contract'):
                    exact=Fraction(int(q)*a['stock_ratio_numerator'],a['stock_ratio_denominator']);qty=exact.numerator//exact.denominator
                else:qty=q*a['ratio']
                held[a['child']]+=qty
                if qty>0:pending[a['child']]=dict(date=day,qty=qty)
        pre=[];ordinary=[]
        for f in fills[day]:
            symbol=f['symbol'];p=pending.get(symbol)
            delivered=f['reason']=='modeled_delivered_share_sale' or bool(p and p['date']<day and abs(f['signed_quantity']+p['qty'])<1e-7)
            if delivered:
                assert p and p['date']<day and abs(f['signed_quantity']+p['qty'])<1e-7
                held[symbol]+=f['signed_quantity'];del pending[symbol];pre.append(f)
            else:ordinary.append(f)
        if day in decisions:
            decision=decisions[day]
            trading=[f for f in ordinary if f['reason']!='end_of_backtest']
            before_cash=cash[day]['capital_including_claims']+sum(f['signed_quantity']*f['execution_price']+f['fee'] for f in trading)
            # Same-day equity sales remain unavailable under native settlement;
            # undo only post-selector purchase costs from available buying power.
            available=cash[day]['available_cash']+sum(f['signed_quantity']*f['execution_price']+f['fee'] for f in ordinary if f['signed_quantity']>0)
            actual={s:q for s,q in held.items() if q>1e-8}
            opens={s:float(data[s].at[date,'open']) for s in actual}
            assert all(math.isfinite(v) and v>0 for v in opens.values())
            nav=before_cash+sum(q*opens[s] for s,q in actual.items());assert nav>0
            feature={s:data[s].loc[decision] if pd.Timestamp(decision) in data[s].index else None for s in members}
            chosen={};survivors=[]
            for s,q in actual.items():
                protected=pending[s]['qty'] if s in pending else 0.
                if protected:assert pending[s]['date']==day and 0<protected<=q
                old=q-protected;f=feature.get(s)
                if old>1e-8 and f is None:raise AssertionError(('unknown source ownership',s,day))
                keep=old>1e-8 and pd.notna(f.connors_rsi2) and f.connors_rsi2<=65
                if keep:survivors.append(s)
                qty=protected+(old if keep else 0.)
                if qty:chosen[s]=qty*opens[s]/nav
            entrants=[]
            for s,f in feature.items():
                if s in actual or s in pending or f is None:continue
                if pd.isna(f.connors_entry_eligible) or not f.connors_entry_eligible or pd.isna(f.connors_above_ma200) or not f.connors_above_ma200:continue
                rsi=f.connors_rsi2
                if not math.isfinite(rsi):continue
                if row['policy']=='cumulative_rsi':allowed=math.isfinite(f.connors_previous_rsi2) and rsi+f.connors_previous_rsi2<35
                else:
                    allowed=rsi<30
                    if row['policy']=='vix_rsi':allowed=allowed and math.isfinite(f.connors_vix_rsi2) and f.connors_vix_rsi2>90 and f.connors_vix_open>f.connors_vix_previous_close
                if allowed:entrants.append(s)
            entrants.sort(key=lambda s:(feature[s].connors_rsi2,s));entrants=entrants[:10-len(survivors)]
            budget=max(0.,min(available/nav,1-sum(chosen.values())))
            if entrants and budget>0:chosen.update(dict.fromkeys(entrants,budget/len(entrants)))
            expected.loc[date]=0.
            for s,w in chosen.items():expected.at[date,s]=w
            records.append(dict(decision=decision,execution=day,held_before=sorted(actual),selected=sorted(chosen),retained_source=sorted(survivors),new_target_names=entrants,protected_child_lots={s:p['qty'] for s,p in pending.items()},open_nav=nav,available_cash_before_selection=available,gross_target=sum(chosen.values()),elective_replacements=0))
        for f in ordinary:held[f['symbol']]+=f['signed_quantity']
    assert len(records)==len(decisions)
    return expected.ffill().fillna(0.),records
