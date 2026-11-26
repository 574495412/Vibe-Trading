"""Auxiliary favorable-excursion diagnostics on actual native fills, never orders.

Use only already completed development-period campaigns. No return simulation,
stock deletion, optimized stop threshold or independent validation claim.
"""

from collections import defaultdict
from pathlib import Path
import json
import pandas as pd
from common import HERE, read, save, sha

v6 = HERE.parent / "crypto_equity_campaign_20261110_v6"
row = next(
    x
    for x in read(v6 / "results.json")["accounts"]
    if (x["market"], x["window"], x["policy"], x["cost"], x["claim"]) == ("US", "full", "equal", "standard", "gross")
)
run = Path(row["run_dir"])
cfg = read(run / "config.json")
fills = defaultdict(list)
actions = defaultdict(list)
for line in (run / "artifacts/fills.jsonl").read_text().splitlines():
    f = json.loads(line)
    fills[f["timestamp"][:10]].append(f)
for a in read(run / "artifacts/corporate_action_journal.json"):
    actions[a["processed_session"]].append(a)
native = {(c["symbol"], c["entry_time"][:10]): c for c in read(run / "artifacts/campaigns.json")["campaigns"]}
prices = {}
active = {}
closed = []
for ts in pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).index:
    day = str(ts.date())
    for a in actions[day]:
        if a["kind"] == "dividend":
            continue
        assert a["kind"] == "split" and not a.get("fractional_size"), "Unclassified action cannot enter diagnostic"
        if a["symbol"] in active:
            active[a["symbol"]]["quantity"] *= a["ratio"]
    for f in fills[day]:
        symbol = f["symbol"]
        if f["action"] == "open":
            active[symbol] = {
                "symbol": symbol,
                "entry_date": day,
                "quantity": 0.0,
                "cash_invested": 0.0,
                "first_notional": f["notional"],
                "peak_close_liquidation_pnl": -f["fee"],
            }
        state = active[symbol]
        state["quantity"] += f["signed_quantity"]
        state["cash_invested"] += f["signed_quantity"] * f["execution_price"] + f["fee"]
        if f["action"] == "close":
            assert abs(state["quantity"]) < 1e-7
            pnl = -state["cash_invested"]
            assert abs(pnl - native[symbol, state["entry_date"]]["net_realized_trading_pnl"]) < 1e-6
            state.update(exit_date=day, final_net_trading_pnl=pnl)
            state["peak_close_liquidation_pnl"] = max(state["peak_close_liquidation_pnl"], pnl)
            closed.append(dict(state))
            del active[symbol]
    for symbol, state in active.items():
        if symbol not in prices:
            prices[symbol] = pd.read_csv(
                run / "artifacts" / ("ohlcv_" + symbol + ".csv"), index_col=0, parse_dates=True
            )
        px = float(prices[symbol].loc[ts, "close"]) * (1 - cfg["slippage_us"])
        fee = max(state["quantity"] * px * cfg["us_commission"], cfg["us_minimum_fee"])
        value = state["quantity"] * px - fee - state["cash_invested"]
        state["peak_close_liquidation_pnl"] = max(state["peak_close_liquidation_pnl"], value)
assert not active and len(closed) == len(native)
train = [x for x in closed if x["exit_date"] <= "2024-12-31"]
losers = [x for x in train if x["final_net_trading_pnl"] < 0]
save(
    HERE / "development_exit_diagnostic.json",
    {
        "scope": "Auxiliary actual-fill marks,not a newaccount/backtest. Only development campaigns closing by2024-12-31;no independentOOS.",
        "source_run": str(run),
        "source_fills_sha256": sha(run / "artifacts/fills.jsonl"),
        "source_campaigns_sha256": sha(run / "artifacts/campaigns.json"),
        "closed_development_campaigns": len(train),
        "losing_development_campaigns": len(losers),
        "losers_ever_positive_after_hypothetical_close_cost": sum(x["peak_close_liquidation_pnl"] > 0 for x in losers),
        "losers_ever_atleast_source_halfpct_initial_notional": sum(
            x["peak_close_liquidation_pnl"] >= 0.005 * x["first_notional"] for x in losers
        ),
        "source_halfpct_not_optimized": True,
        "no_candidate_returns_computed": True,
    },
)
print(read(HERE / "development_exit_diagnostic.json"))
