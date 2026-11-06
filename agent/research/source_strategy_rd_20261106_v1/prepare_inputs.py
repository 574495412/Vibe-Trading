"""Admit daily inputs/calendars; no portfolio simulation or economic metrics."""

from datetime import datetime, timezone
import importlib.util
import json
import sys
import exchange_calendars as xcals
import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from capture_sources import HERE, ROOT, save, sha


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def main():
    protocol = json.loads((HERE / "protocol.json").read_text())
    assert sha(HERE / "protocol.json") == json.loads((HERE / "freeze_receipt.json").read_text())["protocol_sha256"]
    for path, digest in protocol["input_references"].items():
        assert sha(path) == digest, path
    out = HERE / "inputs"
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Keep prepared input versions immutable")
    out.mkdir(exist_ok=True)
    calendars = {
        m: xcals.get_calendar(n, start="2013-01-01", end="2027-02-01").schedule
        for m, n in [("US", "XNYS"), ("HK", "XHKG")]
    }
    # The incumbent needs253 HK closes before its first decision. A full
    # calendar year contains fewer than252 HK sessions: retain the initial
    # freeze and explicitly amend only the warm-up boundary, before returns.
    first = calendars["HK"].index[calendars["HK"].index < pd.Timestamp(protocol["markets"]["HK"]["start"])][-1]
    needed = calendars["HK"].index[calendars["HK"].index.get_loc(first) - 252]
    active = HERE / "protocol.json"
    if needed < pd.Timestamp(protocol["markets"]["HK"]["warmup_start"]):
        protocol["supersedes_protocol_sha256"] = sha(active)
        protocol["technical_amendment"] = {
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "economic_results_seen": 0,
            "reason": "253 HK close warmup requires earlier exchange sessions than Jan2024; no rule, cost, evaluation window or outcome change.",
            "previous_warmup_start": protocol["markets"]["HK"]["warmup_start"],
            "required_first_close": str(needed.date()),
        }
        protocol["markets"]["HK"]["warmup_start"] = str(needed.date())
        active = HERE / "protocol_v2.json"
        if active.exists():
            previous = json.loads(active.read_text())
            assert previous["supersedes_protocol_sha256"] == sha(HERE / "protocol.json")
            assert previous["markets"]["HK"]["warmup_start"] == str(needed.date())
            protocol = previous
        else:
            save(active, protocol)
    save(HERE / "active_freeze_receipt.json", {"path": str(active), "sha256": sha(active), "economic_results_seen": 0})
    frames = {}
    events = {"US": [], "HK": []}
    sources = {}
    quality = {}
    old = HERE.parent / "factor_etf_combinations_20261105_v1"
    data = json.loads((old / "data.json").read_text())
    admission = json.loads((old / "data_admission_v2.json").read_text())
    assert data["data_admission_sha256"] == sha(old / "data_admission_v2.json")
    assert admission["status"] == "PASS_WITH_DECLARED_LIMITS"
    # Verify the frozen financial inputs and issuer captures, not mutable
    # auxiliary report/README files included in the old broad directory seal.
    issuer = json.loads((old / "issuer_data.json").read_text())
    for path, digest in issuer["sources"].items():
        assert sha(path) == digest, path
    sources.update(issuer["sources"])
    sources[str(old / "data.json")] = sha(old / "data.json")
    extract = module("source_issuer_extract", old / "extract_issuer.py")
    sheets, repairs = extract.extract_xml(HERE / "sources/AGG_issuer.xls")
    assert sheets["Holdings"][1][0] == "iShares Core U.S. Aggregate Bond ETF"
    dividends = {
        extract.iso(r[1]): {"ex_date": extract.iso(r[1]), "pay_date": extract.iso(r[2]), "amount": r[3]}
        for r in sheets["Distributions"][1:]
        if r
    }
    nav = {extract.iso(r[0]): float(r[1]) for r in sheets["Historical"][1:] if r and r[0]}
    raw = json.loads((HERE / "sources/AGG_yahoo.json").read_text())["chart"]
    assert raw["error"] is None
    raw = raw["result"][0]
    assert raw["meta"]["symbol"] == "AGG" and raw["meta"]["currency"] == "USD"
    assert not raw.get("events", {}).get("splits"), "AGG split reconstruction required"
    quotes = raw["indicators"]["quote"][0]
    dates = [datetime.fromtimestamp(t, timezone.utc).date().isoformat() for t in raw["timestamp"]]
    assert len(dates) == len(set(dates))
    data["prices"]["AGG"] = {
        d: {k: quotes[k][i] for k in ["open", "high", "low", "close", "volume"]}
        for i, d in enumerate(dates)
        if d <= protocol["markets"]["US"]["end"]
    }
    data["dividends"]["AGG"] = {
        d: a for d, a in dividends.items() if "2013-01-01" <= d <= protocol["markets"]["US"]["end"]
    }
    vendor = {
        datetime.fromtimestamp(a["date"], timezone.utc).date().isoformat(): a["amount"]
        for a in raw.get("events", {}).get("dividends", {}).values()
    }
    conflicts = {
        d: [a, dividends.get(d)]
        for d, a in vendor.items()
        if d <= protocol["markets"]["US"]["end"]
        and (d not in dividends or abs(float(dividends[d]["amount"]) - a) > 0.000501)
    }
    expected = {"2018-11-01": [0.513, {"ex_date": "2018-11-01", "pay_date": "2018-11-07", "amount": "0.25634"}]}
    assert conflicts == expected, conflicts
    matched = [r for r in sheets["Distributions"][1:] if r and extract.iso(r[1]) == "2018-11-01"]
    assert len(matched) == 1 and matched[0][3] == "0.25634"
    ratios = [
        float(r["close"]) / nav[d] for d, r in data["prices"]["AGG"].items() if d in nav and r["close"] is not None
    ]
    assert ratios and 0.95 < min(ratios) <= max(ratios) < 1.05
    quality["AGG"] = {
        "issuer_identity_verified": True,
        "close_nav_ratio_range": [min(ratios), max(ratios)],
        "distribution_conflicts": conflicts,
        "conflict_resolution": "Use sole issuer ex-date row0.25634 payable2018-11-07, as issuer-priority protocol requires; Yahoo0.513 retained as rejected input, never use Yahoo adjusted-close.",
        "issuer_distributions": len(data["dividends"]["AGG"]),
        "parser_bare_ampersand_repairs": repairs,
        "splits": [],
    }
    for p in [HERE / "sources/AGG_yahoo.json", HERE / "sources/AGG_issuer.xls", old / "extract_issuer.py"]:
        sources[str(p)] = sha(p)
    for s in ["QUAL", "MTUM", "SPY", "AGG"]:
        frame = pd.DataFrame.from_dict(data["prices"][s], orient="index").astype(float)
        frame.index = pd.to_datetime(frame.index)
        frame = frame.sort_index()
        frame = frame.loc[protocol["markets"]["US"]["warmup_start"] : protocol["markets"]["US"]["end"]]
        expected = calendars["US"].loc[frame.index[0] : frame.index[-1]].index
        assert frame.index.equals(expected), s
        frame["dividend"] = 0.0
        for day, a in data["dividends"][s].items():
            at = pd.Timestamp(day)
            if at in frame.index:
                frame.loc[at, "dividend"] = float(a["amount"])
                events["US"].append(
                    {
                        "symbol": s + ".US",
                        "date": day,
                        "kind": "dividend",
                        "amount": float(a["amount"]) * 0.7,
                        "pay_date": a["pay_date"],
                        "source": str(old / "issuer_data.json") if s != "AGG" else str(HERE / "sources/AGG_issuer.xls"),
                    }
                )
        frame["total_return"] = (
            (frame["close"].add(frame["dividend"]).div(frame["close"].shift())).iloc[1:].cumprod().reindex(frame.index)
        )
        frame.loc[frame.index[0], "total_return"] = 1.0
        frames[s + ".US"] = frame
    hkroot = ROOT / "research/hk_factor_promotion_20261104"
    sys.path.insert(0, str(hkroot))
    sys.path.insert(0, str(ROOT / "agent"))
    hk = module("source_hk_inputs", hkroot / "run.py")
    hp, hcal, hframes, hquality = hk.inputs(hkroot / "data/capture_20261104_v2", hkroot / "data/tencent_20261104")
    for s, f in hframes.items():
        frame = f.loc[protocol["markets"]["HK"]["warmup_start"] : protocol["markets"]["HK"]["end"]].copy()
        assert frame["valid"].all(), (s, "invalid HK source row")
        assert frame["split"].isin([0, 1]).all(), (s, "unhandled split")
        assert frame.index.equals(calendars["HK"].loc[frame.index[0] : frame.index[-1]].index)
        frame = frame[["open", "high", "low", "close", "volume", "dividend", "total_return_index"]].rename(
            columns={"total_return_index": "total_return"}
        )
        # The inherited TRI scale may include earlier distributions. Only
        # ratios within the admitted warm-up are used, so rebase that segment.
        frame["total_return"] /= frame["total_return"].iloc[0]
        frames[s] = frame
        for day, row in frame[frame["dividend"] > 0].iterrows():
            events["HK"].append(
                {
                    "symbol": s,
                    "date": str(day.date()),
                    "kind": "dividend",
                    "amount": float(row["dividend"]),
                    "pay_date": None,
                    "source": str(hkroot / "data/capture_20261104_v2" / f"{s}.csv"),
                }
            )
        for folder in ["data/capture_20261104_v2", "data/tencent_20261104"]:
            p = hkroot / folder / f"{s}.csv"
            sources[str(p)] = sha(p)
    for p in [hkroot / "run.py", hkroot / "protocol.json"]:
        sources[str(p)] = sha(p)
    quality["HK"] = {
        "source_quality": hquality,
        "complete_evaluation_prices": True,
        "unknown_dividend_pay_dates": len(events["HK"]),
        "historical_lot_history_continuous": False,
        "ordinary_dividend_amounts": "vendor source, not all issuer-verified; gross/zero sensitivity retained",
    }
    lot_source = json.loads((hkroot / "data/venue_rules_20261104/rules.json").read_text())
    lots = {r["symbol"]: r["board_lot"] for r in lot_source["symbols"]}
    for s in hframes:
        assert s in lots, (s, "missing explicit lot")
    schedule = {}
    for market, cal in calendars.items():
        p = protocol["markets"][market]
        all_days = cal.index
        # Full calendar is available separately from price availability.
        monthends = all_days[:-1][all_days[:-1].to_period("M") != all_days[1:].to_period("M")]
        monthstarts = all_days[1:][all_days[:-1].to_period("M") != all_days[1:].to_period("M")]
        monthly_execution = [all_days[all_days.get_loc(d) + 1] for d in monthends]
        turn_entries = list(monthends)
        turn_exits = [all_days[all_days.get_loc(d) + 3] for d in monthstarts if all_days.get_loc(d) + 3 < len(all_days)]
        quarter_execution = [d for d in monthstarts if d.month in [3, 6, 9, 12]]
        holidays = set(USFederalHolidayCalendar().holidays("2013-01-01", "2027-02-01")) if market == "US" else set()
        settlement = [d for d in all_days if d not in holidays]
        schedule[market] = {
            key: [str(d.date()) for d in values]
            for key, values in {
                "monthly_execution": monthly_execution,
                "turn_entries": turn_entries,
                "turn_exits": turn_exits,
                "quarter_execution": quarter_execution,
                "settlement_dates": settlement,
            }.items()
        }
        for symbol, frame in frames.items():
            if (symbol.endswith(".HK")) != (market == "HK"):
                continue
            frame["month_end"] = frame.index.isin(monthends).astype(int)
            frame["quarter_decision"] = frame.index.isin(
                [all_days[all_days.get_loc(d) - 1] for d in quarter_execution]
            ).astype(int)
            # Calendar target at the next open; calendar itself is not future
            # price information. Holding membership includes the entry day.
            holding = set()
            for entry in turn_entries:
                later = [d for d in turn_exits if d > entry]
                if later:
                    holding.update(all_days[(all_days >= entry) & (all_days < later[0])])
            frame["turn_next"] = np.array(
                [all_days[all_days.get_loc(d) + 1] in holding for d in frame.index], dtype=int
            )
    manifest = []
    for s, f in frames.items():
        assert np.isfinite(f[["open", "high", "low", "close", "volume", "total_return"]]).all().all(), s
        assert (f[["open", "high", "low", "close"]] > 0).all().all() and (f.volume >= 0).all(), s
        assert ((f.low <= f[["open", "close"]].min(axis=1)) & (f.high >= f[["open", "close"]].max(axis=1))).all(), s
        dest = out / f"{s}.csv"
        f.to_csv(dest, index_label="date")
        manifest.append(
            {
                "symbol": s,
                "path": str(dest),
                "sha256": sha(dest),
                "rows": len(f),
                "first": str(f.index[0].date()),
                "last": str(f.index[-1].date()),
            }
        )
    save(out / "actions.json", events)
    save(out / "calendars.json", schedule)
    save(
        HERE / "prepared.json",
        {
            "protocol_path": str(active),
            "protocol_sha256": sha(active),
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "prices": manifest,
            "events": events,
            "calendars": schedule,
            "hk_lots": lots,
            "hk_members": hp["members"],
            "sources": sources,
            "quality": quality,
            "source_boundaries": "US current-vintage admitted issuer data; HK current-lot scenario and unpaid-dividend valuation uncertainty. No local economic outputs.",
            "native_engine_gaps_addressed": [
                "HK T2 cash with explicit lots",
                "optional all-in HK fee envelope",
                "US pre2017 T3",
                "native cumulative previous-volume guard",
            ],
            "economic_results_computed": False,
        },
    )
    print(
        json.dumps(
            {
                "symbols": len(frames),
                "rows": sum(len(f) for f in frames.values()),
                "protocol": str(active),
                "HK_warmup": protocol["markets"]["HK"]["warmup_start"],
                "no_economic_results": True,
            }
        )
    )


if __name__ == "__main__":
    main()
