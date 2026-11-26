"""Freeze all early-ending members before classifying their events or returns."""
from datetime import datetime, timezone
from collections import defaultdict
import re

from common import HERE, ROOT, QUOTE, read, save, sha


def main():
    (HERE / "runtime").mkdir(exist_ok=False)
    q = read(QUOTE / "cohort_candidate_review.json")
    members_path = HERE.parent / "us_pre2021_universe_inputs_20261111_v1/members.json"
    members = {r["symbol"]:r for r in read(members_path)["rows"]}
    links_path = HERE.parent / "broad_universe_source_audit_20261105_v1/anchor_security_links_v2.json"
    linked = read(links_path)["members"]
    by_cik = defaultdict(list)
    for name, row in linked.items():
        if row.get("issuer_cik"):
            by_cik[row["issuer_cik"]].append(name)
    targets = []
    for row in q["remaining_quote_exceptions"]:
        if not row["missing_tail"]:
            continue
        member = members[row["symbol"]]
        cik = member["raw_source_cik"]
        assert re.fullmatch(r"[0-9]{10}", cik) and int(cik) > 0
        targets.append(dict(symbol=row["symbol"], company=member["company"], issuer_cik=cik,
            last_observed_quote=row["last"], first_missing_session=row["missing_tail"][0],
            same_cik_2022_label_leads=by_cik.get(cik, []),
            observed_source_end_is_not_legal_completion=True))
    assert len(targets) == 22
    owners = [ROOT / "agent/backtest/loaders/sec_edgar_client.py", ROOT / "agent/backtest/engines/us_cash_account.py",
              ROOT / "agent/src/skills/strategy-dev-manager/SKILL.md"]
    save(HERE / "protocol.json", dict(created_at=datetime.now(timezone.utc).isoformat(), targets=targets,
        source_member_count=505, selected_early_ending_members=22, unique_ciks=len({r["issuer_cik"] for r in targets}),
        source_quote_completion_sha256=sha(QUOTE / "completion.json"), members_sha256=sha(members_path),
        identity_leads_source_sha256=sha(links_path), owner_sha256={str(p):sha(p) for p in owners},
        filing_window="last observed quote minus5 through plus15 calendar days",
        native_SEC_transport=True, reuse_exact_existing_SEC_index_bytes=True, SEC_min_spacing_seconds=1,
        stop_on_refusal=True, no_price_termination_assumed_to_be_cash_merger=True,
        no_consideration_amount_ratio_or_clock_inferred_from_prices=True,
        existing_native_action_reuse_requires_same_issuer_class_date_and_source=True,
        new_accounts_planned=0, full_strategy_admission=False, production_eligible=False))
    print("FROZEN_TERMINAL_EVIDENCE", len(targets), "members", len({r["issuer_cik"] for r in targets}), "issuers", flush=True)


if __name__ == "__main__": main()
