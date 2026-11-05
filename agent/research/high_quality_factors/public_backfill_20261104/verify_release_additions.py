"""Independently summarize new release row counts; does not compare price values."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.dataset as ds

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def counts(column):
    return {x["values"]: x["counts"] for x in pc.value_counts(column).to_pylist()}


def main():
    old_path = ROOT / "data/sp500_20261031/prices.parquet"
    manifest_path = HERE / "JOHNBRICK_DOWNLOAD_RECEIPT.json"
    manifest = json.loads(manifest_path.read_text())
    entry = next(a for a in manifest["assets"] if a["name"] == "prices.parquet")
    new_path = ROOT / entry["path"]
    expected = {old_path: "65d2a2df81f23db4ccf40e52023b0fd853f486ff4aa4ef477acd207df0217d26",
                new_path: entry["sha256"], manifest_path: sha(manifest_path), Path(__file__): sha(Path(__file__))}
    for path, digest in expected.items():
        assert sha(path) == digest
    old_ds, new_ds = ds.dataset(old_path), ds.dataset(new_path)
    old_dates = old_ds.to_table(columns=["date"])["date"]
    new_dates = new_ds.to_table(columns=["date"])["date"]
    old_max = pc.max(old_dates).as_py()
    old_counts, new_counts = counts(old_dates), counts(new_dates)
    date_diffs = {date: new_counts.get(date, 0) - old_counts.get(date, 0)
                  for date in set(old_counts) | set(new_counts)
                  if old_counts.get(date, 0) != new_counts.get(date, 0)}
    yearly = Counter()
    for date, diff in date_diffs.items():
        yearly[str(date.year)] += diff
    filt = ds.field("date") <= old_max
    old_labels = counts(old_ds.to_table(columns=["ticker"], filter=filt)["ticker"])
    new_labels = counts(new_ds.to_table(columns=["ticker"], filter=filt)["ticker"])
    label_diffs = {label: new_labels.get(label, 0) - old_labels.get(label, 0)
                   for label in set(old_labels) | set(new_labels)
                   if new_labels.get(label, 0) != old_labels.get(label, 0)}
    okta_dates = new_ds.to_table(columns=["date"], filter=ds.field("ticker") == "OKTA")["date"]
    output = {
        "status": "INDEPENDENT_ROW_COUNT_COMPARISON_ONLY_NOT_ADMITTED",
        "old_rows": len(old_dates), "new_rows": len(new_dates),
        "net_row_increase": len(new_dates) - len(old_dates),
        "old_last_date": old_max.date().isoformat(),
        "new_last_date": pc.max(new_dates).as_py().date().isoformat(),
        "net_increase_by_year": dict(sorted(yearly.items())),
        "row_count_changed_dates": len(date_diffs),
        "ticker_row_count_differences_through_old_last_date": dict(sorted(label_diffs.items())),
        "new_dates_after_old_last_date": {date.date().isoformat(): count
                                          for date, count in sorted(new_counts.items()) if date > old_max},
        "new_okta_rows": len(okta_dates),
        "new_okta_first_date": pc.min(okta_dates).as_py().date().isoformat(),
        "new_okta_last_date": pc.max(okta_dates).as_py().date().isoformat(),
        "input_and_script_sha256": {str(p.relative_to(ROOT)): digest for p, digest in expected.items()},
        "limitations": ["Row counts alone do not prove existing values are unchanged.",
                        "OKTA source labels do not authenticate permanent security identity.",
                        "This does not change the separate finding of zero repaired original open/endpoint gaps."]}
    assert output["net_row_increase"] == 3976
    assert label_diffs == {"OKTA": 2404}
    for path, digest in expected.items():
        assert sha(path) == digest
    (HERE / "JOHNBRICK_ADDITIONS_VERIFICATION.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({k: v for k, v in output.items() if k not in ("input_and_script_sha256", "limitations")}, indent=2))


if __name__ == "__main__":
    main()
