"""Freeze source adaptations before observing any new economic outcomes."""

from pathlib import Path
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R = HERE.parent


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, x):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(x, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    assert not (HERE / "protocol.json").exists()
    os.environ["VIBE_TRADING_ALLOWED_FILE_ROOTS"] = str(HERE)
    sys.path.insert(0, str(ROOT / "agent"))
    from src.tools.doc_reader_tool import DocReaderTool

    receipts = []
    for i in range(1, 33):
        x = json.loads(DocReaderTool().execute(file_path=str(HERE / "sources/george_hwang_2004.pdf"), pages=str(i)))
        assert x["status"] == "ok" and not x["truncated"]
        receipts.append(x)
    save(HERE / "sources/native_document_receipts.json", receipts)
    us = read(R / "conservative_native_20261106_v1/protocol.json")
    hk = read(R / "source_strategy_rd_20261106_v1/protocol_v2.json")["markets"]["HK"]
    scope = (
        "Historical research, all history seen. Fixed2022 US issuer cohort, exclude multiple listed classes, "
        "no present-day winner-only selection; price/momentum complete observations and dated lifecycle eligibility. "
        "HK fixed2017 ten stocks, conditional current/dated-snapshot board lots, missing dividend pay dates cannot fund buys. "
        "Not full-market original paper replication, no proven historical stock-connect or capacity for US. No orders/deployment."
    )
    protocol = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "economic_results_seen": 0,
        "source_url": "https://www.bauer.uh.edu/tgeorge/papers/gh4-paper.pdf",
        "source_definition": "George/Hwang price divided by trailing12month high; paper long/short top/bottom30%, overlapping6month cohorts. This batch does NOT implement that portfolio.",
        "adaptation": "Reuse academic_high52w on daily adjusted TOTAL-RETURN index, 252 sessions including today, cross-sectional zscore; not nominal price-only high. Core momentum252/21 applied to same TR index via identity split1/dividend0. No new factor discovery claim. Fixed topN, long-only, monthly replacement, equal-weight; not original six-cohort holding. HK is unvalidated market transfer.",
        "selection": "Common complete253-session positive TR history; HIGH and MOM rank percentiles ascending (higher better), COMBO arithmetic mean of two ranks. Select highest score, tie lexicographic ticker. US10 equal names total1; HK3 equal names total0.8. If fewer eligible than N: cash. No stops, trend filters, or post-return threshold tuning. Monthly last actual exchange close; next open. Incumbents retain rules.",
        "scope": scope,
        "factor_ids": {"HIGH": "academic_high52w", "MOM": "core_momentum_252_21"},
        "markets": {
            "US": {
                **{k: us[k] for k in ["start", "end", "warmup_start", "initial_cash", "costs", "claim_cases"]},
                "n": 10,
                "budget": 1.0,
                "names": ["COMBO", "HIGH", "MOM", "SPY", "QQQ", "MTUM", "INCUMBENT"],
            },
            "HK": {
                **{k: hk[k] for k in ["start", "end", "warmup_start", "initial_cash", "costs", "claim_cases"]},
                "n": 3,
                "budget": 0.8,
                "names": ["COMBO", "HIGH", "MOM", "INCUMBENT", "2800"],
            },
        },
        "issuer_members": us["issuer_members"],
        "execution": "Native cash engines, sell before buy, whole US shares/explicit HK lots, settled cash only, no off-schedule retry, no leverage, final liquidation. US same as Conservative corrected action contractv2 including unsupported events; HK same as source-strategy batch incl0.1% priorvolume failclosed guard. Native local extensions not upstream original engines. US grossdividends beforetax; HK no withholding model; no cashinterest.",
        "gates": {
            "material_excess_cagr": 0.05,
            "max_drawdown": 0.35,
            "comparison": "Every standard/stress and gross/zero claim scenario: CAGR at least5 percentagepoints above both incumbent and QQQ forUS; above incumbent and2800 forHK. CalendarCAGR365.25/(last-first) uniform withinmarket. No IC/OOS/forward-profit gate. Incomplete accounts UNKNOWN.35% is historical screen not guaranteed stop.",
            "subperiods": {"HK": [["2025-01-02", "2025-12-31"], ["2026-01-01", "2026-09-30"]]},
        },
        "orders_enabled": False,
        "source_hashes": {},
    }
    refs = [
        R / "conservative_native_20261106_v1/protocol.json",
        R / "conservative_native_20261106_v1/prepared.json",
        R / "conservative_native_20261106_v1/execution_contract_v2.json",
        R / "source_strategy_rd_20261106_v1/prepared.json",
        R / "source_strategy_rd_20261106_v1/protocol_v2.json",
        R / "broad_price_units_20261105_v1/release_subset.parquet",
        R / "broad_price_units_20261105_v1/nominal_price_candidates.parquet",
        R / "quarterly_earnings_inputs_20261105_v1/features.json",
        HERE / "sources/george_hwang_2004.pdf",
        HERE / "sources/native_document_receipts.json",
        ROOT / "agent/src/factors/zoo/academic/high52w.py",
        ROOT / "agent/src/factors/zoo/core/momentum_252_21.py",
    ]
    protocol["source_hashes"] = {str(x): sha(x) for x in refs}
    save(HERE / "protocol.json", protocol)
    print("FROZEN", sha(HERE / "protocol.json"), "32 native PDF page receipts; zero new returns")
