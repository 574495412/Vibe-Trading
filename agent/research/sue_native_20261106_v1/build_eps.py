"""As-known SEC quarterly EPS snapshots, without future facts or account returns."""
from collections import Counter, defaultdict
from decimal import Decimal
import sys

import exchange_calendars as xcals
import numpy as np
import pandas as pd

from common import HERE, ROOT, RESEARCH as R, read, save, sha

sys.path.insert(0, str(ROOT / "agent"))
from research.reported_shares_inputs_20261105_v1.build import filings  # noqa: E402
from src.factors.registry import Registry  # noqa: E402


def quarter_records(metadata, facts):
    by_acc = {m["accessionNumber"]: m for m in metadata if m["form"] in {"10-K", "10-Q", "10-K/A", "10-Q/A"} and m.get("reportDate") and m.get("acceptanceDateTime")}
    grouped = defaultdict(list)
    for fact in facts:
        m = by_acc.get(fact.get("accn"))
        if not m or not fact.get("start") or fact["end"] != m["reportDate"]:
            continue
        if not 75 <= (pd.Timestamp(fact["end"]) - pd.Timestamp(fact["start"])).days + 1 <= 105:
            continue
        value = Decimal(str(fact["val"]))
        if not value.is_finite():
            continue
        grouped[fact["accn"]].append((fact, value))
    records = []
    for acc, rows in grouped.items():
        m = by_acc[acc]
        available = pd.Timestamp(m["acceptanceDateTime"])
        if available.tzinfo is None:
            raise ValueError("Unknown SEC acceptance timezone")
        available += pd.Timedelta(hours=1)
        choices = {(f["start"], f["end"], v) for f, v in rows}
        conflict = len(choices) != 1 or any(f.get("filed") != m["filingDate"] for f, _ in rows)
        records.append({"accession": acc, "period_end": m["reportDate"], "available_at": available.isoformat(),
                        "start": min(f["start"] for f, _ in rows), "value": None if conflict else str(rows[0][1]),
                        "status": "CONFLICT" if conflict else "AVAILABLE", "source_rows": [f for f, _ in rows]})
    return sorted(records, key=lambda r: (r["period_end"], r["available_at"], r["accession"]))


def select(records, asof):
    known = [r for r in records if pd.Timestamp(r["available_at"]) <= asof and pd.Timestamp(r["period_end"]).date() <= asof.date()]
    if not known:
        return {"status": "NO_KNOWN_QUARTER", "value": None}
    r = max(known, key=lambda r: (r["period_end"], r["available_at"], r["accession"]))
    r = {k: v for k, v in r.items() if k != "source_rows"}
    if (asof.date() - pd.Timestamp(r["period_end"]).date()).days > 183:
        r.update(status="STALE", value=None)
    return r


def main():
    p = read(HERE / "protocol.json")
    assert sha(ROOT / "agent/src/factors/zoo/core/sue_monthly.py") == p["factor_code_sha256"]
    for path, digest in p["input_sha256"].items():
        assert sha(path) == digest, path
    out = HERE / "inputs"
    out.mkdir(exist_ok=False)
    schedule = xcals.get_calendar("XNYS", start="2020-01-01", end="2027-01-01").schedule.loc[p["snapshot_start"]:p["end"]]
    monthends = schedule.groupby(schedule.index.to_period("M")).tail(1)
    dates = monthends.index
    asofs = {str(day.date()): pd.Timestamp(row["close"]) + pd.Timedelta(minutes=5) for day, row in monthends.iterrows()}
    members = p["issuer_members"]
    eps = pd.DataFrame(index=dates, columns=sorted(members), dtype=float)
    admission = pd.DataFrame(False, index=dates, columns=eps.columns)
    unit_events = read(R / "broad_price_units_20261105_v1/normalization_plan.json")["adjustment_histories_as_published"]
    counts = Counter()
    sources = {}
    for number, (cik, symbols) in enumerate(sorted(members.items()), 1):
        folder = R / "broad_universe_source_audit_20261105_v1/sec_raw" / cik
        path = folder / "companyfacts.json"
        metadata = filings(folder, sources)
        receipt = read(path.with_name(path.name + ".receipt.json"))
        assert receipt["status"] == "CAPTURED" and sha(path) == receipt["sha256"]
        sources[str(path)] = sha(path)
        facts = read(path).get("facts", {}).get("us-gaap", {}).get("EarningsPerShareBasic", {}).get("units", {}).get("USD/shares", [])
        records = quarter_records(metadata, facts)
        snapshots = {}
        for day in dates:
            label = str(day.date())
            s = select(records, asofs[label])
            snapshots[label] = s
            counts[s["status"]] += 1
            if s["value"] is not None:
                eps.loc[day, cik] = float(s["value"])
        blocked = {}
        for i, day in enumerate(dates):
            if i < 35:
                continue
            history = [snapshots[str(t.date())] for t in dates[i - 35:i + 1]]
            if not all(h["value"] is not None for h in history):
                blocked[str(day.date())] = "incomplete36snapshot_history"
                continue
            earliest = min(h["start"] for h in history)
            actions = [e for s in symbols for e in unit_events.get(s, []) if earliest <= e["date"] <= str(day.date())]
            if actions:
                blocked[str(day.date())] = "unit_change_in_snapshot_history"
            else:
                admission.loc[day, cik] = True
        save(out / "issuers" / f"{cik}.json", {"symbols": symbols, "records": records, "snapshots": snapshots, "blocked": blocked})
        if number % 100 == 0:
            print("EPS issuers", number, flush=True)
    eps.index.name = "date"
    eps.to_csv(out / "eps_snapshots.csv")
    raw = Registry().compute("core_sue_monthly", {"fund:basic_eps_snapshot": eps})
    admitted = raw.where(admission)
    raw.to_csv(out / "raw_sue.csv")
    admitted.to_csv(out / "admitted_sue.csv")
    admission.to_csv(out / "unit_admission.csv")
    # Independent scalar equation check; no registry implementation reused.
    checked = 0
    for i in range(35, len(eps)):
        for cik in eps.columns:
            values = eps[cik].iloc[i - 35:i + 1].to_list()[::-1]
            if not all(np.isfinite(v) for v in values):
                assert pd.isna(raw.iloc[i][cik])
                continue
            differences = [values[j] - values[j + 12] for j in range(0, 24, 3)]
            mean = sum(differences) / 8
            variance = sum((d - mean) ** 2 for d in differences) / 8
            if variance == 0:
                assert pd.isna(raw.iloc[i][cik])
            else:
                assert np.isclose(raw.iloc[i][cik], differences[0] / variance ** 0.5, rtol=1e-12, atol=1e-12)
                checked += 1
    save(HERE / "eps_receipt.json", {"snapshot_counts": dict(counts), "months": len(dates), "linked_issuers": len(members), "original_denominator": 500,
        "raw_valid_cells": int(raw.notna().sum().sum()), "admitted_valid_cells": int(admitted.notna().sum().sum()), "scalar_formula_cells_verified": checked,
        "sources": sources, "files": {str(f): sha(f) for f in out.glob("*.csv")}, "protocol_sha256": sha(HERE / "protocol.json"),
        "limitations": ["Known-accession companyfacts snapshot, not historical SEC API snapshots", "No full-file original HTML authentication of every EPS fact", "DirectQ4 absent may retain previousquarter; source data provider differs", "Unit-change filter uses only effectiveevents bydecision, not exhaustive prospective split announcements"]})
    print({"raw": int(raw.notna().sum().sum()), "admitted": int(admitted.notna().sum().sum()), "scalar_checked": checked})


if __name__ == "__main__":
    main()
