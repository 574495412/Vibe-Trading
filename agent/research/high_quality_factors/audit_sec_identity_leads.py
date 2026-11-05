"""Find SEC-derived identity leads without admitting or joining any prices.

Exact-ticker, dated overlaps identify rows for human follow-up only. They do
not establish unique security identity, independent PIT provenance, trading
availability or whether either input is correct. No factor or returns are run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data/royelee_delist_806078"
MEMBERSHIP = ROOT / "data/sp500_20261031/membership_intervals.parquet"
EXPECTED = {
    "membership": "1e22ffca5e15d52872912413c55e64ead85bbb835e2148f5bbaaf84f33ea7cd0",
    "seeds": "39ce3651cabf6c05de24c9d6c4947f0bd41336515a7c373aab5aab608dfbc9d9",
    "securities": "fc0825683581ba9f2dede4a9564d283ac5f11cdda7584c35c7e3ac92fb7ec0d9",
    "uncertain": "56fe60a12c12bdd29a2efb3bfa7e77e8b37793425864af3aa09450a41b739d61",
    "disputes": "58a15037c07d5638d52da5fefd0367db23f82ac21fb96e67e4ef434a8644dc84",
}


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compare(intervals: pd.DataFrame, seeds: pd.DataFrame, securities: pd.DataFrame,
            uncertain: pd.DataFrame, disputes: pd.DataFrame) -> dict:
    """Report overlap leads for every source label; never construct a mapping."""
    fields = [(intervals, {"ticker", "start", "end"}),
              (seeds, {"ticker", "as_of", "sec_id", "verdict"}),
              (securities, {"sec_id", "figi_source"}),
              (uncertain, {"kind", "sec_id", "ticker", "date"}), (disputes, {"sec_id"})]
    if any(not isinstance(df, pd.DataFrame) or not cols <= set(df) for df, cols in fields):
        raise ValueError("required input fields missing")
    iv, seed = intervals.copy(), seeds.copy()
    if iv.ticker.isna().any() or seed.ticker.isna().any():
        raise ValueError("missing ticker")
    iv["start"] = pd.to_datetime(iv.start, errors="raise")
    iv["end"] = pd.to_datetime(iv.end, errors="raise")
    seed["as_of"] = pd.to_datetime(seed.as_of, errors="raise")
    if iv.start.isna().any() or seed.as_of.isna().any() or ((iv.end.notna()) & (iv.end <= iv.start)).any():
        raise ValueError("invalid interval or observation date")
    for _, group in iv.sort_values(["ticker", "start"]).groupby("ticker", sort=False):
        prior_end = None
        for row in group.itertuples(index=False):
            if prior_end is not None and (pd.isna(prior_end) or row.start < prior_end):
                raise ValueError("overlapping source membership intervals")
            prior_end = row.end
    if securities.sec_id.duplicated().any() or securities.sec_id.isna().any():
        raise ValueError("security table has duplicate or missing ids")
    # Johnbrick's [start,end) semantics apply to membership only. A seed is an
    # observation on its own as_of date, never an inferred interval.
    seed = seed[(seed.as_of >= "2004-01-01") & (seed.as_of < "2026-01-01")]
    joined = seed.merge(iv, on="ticker", how="inner", validate="many_to_many")
    joined = joined[(joined.as_of >= joined.start) & (joined.end.isna() | (joined.as_of < joined.end))].copy()
    joined["sec_id"] = joined.sec_id.fillna("").astype(str).str.strip()
    joined["verdict"] = joined.verdict.fillna("").astype(str).str.strip()
    source = securities.set_index("sec_id").figi_source.to_dict()
    flagged = set(uncertain.loc[uncertain.kind.eq("security"), "sec_id"].dropna().astype(str))
    all_flagged = set(uncertain.sec_id.dropna().astype(str))
    uncertain_seeds = uncertain.loc[uncertain.kind.eq("seed") & uncertain.ticker.notna()
                                     & uncertain.date.notna(), ["ticker", "date"]].copy()
    uncertain_seeds["date"] = pd.to_datetime(uncertain_seeds.date, errors="raise")
    uncertain_seed_keys = set(zip(uncertain_seeds.ticker, uncertain_seeds.date))
    disputed = set(disputes.sec_id.dropna().astype(str))
    overlaps = {}
    for ticker, group in joined.groupby("ticker", sort=True):
        ids = sorted(set(group.sec_id) - {""})
        same_day_conflicts = []
        for day, day_group in group.groupby("as_of", sort=True):
            day_ids = sorted(set(day_group.sec_id) - {""})
            if len(day_ids) > 1:
                same_day_conflicts.append({"date": day.date().isoformat(), "source_sec_ids": day_ids})
        overlaps[ticker] = {
            "overlap_observations": int(len(group)),
            "observation_dates": int(group.as_of.nunique()),
            "source_ids": ids,
            "source_id_count": len(ids),
            "source_verdict_counts": {str(k): int(v) for k, v in group.verdict.value_counts().items()},
            "same_date_multiple_ids": same_day_conflicts,
            "source_identity_uncertain_ids": sorted(set(ids) & flagged),
            "source_any_uncertain_ids": sorted(set(ids) & all_flagged),
            "source_uncertain_seed_dates": sorted({day.date().isoformat() for day in group.as_of
                                                     if (ticker, day) in uncertain_seed_keys}),
            "source_disputed_ids": sorted(set(ids) & disputed),
            "source_id_origins": {id_: str(source.get(id_, "missing_security_row")) for id_ in ids},
        }
    labels = sorted(set(iv.ticker.astype(str)))
    for label in labels:
        overlaps.setdefault(label, {"overlap_observations": 0, "observation_dates": 0,
                                    "source_ids": [], "source_id_count": 0,
                                    "source_verdict_counts": {}, "same_date_multiple_ids": [],
                                    "source_identity_uncertain_ids": [], "source_any_uncertain_ids": [],
                                    "source_uncertain_seed_dates": [], "source_disputed_ids": [],
                                    "source_id_origins": {}})
    labels_with_overlap = [x for x in labels if overlaps[x]["overlap_observations"]]
    return {
        "scope": "exact original ticker, dated seed observation within [start,end); no price join",
        "membership_label_count": len(labels),
        "labels_with_overlap": len(labels_with_overlap),
        "labels_without_overlap": len(labels) - len(labels_with_overlap),
        "labels_with_multiple_source_ids_over_time": sum(overlaps[x]["source_id_count"] > 1 for x in labels),
        "labels_with_same_day_multiple_source_ids": sum(bool(overlaps[x]["same_date_multiple_ids"]) for x in labels),
        "labels_with_source_security_uncertainty": sum(bool(overlaps[x]["source_identity_uncertain_ids"]) for x in labels),
        "labels_with_any_source_uncertainty": sum(bool(overlaps[x]["source_any_uncertain_ids"] or overlaps[x]["source_uncertain_seed_dates"]) for x in labels),
        "labels_with_disputed_source_ids": sum(bool(overlaps[x]["source_disputed_ids"]) for x in labels),
        "overlapping_seed_rows": int(len(joined)),
        "source_verdict_counts": {str(k): int(v) for k, v in joined.verdict.value_counts().items()},
        "classification": "UNVERIFIED_LEADS_ONLY",
        "limitations": ["sparse observations do not verify entire membership intervals",
                        "same-name overlap does not establish security-level identity",
                        "source may share upstream inputs; apparent agreement is not independent confirmation",
                        "publisher verdicts and absence of flags are not independent audits",
                        "PIT availability, raw open, delisting settlement and licensing remain unverified"],
        "per_label": {label: overlaps[label] for label in labels},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--membership", type=Path, default=MEMBERSHIP)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = {"membership": args.membership, "seeds": args.data_dir / "seeds.csv",
             "securities": args.data_dir / "securities.csv", "uncertain": args.data_dir / "uncertain.csv",
             "disputes": args.data_dir / "disputes.csv"}
    if {k: _sha(p) for k, p in paths.items()} != EXPECTED:
        raise ValueError("source SHA-256 mismatch")
    result = compare(pd.read_parquet(paths["membership"]),
                     pd.read_csv(paths["seeds"], dtype=str),
                     pd.read_csv(paths["securities"], dtype=str),
                     pd.read_csv(paths["uncertain"], dtype=str),
                     pd.read_csv(paths["disputes"], dtype=str))
    if {k: _sha(p) for k, p in paths.items()} != EXPECTED:
        raise ValueError("source changed during audit")
    result["input_sha256"] = EXPECTED
    result["source_commit"] = "806078a02b02f9b4d01ddcd7eb7e8fc4eb8db5de"
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "per_label"}, indent=2))


if __name__ == "__main__":
    main()
