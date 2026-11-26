"""Build a bounded native cash-account contract from reviewed corporate actions."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from audit_forward_dividends import iso_date, parse_amount
from capture_forward_material import material_leads
from forward_paper import check_files
from paper_next_open import digest
from preflight_forward_sources import ANCHOR
from run_native import read, save, sha
from stage_filing_paper import OUT

MATCHED_DIVIDENDS = {"matched_declared_terms", "matched_secondary_publisher"}


def compile_contract(inventory, material, dividends, start_on):
    through = inventory["through"]
    if not inventory["capture_sha256"] or any(doc["through"] != through for doc in (material, dividends)):
        raise ValueError("review dates do not match the current capture")
    source_hashes = {**material["source_sha256"]}
    observed_leads = {row["accessionNumber"] for _, _, row in material_leads(inventory)}
    if observed_leads != material["records"].keys():
        raise ValueError("material review must account for every selected filing")
    if any(row["primary"] not in source_hashes for row in material["records"].values()):
        raise ValueError("material review is missing a source digest")
    publisher_sources = dividends["sources"]
    events, unresolved, before_start = [], list(material["unresolved"]), []
    seen = set()
    for result in dividends["records"]:
        symbol, day = result["symbol"], result["ex_date"]
        key = (symbol, day)
        if key in seen or not str(ANCHOR.date()) < day <= through:
            raise ValueError(f"duplicate or out-of-window distribution review: {key}")
        seen.add(key)
        ticker = symbol.removesuffix(".US")
        chart = inventory["evidence"][ticker]["chart"]
        if result["quote_sha256"] != chart["receipt"]["sha256"]:
            raise ValueError(f"dividend review uses other quote bytes: {key}")
        source = publisher_sources[ticker]
        published_sha = result.get("published_sha256", result.get("nasdaq_sha256"))
        if source["sha256"] != published_sha:
            raise ValueError(f"dividend review uses other publisher bytes: {key}")
        source_hashes.update({chart["path"]: result["quote_sha256"], source["path"]: source["sha256"]})
        split = chart.get("vendor_action_leads", {}).get("splits", ())
        split_after_ex = any(day < row["session"] <= through for row in split)
        if result["status"] not in MATCHED_DIVIDENDS or split_after_ex:
            issue = {"symbol": symbol, "date": day, "reason": "split_unit_review" if split_after_ex else result["status"]}
            (before_start if day < start_on else unresolved).append(issue)
            continue
        for row in result.get("published_rows", result.get("nasdaq_rows", ())):
            amount, pay = parse_amount(row["amount"]), iso_date(row["paymentDate"])
            if not amount.is_finite() or amount <= 0 or pay is None or pay < day:
                raise ValueError(f"invalid reviewed dividend terms: {key}")
            events.append({
                "symbol": symbol, "date": day, "kind": "dividend", "amount": float(amount),
                "pay_date": pay, "source": source["path"],
            })
    leads = {
        (f"{ticker}.US", row["session"])
        for ticker, record in inventory["evidence"].items()
        for row in record["chart"].get("vendor_action_leads", {}).get("dividends", ())
        if row["session"] <= through
    }
    if leads - seen:
        raise ValueError("not all dividend leads have a recorded review")
    for event in material["events"]:
        if not str(ANCHOR.date()) < event["date"] <= through or event["source"] not in source_hashes:
            raise ValueError("material event has no reviewed in-window source")
        events.append(event)
    check_files(source_hashes)
    return {
        "coverage_through": through,
        "reviewed_capture_sha256": inventory["capture_sha256"],
        "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha256": source_hashes,
        "events": sorted(events, key=lambda e: (e["date"], e.get("priority", 1), e["symbol"], e["kind"])),
        "unresolved": unresolved,
        "retained_pre_account_exceptions": before_start,
        "account_start_on": start_on,
        "actual_account_advanced": False,
    }


def continue_actions(contract, previous_path):
    previous = read(previous_path)
    if (
        previous["unresolved"]
        or previous["account_start_on"] != contract["account_start_on"]
        or previous["coverage_through"] > contract["coverage_through"]
    ):
        raise ValueError("prior corporate-action contract is outside the append window")
    check_files(previous["source_sha256"])
    through = previous["coverage_through"]
    reviewed = [event for event in contract["events"] if event["date"] <= through]
    expected = previous["events"]

    def terms(events):
        return Counter(digest({key: value for key, value in event.items() if key != "source"}) for event in events)

    if terms(reviewed) != terms(expected):
        raise ValueError("corporate-action terms changed inside the frozen prefix")
    contract["events"] = expected + [event for event in contract["events"] if event["date"] > through]
    contract["source_sha256"].update(previous["source_sha256"])
    contract["source_sha256"][str(previous_path.resolve())] = sha(previous_path)
    contract["frozen_actions_through"] = through
    return contract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--material", type=Path, required=True)
    parser.add_argument("--dividends", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Preserve earlier reviewed action rows and their original source IDs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    material, dividends = read(args.material), read(args.dividends)
    digest = sha(args.inventory)
    if material["inventory_sha256"] != digest or dividends["inventory_sha256"] != digest:
        raise ValueError("action reviews are from another capture")
    start = read(OUT / "profile.json")["start_on"]
    contract = compile_contract(read(args.inventory), material, dividends, start)
    if args.previous:
        contract = continue_actions(contract, args.previous)
    contract["source_sha256"].update({
        str(path.resolve()): sha(path) for path in (args.inventory, args.material, args.dividends)
    })
    save(args.output, contract)


if __name__ == "__main__":
    main()
