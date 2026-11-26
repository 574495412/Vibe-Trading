"""Build the native pair from timestamped signal inputs and reviewed cash-account extensions."""

import argparse
import csv
import math
from pathlib import Path

import pandas as pd
import yaml

from forward_paper import ARMS, check_files
from preflight_forward_sources import ANCHOR, OHLC
from run_native import read, save, sha
from stage_filing_paper import OUT


def prepared(folder):
    folder = folder.resolve()
    path = folder / "snapshot_preflight.json"
    receipt = read(path)
    check_files({str(folder / name): digest for name, digest in receipt["outputs"].items()})
    check_files(receipt["price_archive"])
    if not receipt["capture_sha256"]:
        raise ValueError("forward bundles require a current full-universe capture")
    return path, receipt


def evidence(role, path, timestamp):
    return {"role": role, "path": str(path), "sha256": sha(path), "captured_at_utc": timestamp}


def write_arm(arm, profile, destination, bars, total_return, scores, calendar, actions, settlement, through):
    original = Path(profile["source_run"])
    check_files({str(original / "config.json"): profile["source_config_sha256"]})
    batch = original.parents[1]
    provenance = read(original / "research_provenance.json")
    prepared_path = batch / "prepared.json"
    check_files({
        str(prepared_path): provenance["prepared_sha256"],
        str(original / "data_bridge.yaml"): provenance["bridge_sha256"],
    })
    archived_hashes = read(prepared_path)["bridge_inputs"]
    if arm == "candidate":
        candidate_inputs = read(batch / "candidate_inputs.json")
        archived_hashes = {**archived_hashes, **candidate_inputs["filing_overlay"]["bridge_inputs"]}
    old = read(original / "config.json")
    config = {
        **old,
        "end_date": through,
        "rebalance_mask": [w["execution_session"] for w in calendar["windows"].values()],
        "us_corporate_actions": old["us_corporate_actions"] + actions,
        "us_settlement_dates": old["us_settlement_dates"] + [
            day for day in settlement if day > old["us_settlement_dates"][-1]
        ],
    }
    run = destination / arm
    (run / "code").mkdir(parents=True)
    (run / "inputs").mkdir()
    (run / "code/signal_engine.py").write_bytes((original / "code/signal_engine.py").read_bytes())
    bridge = yaml.safe_load((original / "data_bridge.yaml").read_text())
    originals = {entry["symbol"]: entry for entry in bridge["sources"]}
    deliveries = {event.get("child") for event in actions if event["date"] >= profile["start_on"]}
    new_children = sorted(deliveries - {None} - originals.keys())
    if set(new_children) - set(bars.index.get_level_values("symbol")):
        raise ValueError("new delivery child has no reviewed bars")
    config["codes"] = old["codes"] + new_children
    template = bridge["sources"][0]
    for symbol in new_children:
        bridge["sources"].append({**template, "symbol": symbol, "path": None})
    hashes = {}
    for entry in bridge["sources"]:
        symbol = entry["symbol"]
        path = run / "inputs" / f"{symbol}.csv"
        historical = Path(entry["path"]) if entry["path"] else None
        with path.open("x", newline="") as output:
            writer = csv.writer(output, lineterminator="\n")
            if historical:
                check_files({str(historical): archived_hashes[str(historical)]})
                with historical.open(newline="") as source:
                    rows = csv.reader(source)
                    header = next(rows)
                    writer.writerow(header)
                    writer.writerows(row for row in rows if row[0] <= ANCHOR.date().isoformat())
            else:
                with Path(template["path"]).open(newline="") as source:
                    header = next(csv.reader(source))
                writer.writerow(header)
            if symbol in bars.index.get_level_values("symbol"):
                history = bars.loc[symbol]
                sleeve = scores[symbol].reindex(history.index, method="ffill") if symbol in scores else pd.Series(dtype=float)
                for day, row in history.iterrows():
                    signal = sleeve.get(day, float("nan"))
                    tr = total_return.at[day, symbol] if symbol in total_return else ""
                    values = {
                        "date": day.date().isoformat(), **{key: row[key] for key in OHLC + ["volume"]},
                        "eligible": float(math.isfinite(signal)), "score_MOM": signal if math.isfinite(signal) else "",
                        "score_HIGH": 1.0 if math.isfinite(signal) else "",
                        "total_return": tr, "control_weight": 0.0,
                    }
                    writer.writerow([values.get(field, "") for field in header])
        entry["path"] = str(path)
        hashes[str(path)] = sha(path)
    config_path = run / "config.json"
    bridge_path = run / "data_bridge.yaml"
    save(config_path, config)
    bridge_path.write_text(yaml.safe_dump(bridge))
    save(run / "research_provenance.json", {"config_sha256": sha(config_path), "bridge_sha256": sha(bridge_path)})
    hashes.update({str(path): sha(path) for path in (config_path, bridge_path)})
    return hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("decision", "execution"), required=True)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--signal", type=Path, action="append", default=[])
    parser.add_argument("--actions", type=Path, required=True)
    parser.add_argument("--settlement", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    calendar = read(OUT / "calendar.json")
    bar_path, bar_receipt = prepared(args.bars)
    through = bar_receipt["decision_session"]
    if through < calendar["start_on"]:
        raise ValueError("execution bundle predates the isolated forward account")
    signals = {}
    for folder in args.signal:
        path, receipt = prepared(folder)
        if receipt["kind"] != "signal" or not receipt["captured_in_decision_window"]:
            raise ValueError("signal was not captured before its next execution open")
        day = receipt["decision_session"]
        if day in signals:
            raise ValueError("multiple signal snapshots for the same session")
        signals[day] = (folder.resolve(), path, receipt)
    required = {
        day for day, window in calendar["windows"].items()
        if (window["execution_session"] <= through if args.stage == "execution" else day <= through)
    }
    if signals.keys() != required or (args.stage == "decision" and through not in signals):
        raise ValueError("signal snapshots do not cover the frozen decision schedule")
    action_path = args.actions.resolve()
    settlement_path = args.settlement.resolve()
    actions, settlement = read(action_path), read(settlement_path)
    for receipt in (actions, settlement):
        if not receipt["source_sha256"]:
            raise ValueError("reviewed execution extensions require source evidence")
        check_files(receipt["source_sha256"])
    if (
        actions["unresolved"]
        or actions["coverage_through"] != through
        or actions["account_start_on"] != calendar["start_on"]
        or actions["reviewed_capture_sha256"] != bar_receipt["capture_sha256"]
        or settlement["dates"] != sorted(set(settlement["dates"]))
        or settlement["dates"][-1] <= through
    ):
        raise ValueError("cash-account extensions do not cover the execution bundle")
    action_events = actions["events"]
    if any(not ANCHOR.date().isoformat() < event["date"] <= through for event in action_events):
        raise ValueError("corporate actions must append only in the admitted date range")
    bars = pd.read_csv(args.bars / "candidate_bars.csv", parse_dates=["date"], float_precision="round_trip").set_index(
        ["symbol", "date"]
    )
    total_return = pd.read_csv(args.bars / "total_return.csv", index_col=0, parse_dates=True, float_precision="round_trip")
    if actions.get("delivery_bars"):
        delivery_path = actions["delivery_bars"]
        check_files({delivery_path: actions["source_sha256"][delivery_path]})
        deliveries = pd.read_csv(delivery_path, parse_dates=["date"]).set_index(["symbol", "date"])
        bars = pd.concat([bars, deliveries])
    dates = bars.index.get_level_values("date")
    if not bars.index.is_unique or dates.min() <= ANCHOR or dates.max() != pd.Timestamp(through):
        raise ValueError("execution quotes do not have unique dates within the append-only window")
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for arm, profile_name in ARMS.items():
        profile = read(OUT / profile_name)
        score_file = "overlay.csv" if arm == "candidate" else "momentum.csv"
        frames = [
            pd.read_csv(folder / score_file, index_col=0, parse_dates=True)
            for folder, _, _ in signals.values()
        ]
        scores = pd.concat(frames).sort_index() if frames else pd.DataFrame(index=pd.DatetimeIndex([]))
        if scores.index.strftime("%Y-%m-%d").tolist() != sorted(required):
            raise ValueError("score rows do not match their declared decision dates")
        hashes.update(write_arm(
            arm, profile, destination, bars, total_return, scores, calendar, action_events, settlement["dates"], through,
        ))
    save(destination / "snapshot.json", {
        "scope": "isolated_forward_paper",
        "stage": args.stage,
        "through": through,
        "input_sha256": hashes,
        "sources": [
            evidence("prices", bar_path, bar_receipt["latest_price_capture_utc"]),
            evidence("filings", bar_path, bar_receipt["latest_filing_capture_utc"]),
            *(evidence("filings", path, receipt["latest_filing_capture_utc"]) for _, path, receipt in signals.values()),
            evidence("lifecycle", action_path, actions["reviewed_at_utc"]),
            evidence("actions", action_path, actions["reviewed_at_utc"]),
            evidence("settlement", settlement_path, settlement["reviewed_at_utc"]),
        ],
    })


if __name__ == "__main__":
    main()
