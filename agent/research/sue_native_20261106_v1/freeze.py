"""Freeze source adaptation and comparisons before new signal or return results."""
from datetime import datetime, timezone
from common import HERE, ROOT, RESEARCH as R, read, save, sha

if (HERE / "protocol.json").exists():
    raise SystemExit("Frozen protocol already exists")
old = read(R / "native_factor_migration_20261106_v1/protocol.json")
issuer = read(R / "earnings_factor_rd_20261106_v1/protocol.json")
sources = [
    R / "native_factor_migration_20261106_v1/protocol.json",
    R / "earnings_factor_rd_20261106_v1/protocol.json",
    R / "earnings_factor_rd_20261106_v1/formation/decisions.json",
    R / "broad_price_units_20261105_v1/normalization_plan.json",
    R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet",
    R / "broad_price_units_20261105_v1/release_subset.parquet",
    R / "factor_etf_combinations_20261105_v1/data.json",
    R / "equity_factor_learning_20261106_v1/sources/qc_sue.html",
]
save(HERE / "protocol.json", {
    "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
    "source_url": "https://www.quantconnect.com/research/15369/standardized-unexpected-earnings/",
    "name": "SUE_SEC_MONTHLY", "scope": "Explicit local SEC/fixed-universe adaptation; not QC/Morningstar or whole-US exact reproduction",
    "snapshot_rule": "Last trading session each month, close+5minutes. Only SEC10-K/10-Q and amendments accepted+1h by decision. Latest period-end directly reported75-105day basicEPS from a filing whose reportDate matches the EPS end; latest available accession for that end; ambiguous units/values/starts unknown. Retain previous quarter through an annual filing lacking explicitQ4; max183days old. No annual-minus-nine-month derivation, no future restatements.",
    "arithmetic": "36finite consecutive monthly snapshots. numerator EPS_t-EPS_t-12; std population(ddof0) of differences at0,3,..21 months versus12,15,..33months; current innovation included; zero variance unknown.",
    "unit_rule": "If any already-effective publisher unit-adjustment event falls between earliest snapshot quarter-start and decision, issuer score unknown. Do not repair by guessing share units. All such observations retained. Prospective split reflected before effective date remains a stated source-data limitation; no future event used for screening.",
    "selection": "500issuer denominator, fixed2022 historical membership. Keep linked issuers, finite SUE and12-1 momentum, allclass nominalprices>5, no known terminated/restricted issuer. Rank rawSUE descending acrosscommon pool; no sector transformation; tiesCIK. ceil(5%*validpool) issuers equally weighted, classes share issuerweight. M12_COMMON samepool/samecount; COMMON_EQ allcommon issuers equalweight. No retuning.",
    "controls": ["M12_COMMON", "COMMON_EQ", "SPY", "MTUM", "QQQ", "INCUMBENT"],
    "names": ["SUE", "M12_COMMON", "COMMON_EQ", "SPY", "MTUM", "QQQ", "INCUMBENT"],
    "issuer_members": issuer["issuer_members"], "unlinked_labels_retained": issuer.get("unlinked_labels_retained", []),
    "start": old["start"], "end": old["end"], "warmup_start": old["warmup_start"], "snapshot_start": "2020-01-01",
    "initial_cash": 10000, "costs": old["costs"], "claim_cases": ["gross", "zero"],
    "events": old["events"], "settlement_dates": old["settlement_dates"], "rebalance_dates": old["rebalance_dates"],
    "account": "Native US cash engine; whole shares; sell-first settledcash; buyallocation completion; nextsessionopen; final liquidation; same grossdividend/nonspendableclaim assumptions as nativefactor baseline. No leverage, interest or withholding. No capacity model: publisher volume unit not admitted; this limitation applies to all matched accounts.",
    "assumptions": old["assumptions"],
    "comparison": "Historical full-window netCAGR, maxDD<=35%; no forward-profit or OOS prerequisite. Report excess versus incumbent and ALL strong controls separately, no global best claim for partialruns.",
    "history_seen": "All priorfailed EQ/FIP/timing results and incumbent/QQQ history observed. No SUE signals or returns observed before this freeze.",
    "input_sha256": {str(p): sha(p) for p in sources},
    "factor_code_sha256": sha(ROOT / "agent/src/factors/zoo/core/sue_monthly.py"),
    "orders_enabled": False,
})
print("Frozen SUE adaptation and seven account definitions")
