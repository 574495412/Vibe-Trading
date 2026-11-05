"""Seal actual contemporary observations, without historical backfill or orders."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SYMBOLS = ("BTCUSDT", "ETHUSDT")
DAY_MS = 86_400_000


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def instant(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("UTC-aware collection times required")
    return result.astimezone(timezone.utc)


def D(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("nonfinite source value")
    return result


def score_daily(rows, captured):
    completed = {}
    excluded = 0
    cutoff_ms = int(captured.timestamp() * 1000)
    for row in rows:
        if len(row) < 7 or not isinstance(row[0], int) or row[0] % DAY_MS:
            raise ValueError("invalid UTC daily label")
        if row[6] != row[0] + DAY_MS - 1:
            raise ValueError("invalid UTC daily close time")
        if row[6] >= cutoff_ms:
            excluded += 1
            continue
        day = datetime.fromtimestamp(row[0] / 1000, timezone.utc).date()
        if day in completed:
            raise ValueError("duplicate completed daily candle")
        op, high, low, close, volume = (D(value) for value in row[1:6])
        if not (0 < low <= min(op, close) <= max(op, close) <= high and volume > 0):
            raise ValueError("invalid completed daily OHLCV")
        completed[day] = close
    latest = captured.date() - timedelta(days=1)
    required = [latest - timedelta(days=offset) for offset in range(29)]
    if any(day not in completed for day in required):
        raise ValueError("missing completed daily candle in required 29-day grid")
    change = completed[latest] / completed[required[-1]] - 1
    return {"last_completed_day": latest.isoformat(), "lag28_day": required[-1].isoformat(),
            "last_completed_close": str(completed[latest]), "lag28_close": str(completed[required[-1]]),
            "return_28d": str(change), "observed_rule_weight": "0.4" if change > 0 else "0",
            "required_complete_daily_candles": 29, "excluded_incomplete_candles": excluded}


def quote_cost(depth, quote_budget="400"):
    bids, asks = depth.get("bids", []), depth.get("asks", [])
    if not bids or not asks:
        return {"status": "UNKNOWN_EMPTY_DEPTH"}
    bid, ask = D(bids[0][0]), D(asks[0][0])
    if not 0 < bid <= ask:
        return {"status": "UNKNOWN_INVALID_SPREAD"}
    midpoint = (bid + ask) / 2
    qty = D(quote_budget) / midpoint
    estimates = {}
    for side, levels in (("buy", asks), ("sell", bids)):
        remaining, notional = qty, Decimal(0)
        previous = None
        for raw_price, raw_size in levels:
            price, size = D(raw_price), D(raw_size)
            if price <= 0 or size < 0:
                raise ValueError("invalid depth level")
            if previous is not None and ((side == "buy" and price < previous) or
                                         (side == "sell" and price > previous)):
                raise ValueError("unordered depth levels")
            previous = price
            used = min(remaining, size)
            remaining -= used
            notional += used * price
            if remaining == 0:
                break
        if remaining:
            estimates[side] = {"status": "UNKNOWN_INSUFFICIENT_DISPLAYED_DEPTH", "uncovered_quantity": str(remaining)}
        else:
            vwap = notional / qty
            estimates[side] = {"status": "DISPLAYED_DEPTH_ESTIMATE_NOT_A_FILL", "quantity": str(qty),
                "vwap": str(vwap), "price_impact_and_half_spread_bps": str(abs(vwap / midpoint - 1) * 10000),
                "fee_10bp_usdt": str(notional * Decimal("0.001")),
                "fee_20bp_usdt": str(notional * Decimal("0.002"))}
    return {"status": "OBSERVED_DISPLAYED_BOOK_ONLY", "bid": str(bid), "ask": str(ask),
            "midpoint": str(midpoint), "spread_bps": str((ask - bid) / midpoint * 10000),
            "reference_mid_notional_usdt": quote_budget, "estimates": estimates,
            "exchange_observation_timestamp": None, "book_update_id": depth.get("lastUpdateId")}


def decision_times(start, end, generated=None, grace_seconds=60):
    generated = end if generated is None else generated
    candidate = start.replace(hour=0, minute=5, second=0, microsecond=0)
    candidate += timedelta(days=(0 - candidate.weekday()) % 7)
    scheduled = (start.weekday() == 0 and candidate <= start <= end <= generated <= candidate + timedelta(seconds=grace_seconds))
    if candidate <= end:
        candidate += timedelta(days=7)
    return scheduled, candidate.isoformat()


def observe(manifest_path, root=ROOT):
    manifest_path = Path(manifest_path).resolve()
    root = Path(root).resolve()
    manifest = json.loads(manifest_path.read_text())
    destination = root / "observations" / (manifest_path.parent.name + ".json")
    if destination.exists():
        prior = json.loads(destination.read_text())
        if prior.get("input_sha256", {}).get("manifest") != sha(manifest_path):
            raise ValueError("existing observation belongs to different capture bytes")
        # A replay reads the already sealed record, never generates a new
        # timestamp or retroactively promotes an unscheduled observation.
        return destination
    registration_path = root / manifest.get("registration_path", "registration.json")
    if registration_path.parent != root:
        raise ValueError("registration must be in observer root")
    registration = json.loads(registration_path.read_text())
    if sha(registration_path) != manifest["registration_sha256"]:
        raise ValueError("registration changed since capture")
    if sha(root / registration.get("protocol_path", "PROTOCOL.md")) != registration["protocol_sha256"]:
        raise ValueError("protocol changed since registration")
    if sha(root / "factor_source_snapshot.py") != registration["factor_sha256"]:
        raise ValueError("frozen factor source changed")
    start, end = instant(manifest["captured_start_utc"]), instant(manifest["captured_end_utc"])
    if start < instant(registration["registered_utc"]) or end < start:
        raise ValueError("capture is before registration or has reversed times")
    if end > datetime.now(timezone.utc) + timedelta(seconds=5):
        raise ValueError("future capture timestamp")
    payloads = {}
    input_hashes = {"manifest": sha(manifest_path)}
    errors = {}
    for entry in manifest["records"]:
        if entry.get("error") or entry.get("http_status") != 200:
            errors[entry["name"]] = entry.get("error") or "non-200 capture"
            continue
        path = manifest_path.parent / entry["path"]
        if path.parent != manifest_path.parent or sha(path) != entry["sha256"]:
            raise ValueError("capture path or hash mismatch")
        requested, received = instant(entry["requested_utc"]), instant(entry["received_utc"])
        if not start <= requested <= received <= end:
            raise ValueError("capture request times outside manifest window")
        payloads[entry["name"]] = json.loads(path.read_text())
        input_hashes[entry["name"]] = entry["sha256"]
    scores, costs = {}, {}
    info = {r["symbol"]: r for r in payloads.get("exchange_info", {}).get("symbols", [])}
    for symbol in SYMBOLS:
        try:
            scores[symbol] = score_daily(payloads[symbol + "_daily"], start)
            rules = info.get(symbol)
            if rules is None or rules.get("status") != "TRADING" or not rules.get("isSpotTradingAllowed"):
                raise ValueError("current spot trading status unavailable or not allowed")
            scores[symbol]["current_status"] = rules["status"]
            scores[symbol]["filters"] = rules["filters"]
            costs[symbol] = quote_cost(payloads[symbol + "_depth"])
        except (KeyError, ValueError) as error:
            errors[symbol] = str(error)
    generated = datetime.now(timezone.utc)
    scheduled, next_decision = decision_times(start, end, generated,
                                             registration.get("decision_grace_seconds", 300))
    if (end - start).total_seconds() > 30:
        errors["freshness"] = "collection window exceeds 30 seconds"
    sealed = scheduled and not errors
    result = {"stage": "PROSPECTIVE_OBSERVATION_ONLY", "promotion": "NOT_PROMOTED",
              "kind": "SCHEDULED_FORECAST_SEALED" if sealed else "CONTEMPORARY_UNSCHEDULED_OBSERVATION",
              "capture_start_utc": start.isoformat(), "capture_end_utc": end.isoformat(),
              "actual_generated_at_utc": generated.isoformat(),
              "scheduled_time_utc": start.replace(hour=0, minute=5, second=0, microsecond=0).isoformat() if start.weekday() == 0 else None,
              "forecast_deadline_utc": (start.replace(hour=0, minute=5, second=0, microsecond=0) + timedelta(seconds=registration.get("decision_grace_seconds", 300))).isoformat() if start.weekday() == 0 else None,
              "next_scheduled_decision_utc": next_decision,
              "scheduled_forecast": sealed, "future_outcome": "UNKNOWN_NOT_YET_OBSERVED",
              "scores": scores, "displayed_cost_evidence": costs, "errors": errors,
              "reference_observation_account": {"cash_usdt": "1000", "positions": {},
                    "paper_trades": 0, "real_trades": 0, "activated": False,
                    "nav_is_strategy_performance": False},
              "fee_source": {"url": "https://www.binance.com/en/fee/trading", "checked_date": "2026-11-04",
                  "public_regular_user_taker": "0.001", "account_specific_rate": "UNKNOWN",
                  "stress_assumption": "0.002", "bnb_discount_assumed": False},
              "real_orders_enabled": False, "paper_orders_enabled": False,
              "manifest_path": str(manifest_path), "input_sha256": input_hashes,
              "registration_path": str(registration_path),
              "registration_sha256": sha(registration_path), "observer_code_sha256": sha(Path(__file__)),
              "limitations": ["Scores observed outside Monday window are not backdated strategy decisions.",
                  "Local request/receipt times are not authenticated exchange publication timestamps.",
                  "Displayed depth estimates do not certify fills, queue position or order capacity.",
                  "No new profitability or paper promotion is established by a capture."]}
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if destination.exists():
        if destination.read_text() != content:
            raise FileExistsError("refusing to replace an existing different observation")
    else:
        with destination.open("x") as f:
            f.write(content)
    pointer = {"observation": str(destination), "sha256": sha(destination),
               "captured_utc": end.isoformat(), "next_decision_utc": next_decision,
               "next_forecast_deadline_utc": (instant(next_decision) + timedelta(seconds=registration.get("decision_grace_seconds", 300))).isoformat(),
               "stage": result["stage"], "promotion": result["promotion"]}
    previous_pointer = root / "latest.json"
    if previous_pointer.exists() and instant(json.loads(previous_pointer.read_text())["captured_utc"]) > end:
        return destination
    temporary = root / ".latest.json.tmp"
    temporary.write_text(json.dumps(pointer, indent=2) + "\n")
    temporary.replace(root / "latest.json")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(observe(args.manifest))


if __name__ == "__main__":
    main()
