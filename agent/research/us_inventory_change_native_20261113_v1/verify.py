"""Independent raw-fact, source-mask and native predictive output readback."""
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src.factors.registry import Registry

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text())


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def number(value):
    try:
        x = Decimal(str(value))
        return x if x.is_finite() else None
    except Exception:
        return None


def main():
    protocol = read(HERE / "protocol.json")
    clocks = read(protocol["snapshot_clocks"])
    source_cells, statuses, nonempty_future_sources, future_rows = 0, 0, 0, 0
    for p in (HERE / "runtime/snapshots").glob("*.json"):
        issuer = read(p)
        source = read(Path(protocol["financial_source_root"]) / p.name)
        files = [f for f in source["sources"] if f.endswith("/companyfacts.json")]
        gaap = read(files[0])["facts"]["us-gaap"]
        relevant = [r for tag in ["InventoryNet", "Assets"] for rows in gaap.get(tag, {}).get("units", {}).values() for r in rows]
        n = sum(r.get("filed", "9999") > "2024-12-31" for r in relevant)
        nonempty_future_sources += bool(n)
        future_rows += n
        for state in issuer["states"]:
            proof = issuer["proofs"][state["proof_sha256"]]
            assert hashlib.sha256(json.dumps(proof, sort_keys=True, allow_nan=False).encode()).hexdigest() == state["proof_sha256"]
            stamp = pd.Timestamp(clocks[state["decision"]]["asof"])
            annual = source["annual_records"].get(state["selected_state"].get("accession")) if state["selected_state"].get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED" else None
            good = bool(annual and not annual["annual_start_conflict"] and annual.get("annual_start") and annual.get("period_end"))
            extracted = {}
            if good:
                available = pd.Timestamp(annual["available_at"])
                start, end = date.fromisoformat(annual["annual_start"]), date.fromisoformat(annual["period_end"])
                previous = (start - timedelta(days=1)).isoformat()
                good = (available <= stamp <= available + pd.Timedelta(days=550) and 330 <= (end-start).days+1 <= 400
                        and end <= stamp.date() and annual["form"] in {"10-K", "10-K/A"})
                for field, tag, endpoint in [("inventory", "InventoryNet", end.isoformat()), ("previous_inventory", "InventoryNet", previous),
                                              ("assets", "Assets", end.isoformat()), ("previous_assets", "Assets", previous)]:
                    candidates = [r for r in gaap.get(tag, {}).get("units", {}).get("USD", []) if r.get("accn") == annual["accession"]
                                  and not r.get("start") and r.get("end") == endpoint and r.get("form") == annual["form"]
                                  and r.get("filed") and date.fromisoformat(r["filed"]) <= stamp.date()]
                    values = [number(r.get("val")) for r in candidates]
                    value = values[0] if values and None not in values and len(set(values)) == 1 else None
                    if value is None or (value < 0 if tag == "InventoryNet" else value <= 0):
                        good = False
                    extracted[field] = value
                    if field.endswith("assets"):
                        skeleton = annual["fields"].get(field, {})
                        evidence = skeleton.get("source_rows", [])
                        good &= (skeleton.get("status") == "AVAILABLE" and skeleton.get("unit") == "USD" and skeleton.get("start") is None
                                 and skeleton.get("end") == endpoint and number(skeleton.get("value")) == value and bool(evidence))
                        good &= all(r.get("accn") == annual["accession"] and r.get("start") is None and r.get("end") == endpoint
                                    and r.get("form") == annual["form"] and number(r.get("val")) == value
                                    and r.get("filed") and date.fromisoformat(r["filed"]) <= stamp.date() for r in evidence)
            assert (proof["status"] == "KNOWN_FIELDS") == good, (p.name, state["decision"], proof["reason"])
            statuses += 1
            if good:
                for name, value in extracted.items():
                    assert Decimal(proof["fields"][name]["value"]) == value
                    source_cells += 1
    inputs = {"fund:" + name: pd.read_csv(HERE / "runtime" / ("fund_" + name + ".csv"), index_col=0, parse_dates=True, float_precision="round_trip")
              for name in ["annual_inventory", "previous_annual_inventory", "annual_assets", "previous_annual_assets"]}
    registry, cutoff = Registry(), pd.Timestamp("2024-12-31")
    original = registry.compute(protocol["factor_id"], inputs)
    changed = {k: v.copy() for k,v in inputs.items()}
    for k,v in changed.items():
        v.loc[v.index > cutoff] *= 7 if "inventory" in k else 13
    pd.testing.assert_frame_equal(original.loc[:cutoff], registry.compute(protocol["factor_id"], changed).loc[:cutoff], check_exact=True)
    pd.testing.assert_frame_equal(original.loc[:cutoff], registry.compute(protocol["factor_id"], {k:v.loc[:cutoff] for k,v in inputs.items()}), check_exact=True)
    group_cells, max_error, stats = 0, 0., []
    for split in ["all", "first_half", "second_half"]:
        folder = HERE / "runtime" / split
        factor = pd.read_csv(folder / "factor.csv", index_col=0)
        labels = pd.read_csv(folder / "returns.csv", index_col=0)
        nav = pd.read_csv(folder / "analysis/group_equity.csv", index_col=0)
        running, ics = np.ones(5), []
        for day in nav.index:
            aligned = pd.DataFrame(dict(f=factor.loc[day], r=labels.loc[day])).dropna()
            ordered = aligned.sort_values("f", kind="stable")
            groups = np.searchsorted(np.linspace(1, len(ordered), 6)[1:], np.arange(1, len(ordered)+1), side="left")
            for g in range(5):
                values = ordered.r.to_numpy()[groups == g]
                running[g] *= 1 + sum(float(v) for v in values) / len(values)
                error = abs(running[g] - nav.at[day, f"Group_{g+1}"])
                assert error < 1e-12
                max_error = max(error, max_error)
                group_cells += 1
            ics.append(float(spearmanr(aligned.f, aligned.r).statistic))
        expected = dict(ic_mean=float(np.mean(ics)), ic_std=float(np.std(ics, ddof=1)), ir=float(np.mean(ics)/np.std(ics, ddof=1)), ic_positive_ratio=float(np.mean(np.array(ics)>0)))
        observed = read(folder / "analysis/ic_summary.json")
        for key, value in expected.items():
            assert abs(value-observed[key]) < .000051, (split, key)
        stats.append(dict(split=split, independent=expected, reported=observed))
    assert statuses == 20790 and source_cells == 47456 and group_cells == 420
    save(HERE / "independent_verification.json", dict(
        issuer_month_statuses_checked=statuses, known_source_field_cells_checked=source_cells,
        future_row_counts_after_2024_12_31=future_rows, source_issuers_with_nonempty_future_rows=nonempty_future_sources,
        issuer_checks_include_sources_without_future_rows=True,
        real_factor_future_input_perturbation_and_truncation_exact=True,
        native_group_NAV_cells=group_cells, max_absolute_group_NAV_error=max_error, native_IC_checks=stats,
        no_funded_account_return_computed=True,
    ))
    print("INDEPENDENT_INVENTORY_VERIFIED", statuses, "states;", source_cells, "fields;", group_cells, "native group NAV points")


if __name__ == "__main__":
    main()
