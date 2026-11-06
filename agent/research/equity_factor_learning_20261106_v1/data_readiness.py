"""Audit cached raw-field presence, not point-in-time factor availability."""
from collections import Counter
import hashlib
import json

from capture import HERE, save

source = HERE.parent / "broad_universe_source_audit_20261105_v1/sec_raw"
tags = [
    "PaymentsOfDividendsCommonStock", "PaymentsOfDividends",
    "PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity",
    "ProceedsFromStockOptionsExercised", "ProceedsFromIssuanceOfCommonStock",
    "StockIssuedDuringPeriodValueNewIssues", "EarningsPerShareBasic",
    "EarningsPerShareDiluted", "GrossProfit", "Revenues", "CostOfRevenue",
    "CostOfGoodsAndServicesSold", "StockholdersEquity", "AssetsCurrent",
    "LiabilitiesCurrent", "LongTermDebtCurrent", "LongTermDebtNoncurrent",
]
counts = Counter()
records = []
errors = []
for path in sorted(source.glob("*/companyfacts.json")):
    raw = path.read_bytes()
    try:
        facts = json.loads(raw).get("facts", {}).get("us-gaap", {})
    except (ValueError, AttributeError) as exc:
        errors.append({"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(), "error": str(exc)})
        continue
    present = [tag for tag in tags if facts.get(tag, {}).get("units")]
    counts.update(present)
    records.append({"cik": path.parent.name, "path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(), "present_tags": present})
prior = HERE.parent / "quarterly_earnings_inputs_20261105_v1/readiness_summary_v2.json"
eps = json.loads(prior.read_text())
save(HERE / "data_readiness.json", {
    "scope": "All cached issuer companyfacts snapshots. Tag presence anywhere in history is NOT dated financial availability, not simultaneous coverage, and not a tradable universe.",
    "snapshot_count": len(records), "unreadable_snapshots": errors, "tag_presence_issuer_counts": dict(counts), "sources": records,
    "implementation_note": "Initial inventory stopped on a pre-existing non-JSON companyfacts response. Fixed by retaining unreadable inputs explicitly; no data rewritten.",
    "prior_eps_inventory": {"path": str(prior.resolve()), "sha256": hashlib.sha256(prior.read_bytes()).hexdigest(), "counts": eps["counts"], "denominator_issuer_months": 22500},
    "gaps": [
        "Current and prior EPS pair coverage does not establish 8-quarter innovations or split-consistent as-known EPS history. GAAP EPS is not Compustat EPSPXQ.",
        "Repurchases alone are not net payout; issuance, preferred adjustments, employee options and shares unit changes require an explicit source contract. Missing issuance is not zero.",
        "Fixed 2022 issuer set is not historical top1000/NYSE/StockConnect eligibility. Delisted securities and corporate action entitlements remain required.",
        "HK historical financials, float, southbound membership, industry, board lots and index rule vintages are not supplied by US SEC fields.",
    ], "new_factor_values": 0, "new_backtests": 0,
})
print(json.dumps({"snapshots": len(records), "tag_presence": dict(counts)}, indent=2))
