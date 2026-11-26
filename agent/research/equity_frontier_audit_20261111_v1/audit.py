"""Summarize existing native equity accounts without constructing an account."""
from collections import defaultdict
from pathlib import Path
import csv
import hashlib
import json
import sqlite3

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FINANCIAL = ("equity.csv", "fills.jsonl", "trades.csv", "positions.csv", "target_positions.csv",
             "cash_account_journal.json", "corporate_action_journal.json")
QUOTE_COLUMNS = ("open", "high", "low", "close", "volume", "active", "core_member")


def read(path):
    return json.loads(Path(path).read_text())


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class Inputs:
    def __init__(self):
        self.quotes, self.files, self.databases = {}, {}, {}

    def file_hash(self, path):
        stat = path.stat()
        key = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
        if key not in self.files:
            self.files[key] = sha(path)
        return self.files[key]

    def quote_hash(self, path, first, last):
        stat = path.stat()
        key = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, str(first), str(last)
        if key in self.quotes:
            return self.quotes[key]
        with path.open() as stream:
            header = next(csv.reader(stream))
        columns = [name for name in QUOTE_COLUMNS if name in header]
        assert set(QUOTE_COLUMNS[:5]).issubset(columns), path
        frame = pd.read_csv(path, usecols=[header[0], *columns], index_col=0, float_precision="round_trip")
        frame.index = pd.to_datetime(frame.index, utc=True)
        assert frame.index.is_unique and frame.index.is_monotonic_increasing
        prior = frame.index[frame.index < first]
        begin = prior[-1] if len(prior) else first
        frame = frame.loc[begin:last, columns]
        values = frame.to_numpy(dtype="<f8", copy=True)
        values[np.isnan(values)] = np.nan
        value = hashlib.sha256()
        value.update(json.dumps(columns).encode())
        value.update(frame.index.asi8.astype("<i8").tobytes())
        value.update(values.tobytes(order="C"))
        self.quotes[key] = value.hexdigest()
        return self.quotes[key]

    def database(self, run):
        path = next((p / "strategy_store.db" for p in run.parents if (p / "strategy_store.db").exists()), None)
        if path is None:
            raise ValueError("No owning native strategy store")
        if path not in self.databases:
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                records = [dict(row) for row in db.execute("select * from bench_history")]
                states = dict(db.execute("select id,status from artifacts"))
            self.databases[path] = records, states
        return path, self.databases[path]


def inspect(row, source, cache):
    run = Path(row["run_dir"]).resolve()
    if not run.is_relative_to(ROOT / "agent/research"):
        raise ValueError("Run is outside the research root")
    config = read(run / "config.json")
    if str(config.get("interval", "1D")).lower() != "1d":
        raise ValueError("Outside daily research scope")
    if config.get("us_cash_account"):
        market = "US"
    elif config.get("hk_cash_account"):
        market = "HK"
    else:
        raise ValueError("No explicit equity cash account contract")
    state = read(run / "state.json")["status"]
    if state != "success":
        raise ValueError("Native run is terminal without successful return evidence: " + state)
    artifact = config["artifact_id"]
    database, (records, statuses) = cache.database(run)
    benches = [r for r in records if r["artifact_id"] == artifact and Path(r["run_dir"]).resolve() == run]
    if len(benches) != 1:
        raise ValueError(f"Expected exactly one actual matching bench, got {len(benches)}")
    nav = pd.read_csv(run / "artifacts/equity.csv", index_col=0, float_precision="round_trip").equity
    nav.index = pd.to_datetime(nav.index, utc=True)
    assert nav.index.is_unique and nav.index.is_monotonic_increasing and nav.gt(0).all()
    initial = float(config["initial_cash"])
    years = (nav.index[-1] - nav.index[0]).total_seconds() / (86400 * 365.25)
    assert initial > 0 and years > 0
    cagr = float((nav.iloc[-1] / initial)**(1 / years) - 1)
    values = np.r_[initial, nav.to_numpy()]
    drawdown = float(np.min(values / np.maximum.accumulate(values) - 1))
    assert abs(drawdown - benches[0]["max_drawdown"]) < 2e-6, (run, drawdown, benches[0]["max_drawdown"])
    financial = {name: cache.file_hash(run / "artifacts" / name) for name in FINANCIAL}
    quote_files = sorted((run / "artifacts").glob("ohlcv_*.csv"))
    assert quote_files
    observed = {p.name: cache.quote_hash(p, nav.index[0], nav.index[-1]) for p in quote_files}
    contract = {key: value for key, value in config.items() if key not in ("artifact_id", "bench_type")}
    signature = digest(dict(config=contract, observed_native_quotes=observed))
    date = nav.index[0].strftime("%Y-%m-%d")
    return dict(study=source["study"], policy=row.get("policy", row.get("variant", row.get("key", "unknown"))),
        key=row.get("key"), cohort=row.get("cohort"), cost=row.get("cost"), claim=row.get("claim"),
        run_dir=str(run), database=str(database), artifact_id=artifact, artifact_status=statuses[artifact],
        actual_bench_count=1, interval="1D", market=market, capital=initial,
        start=date, end=nav.index[-1].strftime("%Y-%m-%d"), equity_rows=len(nav),
        calendar_cagr=cagr, max_drawdown=drawdown, final_nav=float(nav.iloc[-1]),
        contract_signature=signature, config_sha256=sha(run / "config.json"),
        quote_signature=digest(observed), financial_sha256=financial, financial_signature=digest(financial),
        source_report=str(source["path"]), source_report_sha256=source["sha256"],
        retrospective_preformation_US=(market == "US" and date < "2023-01-01"),
        independent_oos=False, qualified_for_promotion=False)


