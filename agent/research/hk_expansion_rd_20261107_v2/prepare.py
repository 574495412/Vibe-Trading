"""Prepare expanded panels, then call native factor_analysis across horizons."""
import importlib.util
from io import StringIO
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import exchange_calendars as xcals
import yaml

from common import HERE, ROOT, read, save, sha
sys.path.insert(0, str(ROOT / "agent"))
from src.factors.registry import Registry
from src.factors.horizon_research import forward_labels, market_states, decision_calendar, equal_rank_blend, causal_regime_weights, apply_weights
from src.tools.factor_analysis_tool import FactorAnalysisTool


def day(epoch):
    return pd.Timestamp(epoch, unit="s", tz="UTC").tz_convert("Asia/Hong_Kong").normalize().tz_localize(None)


def data_inputs():
    p = read(HERE / "protocol.json")
    source = HERE / "sources/capture_v1"
    calendar = xcals.get_calendar("XHKG", start="2017-01-01", end="2027-03-01").sessions
    calendar = calendar.difference(pd.to_datetime(["2023-07-17", "2023-09-01", "2023-09-08"]))
    calendar = calendar[(calendar >= p["history_start"]) & (calendar <= p["end"])]
    raw, adjusted, events, tri, diagnostics = {}, {}, [], {}, []
    symbols = p["cohorts"]["expanded50"] + ["2800.HK", "9618.HK", "3690.HK"]
    for symbol in symbols:
        folder = source / symbol
        frame = pd.read_csv(folder / "nominal.csv", index_col=0, parse_dates=True)
        result = (read(folder / "yahoo.json").get("chart", {}).get("result") or [None])[0]
        if result:
            q = pd.DataFrame(result["indicators"]["quote"][0], index=pd.DatetimeIndex([day(t) for t in result["timestamp"]]))
            adj = pd.Series(result["indicators"]["adjclose"][0]["adjclose"], index=q.index)
            q = q.loc[q.index.isin(calendar)]
            adj = adj.reindex(q.index)
            adjusted[symbol] = adj
            splits = {day(x["date"]): float(x["numerator"]) / float(x["denominator"]) for x in result.get("events", {}).get("splits", {}).values()}
            dividends = {day(x["date"]): float(x["amount"]) for x in result.get("events", {}).get("dividends", {}).values()}
            if frame.empty:  # explicitly separate child-price vendor, not a cohort replacement
                assert symbol in {"9618.HK", "3690.HK"} and not splits
                frame = q[["open", "high", "low", "close", "volume"]].copy()
            for date, ratio in splits.items():
                events.append({"symbol":symbol,"date":str(date.date()),"kind":"split","ratio":ratio,"source":str(folder / "yahoo.json"),"priority":2})
        else:
            assert symbol == "0011.HK"
            splits, dividends = {}, {}
            table = pd.read_csv(source / "hangseng_digrin.csv")
            sp = pd.read_csv(source / "hangseng_sp_global.csv")
            for _, row in table.iterrows():
                date = pd.Timestamp(row["Ex-dividend date"])
                dividends[date] = float(str(row["Dividend amount (change)"]).split()[0])
            for _, row in sp.iterrows():
                date = pd.Timestamp(row.iloc[0]); amount = float(str(row.iloc[1]).split()[0])
                assert abs(dividends[date] - amount) < 1e-9
        assert frame.index.is_unique and frame.index.is_monotonic_increasing
        frame = frame.loc[frame.index.isin(calendar)]
        raw[symbol] = frame
        cash = pd.Series(0.0, index=frame.index)
        ratios = pd.Series(1.0, index=frame.index)
        for date, ratio in splits.items():
            if date in ratios.index: ratios.at[date] = ratio
        for date, amount in dividends.items():
            if date not in frame.index: continue
            later_ratio = np.prod([ratio for d, ratio in splits.items() if d > date])
            nominal_amount = amount * later_ratio
            if symbol == "0003.HK" and date.year <= 2020:
                # Issuer 2020 annual report: 23c final /12c interim. Yahoo's
                # historic final-bonus records have inconsistent split units.
                nominal_amount = 0.23 if date.month < 8 else 0.12
            cash.at[date] += nominal_amount
            events.append({"symbol":symbol,"date":str(date.date()),"kind":"dividend","amount":nominal_amount,"pay_date":None,
                           "source":str(folder / "yahoo.json") if result else str(source / "hangseng_digrin.csv"),"priority":1})
        growth = (frame.close * ratios + cash).div(frame.close.shift(1))
        growth.iloc[0] = 1.0
        tri[symbol] = growth.cumprod() * float(frame.close.iloc[0])
        if result and symbol not in {"9618.HK", "3690.HK"}:
            future = pd.Series(1.0, index=frame.index)
            for date, ratio in splits.items(): future.loc[future.index < date] *= ratio
            comparison = q.close.reindex(frame.index) * future
            errors = (comparison / frame.close - 1).abs()
            diagnostics.append({"symbol":symbol,"quote_common":int(errors.notna().sum()),"max_nominal_quote_gap":float(errors.max()),
                                "quote_gap_over_0_5pct":int(errors.gt(.005).sum()),"zero_volume":int(frame.volume.eq(0).sum())})
        frame["cash_dividend"] = cash
        frame["split_ratio"] = ratios
    # Economic signal index includes documented distributed assets, not fake cash.
    known = read(ROOT / "research/hk_factor_promotion_20261104/historical_actions_20261105_v1/actions.json")
    for action in known:
        parent, child = action["symbol"], action["child_symbol"]
        date = pd.Timestamp(action["ex_date"])
        ratio = action["ratio_numerator"] / action["ratio_denominator"]
        f = raw[parent]
        growth = (f.close * f.split_ratio + f.cash_dividend).div(f.close.shift(1))
        growth.iloc[0] = 1.0
        # Both distributions must be in the same corrected index.
        for a in known:
            d = pd.Timestamp(a["ex_date"])
            growth.at[d] += raw[a["child_symbol"]].loc[d,"close"] * a["ratio_numerator"] / a["ratio_denominator"] / f.close.shift(1).loc[d]
        tri[parent] = growth.cumprod() * f.close.iloc[0]
        events.append({"symbol":parent,"date":action["ex_date"],"kind":"unsupported","terminal":False,
                       "reason":"IN_SPECIE_DELIVERY_AND_ODD_LOT_CASH_NOT_CERTIFIED","source":action["source_url"],"child_signal_value":float(raw[child].loc[date,"close"] * ratio)})
    events.append({"symbol":"0011.HK","date":"2026-01-26","kind":"merger","amount":155.,"pay_date":None,
                   "hk_cash_merger_contract":True,"last_trade_date":"2026-01-14","notice_date":"2025-12-15",
                   "source":str(HERE / "sources/hangseng_scheme.pdf")})
    # Detect unexplained adjusted-index changes as input gaps, never share counts.
    suspicious = []
    for symbol, series in tri.items():
        if symbol not in adjusted or symbol in {"9618.HK", "3690.HK"}: continue
        left = series.pct_change(fill_method=None)
        right = adjusted[symbol].pct_change(fill_method=None).reindex(left.index)
        # A Yahoo zero-volume placeholder is not an independent traded quote.
        # Both endpoints must be observed trades before it can challenge the
        # frozen primary nominal source or imply an unexplained adjustment.
        vendor = (read(source / symbol / "yahoo.json")["chart"]["result"])[0]
        volume = pd.Series(vendor["indicators"]["quote"][0]["volume"], index=[day(t) for t in vendor["timestamp"]])
        volume = volume.loc[volume.index.isin(calendar)]
        actual = volume.gt(0) & volume.shift(1).gt(0)
        right = right.where(actual.reindex(right.index).fillna(False))
        gaps = (left - right).abs()
        known_dates = {pd.Timestamp(e["date"]) for e in events if e["symbol"] == symbol and e["kind"] != "dividend"}
        for date in gaps.index[gaps.gt(.0075)]:
            if date in known_dates: continue
            event = {"symbol":symbol,"date":str(date.date()),"kind":"unsupported","terminal":False,
                     "reason":"UNEXPLAINED_VENDOR_ADJUSTMENT","source":str(source / symbol / "yahoo.json"),"return_gap":float(gaps[date])}
            events.append(event); suspicious.append(event)
            tri[symbol].at[date] = np.nan
    panel = pd.DataFrame(tri).reindex(calendar)
    lots_source = ROOT / "research/hk_factor_promotion_20261104/data/venue_rules_20261104/ListOfSecurities.xlsx"
    table = pd.read_excel(lots_source, header=2, dtype=str)
    lots = {}
    for _, row in table.iterrows():
        code = str(row["Stock Code"])
        if code.isdigit(): lots[f"{int(code):04d}.HK"] = int(str(row["Board Lot"]).replace(",", ""))
    lots["0011.HK"] = 100  # historical HKEX options table; explicitly tagged backcast scenario
    assert set(symbols) <= lots.keys()
    folder = HERE / "inputs_v3"
    folder.mkdir(exist_ok=False)
    panel.to_csv(folder / "total_return.csv")
    for symbol, frame in raw.items(): frame.to_csv(folder / f"{symbol}.csv", index_label="date")
    save(folder / "events.json", events)
    save(folder / "lots.json", {s:lots[s] for s in symbols})
    save(HERE / "data_quality.json", {"quotes":diagnostics,"unexplained_adjustments":suspicious,"frozen_cohort_size":50,
                                      "row_count":len(panel),"last":str(panel.index[-1].date()),
                                      "current_lot_backcast_not_certified":True,"lots_source":str(lots_source),"lots_source_sha256":sha(lots_source),
                                      "unknown_distribution_events_preserved":2,"delisted_member_retained":True})
    return panel, raw, events, lots, calendar


