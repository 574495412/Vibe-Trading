"""Rank entry/exit hysteresis through the native actual-holdings selector."""

import inspect
import math


def buffered_targets(scores, held, quality, count, budget, use_quality):
    if count < 1 or not 0 < budget <= 1:
        raise ValueError("Invalid buffer portfolio contract")
    ranked=[]
    for symbol,score in scores.items():
        q=quality.get(symbol,float("nan"))
        if math.isfinite(score) and score>0 and (
                symbol in held or not use_quality or (math.isfinite(q) and q>=25)):
            ranked.append(symbol)
    ranked.sort(key=lambda s:(-scores[s],s))
    rank={s:i+1 for i,s in enumerate(ranked)}
    incumbents=[s for s in ranked if s in held][:count]
    selected=set(incumbents)
    candidates=[s for s in ranked[:count] if s not in selected]
    for symbol in candidates:
        if len(selected)<count:
            selected.add(symbol)
    remaining=[s for s in ranked[:count] if s not in selected]
    removable=[s for s in incumbents if rank[s]>2*count]
    if len(selected)==count and remaining and removable:
        selected.remove(max(removable,key=rank.__getitem__))
        selected.add(remaining[0])
    return dict.fromkeys(sorted(selected),budget/count)


def build_signal(parent,method,budget):
    if not 0 < budget <= 1:
        raise ValueError("Invalid market budget")
    if method=="off":
        return parent
    if method=="feasible":
        marker="        if len(ranked) < TOP_K:\n            return {}\n"
        if parent.count(marker)!=1:
            raise ValueError("Parent fixed-slot contract changed")
        return parent.replace(marker,"")
    if method not in {"buffer","combined"}:
        raise ValueError("Unknown rank buffer policy")
    start=parent.index("    def select_rebalance_targets_at(")
    end=parent.index("    def select_rebalance_targets(",start)
    replacement='''    def select_rebalance_targets_at(self, scores, held, timestamp):
        quality = {s: values.loc[timestamp] for s, values in self._entry_quality.items()}
        return buffered_targets(scores, held, quality, TOP_K, MARKET_BUDGET, ENTRY_QUALITY == 'on')

'''
    return parent[:start]+replacement.replace("MARKET_BUDGET",repr(budget))+parent[end:]+"\n\n"+inspect.getsource(buffered_targets)
