"""Freeze source/account interpretations before new local economic results."""

from datetime import datetime, timezone
import json
from capture_sources import HERE, ROOT, save, sha

path = HERE / "protocol.json"
if path.exists():
    raise FileExistsError("Do not overwrite a frozen protocol")
catalog = json.loads((HERE / "source_catalog.json").read_text())
ready = {r["id"] for r in catalog["schemes"] if r["screen_status"] == "SOURCE_READY_ACCOUNT_ADAPTATION_REQUIRED"}
assert ready == {"faber_timing", "qc_paired_switch", "qc_turn_month"}
audit = json.loads((HERE / "source_audit.json").read_text())
for entry in audit["protected_files"]:
    assert sha(entry["path"]) == entry["sha256"], entry["path"]
for entry in audit["protected_services"]:
    assert sha(entry["release_path"]) == entry["release_sha256"], entry["release_path"]

candidates = [
    {"id": "FABER_US", "source_id": "faber_timing", "market": "US", "symbols": ["SPY.US"], "family": "monthly_trend"},
    {"id": "TURN_US", "source_id": "qc_turn_month", "market": "US", "symbols": ["SPY.US"], "family": "calendar"},
    {
        "id": "PAIRED_US",
        "source_id": "qc_paired_switch",
        "market": "US",
        "symbols": ["SPY.US", "AGG.US"],
        "family": "relative_rotation",
    },
    {"id": "FABER_HK", "source_id": "faber_timing", "market": "HK", "symbols": ["2800.HK"], "family": "monthly_trend"},
    {"id": "TURN_HK", "source_id": "qc_turn_month", "market": "HK", "symbols": ["2800.HK"], "family": "calendar"},
]
for candidate in candidates:
    candidate["evidence_label"] = "SOURCE_RULES_WITH_DECLARED_CASH_ACCOUNT_ADAPTATION"
    if candidate["market"] == "HK":
        candidate["evidence_label"] += "; UNVALIDATED_HK_MARKET_TRANSFER"

