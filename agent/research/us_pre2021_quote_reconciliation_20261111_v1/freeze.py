"""Freeze quote exceptions and source/field rules before replacement selection."""
from datetime import datetime, timezone
from common import HERE, ROOT, PRIOR, read, save, sha


def main():
    (HERE / "runtime").mkdir(exist_ok=False)
    prior = read(PRIOR / "cohort_review.json")
    profiles = read(prior["profiles_path"])
    bad = {r["symbol"]: r["invalid_ohlc_dates"] for r in profiles if r["invalid_ohlc_dates"]}
    assert sum(map(len, bad.values())) == 17
    save(HERE / "protocol.json", dict(created_at=datetime.now(timezone.utc).isoformat(),
        cohort="unchanged 2020-12-31 505 securities", quote_window=["2019-01-01", "2022-12-31"],
        prior_completion_sha256=sha(PRIOR / "completion.json"), prior_profiles_sha256=sha(prior["profiles_path"]),
        exceptions=bad, auxiliary_frozen_nominal_candidates=str(HERE.parent / "broad_price_units_20261105_v1/nominal_price_candidates.parquet"),
        fields_policy="Observed high/low only for nonzero primary bars; observed full OHLCV for all-zero bars. All other observations unchanged.",
        direct_request_policy="One original-source alias request each for PARA and CBS, targeted Longbridge dates for CAT/COO/CVS/ROP; retain failures",
        no_interpolation_extrema_synthesis_or_fill=True,
        unit_reconciliation="Compare full overlap nominal close, report float32 serialization envelope and all mismatches; at least250 positive overlaps. Do not equate this to full identity or adjustment certification.",
        original_documents=[
            "https://ir.paramount.com/news-releases/news-release-details/viacomcbs-unveils-new-company-name-global-content-slate-and",
            "https://ir.paramount.com/node/67291/html",
            "https://infomemo.theocc.com/infomemos?number=50074"],
        known_alias=dict(old="VIAC", new="PARA", issuer_cik="0000813828", share_class="Class B Common Stock", effective="2022-02-17"),
        source_vintage="current provider history, not a point-in-time provider archive",
        full_strategy_admission=False, new_accounts_planned=0, production_eligible=False))
    print("FROZEN_QUOTE_RECONCILIATION", len(bad), "symbols", 17, "bars", flush=True)


if __name__ == "__main__":
    main()
