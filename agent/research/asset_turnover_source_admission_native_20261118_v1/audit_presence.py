"""Read cached source bytes and report presence bounds; never compute a factor.

Only this checkpoint's inventory is written. No source, native owner, Registry,
hypothesis, account, or previous experiment is mutated.
"""
from __future__ import annotations

import collections
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sys


STUDY = Path(__file__).resolve().parent
REPO = STUDY.parents[2]
PROTOCOL = STUDY / "protocol.json"


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def load_pinned(relative: str, expected: str | None = None):
    path = REPO / relative
    body = path.read_bytes()
    actual = digest(body)
    if expected is not None and actual != expected:
        raise ValueError(f"Pinned input SHA mismatch: {relative}")
    return json.loads(body), {"path": relative, "sha256": actual}


def month_sequence(first: str, count: int) -> list[str]:
    year, month = map(int, first.split("-"))
    ordinal = year * 12 + month - 1
    return [f"{n // 12:04}-{n % 12 + 1:02}" for n in range(ordinal, ordinal + count)]


def back_years(month: str, years: int) -> str:
    year, number = map(int, month.split("-"))
    return f"{year - years:04}-{number:02}"


def main() -> int:
    protocol, protocol_source = load_pinned(str(PROTOCOL.relative_to(REPO)))
    plan, membership_source = load_pinned(**{
        "relative": protocol["membership"]["path"],
        "expected": protocol["membership"]["sha256"],
    })
    source_file = REPO / protocol["source_kernel"]["path"]
    if digest(source_file.read_bytes()) != protocol["source_kernel"]["sha256"]:
        raise ValueError("Source kernel SHA mismatch")
    members = {cik: labels[0] for cik, labels in plan["issuer_members"].items()
               if len(labels) == 1}
    if len(members) != 495:
        raise ValueError("Exact 495 single-label issuer membership required")

    strict = {field: tuple(tags) for field, tags in protocol["strict_anchor_tags"].items()}
    permissive = dict(strict)
    for field, tags in protocol["unadmitted_permissive_extensions"].items():
        if field in permissive:
            permissive[field] = (*permissive[field], *tags)
    direct = tuple(protocol["intan_presence_routes"]["direct"])
    components = tuple(tuple(tags) for tags in protocol["intan_presence_routes"]["complete_disjoint_components"])
    sales = tuple(protocol["sales_tags"])
    tags = set(sales) | set(direct)
    for group in permissive.values():
        tags.update(group)
    for group in components:
        tags.update(group)

    def complete_tags(found: set[str], groups) -> bool:
        return (all(set(alternatives) & found for alternatives in groups.values())
                and (bool(set(direct) & found)
                     or any(set(parts) <= found for parts in components)))

    def combine_report_keys(index, groups):
        result = None
        for alternatives in groups.values():
            keys = set().union(*(index.get(tag, set()) for tag in alternatives))
            result = keys if result is None else result & keys
        intangible = set().union(*(index.get(tag, set()) for tag in direct))
        for parts in components:
            joint = None
            for tag in parts:
                values = set(index.get(tag, set()))
                joint = values if joint is None else joint & values
            intangible |= joint
        return result & intangible

    ever = collections.Counter()
    literal_tags = collections.Counter()
    annual_any = collections.Counter()
    report_any = collections.Counter()
    fields_monthly = {name: {} for name in ["strict_anchor", "unadmitted_permissive"]}
    bounds = {name: {"current": collections.Counter(), "all_0_12_24": collections.Counter()}
              for name in fields_monthly}
    any_issuers = {name: set() for name in fields_monthly}
    raw_sources = []
    selection_sources = []
    definitions = {}
    expected_months = month_sequence("2021-03", 66)
    target_months = month_sequence("2023-03", 42)

    for cik, symbol in sorted(members.items()):
        raw_path = f"{protocol['cached_sources']['companyfacts_root']}/{cik}/companyfacts.json"
        raw, raw_source = load_pinned(raw_path)
        raw_sources.append(raw_source)
        facts = raw.get("facts", {}).get("us-gaap", {})
        found = set(facts)
        for tag in tags:
            if tag in found:
                literal_tags[tag] += 1
                definitions.setdefault(tag, {
                    "label": facts[tag].get("label"),
                    "description": facts[tag].get("description"),
                    "example_source": raw_source,
                })
        for field, alternatives in permissive.items():
            if set(alternatives) & found:
                ever[field] += 1
        if set(direct) & found:
            ever["intan_direct"] += 1
        if bool(set(direct) & found) or any(set(parts) <= found for parts in components):
            ever["intan_complete"] += 1
        if set(sales) & found:
            ever["sales"] += 1
        for name, groups in [("strict_anchor", strict), ("unadmitted_permissive", permissive)]:
            if complete_tags(found, groups):
                ever[name + "_8"] += 1
                if set(sales) & found:
                    ever[name + "_9"] += 1

        # These sets contain source identities only, never accounting balances.
        index = {}
        for tag in tags:
            keys = set()
            for row in facts.get(tag, {}).get("units", {}).get("USD", []):
                if row.get("form") not in {"10-K", "10-K/A"}:
                    continue
                try:
                    filed = date.fromisoformat(row["filed"])
                    end = date.fromisoformat(row["end"])
                    if filed > date(2026, 9, 30):
                        continue
                    if isinstance(row.get("val"), bool) or not math.isfinite(float(row["val"])):
                        continue
                    if tag in sales:
                        if not 330 <= (end - date.fromisoformat(row["start"])).days + 1 <= 400:
                            continue
                    elif row.get("start") is not None:
                        continue
                except (TypeError, ValueError, OverflowError, KeyError):
                    continue
                if not isinstance(row.get("accn"), str) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", row["accn"]):
                    continue
                keys.add((row["accn"], row["end"], row["form"], row["filed"]))
            index[tag] = keys

        for field, alternatives in permissive.items():
            if any(index[tag] for tag in alternatives):
                annual_any[field] += 1
        report_sets = {
            "strict_anchor": combine_report_keys(index, strict),
            "unadmitted_permissive": combine_report_keys(index, permissive),
        }
        sales_keys = set().union(*(index[tag] for tag in sales))
        for name, keys in report_sets.items():
            if keys:
                report_any[name + "_8"] += 1
            if keys & sales_keys:
                report_any[name + "_9"] += 1

        selection_path = f"{protocol['cached_sources']['annual_selection_proofs_root']}/{cik}.json"
        selected, selection_source = load_pinned(selection_path)
        selection_sources.append(selection_source)
        if [state["decision"][:7] for state in selected["states"]] != expected_months:
            raise ValueError(f"Complete 66-month native source grid required: {cik}")
        states = {}
        for state in selected["states"]:
            proof = selected["proofs"][state["proof_sha256"]]
            key = (proof.get("accession"), proof.get("period_end"), proof.get("form"), proof.get("filed"))
            now = datetime.fromisoformat(state["asof"])
            usable = bool(proof.get("available_at")) and proof.get("form") in {"10-K", "10-K/A"}
            if usable:
                available = datetime.fromisoformat(proof["available_at"])
                usable = (available <= now and (now - available).total_seconds() <= 550 * 86400
                          and proof["period_end"] <= str(now.date())
                          and proof["filed"] <= str(now.date()))
            states[state["decision"][:7]] = {
                name: usable and key in keys for name, keys in report_sets.items()
            } | {"sales": usable and key in sales_keys}

        for name in report_sets:
            field_flags = []
            for month in target_months:
                current = states[month]
                prior12 = states[back_years(month, 1)]
                prior24 = states[back_years(month, 2)]
                current_flag = current[name] and current["sales"]
                all_flag = (current_flag and prior12[name] and prior24[name] and prior12["sales"])
                bounds[name]["current"][month] += int(current_flag)
                bounds[name]["all_0_12_24"][month] += int(all_flag)
                field_flags.append(bool(all_flag))
                if all_flag:
                    any_issuers[name].add(cik)
            fields_monthly[name][cik] = {"symbol": symbol, "necessary_presence": field_flags}

    reference = protocol["cached_sources"]
    baseline, baseline_source = load_pinned(reference["baseline_hash_reference"], reference["baseline_hash_reference_sha256"])
    original_financial = baseline["original14financial_files_exact"]
    if len(original_financial) != 14:
        raise ValueError("Exactly 14 existing financial files required")
    financial_checks = []
    for path, expected in sorted(original_financial.items()):
        actual = digest(Path(path).read_bytes())
        financial_checks.append({"path": path, "expected_sha256": expected,
                                 "actual_sha256": actual, "exact": actual == expected})
    if not all(item["exact"] for item in financial_checks):
        raise ValueError("Existing baseline financial bytes changed")

    sys.path.insert(0, str(REPO / "agent"))
    from src.factors.registry import Registry

    registry = Registry()
    registry_matches = []
    for factor_id in registry.list():
        if re.search(r"asset.?turnover|chasset|net.?operating.?assets|DeltaATO|delta.?ato|\bNOA\b",
                     json.dumps(registry.get(factor_id).meta), re.I):
            registry_matches.append(factor_id)

    owner_paths = [
        "agent/backtest/loaders/annual_operating_inputs.py",
        "agent/backtest/loaders/annual_gross_profit_inputs.py",
        "agent/backtest/loaders/annual_investment_inputs.py",
        "agent/backtest/loaders/sec_common_equity.py",
        "agent/backtest/loaders/_fundamental_schema.py",
        "agent/src/factors/registry.py",
    ]
    summaries = {}
    for name, group in bounds.items():
        summaries[name] = {"any_issuer_count": len(any_issuers[name])}
        for window, counts in group.items():
            summaries[name][window] = {
                "total_stock_months": sum(counts.values()), "month_min": min(counts.values()),
                "month_max": max(counts.values()), "monthly": dict(sorted(counts.items())),
            }

    output = {
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "SOURCE_INPUT_ADMISSION_TERMINATED_NO_FACTOR_OR_ACCOUNT",
        "protocol": protocol_source, "membership": membership_source,
        "source_kernel": protocol["source_kernel"],
        "issuer_count": len(members), "raw_facts_sources_rehashed": len(raw_sources),
        "annual_selection_sources_rehashed": len(selection_sources),
        "strict_anchor_tags": strict,
        "unadmitted_permissive_tags": permissive,
        "literal_tag_ever_counts": dict(sorted(literal_tags.items())),
        "ever_presence_bounds": dict(sorted(ever.items())),
        "annual_USD_point_any_permissive_field_counts": dict(sorted(annual_any.items())),
        "same_report_any_presence_bounds": dict(sorted(report_any.items())),
        "calendar_presence_bounds": summaries,
        "month_axis": target_months,
        "necessary_presence_by_issuer": fields_monthly,
        "definitions_from_original_cached_SEC_bytes": definitions,
        "source_manifests": {"companyfacts": raw_sources, "native_annual_selection": selection_sources},
        "native_owner_sources_read_only": [{"path": path, "sha256": digest((REPO / path).read_bytes())}
                                           for path in owner_paths],
        "Registry_read_only_metadata_audit": {
            "loaded_count": len(registry.list()), "health": registry.health(),
            "asset_turnover_NOA_metadata_matches": registry_matches,
            "note": "Metadata search only; no factor compute, registration, or mutation. Old reference PS/ChAssetTurnover source-admission failures are not Registry factors.",
        },
        "original14financial_reference": baseline_source,
        "original14financial_exact_count": sum(item["exact"] for item in financial_checks),
        "original14financial_checks": financial_checks,
        "interpretation": protocol["presence_rules"]["limits"],
        "mapping_risks": [
            "AccountsReceivableNetCurrent is customer/trade narrower than aggregate current receivables; a source-RECT equivalence has not been established.",
            "OtherAssetsCurrent and prepaid-plus-other aggregates can differ in financial-statement scope; permissive use is not an admitted alias.",
            "Finite-lived intangibles alone omit indefinite-lived intangibles and goodwill; components must be complete and nonoverlapping in the exact same report.",
            "AccountsPayableAndAccruedLiabilitiesCurrent cannot replace ap plus lco without proving scope and avoiding double counting.",
            "No numeric alias agreement, denominator eligibility, or derived-signal calculation is performed; necessary bounds may shrink further.",
        ],
        "B_values_computed": 0, "ATO_values_computed": 0, "DeltaATO_values_computed": 0,
        "factor_analysis_calls": 0, "new_Registry_entries": 0, "new_hypotheses": 0,
        "new_configs": 0, "new_accounts": 0, "new_SEC_requests": 0,
        "new_corporate_action_requests": 0, "new_dividend_requests": 0,
        "native_owner_changes": 0, "orders": False, "goal_complete": False,
    }
    inventory = STUDY / "inventory.json"
    if inventory.exists():
        raise FileExistsError("Preserve the existing inventory; use a separate attempt file if a rerun is needed")
    inventory.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": output["status"], "issuer_count": len(members),
                      "source_counts": [len(raw_sources), len(selection_sources)],
                      "ever": dict(ever), "same_report": dict(report_any),
                      "calendar_presence_bounds": summaries,
                      "original14financial_exact_count": output["original14financial_exact_count"],
                      "Registry_count": len(registry.list()),
                      "new_factor_values_or_accounts": 0,
                      "inventory_sha256": digest(inventory.read_bytes())}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
