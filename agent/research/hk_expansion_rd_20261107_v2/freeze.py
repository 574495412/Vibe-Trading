"""Freeze historical cohort and rules before downloading expanded performance inputs."""
import re
from common import HERE, read, save, sha

text = read(HERE / "sources/universe_pages.json")[0]["text"]
members = []
sector = None
for line in text.splitlines():
    if line.startswith(("Finance (", "Utilities (", "Properties (", "Commerce & Industry (")):
        sector = line.split(" (")[0]
    match = re.match(r"\s*(\d{5})\s+(.+?)\s+[\d,]+\.\d+\s", line)
    if match:
        members.append({"symbol": f"{int(match[1]):04d}.HK", "name": match[2], "sector": sector})
assert len(members) == 50 and len({x["symbol"] for x in members}) == 50
save(HERE / "universe.json", {"as_of": "2019-12-31", "source": read(HERE / "sources/universe_receipt.json"), "members": members})
save(HERE / "protocol.json", {
    "version": 2, "date": "2026-11-07 Asia/Shanghai", "project_version": "0.1.18",
    "objective": "Expanded historical HK cohort test of acceleration, holding horizons and observed-regime factor combinations",
    "universe_sha256": sha(HERE / "universe.json"),
    "cohorts": {"expanded50": [x["symbol"] for x in members], "original10": ["0001.HK", "0005.HK", "0388.HK", "0700.HK", "0939.HK", "0941.HK", "1299.HK", "1398.HK", "2318.HK", "3988.HK"]},
    "source_publication_bound": "HKEX book created March 2020; all evaluated decisions start after 2020. Fixed 2019 cohort, not dynamic index replication or full HK market.",
    "history_start": "2018-01-01", "evaluation_start": "2021-01-04", "end": "2026-09-30", "split": "2024-01-01",
    "factor_ids": ["core_momentum_acceleration_231_21", "academic_high52w", "core_risk_adjusted_momentum_252_21", "core_low_volatility_63", "core_equity_reversal_5", "academic_strev", "core_equity_momentum_63_5"],
    "horizons": [5, 10, 21, 42, 63], "offsets": "0 and floor(h/2), nonoverlapping within each offset",
    "policies": ["acceleration", "static", "horizon", "stage", "learned"],
    "rules": {
        "acceleration": "Registered 231/126/21-session log acceleration, original positive direction, no parameter tuning",
        "static": "Equal percentile rank of acceleration, high52 and risk-adjusted momentum",
        "horizon": "h<=10 reversal5/reversal21; h=21 acceleration/high52; h>=42 risk-adjusted momentum/low-volatility, equal percentiles",
        "stage": "Observed ETF2800 TRI: below MA200 or 21d annual vol>20% risk; otherwise positive 21d return trend else range. Trend acceleration/high52, range reversal5/reversal21, risk low-volatility/risk-adjusted momentum.",
        "learned": "Same-h matured nonoverlap labels, s+h<t; trailing504 sessions; min12 IC observations (raised from prior exploratory6 before viewing expanded results); same-state min4 and n/(n+12) shrinkage; positive IC normalized, no sign flips; fallback=horizon. Uses only previous labels, not test-period optimization."
    },
    "factor_contract": "Registry.compute on explicit dividend/split total-return index, common score/label coverage; unsupported corporate action windows censored and disclosed. Labels close t to close t+h are diagnostic, not executable net returns.",
    "analysis": "2 cohorts x 5 horizons x 2 offsets x 12 scores x 7 slices(all/trend/range/risk/train/replay/2026); native factor_analysis, report minimum sample12, IC>=.03, IR>=.5, positive>=.55; cross-offset and train/replay checks plus native multiple-testing module. Failed and small samples retained.",
    "native_accounts": "expanded50:5 horizons x5 policies x4 cost/claim cases=100; original10 matched top5:21 sessions x5 policies x4=20; ETF2800 control x4=4; total124. Exact h-session execution, previous close decision, complete native target panel, native cash/settlement/actions/fees/lots/capacity/terminal liquidation, actual bench readback. No independent account simulator.",
    "initial_cash_hkd": 100000, "budget": .8, "top_k": 5,
    "costs": {"standard": {"fee_bps":50,"minimum_fee":15,"slippage_bps":10},"stress":{"fee_bps":100,"minimum_fee":30,"slippage_bps":20}},
    "claim_cases": ["gross", "zero"], "max_previous_volume_fraction": .001,
    "data_contract": "Tencent raw nominal OHLCV primary; Yahoo quotes cross-check plus explicit dividends/splits. Restore split-adjusted historic Yahoo dividends to nominal-share units using declared split ratios, never infer shares from adjustment factors. Missing/failure preserved. 0011 use archived Tencent and independently captured dividend tables; official HSBC scheme cash event. Unknown pay dates cannot fund trades. Current lots backcast only as explicitly uncertified historical quantity scenarios unless dated historical evidence exists.",
    "limitations": ["Fixed historical cohort, historical supplier vintage not point-in-time certified", "Previously observed price history and prior selected candidate; temporal replay not independent OOS", "Current board lots do not certify continuous history; retain lot evidence and changes", "Rights, distributions and missing quotes must pass native action checks; failures are UNKNOWN, not zero", "Factors whose metadata only declares US are experimental HK transfers", "No new parameter search after expanded results"],
    "deployment": False, "orders_enabled": False
})
print("FROZEN", len(members), "historical members")
