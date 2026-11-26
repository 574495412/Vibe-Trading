"""Independent allocation audit from native fills/actions and declared features.
No alternative account simulation or hypothetical fill/PnL calculation.
"""
from collections import defaultdict
from fractions import Fraction
import json,math
import pandas as pd
from baseline_target_audit import expected_panel as baseline_expected


def expected_panel(row,prepared,protocol,data,targets,artifacts):
    if row['policy'] in {'baseline','full_control'}:return baseline_expected(row,prepared,protocol,data,targets,artifacts)
    calendar=prepared['calendars']['weekly'];decisions=dict(zip(calendar['executions'],calendar['decisions'],strict=True))
    # Fixed membership is recovered from the prepared source feature columns;
    # auxiliary successor/benchmark quote symbols never become source members.
    from common import HERE
    members=list(pd.read_csv(HERE/'runtime/inputs_recent/source_scores.csv',nrows=0).columns[1:]);assert len(members)==495
    fills=defaultdict(list);actions=defaultdict(list)
    for line in (artifacts/'fills.jsonl').read_text().splitlines():
        f=json.loads(line);fills[f['timestamp'][:10]].append(f)
    for action in json.loads((artifacts/'corporate_action_journal.json').read_text()):actions[action['processed_session']].append(action)
    cash={r['date']:r for r in json.loads((artifacts/'cash_account_journal.json').read_text())};held=defaultdict(float);expected=pd.DataFrame(float('nan'),index=targets.index,columns=targets.columns);records=[]
    for date in targets.index:
        day=str(date.date())
        for a in actions[day]:
            symbol=a['symbol'];quantity=held[symbol];assert abs(quantity-a['held_size'])<1e-7
            if a['kind']=='split':held[symbol]=quantity*a['ratio']-a.get('fractional_size',0)
            elif a['kind']=='merger':held[symbol]=0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    q=Fraction(int(quantity)*a['stock_ratio_numerator'],a['stock_ratio_denominator']);held[a['child']]+=q.numerator//q.denominator
                else:held[a['child']]+=quantity*a['ratio']
        for f in fills[day]:
            if f['reason']=='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
        if day in decisions:
            decision=decisions[day];ordinary=[f for f in fills[day] if f['reason']!='modeled_delivered_share_sale']
            # Undo only recorded post-selector cash flows;pre-selector modeled
            # child-sale cash remains in this native-account reconstruction.
            before=float(cash[day]['capital_including_claims'])+sum(f['signed_quantity']*f['execution_price']+f['fee'] for f in ordinary)
            marks={}
            for symbol,q in held.items():
                if abs(q)<1e-9:continue
                opening=float(data[symbol].at[date,'open'])
                if not math.isfinite(opening) or opening<=0:
                    history=data[symbol].loc[data[symbol].index<date,'close'].dropna()
                    assert len(history),'Known causal prior mark required';opening=float(history.iloc[-1])
                marks[symbol]=opening
            nav=before+sum(q*marks[s] for s,q in held.items() if abs(q)>1e-9);assert nav>0
            present=[s for s in members if pd.Timestamp(decision) in data[s].index]
            values={s:float(data[s].at[pd.Timestamp(decision),'score_weekly_source']) if s in present else float('nan') for s in members};ordered=sorted((s for s,v in values.items() if math.isfinite(v)),key=lambda s:(-values[s],s))
            selected={};remaining=1.;common_gate=[bool(data[s].at[pd.Timestamp(decision),'market_entry_weekly']) for s in present if pd.notna(data[s].at[pd.Timestamp(decision),'market_entry_weekly'])];assert common_gate and len(set(common_gate))==1
            allow=row['policy']=='weekly_no_gate' or common_gate[0]
            for symbol in ordered[:int(round(.2*len(members)))]:
                f=data[symbol].loc[decision];trend=f['above_ma100_weekly'];move=f['max_move90_weekly'];p=f['feature_close_weekly'];atr=f['atr20_weekly']
                if pd.isna(trend) or not trend or not math.isfinite(move) or move>=.15 or not math.isfinite(p) or p<=0 or not math.isfinite(atr) or atr<=0:continue
                weight=min(remaining,.001*p/atr)
                if not allow:
                    opening=float(data[symbol].at[date,'open']);current=held[symbol]*opening/nav if math.isfinite(opening) and opening>0 else 0.;weight=min(weight,current)
                if weight>0:selected[symbol]=weight;remaining-=weight
            expected.loc[date]=0.
            for symbol,w in selected.items():expected.at[date,symbol]=w
            before_symbols=sorted(s for s,q in held.items() if q>1e-9)
            records.append(dict(decision=decision,execution=day,selected=sorted(selected),held_before=before_symbols,market_entry_allowed=bool(allow),open_nav_reconstructed=nav,gross_target=sum(selected.values()),elective_replacements=None,source_model_directed_exits=len(set(before_symbols)-set(selected)),source_calendar_and_weights_verified=True))
        for f in fills[day]:
            if f['reason']!='modeled_delivered_share_sale':held[f['symbol']]+=f['signed_quantity']
    assert len(records)==len(decisions)
    return expected.ffill().fillna(0.),records