def main():
    protocol = read(HERE / "protocol.json")
    assert not (HERE / "results.json").exists()
    cache = Inputs()
    references, excluded, unique, duplicate_references = [], [], {}, []
    for source in protocol["sources"]:
        assert sha(source["path"]) == source["sha256"]
        data = read(source["path"])
        for key in source["account_keys"]:
            for row in data[key]:
                if not isinstance(row, dict) or not row.get("run_dir"):
                    excluded.append(dict(study=source["study"], reason="No referenced native run directory"))
                    continue
                run = str(Path(row["run_dir"]).resolve())
                if run in unique:
                    duplicate_references.append(dict(run_dir=run, repeated_study=source["study"]))
                    continue
                try:
                    record = inspect(row, source, cache)
                except Exception as error:
                    excluded.append(dict(study=source["study"], run_dir=run, reason=str(error), return_evidence="UNKNOWN_OR_OUTSIDE_SCOPE"))
                    continue
                unique[run] = record
                references.append(record)
        print("AUDITED_REPORT", source["study"], "runs", len(references), "excluded", len(excluded), flush=True)
    groups = defaultdict(list)
    for row in references:
        groups[row["contract_signature"]].append(row)
    output = []
    for signature, rows in sorted(groups.items()):
        economic = {}
        for row in rows:
            path = economic.setdefault(row["financial_signature"], dict(representative=row, aliases=[]))
            path["aliases"].append(dict(study=row["study"], policy=row["policy"], run_dir=row["run_dir"]))
        candidates = list(economic.values())
        frontier = []
        for candidate in candidates:
            row = candidate["representative"]
            dominated = any(
                other["representative"]["calendar_cagr"] >= row["calendar_cagr"]
                and other["representative"]["max_drawdown"] >= row["max_drawdown"]
                and (other["representative"]["calendar_cagr"] > row["calendar_cagr"]
                     or other["representative"]["max_drawdown"] > row["max_drawdown"])
                for other in candidates)
            if not dominated:
                frontier.append(candidate)
        views = []
        for rule in protocol["illustrative_views"]:
            matches = [c for c in candidates if abs(c["representative"]["max_drawdown"]) <= rule["maximum_drawdown"]
                       and (rule["minimum_cagr"] is None or c["representative"]["calendar_cagr"] >= rule["minimum_cagr"])]
            best = max(matches, key=lambda c: c["representative"]["calendar_cagr"]) if matches else None
            views.append(dict(rule=rule, descriptive_matches=len(matches), best=best))
        first = rows[0]
        output.append(dict(signature=signature, market=first["market"], capital=first["capital"],
            start=first["start"], end=first["end"], cost_labels=sorted({str(r["cost"]) for r in rows}),
            claim_labels=sorted({str(r["claim"]) for r in rows}), native_runs=len(rows), unique_financial_paths=len(candidates),
            retrospective_preformation_US=first["retrospective_preformation_US"],
            frontier=sorted(frontier, key=lambda c: -c["representative"]["calendar_cagr"]), views=views))
    save(HERE / "results.json", dict(source_reports=len(protocol["sources"]), actual_native_runs=len(references),
        duplicate_report_references=duplicate_references, excluded=excluded, accounts=references,
        exact_contract_groups=output, unique_financial_paths=sum(g["unique_financial_paths"] for g in output),
        no_global_winner_claim=True, no_new_account_simulation=True, independent_oos=False, broader_goal_complete=False))
    print("FRONTIER_AUDITED", len(references), "groups", len(output), "excluded", len(excluded), flush=True)


if __name__ == "__main__":
    main()
