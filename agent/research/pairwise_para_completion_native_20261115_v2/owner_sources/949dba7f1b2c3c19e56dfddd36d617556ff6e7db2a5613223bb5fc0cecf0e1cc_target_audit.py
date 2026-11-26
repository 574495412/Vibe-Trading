"""Independent monthly ranking from sources and actually funded holdings."""
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
import json

import pandas as pd

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def expected_panel(row, prepared, protocol, data, targets, artifacts):
    study = read(HERE / 'protocol.json'); monthly = study['monthly']; field={'control':'score_monthly_baseline','expanded_control':'score_monthly_baseline','ranker':'score_monthly_pairwise'}[row['policy']]
    fills = defaultdict(list); actions = defaultdict(list)
    for line in (artifacts / 'fills.jsonl').read_text().splitlines():
        f = json.loads(line); fills[f['timestamp'][:10]].append(f)
    for a in read(artifacts / 'corporate_action_journal.json'):
        actions[a['processed_session']].append(a)
    held = defaultdict(float); records = []
    expected = pd.DataFrame(float('nan'), index=targets.index, columns=targets.columns)
    for date in targets.index:
        day = str(date.date())
        for a in actions[day]:
            if a.get('successor_processing_phase')=='close': continue
            symbol = a['symbol']; q = held[symbol]; assert abs(q-a['held_size']) < 1e-7
            if a['kind'] == 'split':
                held[symbol] = q * a['ratio'] - a.get('fractional_size', 0)
            elif a['kind'] == 'merger':
                held[symbol] = 0
            if a.get('child'):
                if a.get('us_stock_merger_cil_contract'):
                    fraction = Fraction(int(q)*a['stock_ratio_numerator'], a['stock_ratio_denominator'])
                    held[a['child']] += fraction.numerator // fraction.denominator
                else:
                    held[a['child']] += q * a['ratio']
        for f in fills[day]:
            if f['reason'] == 'modeled_delivered_share_sale':
                held[f['symbol']] += f['signed_quantity']
        if day in monthly:
            source_day, gross = monthly[day]
            assert source_day < day
            # A same-month block expires before these original first-session
            # monthly elections. No new same-month election is introduced.
            ordered = sorted((s for s in data if pd.Timestamp(source_day) in data[s].index
                              and pd.notna(data[s].loc[source_day, field])),
                key=lambda s: (-float(data[s].loc[source_day, field]), s))
            incumbents = [s for s in ordered if held[s] > 1e-8][:10]
            chosen = set(incumbents)
            for s in ordered:
                if len(chosen) == 10:
                    break
                chosen.add(s)
            rank = {s: i for i, s in enumerate(ordered)}
            for entrant in ordered:
                if entrant in chosen:
                    continue
                worst = max(chosen, key=rank.__getitem__)
                if rank[entrant] >= rank[worst] or len(set(incumbents)-chosen) >= 1:
                    break
                chosen.remove(worst); chosen.add(entrant)
            expected.loc[date] = 0.
            if chosen:
                expected.loc[date, sorted(chosen)] = gross / 10
            records.append(dict(execution=day, decision=source_day, gross=gross,
                actual_funded_incumbents=incumbents, selected=sorted(chosen), elective_replacements=len(set(incumbents)-chosen)))
        for f in fills[day]:
            if f['reason'] != 'modeled_delivered_share_sale':
                held[f['symbol']] += f['signed_quantity']
        for a in actions[day]:
            if a.get('successor_processing_phase')=='close':
                assert not fills[day]
                q=held[a['symbol']]; assert abs(q-a['held_size'])<1e-7
                held[a['symbol']]=0; held[a['child']]+=q
    assert len(records) == 42
    return expected.ffill().fillna(0.), records
