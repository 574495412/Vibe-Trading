"""Read frozen native feature inputs; never rewrite them or infer profit harm."""
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from common import HERE, read, save, sha


def main():
    old = HERE.parent / "crypto_equity_rank_buffer_20261110_v14"
    account = next(r for r in read(old / "results.json")["accounts"] if r["key"] == "HK_full_off_standard_gross")
    bridge = yaml.safe_load((Path(account["run_dir"]) / "data_bridge.yaml").read_text())
    sources = {s["symbol"]: s["path"] for s in bridge["sources"]}
    frames = {}
    rows = []
    for fact in read(HERE / "eligible_source_event_facts.json"):
        path = sources[fact["symbol"]]
        if path not in frames:
            frames[path] = pd.read_csv(path, index_col=0, parse_dates=True)
        frame = frames[path]
        i = frame.index.get_loc(pd.Timestamp(fact.get("catalog_ex_date", fact["ex_date"])))
        implied = frame.iloc[i].total_return / frame.iloc[i-1].total_return * frame.iloc[i-1].close - frame.iloc[i].close
        final = float(fact["final_hkd_per_share_decimal"])
        assert abs(implied - final) < 1e-8, fact["event_id"]
        rows.append({"event_id": fact["event_id"], "source_path": path, "source_sha256": sha(path),
                     "implied_exdate_cash": implied, "final_hkd_per_share": final,
                     "final_amount_known_date": fact["final_amount_known_date"],
                     "final_not_usable_at_ex_open": fact["final_amount_not_usable_at_ex_open"],
                     "old_native_feature_is_corrected": False, "causal_profit_overstatement": "NOT_INFERRED"})
    save(HERE / "legacy_native_feature_reconciliation.json", rows)
    old_facts = read(HERE.parent / "crypto_equity_dividend_sources_20261110_v17/bank_event_facts.json")
    all_facts = old_facts + read(HERE.parent / "crypto_equity_dividend_completion_20261110_v19/eligible_source_event_facts.json") + read(HERE.parent / "crypto_equity_dividend_narratives_20261110_v20/eligible_source_event_facts.json") + read(HERE.parent / "crypto_equity_dividend_foreign_20261110_v21/eligible_source_event_facts.json") + read(HERE / "eligible_source_event_facts.json")
    assert len({f["event_id"] for f in all_facts}) == 176
    late = [f["event_id"] for f in all_facts if f["final_amount_not_usable_at_ex_open"]]
    save(HERE / "coverage_summary.json", {"new_source_contracts": len(rows),
         "new_legacy_native_feature_rows_reconciled": len(rows),
         "new_subset_final_not_usable_at_ex": dict(Counter(r["event_id"].split(":")[0] for r in rows if r["final_not_usable_at_ex_open"])),
         "cumulative_unique_event_contracts": len(all_facts), "cumulative_late_final_event_ids": late,
         "remaining_by_symbol": dict(Counter(f["symbol"] for f in read(HERE / "remaining_event_inventory.json"))),
         "cumulative_by_symbol": dict(Counter(f["symbol"] for f in all_facts)),
         "cash_feature_contract_still_needs_native_causal_repair": True,
         "new_reconstructed_ex_dates": 0, "new_issuer_explicit_ex_dates": 2,
         "new_contracts_have_conditional_payment_and_approval_scenarios": True,
         "affected_dividend_face_is_not_profit_overstatement": True,
         "all_previous_inputs_and_runs_preserved": True})
    print({"feature_rows": len(rows), "cumulative_late_final_events": len(late)})


if __name__ == "__main__":
    main()
