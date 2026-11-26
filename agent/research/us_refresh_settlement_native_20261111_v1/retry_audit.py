"""Reuse prior immutable native-evidence verification; no simulated execution."""
from collections import defaultdict
import json
import pandas as pd
from common import read

def audit_retry(row, run, cfg, journal, protocol):
    if row["retry_mode"] == "off":
        assert cfg["cash_rebalance_retry_sessions"] == 0 and not journal
        return {"mode": "off", "retry_fills": 0, "fill_indices": []}
    assert cfg["cash_rebalance_retry_sessions"] == 5
    fills = [json.loads(line) for line in (run / "artifacts/fills.jsonl").read_text().splitlines()]
    dates = pd.read_csv(run / "artifacts/equity.csv", index_col=0, parse_dates=True).index
    targets = pd.read_csv(run / "artifacts/target_positions.csv", index_col=0, parse_dates=True)
    state, ids, retry_indices = {}, set(), set()
    born_count = attempt_count = 0
    reasons = defaultdict(int)
    for event in journal:
        day = event["date"]
        bar = dates.get_loc(pd.Timestamp(day))
        if event["event"] == "enqueue":
            assert day in cfg["rebalance_mask"] and bar < len(dates) - 1
            assert event["id"] not in ids and event["symbol"] not in state
            assert event["born_bar"] == bar and event["expires_bar"] == bar + 5
            assert event["remaining"] == event["initial_unfilled"] > 0
            assert event["locked_sale_proceeds"] > 0
            assert abs(event["target_weight"] - targets.loc[day, event["symbol"]]) < 1e-12
            assert abs(event["budget"] - targets.loc[day].clip(lower=0).sum()) < 1e-12
            assert any(f["signed_quantity"] < 0 and f["timestamp"][:10] <= day for f in fills)
            ids.add(event["id"])
            state[event["symbol"]] = dict(event)
            born_count += 1
        elif event["event"] == "attempt":
            assert day not in cfg["rebalance_mask"] and bar < len(dates) - 1 and event["bar"] == bar
            attempt_count += 1
            actual = fills[event["first_fill_index"] : event["first_fill_index"] + event["fill_count"]]
            assert len(actual) == len(event["filled"])
            filled_qty = defaultdict(float)
            for offset, (fill, claimed) in enumerate(zip(actual, event["filled"], strict=True)):
                idx = event["first_fill_index"] + offset
                assert idx not in retry_indices
                retry_indices.add(idx)
                assert fill["timestamp"][:10] == day and fill["signed_quantity"] > 0
                assert fill["symbol"] == claimed["symbol"] and fill["signed_quantity"] == claimed["quantity"]
                assert (
                    abs(fill["execution_price"] - claimed["price"]) < 1e-8 and abs(fill["fee"] - claimed["fee"]) < 1e-8
                )
                assert fill["symbol"] in state
                filled_qty[fill["symbol"]] += fill["signed_quantity"]
            notional = sum(f["quantity"] * f["price"] for f in event["filled"])
            spent = notional + sum(f["fee"] for f in event["filled"])
            assert spent <= event["available_before"] + 1e-7
            assert notional <= event["buy_notional_room"] + 1e-7
            assert (
                event["gross_before"] + notional <= event["pre_fee_budget"] * event["open_equity_before"] + 1e-7
                or notional == 0
            )
            assert {i["symbol"] for i in event["intents"]} == set(state)
            for intent in event["intents"]:
                previous = state[intent["symbol"]]
                assert previous["id"] == intent["id"] and previous["born_bar"] < bar <= previous["expires_bar"]
                assert intent["initial_unfilled"] == previous["initial_unfilled"]
                assert abs(previous["remaining"] - filled_qty[intent["symbol"]] - intent["remaining"]) < 1e-7
                assert -1e-7 <= intent["remaining"] <= intent["initial_unfilled"]
                state[intent["symbol"]].update(intent)
        elif event["event"] == "cancel":
            original = state.pop(event["symbol"])
            assert original["id"] == event["id"] and abs(original["remaining"] - event["remaining"]) < 1e-7
            reason = event["reason"]
            reasons[reason] += 1
            if reason == "completed":
                assert original["remaining"] <= 1e-8
            elif reason == "expired":
                assert bar > original["expires_bar"]
            elif reason == "new_scheduled_target":
                assert day in cfg["rebalance_mask"]
            elif reason == "terminal":
                assert bar == len(dates) - 1
            elif reason == "corporate_action":
                prefix = row["market"].lower()
                assert any(
                    e["symbol"] == event["symbol"]
                    and e["kind"] != "dividend"
                    and original["born_date"] < e["date"] <= day
                    for e in cfg[prefix + "_corporate_actions"]
                )
            else:
                assert reason == "stopped"
        else:
            raise AssertionError(event)
    assert not state
    return {
        "mode": "settlement",
        "enqueued_intents": born_count,
        "attempts": attempt_count,
        "retry_fills": len(retry_indices),
        "cancellations": dict(reasons),
        "all_original_quantity_caps_checked": True,
        "fill_indices": sorted(retry_indices),
    }
