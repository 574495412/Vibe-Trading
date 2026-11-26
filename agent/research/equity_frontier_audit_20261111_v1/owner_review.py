"""Require archived native execution owners in the final comparable groups."""
from collections import defaultdict
from pathlib import Path

from audit import HERE, ROOT, read, save, sha, digest

REQUIRED = {"agent/backtest/engines/base.py", "agent/backtest/engines/global_equity.py",
            "agent/backtest/engines/us_cash_account.py", "agent/backtest/loaders/local_loader.py",
            "agent/backtest/runner.py"}


def main():
    evidence = read(HERE / "eligibility_review_v2.json")
    accounts, unknown, groups, source_cache = [], [], defaultdict(list), {}
    pool = {}
    for row in evidence["accounts"]:
        provenance = read(Path(row["run_dir"]) / "research_provenance.json")
        for file, checksum in provenance["source_hashes"].items():
            path = Path(file)
            if not path.is_relative_to(ROOT):
                continue
            archive = Path(row["database"]).parent / "owner_sources" / path.relative_to(ROOT)
            if archive.exists() and sha(archive) == checksum:
                pool[checksum] = archive
    for path in (HERE.parent / "known_cash_merger_native_20261111_v1/runtime/owner_sources").glob("*.py"):
        pool[sha(path)] = path
    captured = HERE / "runtime/owner_objects"
    captured.mkdir(parents=True, exist_ok=True)
    for original in evidence["accounts"]:
        row = dict(original)
        run = Path(row["run_dir"])
        provenance = read(run / "research_provenance.json")
        owners = {}
        owner_objects = {}
        verified = True
        for file, checksum in provenance["source_hashes"].items():
            path = Path(file)
            if not path.is_relative_to(ROOT):
                continue
            name = str(path.relative_to(ROOT))
            if not (name.startswith("agent/backtest/engines/") or name in REQUIRED):
                continue
            archive = Path(row["database"]).parent / "owner_sources" / name
            if archive not in source_cache:
                source_cache[archive] = sha(archive) if archive.exists() else None
            if source_cache[archive] != checksum:
                archive = pool.get(checksum)
                if archive is None and path.exists() and sha(path) == checksum:
                    # Exact matching current bytes can restore a missing code
                    # object; this does not establish an independent run clock.
                    archive = captured / (checksum + ".py")
                    if not archive.exists():
                        archive.write_bytes(path.read_bytes())
                    pool[checksum] = archive
                if archive is None or sha(archive) != checksum:
                    verified = False
            if archive is not None and archive.exists():
                owner_objects[name] = dict(path=str(archive),sha256=checksum)
            owners[name] = checksum
        verified &= REQUIRED.issubset(owners)
        row.update(archived_execution_owners_verified=bool(verified), execution_owners=owners,
                   owner_objects=owner_objects,
                   owner_signature=digest({f:h for f,h in owners.items() if f in REQUIRED}) if verified else None)
        if not verified:
            unknown.append(dict(run_dir=str(run), reason="Incomplete archived owner evidence"))
        if verified and row.get("strict_group_signature"):
            row["final_group_signature"] = digest([row["strict_group_signature"], row["owner_signature"]])
            groups[row["final_group_signature"]].append(row)
        accounts.append(row)
    output = []
    for signature, rows in groups.items():
        paths = {}
        for row in rows:
            item = paths.setdefault(row["financial_signature"], dict(representative=row, aliases=[]))
            item["aliases"].append(dict(study=row["study"], policy=row["policy"], run_dir=row["run_dir"]))
        candidates = list(paths.values())
        frontier = []
        for item in candidates:
            a = item["representative"]
            if not any(b["representative"]["calendar_cagr"] >= a["calendar_cagr"]
                       and b["representative"]["max_drawdown"] >= a["max_drawdown"]
                       and (b["representative"]["calendar_cagr"] > a["calendar_cagr"]
                            or b["representative"]["max_drawdown"] > a["max_drawdown"])
                       for b in candidates):
                frontier.append(item)
        a = rows[0]
        output.append(dict(signature=signature, market=a["market"], start=a["start"], end=a["end"],
            cost_labels=sorted({str(r["cost"]) for r in rows}), claim_labels=sorted({str(r["claim"]) for r in rows}),
            minimum_names=a["minimum_names"], eligible_stock_observations=a["eligible_stock_observations"],
            native_runs=len(rows), unique_financial_paths=len(paths), owner_signature=a["owner_signature"],
            retrospective_preformation_US=a["retrospective_preformation_US"],
            frontier=sorted(frontier,key=lambda item:-item["representative"]["calendar_cagr"])))
    save(HERE / "owner_review_v2.json", dict(previous_evidence_sha256=sha(HERE / "eligibility_review_v2.json"),
        accounts=accounts, owner_unknown=unknown, owner_verified_runs=sum(r["archived_execution_owners_verified"] for r in accounts),
        final_comparable_groups=output, fully_comparable_runs=sum(g["native_runs"] for g in output),
        grouping_owner_modules=sorted(REQUIRED), code_objects_restored_by_exact_hash=True,
        current_captures_are_not_independent_execution_clock_certification=True,
        no_global_winner_claim=True, no_new_backtests=True, independent_oos=False))
    print("OWNER_REVIEWED", len(accounts)-len(unknown), "verified; comparable",sum(g["native_runs"] for g in output),
          "groups",len(output),flush=True)


if __name__ == "__main__":
    main()
