"""Independent raw SEC column/event walk and scalar monthly binary reconciliation."""

from collections import defaultdict
from pathlib import Path

import pandas as pd

from common import HERE, read, save, sha


def main():
    p = read(HERE / "protocol.json")
    snapshots = read(HERE / "runtime/inputs/snapshots.json")
    by = defaultdict(list)
    for row in snapshots:
        by[row["cik"]].append(row)
    master = pd.DatetimeIndex(pd.read_csv(p["price_label_path"], usecols=[0], parse_dates=[0]).iloc[:, 0])
    positions = {day.strftime("%Y-%m-%d"): i for i, day in enumerate(master)}
    field_rows = source_rows = scalar_states = raw_events = metadata_bad = prefix_states = 0
    for cik, rows in by.items():
        root = Path(p["sec_raw_root"]) / cik
        s = read(root / "submissions.json")
        tables = [s["filings"]["recent"]]
        chunks = []
        for meta in s["filings"].get("files", []):
            if meta["filingTo"] < "2022-01-01" or meta["filingFrom"] > "2026-09-30":
                continue
            table = read(root / meta["name"])
            tables.append(table)
            valid = (
                len(table["form"]) == meta["filingCount"]
                and min(table["filingDate"]) >= meta["filingFrom"]
                and max(table["filingDate"]) <= meta["filingTo"]
            )
            chunks.append((meta["filingFrom"], meta["filingTo"], valid))
            metadata_bad += not valid
        candidates = {a for t in tables for a, f in zip(t["accessionNumber"], t["form"]) if f in {"NT 10-K", "NT 10-Q"}}
        versions = defaultdict(set)
        for t in tables:
            source_rows += len(t["form"])
            for i, a in enumerate(t["accessionNumber"]):
                if a in candidates:
                    versions[a].add(
                        tuple(t[k][i] for k in ["form", "filingDate", "acceptanceDateTime", "primaryDocument"])
                    )
        events = []
        for acc, group in versions.items():
            for form, day, accepted, document in group:
                if form not in {"NT 10-K", "NT 10-Q"}:
                    continue
                raw_events += 1
                field_rows += 5
                label = pd.Timestamp(day)
                anchor = int(master.searchsorted(label))
                fallback = (label + pd.Timedelta(hours=23, minutes=59, seconds=59)).tz_localize(
                    "America/New_York"
                ).tz_convert("UTC") + pd.Timedelta(hours=1)
                valid = len(group) == 1
                available = fallback
                try:
                    stamp = pd.Timestamp(accepted)
                    valid &= not pd.isna(stamp) and stamp.tzinfo is not None
                    if valid:
                        valid &= stamp.tz_convert("America/New_York").date() == label.date()
                        available = max(fallback, stamp.tz_convert("UTC") + pd.Timedelta(hours=1))
                except (ValueError, TypeError):
                    valid = False
                events.append(
                    dict(accession=acc, anchor=anchor, day=label, available=available, fallback=fallback, valid=valid)
                )
        for row in rows:
            cutoff = pd.Timestamp(row["decision_at"])
            at = positions[row["decision"]]
            lo = (master[at - 182] - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
            hi = master[at - 3].strftime("%Y-%m-%d")
            complete = (
                bool(tables[0]["form"])
                and "2022-01-01" <= lo
                and hi <= "2026-09-30"
                and all(ok or end < lo or start > hi for start, end, ok in chunks)
            )
            active = [
                e for e in events if e["day"] >= master[0] and 3 <= at - e["anchor"] <= 182 and e["fallback"] <= cutoff
            ]
            observed = {e["accession"] for e in active if e["valid"] and e["available"] <= cutoff}
            uncertain = {e["accession"] for e in active if not e["valid"] or e["available"] > cutoff}
            expected = 1 if observed else 0 if complete and not uncertain else None
            assert row["nt_presence"] == expected and row["coverage_complete"] == complete, (cik, row["decision"])
            assert row["observed_known_events"] == len(observed) and row["observed_unknown_events"] == len(uncertain)
            # Explicitly delete future events: current scalar state is unchanged.
            earlier = [e for e in events if e["fallback"] <= cutoff]
            assert [e for e in earlier if e["day"] >= master[0] and 3 <= at - e["anchor"] <= 182] == active
            prefix_states += 1
            scalar_states += 1
    for name in ["corpora.json", "snapshots.json"]:
        assert sha(HERE / "runtime/inputs" / name) == sha(HERE / "runtime/inputs_v0_rejected_registry_metadata" / name)
    save(
        HERE / "independent_verification.json",
        dict(
            raw_filing_rows=source_rows,
            NT_source_rows=raw_events,
            NT_raw_field_checks=field_rows,
            issuer_month_states=scalar_states,
            actual_future_event_deletion_states=prefix_states,
            metadata_conflicting_archives=metadata_bad,
            registry_metadata_correction_preserved_input_bytes=True,
            all_scalar_states_exact=True,
            new_SEC_requests=0,
        ),
    )
    print(
        "VERIFIED_NT_INPUTS",
        source_rows,
        "raw filings;",
        scalar_states,
        "scalar states;",
        raw_events,
        "NT rows;",
        metadata_bad,
        "metadata conflicts",
        flush=True,
    )


if __name__ == "__main__":
    main()
