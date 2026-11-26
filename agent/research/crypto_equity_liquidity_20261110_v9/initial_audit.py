"""Read-only evidence on independent validation and already-executed HK additions."""

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3

from common import HERE, ROOT, read, save, sha

V8 = HERE.parent / "crypto_equity_entry_quality_20261110_v8"
FORWARD = HERE.parent / "topk_dropout_native_20261106_v1"
p = read(V8 / "protocol_v3.json")
for f, digest in {**p["source_hashes"], **p["protected_hashes"], **read(V8 / "completion.json")["evidence_hashes"]}.items():
    assert sha(f) == digest, f
db = FORWARD / "runtime/paper_filing_forward_v1/paper-trading/accounts.db"
with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as connection:
    connection.execute("BEGIN")
    accounts = [json.loads(row[0]) for row in connection.execute("SELECT document FROM accounts")]
    steps = connection.execute("SELECT count(*) FROM steps").fetchone()[0]
assert len(accounts) == 2 and steps == 0
assert all(a["revision"] == 0 and not a["account_state"]["positions"] and a["last_date"] is None for a in accounts)
post = FORWARD / "runtime/post_cutoff_native_execution_preflight_v1/verification.json"
evidence = {
    "audited_at_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "This old isolated filing-overlay pair only,not all user paper/live accounts",
    "read_only_database": str(db), "steps": steps,
    "accounts": [{k: a[k] for k in ["id", "revision", "last_date", "account_state"]} for a in accounts],
    "post_cutoff_preflight": {"path": str(post), "sha256": sha(post), "receipt": read(post)},
    "new_independent_prospective_profit_evidence": False,
    "reason": "Oct/Nov quotes already used in after-fact projectpreflight;no native forward steps;ADXselectedafter those dates",
    "orders": 0, "services_changed": 0,
}
save(HERE / "independence_audit.json", evidence)
rows = read(V8 / "results.json")["accounts"]
row = next(r for r in rows if all(r[k] == v for k, v in {
    "market": "HK", "window": "full", "cost": "standard", "claim": "gross", "policy": "off"}.items()))
run = Path(row["run_dir"])
fills = [json.loads(x) for x in (run / "artifacts/fills.jsonl").read_text().splitlines()]
report = read(run / "artifacts/campaigns.json")
counts = Counter()
for campaign in report["campaigns"]:
    assert campaign["complete"]
    entries = sum(fills[i]["signed_quantity"] > 0 for i in campaign["fill_indices"])
    side = "winning" if campaign["net_realized_trading_pnl"] > 0 else "losing_or_flat"
    counts[(side, entries)] += 1
assert all(entries <= 3 for (_, entries) in counts)
save(HERE / "addition_diagnostic.json", {
    "source_run": str(run), "campaigns_sha256": sha(run / "artifacts/campaigns.json"),
    "fills_sha256": sha(run / "artifacts/fills.jsonl"),
    "counts": [{"outcome": side, "actual_buy_fills_per_campaign": entries, "campaigns": count}
        for (side, entries), count in sorted(counts.items())],
    "maximum_three_entry_filter_changes_no_this_account_fill": True,
    "new_policy_account_simulation": False,
    "do_not_suppress_fourth_entries_as_a_false_new_research_gain": True})
crypto = ROOT.parent / "freqtrade"
upstream = read(crypto / "deploy/upstream-source.json")
source = crypto / "freqtrade/plugins/pairlist/VolumePairList.py"
assert sha(source) == upstream["files"]["freqtrade/plugins/pairlist/VolumePairList.py"]
save(HERE / "source_audit.json", {
    "crypto_owner": {"repository": upstream["repository"], "commit": upstream["commit"],
        "source": str(source), "sha256": sha(source), "historical_backtest_supported": False},
    "crypto_lesson": "Rank tradable assets by known quote turnover;range mode typicalprice*reportedvolume proxy",
    "inherited_crypto_profit_validation": False,
    "native_equity_owner": {"registry_id": "gtja191_132", "source": str(ROOT / "agent/src/factors/zoo/gtja191/alpha_132.py"),
        "sha256": sha(ROOT / "agent/src/factors/zoo/gtja191/alpha_132.py"), "formula": "mean(amount,20)",
        "original_universe": "equity_cn", "local_HK_use_unvalidated": True},
    "local_changes": "HKD typicalprice-volume proxy;20venue-session nativefactor;top5of10 entryadmission;not exactcrypto80pair/24h replication"})
print("Read-only independent-evidence/source/addition audits complete")
