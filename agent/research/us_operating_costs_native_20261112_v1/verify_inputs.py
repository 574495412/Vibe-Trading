"""Independent cached raw-fact reconciliation; no prices, labels or account NAV."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
import pandas as pd

from common import HERE, read, save, sha


def number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() else None


def main():
    p = read(HERE / "protocol.json")
    records = read(HERE / "runtime/snapshots/snapshots.json")
    groups = defaultdict(list)
    for row in records:
        groups[row["cik"]].append(row)
    counts = Counter()
    fields_checked = prefix_checks = 0
    concepts = {
        "assets": ["Assets"],
        "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
        "sga": ["SellingGeneralAndAdministrativeExpense"],
    }
    for cik, snapshots in groups.items():
        source = read(Path(p["financial_source_root"]) / (cik + ".json"))
        raw_path = next(path for path in source["sources"] if path.endswith("/companyfacts.json"))
        raw = read(raw_path)
        assert sha(raw_path) == source["sources"][raw_path]
        indexed = defaultdict(list)
        for field, tags in concepts.items():
            for tag in tags:
                for unit, entries in raw.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).items():
                    for entry in entries:
                        indexed[
                            field, entry.get("accn"), entry.get("start"), entry.get("end"), entry.get("form")
                        ].append((unit, entry))
        for row in snapshots:
            now = pd.Timestamp(row["decision_at"])
            state = source["states"].get(row["decision"], {})
            annual = (
                source["annual_records"].get(state.get("accession"))
                if state.get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED"
                else None
            )
            valid = bool(annual and annual.get("available_at"))
            if valid:
                known = pd.Timestamp(annual["available_at"])
                start, end = annual.get("annual_start"), annual.get("period_end")
                valid = (
                    known <= now
                    and (now - known).total_seconds() <= 550 * 86400
                    and not annual.get("annual_start_conflict", True)
                    and bool(start and end)
                    and annual.get("form") in {"10-K", "10-K/A"}
                    and bool(annual.get("accession"))
                )
                if valid:
                    valid = (
                        330 <= (date.fromisoformat(end) - date.fromisoformat(start)).days + 1 <= 400
                        and date.fromisoformat(end) <= now.date()
                    )
            if not valid:
                assert (
                    row["reason"] == "invalid_or_unavailable_annual"
                    and row["strict_ratio"] is None
                    and row["source_zero_ratio"] is None
                )
                counts[row["reason"]] += 1
                continue
            actual = {}
            for field in concepts:
                entries = indexed[field, annual["accession"], None if field == "assets" else start, end, annual["form"]]
                known_entries = [
                    (unit, entry)
                    for unit, entry in entries
                    if entry.get("filed") and date.fromisoformat(entry["filed"]) <= now.date()
                ]
                usd = [entry for unit, entry in known_entries if unit == "USD"]
                values = [number(entry.get("val")) for entry in usd]
                status = "missing" if not known_entries else "wrong_unit" if not usd else "known"
                if usd and any(v is None for v in values):
                    status = "invalid_value"
                elif len(set(values)) > 1:
                    status = "conflict"
                value = values[0] if status == "known" else None
                assert row[field + "_status"] == status and number(row[field]) == value, (cik, row["decision"], field)
                assert len(row["fields"][field]["source_rows"]) == len(usd)
                actual[field] = value
                fields_checked += 1
            assets = actual["assets"]
            skeleton = annual["fields"].get("assets", {})
            evidence = skeleton.get("source_rows", [])
            asset_valid = (
                assets is not None
                and assets > 0
                and skeleton.get("status") == "AVAILABLE"
                and skeleton.get("unit") == "USD"
                and skeleton.get("start") is None
                and skeleton.get("end") == end
                and number(skeleton.get("value")) == assets
                and bool(evidence)
            )
            if asset_valid:
                asset_valid = all(
                    e.get("accn") == annual["accession"]
                    and e.get("form") == annual["form"]
                    and e.get("start") is None
                    and e.get("end") == end
                    and number(e.get("val")) == assets
                    and e.get("filed")
                    and date.fromisoformat(e["filed"]) <= now.date()
                    for e in evidence
                )
            strict = proxy = None
            imputed = False
            if not asset_valid:
                reason = "invalid_or_unverified_assets"
            elif actual["cogs"] is None:
                reason = "unknown_cogs"
            elif actual["sga"] is not None:
                strict = proxy = float((actual["cogs"] + actual["sga"]) / assets)
                reason = "known_strict"
            elif row["sga_status"] == "missing":
                proxy = float(actual["cogs"] / assets)
                imputed = True
                reason = "source_missing_sga_zero_proxy"
                assert row["sga"] is None
            else:
                reason = "unknown_or_conflicting_sga"
            assert row["reason"] == reason and row["sga_imputed_for_source_formula"] == imputed
            for key, expected in [("strict_ratio", strict), ("source_zero_ratio", proxy)]:
                assert (row[key] is None) == (expected is None)
                if expected is not None:
                    assert abs(row[key] - expected) <= 1e-12 * max(1, abs(expected))
            counts[reason] += 1
        # Actual source prefix deletion must not alter either values or missing states.
        # This checks the owning module independently of the scalar reconciliation above.
        from backtest.loaders.sec_operating_costs import admit_operating_costs, index_cost_facts

        sample = snapshots[len(snapshots) // 2]
        state = source["states"].get(sample["decision"], {})
        annual = (
            source["annual_records"].get(state.get("accession"))
            if state.get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED"
            else None
        )
        cutoff = pd.Timestamp(sample["decision_at"]).date()
        prefix = {"facts": {"us-gaap": {}}}
        for tag, body in raw.get("facts", {}).get("us-gaap", {}).items():
            if tag not in set(sum(concepts.values(), [])):
                continue
            prefix["facts"]["us-gaap"][tag] = {
                "units": {
                    unit: [e for e in entries if e.get("filed") and date.fromisoformat(e["filed"]) <= cutoff]
                    for unit, entries in body.get("units", {}).items()
                }
            }
        assert admit_operating_costs(
            annual, index_cost_facts(raw), asof=sample["decision_at"]
        ) == admit_operating_costs(annual, index_cost_facts(prefix), asof=sample["decision_at"])
        prefix_checks += 1
    receipt = read(HERE / "runtime/snapshots/snapshot_receipt.json")
    assert dict(counts) == receipt["reason_counts"] and len(records) == receipt["issuer_months"]
    folder = HERE / "runtime/inputs_recent"
    panels = {
        name: pd.read_csv(folder / (name + ".csv"), index_col=0, parse_dates=True, float_precision="round_trip")
        for name in ["strict_source", "strict_coverage", "zero_source", "zero_coverage", "baseline", "blend"]
    }
    for a, b in [("strict_source", "strict_coverage"), ("zero_source", "zero_coverage"), ("baseline", "blend")]:
        assert panels[a].notna().equals(panels[b].notna())
    cells = 0
    for row in records:
        day = pd.Timestamp(row["decision"])
        for symbol in row["symbols"]:
            eligible = pd.notna(panels["baseline"].at[day, symbol])
            for policy, key in [("strict_source", "strict_ratio"), ("zero_source", "source_zero_ratio")]:
                value = panels[policy].at[day, symbol]
                expected = row[key] if eligible else None
                assert pd.isna(value) == (expected is None)
                if expected is not None:
                    assert np.isclose(value, expected, rtol=1e-12, atol=1e-12)
                cells += 1
    result = dict(
        issuer_months=len(records),
        raw_fact_field_contracts=fields_checked,
        actual_prefix_deletion_checks=prefix_checks,
        security_month_ratio_cells=cells,
        reason_counts=dict(counts),
        strict_and_source_coverage_exact=True,
        blend_eligibility_exact=True,
        source_zero_sga_is_not_reported_zero=True,
        independent_decimal_ratios=True,
        new_data_requests=0,
        historical_first_seen_certified=False,
    )
    save(HERE / "independent_verification.json", result)
    print("VERIFIED_OPERATING_COST_INPUTS", result, flush=True)


if __name__ == "__main__":
    main()
