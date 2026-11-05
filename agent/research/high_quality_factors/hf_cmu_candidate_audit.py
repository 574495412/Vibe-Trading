"""Compare frozen HF candidate opens to same-text/date CMU opens, without joining data."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import sys
import tarfile

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from research.high_quality_factors.cmu_open_coverage_audit import parse_rows

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "hf_2005_open_supplement"
CMU = ROOT / "data" / "cmu_stock_history_2007" / "history.tar.gz"
SOURCE = ROOT / "HF_2005_LABEL_DIAGNOSTIC_RECEIPT.json"
MANIFEST = ROOT / "HF_2005_OPEN_MANIFEST.json"
PROTOCOL = ROOT / "HF_CMU_CANDIDATE_PROTOCOL.md"
PINNED = {
    SOURCE: "4c35bd0492287abb0d37b6a4b08c193a86a0c65f649ddd05f2fd5350aa58e35b",
    MANIFEST: "f71a2caa0f245fd34e7d518d7594f038f27ccf945ffe1b34945a6692471bc83f",
    PROTOCOL: "ec200b55afe6182cb2e7c141eb1c9541403a430e5d76886812fb7c5456e15a13",
    CMU: "0c57ced65ffc0b2f79e2d0962f09581377d3e442bbafd9fca60b6cd06cf01813",
    ROOT / "cmu_open_coverage_audit.py": "b7b93f2e78413f7d9b60018fea765a4fc12b325c61af7f4bcf81bf99c798ca47",
}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_inputs() -> dict:
    for path, expected in PINNED.items():
        if digest(path) != expected:
            raise ValueError(f"input hash mismatch: {path}")
    manifest = json.loads(MANIFEST.read_text())
    entries = manifest["files"]
    if len(entries) != 12:
        raise ValueError("expected twelve fixed minute shards")
    for month, entry in entries.items():
        path = DATA / f"{month}.parquet"
        if path.stat().st_size != entry["bytes"] or digest(path) != entry["sha256"]:
            raise ValueError(f"minute shard mismatch: {month}")
    return entries


def positive(value) -> float | None:
    if isinstance(value, (bool, np.bool_, complex, np.complexfloating, str, bytes)):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def compare_rows(rows: pd.DataFrame, file_present: bool, date_present: bool,
                 cmu_open: float | None) -> dict:
    """Classify missing and malformed rows without inventing zero prices."""
    result = {"status": None, "hf_open": None, "hf_volume": None,
              "cmu_open": None, "hf_over_cmu": None}
    if len(rows) == 0:
        result["status"] = "hf_missing"
        return result
    if len(rows) != 1:
        result["status"] = "hf_duplicate"
        return result
    op = positive(rows.iloc[0]["open"])
    volume = positive(rows.iloc[0]["volume"])
    if op is None or volume is None:
        result["status"] = "hf_invalid"
        return result
    result.update(hf_open=op, hf_volume=volume)
    if not file_present:
        result["status"] = "cmu_file_missing"
    elif not date_present:
        result["status"] = "cmu_date_missing"
    elif positive(cmu_open) is None:
        result["status"] = "cmu_invalid"
    else:
        price = positive(cmu_open)
        ratio = op / price
        if not math.isfinite(ratio):
            raise ValueError("price ratio overflows")
        result.update(cmu_open=price, hf_over_cmu=ratio,
                      status="agree" if math.isclose(op, price, rel_tol=.01, abs_tol=.01) else "disagree")
    return result


def selected_pairs(receipt: dict) -> list[dict]:
    pairs = []
    for pair in receipt["pairs"]:
        variants = [v["candidate"] for v in pair["candidate_text_variants"]
                    if v["open_positive_unique"] and not v["matches_other_active_label"]
                    and not v["shared_by_active_labels"]]
        if len(variants) > 1:
            raise ValueError("more than one non-colliding variant for one source label")
        if variants:
            pairs.append({"signal_date": pair["signal_date"], "next_session": pair["next_session"],
                          "source_label": pair["ticker"], "candidate": variants[0]})
    keys = {(r["signal_date"], r["source_label"]) for r in pairs}
    if len(pairs) != 713 or len(keys) != 713:
        raise ValueError("frozen selection must contain 713 unique source-label/month pairs")
    return pairs


def load_cmu(pairs: list[dict]) -> tuple[set[str], dict]:
    needed = defaultdict(set)
    for pair in pairs:
        needed[pair["candidate"]].add(pair["next_session"])
    found = {}
    seen = set()
    with tarfile.open(CMU, "r|gz") as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            if (not item.isfile() or len(path.parts) != 2 or path.parts[0] != "history"
                    or path.suffix != ".csv" or path.stem not in needed):
                continue
            label = path.stem
            if label in seen:
                raise ValueError(f"duplicate CMU label file: {label}")
            seen.add(label)
            source = archive.extractfile(item)
            if source is None:
                raise ValueError("unreadable CMU archive member")
            for day, value in parse_rows(source.read(), needed[label]).items():
                found[(label, day)] = value
    return seen, found


def run() -> tuple[dict, list[dict]]:
    if xcals.__version__ != "4.13.2":
        raise ValueError("exchange_calendars 4.13.2 required")
    entries = verify_inputs()
    pairs = selected_pairs(json.loads(SOURCE.read_text()))
    labels, cmu = load_cmu(pairs)
    calendar = xcals.get_calendar("XNYS", start="2005-01-01", end="2006-01-15")
    results = []
    dates = sorted({r["next_session"] for r in pairs})
    if len(dates) != 12:
        raise ValueError("expected twelve next-session dates")
    for day in dates:
        part = [r for r in pairs if r["next_session"] == day]
        when = calendar.session_open(pd.Timestamp(day))
        path = DATA / f"{day[:7]}.parquet"
        selected = sorted({r["candidate"] for r in part})
        table = ds.dataset(path, format="parquet").to_table(
            columns=["ticker", "timestamp", "open", "volume"],
            filter=(ds.field("timestamp") == when.to_pydatetime()) & ds.field("ticker").isin(selected))
        frame = table.to_pandas()
        grouped = {k: v for k, v in frame.groupby("ticker", sort=False)}
        empty = frame.iloc[:0]
        for item in part:
            key = (item["candidate"], day)
            result = compare_rows(grouped.get(item["candidate"], empty), item["candidate"] in labels,
                                  key in cmu, cmu.get(key))
            results.append({**item, **result})
    results.sort(key=lambda r: (r["signal_date"], r["source_label"]))
    if len(results) != 713:
        raise ValueError("incomplete candidate outputs")
    verify_inputs()
    statuses = ("agree", "disagree", "hf_missing", "hf_duplicate", "hf_invalid",
                "cmu_file_missing", "cmu_date_missing", "cmu_invalid")
    def summarize(items):
        counts = Counter(r["status"] for r in items)
        return {"candidate_pairs": len(items), **{status: counts[status] for status in statuses}}
    result = {"status": "NOT_ADMITTED", "protocol_sha256": PINNED[PROTOCOL],
              "source_receipt_sha256": PINNED[SOURCE], "cmu_archive_sha256": PINNED[CMU],
              "cmu_parser_sha256": PINNED[ROOT / "cmu_open_coverage_audit.py"],
              "minute_shards": {k: v["sha256"] for k, v in entries.items()},
              "audit_code_sha256": digest(Path(__file__)), "calendar_version": xcals.__version__,
              "overall": summarize(results),
              "months": {day: summarize([r for r in results if r["next_session"] == day]) for day in dates},
              "limitations": ["Selected 713 records are post-hoc text leads, not securities or investment universe.",
                              "Same text/date and price do not prove identity, source independence, adjustment or execution.",
                              "CMU may be survivorship biased; missing prices remain unknown."]}
    return result, results


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: hf_cmu_candidate_audit.py SUMMARY_JSON DETAIL_JSON")
    summary, details = run()
    detail_bytes = (json.dumps(details, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    detail_path = Path(sys.argv[2])
    detail_path.write_bytes(detail_bytes)
    summary["detail_sha256"] = hashlib.sha256(detail_bytes).hexdigest()
    Path(sys.argv[1]).write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(json.dumps(summary["overall"], indent=2))