protocol = {
    "schema": "source-strategy-frozen-batch.v1",
    "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
    "selection_basis": "Complete public entry/exit/allocation rules, transparent differences, obtainable daily inputs, no shorting. Not selected by new local returns.",
    "counts": {"screened_distinct_schemes": 14, "frozen_market_candidates": 5, "independent_rule_families": 3},
    "count_boundary": "US/HK transfers are separate account candidates but NOT independent source discoveries. No claim of five independent alpha families.",
    "candidates": candidates,
    "rules": {
        "FABER": "On each actual exchange month-end, use that close total-return index and arithmetic mean of last10 completed month-end levels INCLUDING current. Above: target1, below:target0, equality:retain prior state (initial0). No intramonth stop. Execute following session open. No additional filters.",
        "TURN": "Target1 for execution at last exchange session open of each month, then target0 at fourth exchange session open of next month (held last session plus first3). Decisions are calendar-known at previous close. No monthly reinvestment within hold interval or extra stop.",
        "PAIRED": "March/June/September/December first exchange session open; previous close decides from trailing90 calendar-day total-return levels. Compare (last-first)/last, select higher, tie AGG. Target1 chosen,0 other. Before first March event remain cash. No absolute filter.",
    },
    "source_differences": {
        "FABER": [
            "SPY investable total-return signal replaces theoretical S&P500 index.",
            "Signal-close fills replaced with next-open; idle account cash earns0, not90-day T-bills.",
            "Fees, taxes, lots, settlement and cash constraints included.",
            "HK uses2800 and XHKG calendar, not author-validated HK evidence.",
        ],
        "TURN": [
            "Exact09:31 source quote unavailable; daily open is a declared execution approximation.",
            "Explicit session interpretation replaces framework daily OnData counter; no claim of byte-for-byte LEAN behavior.",
            "HK uses local month-end/holiday calendar and2800; not original US-market strategy proof.",
        ],
        "PAIRED": [
            "Original minute price/history replaced by completed daily total-return levels and next-open fills.",
            "Quarter cycle anchored March as source starts March2005.",
            "Gross full distribution reinvestment for signal; realized cash follows tax and payment contract.",
            "Cash settlement can delay/limit switching; no assumed borrowing.",
        ],
    },
    "markets": {
        "US": {
            "currency": "USD",
            "initial_cash": 10000,
            "warmup_start": "2013-01-01",
            "start": "2015-01-02",
            "end": "2026-09-30",
            "controls": {
                "QUALITY_MOMENTUM": {"QUAL.US": 0.5, "MTUM.US": 0.5},
                "SPY": {"SPY.US": 1},
                "MTUM": {"MTUM.US": 1},
                "SPY_AGG_EQ": {"SPY.US": 0.5, "AGG.US": 0.5},
            },
            "control_clock": "Prior month-end targets, next open; first prior2014-12-31 target included.",
            "settlement": "Supplied NYSE sessions excluding federal-bank holidays; T3 before2017-09-05, T2 before2024-05-28, T1 thereafter; sale cash usable after settlement-date close.",
            "tax": "Uniform30% dividend withholding research assumption for all US-listed funds, including AGG; not individualized tax advice or broker statement.",
            "costs": {
                "standard": {"fee_bps": 30, "minimum_fee": 1, "slippage_bps": 10},
                "stress": {"fee_bps": 60, "minimum_fee": 2, "slippage_bps": 20},
            },
            "claim_cases": ["gross"],
            "dividends": "Issuer exact ex-date/pay-date amounts; net entitlements accrue on ex-date, spendable following pay-date close. Unknown pay date cannot be spent.",
            "window_reason": "Common incumbent ETF history with admitted issuer distributions; all historical periods already seen, no independent OOS.",
        },
        "HK": {
            "currency": "HKD",
            "initial_cash": 100000,
            "warmup_start": "2024-01-01",
            "start": "2025-01-02",
            "end": "2026-09-30",
            "controls": ["INCUMBENT_RISK_MOMENTUM_80", "FIXED_TEN_EQUAL_80", "2800_FULL", "2800_80"],
            "incumbent": "Same frozen2017top10; rank (TR[t-21]/TR[t-252]-1)/std63(dailyTR), top3 .8/3 each, month-end then next open; ascending symbol ties.",
            "control_clock": "Monthly last-session decisions, following open; first prior2024-12-31 decision included.",
            "settlement": "HK settlement calendar; T2 cash released after settlement-date close, no USD/HKD transfers or collateral borrowing.",
            "costs": {
                "standard": {"fee_bps": 50, "minimum_fee": 15, "slippage_bps": 10},
                "stress": {"fee_bps": 100, "minimum_fee": 30, "slippage_bps": 20},
            },
            "fees": "All-in research fee envelope, not additional charges stacked on native stamp/levy defaults. No claim to actual broker tariff.",
            "claim_cases": ["gross", "zero"],
            "dividends": "Source entitlements accrue as nonspendable receivables where payable date missing; gross-value and zero-value sensitivity. Never invent receipt dates.",
            "board_lots": "Explicit per-symbol table only. Current table with dated HKEX snapshots remains a historical scenario unless continuous effective-date history established; never silently default100.",
            "window_reason": "Existing cash/lot scenario and2024warmup avoid known Tencent2022/2023 in-specie events. This is a data-scope choice, not a return-based window. Short history and lot/payment evidence limit acceptance.",
        },
    },
    "execution": {
        "engine": "Native GlobalEquityEngine/BaseEngine only; extend native opt-in accounting as needed.",
        "lag": "Completed close targets, one native bar lag to open; use complete exchange calendars; no incomplete last-month shortcut.",
        "max_leverage": 1,
        "shorts": False,
        "quantity": "US integer shares, HK explicit board-lot multiples.",
        "allocation": "Native sell-before-buy proportional fit to settled cash; native allocator ordering/rounding recorded. No aftermarket cash injection or invented fill.",
        "unfilled": "No unscheduled retry; a new scheduled target may create new intents. Prior target reductions and free cash obey same model for candidates and controls.",
        "capacity": "Every symbol/session cumulative absolute fill quantity must be <=0.001*previous-session reported volume; current volume must be positive. Enforce native fail-closed capacity guard. Any breach produces UNKNOWN_CAPACITY, not a smaller invented fill or eligible return; report failed run. This is an admissibility bound, not an intraday fill model.",
        "cash_yield": 0,
        "final_exit": "Native terminal liquidation with same adverse slip, fees, lots and capacity guard; receivables remain separately valued per case.",
        "cash_claims": "NAV includes only declared claim valuation; buying power excludes unpaid claims and unsettled proceeds. Missing held marks/material actions fail closed.",
    },
    "gates": {
        "return": "In both cost scenarios, net CAGR strictly exceeds incumbent AND same-market full-investment benchmark; historical daily-close max drawdown<=0.35.",
        "additional_strategy_gate": "Sharpe>0.5; standard native30%DD diagnostic also report but user35% threshold governs.",
        "HK_robustness": "Report gross/zero claims separately; no unconditional acceptance from uncertain lot/action/payment history. UNKNOWN evidence stays UNKNOWN even when modeled return threshold passes.",
        "comparators": "Also report increment against strongest simple control; US SPY_AGG_EQ paired-rotation attribution included. No cross-currency ranking.",
        "factor_gates": "Not applied to these complete timing/rotation strategies; incumbent factor is fixed control.",
        "multi_trial": "Five market candidates, three families, no grid or retuning; disclose dependence. No best-run cherry picking across cost/claim cases.",
        "report": [
            "CAGR",
            "total_return",
            "max_drawdown",
            "Sharpe",
            "exposure",
            "turnover",
            "cash_drag",
            "fees",
            "slippage",
            "unpaid_claims",
            "calendar_years",
            "fixed_subperiods",
        ],
        "subperiods": {
            "US": [["2015-01-02", "2018-12-31"], ["2019-01-01", "2022-12-31"], ["2023-01-01", "2026-09-30"]],
            "HK": [["2025-01-02", "2025-12-31"], ["2026-01-01", "2026-09-30"]],
        },
    },
    "evidence": {
        "independent_oos": False,
        "history_seen": True,
        "source_original_results_reproduced": False,
        "deployment_authorized": False,
        "orders_enabled": False,
        "paper_services_protected": True,
        "economic_results_at_freeze": 0,
        "independent_reconciliation": "Separate calculations from recorded targets/bars/fills/actions: NAV, settled cash, claim balance, fees/slippage, whole lots, causal dates, capacity, metrics, source/config hashes and actual bench rows.",
    },
    "source_catalog_sha256": sha(HERE / "source_catalog.json"),
    "input_references": {
        str(p): sha(p)
        for p in [
            HERE.parent / "factor_etf_combinations_20261105_v1/data.json",
            HERE.parent / "factor_etf_combinations_20261105_v1/data_admission_v2.json",
            HERE / "sources/AGG_yahoo.json",
            HERE / "sources/AGG_issuer.xls",
            ROOT / "research/hk_factor_promotion_20261104/data/venue_rules_20261104/rules.json",
            ROOT
            / "research/hk_factor_promotion_20261104/historical_lot_evidence_20261105_v1/verification_four_snapshots.json",
        ]
    },
}
save(path, protocol)
save(
    HERE / "freeze_receipt.json",
    {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_sha256": sha(path),
        "native_economic_runs": 0,
        "candidate_count": len(candidates),
        "family_count": 3,
        "protected_sources_unchanged": True,
    },
)
print(
    json.dumps({"protocol": str(path), "sha256": sha(path), "candidates": 5, "families": 3, "native_economic_runs": 0})
)
