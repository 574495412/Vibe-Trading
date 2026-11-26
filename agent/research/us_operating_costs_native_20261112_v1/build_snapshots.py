"""Cached issuer disclosures into native monthly annual-cost inputs only."""

from collections import Counter
from pathlib import Path

import pandas as pd

from common import HERE, read, save, sha
from backtest.loaders.sec_operating_costs import index_cost_facts, admit_operating_costs


def main():
    p = read(HERE / "protocol.json")
    for path, digest in p["inputs"].items():
        assert sha(path) == digest, path
    parent = read(p["parent_prepared"])["markets"]["US"]
    dates = parent["calendars"]["monthly"]["decisions"]
    clocks = {day: read(p["snapshot_clocks"])[day]["asof"] for day in []}
    clock_source = read(p["snapshot_clocks"])
    clocks = {day: clock_source[day]["asof"] for day in dates}
    members = read(p["issuer_plan"])["issuer_members"]
    symbols = set(pd.read_csv(p["price_label_path"], nrows=0).columns[1:])
    out = HERE / "runtime/snapshots"
    out.mkdir(exist_ok=False)
    dependencies = dict(p["inputs"])
    records = []
    counts = Counter()
    source_fields = 0
    for number, (cik, names) in enumerate(sorted(members.items())):
        stocks = [s + ".US" for s in names if s + ".US" in symbols]
        if not stocks:
            continue
        file = Path(p["financial_source_root"]) / (cik + ".json")
        source = read(file)
        dependencies[str(file)] = sha(file)
        for path, digest in source["sources"].items():
            assert sha(path) == digest, path
            dependencies[path] = digest
        facts_paths = [path for path in source["sources"] if path.endswith("/companyfacts.json")]
        assert len(facts_paths) == 1
        facts = read(facts_paths[0])
        index = index_cost_facts(facts)
        for day in dates:
            state = source["states"].get(day, {})
            annual = (
                source["annual_records"].get(state.get("accession"))
                if state.get("status") == "DISCLOSURE_CHECKED_NOT_SECURITY_ADMITTED"
                else None
            )
            admitted = admit_operating_costs(
                annual,
                index,
                asof=clocks[day],
                max_age_days=p["operating_cost_parameters"]["max_availability_age_days"],
            )
            record = dict(
                cik=cik,
                symbols=stocks,
                decision=day,
                decision_at=clocks[day],
                selected_state_status=state.get("status"),
                **admitted,
            )
            records.append(record)
            counts[admitted["reason"]] += 1
            source_fields += sum(len(row["source_rows"]) for row in admitted.get("fields", {}).values())
        if number % 50 == 0:
            print("ANNUAL_COSTS", number, "issuers", len(records), "snapshots", flush=True)
    save(out / "snapshots.json", records)
    save(
        out / "snapshot_receipt.json",
        dict(
            issuer_months=len(records),
            decision_dates=dates,
            reason_counts=dict(counts),
            source_field_rows=source_fields,
            source_dependencies=dependencies,
            asof_from_existing_monthly_archive=True,
            new_sec_requests=0,
            new_corporate_action_requests=0,
            securities_share_their_mapped_issuer_ratio=True,
            first_seen_certified=False,
        ),
    )
    print("COST_SNAPSHOTS_COMPLETE", len(records), dict(counts), flush=True)


if __name__ == "__main__":
    main()
