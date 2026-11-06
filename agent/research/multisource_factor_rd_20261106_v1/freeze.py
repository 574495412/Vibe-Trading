from pathlib import Path
from datetime import datetime, timezone
import json
import hashlib

H = Path(__file__).resolve().parent
R = H.parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


p0 = json.loads((R / "paper_factor_rd_20261106_v1/protocol.json").read_text())
p = {
    k: p0[k]
    for k in [
        "start",
        "end",
        "warmup_start",
        "initial_cash",
        "costs",
        "claim_assumptions",
        "settlement_dates",
        "rebalance_dates",
        "events",
        "native_contract_differences",
        "assumptions",
    ]
}
p.update(
    created_at_utc=datetime.now(timezone.utc).isoformat(),
    candidates=["HQM", "CLENOW90", "DBETA80"],
    names=["HQM", "CLENOW90", "DBETA80", "M12_PRICE", "SLOPE90", "BETA80", "COMMON_EQ", "SPY", "MTUM"],
    source_rule="User amendment: papers, author GitHub, YouTube quantitative creators and blogs. 9 paper leads and 4 creator/source families screened; 3 fixed candidates. No return selection.",
    formulas={
        "HQM": "Mean of cross-sectional percentile ranks of complete 12,6,3,1-calendar-month price returns ending at observation month-end; average ties; all horizons on common issuer mask.",
        "CLENOW90": "(exp(252*OLS_slope(log(price),time))-1)*R_squared over exactly 90 observed closes, with complete intervening return observations; author slide formula, 90-day stock-method window; fraction units.",
        "DBETA80": "Past 12 full calendar months ending at month-end: cov(stock excess,market excess | market excess<its window mean)/var(market excess | condition). Select high beta after excluding the top ceil(N*.2) issuer volatilities. Volatility=sample std of daily log total returns. All estimation uses past data only.",
    },
    controls={
        "HQM": "M12_PRICE: 12-month price return on same common mask",
        "CLENOW90": "SLOPE90: annualized regression slope without R2 on same common mask",
        "DBETA80": "BETA80: unconditional CAPM beta within identical low-80%-volatility mask",
    },
    input_contract="Publisher split-adjusted close for price scores; adj_close arithmetic total returns minus publisher daily RF for risk beta. Kenneth French daily market excess/RF 202609 snapshot; this is an aggregate market proxy, not constituent CRSP replication. Mark material nonordinary action returns unknown and propagate through every required window. Input has complete XNYS grid. All share-class scores require all classes present, then average by issuer before selection.",
    selection="Inherit 2022 PIT issuer cohort/common mask from earnings decisions; require all candidates and controls available and every share class nominal month-end close>=5 USD. Global issuer rank; top20 at5% each, split across share classes, exact ties CIK ascending, unused slots cash. DBETA80/BETA80 share a mask excluding top ceil(N*.2) volatilities, ties CIK ascending. COMMON_EQ holds entire common mask at equal issuer weights, gross min(N,20)*5%. Native SignalEngine owns ranking/targets. Missing current quote => ineligible, no stale eligibility fill.",
    factor_gate={"ic_mean_gt": 0.03, "ir_gt": 0.5, "ic_positive_ratio_gt": 0.55},
    economic_gate="All 4 cost/claim scenarios: full net calendar CAGR>same SPY, absolute max drawdown<=35%, seen2026 return>SPY and CAGR>matched control. Native factor gate also required. No independent OOS claim.",
    dedup_rule="Before economic outcomes, pooled cross-sectional rank correlations against old EQ,M12,MAX,FIP and native lowvol/path plus each matched control; abs>.99 duplicate => do not count as new alpha, .90-.99 variant label. Native workflow still records planned controls/diagnostics; no replacing failed or duplicate candidates with fresh return-tested candidates.",
    adaptations=[
        "Factor-only extraction and monthly 20-issuer cash portfolios; not complete original creator/paper strategies",
        "HQM vendor-return definition replaced by explicit complete calendar-month price-return compounding; intended ranking corrects source notebook bugs",
        "Clenow author-2025 formula and disclosed 90-close stock lookback; no weekly ATR or index timing filters",
        "Downside paper NYSE market/universe replaced by frozen issuer cohort and French daily aggregate market; $5 common filter; no value/size portfolio adjustment",
        "Data vintage and existing historical samples already seen; no independent OOS; no capacity/tax model",
    ],
    no_rescue="No candidate/window/direction/threshold/weight changes after new factor or account results. Preserve negative results, unsupported actions and interrupted versions. No trades/deployment.",
    new_factor_or_account_results_seen=False,
    independent_oos_verified=False,
    paper_admission=False,
    real_orders_enabled=False,
)
files = [
    H / "source_catalog.json",
    H / "github_sources.json",
    H / "web_sources.json",
    H / "document_receipts.json",
    H / "market_source.json",
    R / "paper_factor_rd_20261106_v1/protocol.json",
    R / "native_factor_migration_20261106_v1/protocol.json",
    R / "earnings_factor_rd_20261106_v1/formation/decisions.json",
    R / "broad_price_units_20261105_v1/release_subset.parquet",
]
p["input_sha256"] = {str(q): sha(q) for q in files}
with (H / "protocol.json").open("x") as f:
    json.dump(p, f, indent=2, ensure_ascii=False)
print("Frozen 3 candidates before new results: HQM CLENOW90 DBETA80")
