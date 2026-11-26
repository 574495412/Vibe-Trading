"""Stateful source MRL requests through the native completed-close interface."""
import math
import pandas as pd


class SignalEngine:
    def generate(self, data_map):
        return {s: pd.Series(0., index=f.index) for s, f in data_map.items()}

    def plan_cash_day_orders(self, bars, state, timestamp):
        day = str(timestamp.date())
        orders = []
        future_exits = 0
        for symbol, pos in sorted(state["positions"].items()):
            meta = pos["campaign"]["metadata"]
            campaign = pos["campaign"]["id"]
            age = pos["held_bars"]
            if not 1 <= age <= 3:
                raise ValueError("MRL fourth-session close failed or campaign age unknown")
            def exit_order(kind, **extra):
                return dict(id=f"{day}:{symbol}:{kind}", kind=kind, symbol=symbol,
                            campaign_id=campaign, quantity=int(pos["size"]), **extra)
            if float(bars[symbol]["close"]) >= meta["target"]:
                orders.append(exit_order("sell_open"))
                future_exits += 1
            else:
                orders.append(exit_order("sell_stop", price=meta["stop"]))
                if age == 3:
                    # The age exit is knowable before the fourth close. The
                    # standing stop still protects that session first.
                    orders.append(exit_order("sell_close"))
        vacancies = 10 - (len(state["positions"]) - future_exits)
        candidates = sorted((s for s, b in bars.items() if s not in state["positions"]
                             and b.get("mrl_candidate") == 1.),
                            key=lambda s: (float(bars[s]["mrl_rsi3"]), s))
        for symbol in candidates[:max(vacancies, 0)]:
            bar = bars[symbol]
            limit, stop, target = [float(bar[k]) for k in ("mrl_limit", "mrl_stop", "mrl_target")]
            if not all(math.isfinite(x) and x > 0 for x in (limit, stop, target)) or not stop < limit < target:
                raise ValueError("Unknown MRL source order terms")
            equity = state["equity"]
            quantity = min(math.floor(.02 * equity / max(.10, limit-stop)), math.floor(.10 * equity / limit))
            if quantity > 0:
                orders.append(dict(id=f"{day}:{symbol}:buy_limit", kind="buy_limit", symbol=symbol,
                    quantity=int(quantity), price=limit, metadata=dict(trigger=limit, stop=stop, target=target,
                        source_decision=day, source_rsi3=float(bar["mrl_rsi3"]))))
        return orders