def compose(scores, labels, states, decisions, horizon):
    blend = lambda names: equal_rank_blend(scores, names)
    short = blend(["core_equity_reversal_5", "academic_strev"])
    mid = blend(["core_momentum_acceleration_231_21", "academic_high52w"])
    long = blend(["core_risk_adjusted_momentum_252_21", "core_low_volatility_63"])
    fixed = short if horizon <= 10 else mid if horizon == 21 else long
    stage = fixed.copy()
    for state, frame in {"trend":mid,"range":short,"risk":long}.items():
        at = states.index[states.eq(state).fillna(False)]
        stage.loc[at] = frame.loc[at]
    weights, log = causal_regime_weights(scores, labels, states, decisions, horizon, window=max(504,14*horizon), min_samples=12)
    return {"acceleration":scores["core_momentum_acceleration_231_21"].reindex(decisions),
            "static":blend(["core_momentum_acceleration_231_21", "academic_high52w", "core_risk_adjusted_momentum_252_21"]).reindex(decisions),
            "horizon":fixed.reindex(decisions),"stage":stage.reindex(decisions),
            "learned":apply_weights(scores, weights, fixed)}, weights, log


def main():
    p = read(HERE / "protocol.json")
    close, raw, events, lots, calendar = data_inputs()
    states = market_states(close["2800.HK"]).state
    out = HERE / "runtime/diagnostics_v3"; out.mkdir(parents=True, exist_ok=False)
    receipts, bridges, calendars = [], {}, {}
    registry = Registry()
    for cohort, symbols in p["cohorts"].items():
        prices = close[symbols]
        scores = {name:registry.compute(name,{"close":prices}) for name in p["factor_ids"]}
        common = prices.notna()
        for frame in scores.values(): common &= frame.notna()
        scores = {name:frame.where(common) for name, frame in scores.items()}
        outputs = {}
        for h in p["horizons"]:
            decisions, execution = decision_calendar(close.index, p["evaluation_start"], h)
            labels = forward_labels(prices, h, events)
            methods, weights, log = compose(scores, labels, states, decisions, h)
            folder = out / cohort / str(h); folder.mkdir(parents=True)
            weights.to_csv(folder / "weights.csv"); log.to_csv(folder / "learning_log.csv")
            calendars[str(h)] = {"decisions":[str(d.date()) for d in decisions],"executions":[str(d.date()) for d in execution]}
            for name, frame in methods.items(): outputs[f"score_{h}_{name}"] = frame
            for offset in (0,h//2):
                positions = close.index.get_indexer(decisions) + offset
                sample = close.index[positions[positions+h < len(close)]]
                mixed, _, _ = compose(scores, labels, states, sample, h)
                all_scores = {**{n:f.reindex(sample) for n,f in scores.items()},**mixed}
                mask = labels.reindex(sample).notna()
                for f in all_scores.values(): mask &= f.notna()
                returns = labels.reindex(sample).where(mask)
                ends = pd.Series(close.index,index=close.index).shift(-h).reindex(sample)
                cut = pd.Timestamp(p["split"])
                slices = {"all":pd.Series(True,index=sample),"train":ends.lt(cut),"replay":pd.Series(sample>=cut,index=sample),
                          "2026":pd.Series(sample>=pd.Timestamp("2026-01-01"),index=sample),
                          **{s:states.reindex(sample).eq(s).fillna(False) for s in ["trend","range","risk"]}}
                for split, selected in slices.items():
                    path = folder / f"offset_{offset}" / split; path.mkdir(parents=True)
                    labels_file = path / "returns.csv"; returns.loc[selected].to_csv(labels_file)
                    for name, score in all_scores.items():
                        factor_file=path / f"{name}.csv"; score.where(mask).loc[selected].to_csv(factor_file)
                        result = __import__('json').loads(FactorAnalysisTool().execute(factor_csv=str(factor_file),return_csv=str(labels_file),
                            output_dir=str(path / "artifacts/factor" / name),n_groups=5))
                        receipts.append({"cohort":cohort,"horizon":h,"offset":offset,"slice":split,"factor":name,"result":result,
                                         "factor_sha256":sha(factor_file),"label_sha256":sha(labels_file)})
            save(out / "factor_receipts.json",receipts)
            print("DIAGNOSTICS",cohort,h,len(receipts),flush=True)
        data = out / cohort / "inputs"; data.mkdir()
        sources=[]; fields=list(outputs)+[f"decision_{h}" for h in p["horizons"]]
        for symbol, frame in raw.items():
            if symbol not in symbols and symbol not in {"2800.HK","9618.HK","3690.HK"}:continue
            frame=frame[["open","high","low","close","volume"]].copy()
            for field, value in outputs.items(): frame[field]=value[symbol].reindex(frame.index) if symbol in value else np.nan
            for h in p["horizons"]:frame[f"decision_{h}"]=frame.index.isin(pd.to_datetime(calendars[str(h)]["decisions"])).astype(int)
            file=data / f"{symbol}.csv";frame.to_csv(file,index_label="date")
            sources.append({"symbol":symbol,"type":"csv","path":str(file),"columns":dict(zip(fields,fields))})
        bridge=out / cohort / "data_bridge.yaml";bridge.write_text(yaml.safe_dump({"sources":sources}));bridges[cohort]=str(bridge)
    source_paths=[Path(__file__),ROOT / "agent/src/factors/horizon_research.py",ROOT / "agent/src/factors/registry.py",
                  ROOT / "agent/src/tools/factor_analysis_tool.py",ROOT / "agent/src/factors/factor_analysis_core.py"]
    source_paths += [Path(importlib.util.find_spec(registry.get(name).module_path).origin) for name in p["factor_ids"]]
    save(HERE / "prepared.json", {"protocol_sha256":sha(HERE / "protocol.json"),"bridges":bridges,"calendars":calendars,
        "settlement_dates":[str(d.date()) for d in xcals.get_calendar("XHKG",start="2017-01-01",end="2027-03-01").sessions if str(d.date()) not in {"2023-07-17","2023-09-01","2023-09-08"}],
        "factor_calls":len(receipts),"input_hashes":{str(f):sha(f) for f in (HERE / "inputs_v3").glob('*') if f.is_file()},
        "source_hashes":{str(f):sha(f) for f in source_paths},
        "bridge_hashes":{str(f):sha(f) for f in out.rglob('*.csv') if '/inputs/' in str(f)},"lots":{s:lots[s] for s in raw}})


if __name__ == "__main__": main()
