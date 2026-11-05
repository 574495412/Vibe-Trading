"""Offline, hash-bound inspection of downloaded reference-data leads."""
from __future__ import annotations
import collections
import csv
import datetime as dt
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent

def sha(body):
    return hashlib.sha256(body).hexdigest()

def archive_profile(name):
    p = ROOT / "raw" / name
    if not p.exists():
        return {"downloaded":False}
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate ZIP members")
        bad = z.testzip()
        if bad:
            raise ValueError(f"ZIP CRC failure: {bad}")
        result = {"downloaded":True,"bytes":p.stat().st_size,"sha256":sha(p.read_bytes()),
                  "crc_verified":True,"members":len(names)}
        profiles = {}
        for name in names:
            if name.endswith(".csv"):
                rows = list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))))
                dates = [r.get("date") or r.get("effective_date") for r in rows]
                dates = [v for v in dates if v]
                profiles[name.split("/",1)[1]] = {"rows":len(rows), "columns":list(rows[0]) if rows else [],
                    "min_date":min(dates) if dates else None,"max_date":max(dates) if dates else None}
            if name.endswith("/pitindex/data/build_metadata.json"):
                result["publisher_build_metadata"] = json.loads(z.read(name))
        result["csv_profiles"] = profiles
        groups = collections.defaultdict(list)
        rejected = []
        for name in names:
            rel = name.split("/",1)[-1]
            if rel.startswith("data/") and name.endswith(".gz"):
                # Inspect gzip integrity, but never treat quarantined data as valid.
                data = gzip.decompress(z.read(name))
                if "/_rejected/" in rel:
                    rejected.append(rel)
                    continue
                group = "/".join(rel.split("/")[:3])
                groups[group].append({"path":rel,"bytes":len(data)})
        result["gzip_groups"] = {k:{"files":len(v), "decompressed_bytes":sum(r["bytes"] for r in v),
                                         "first_path":min(r["path"] for r in v),"last_path":max(r["path"] for r in v)}
                                 for k,v in groups.items()}
        result["rejected_files_excluded"] = rejected
    return result

def actions_profile():
    manifest = json.loads((ROOT / "azure_actions_manifest.json").read_text())
    out = {"coverage":manifest["coverage"], "files":[], "rows":collections.Counter()}
    for rec in manifest["files"]:
        if not rec["downloaded"]:
            continue
        p = ROOT / rec["file"]
        body = p.read_bytes()
        if sha(body) != rec["sha256"]:
            raise ValueError(f"Input mutated: {p}")
        if p.suffix != ".txt":
            continue
        rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
        kind = "dividend" if "StockDividend" in str(p) else "split"
        dates = []
        values = []
        formats = collections.Counter()
        for r in rows:
            if len(r) != 2:
                raise ValueError(f"Expected 2 columns: {p}")
            fmt = "%Y-%m-%d" if re.fullmatch(r"\d{4}-\d{2}-\d{2}",r[0]) else "%m/%d/%y"
            date = dt.datetime.strptime(r[0],fmt).date()
            formats[fmt] += 1
            value = Decimal(r[1])
            if not value.is_finite() or value <= 0:
                raise ValueError(f"Invalid action magnitude: {p}")
            if date > dt.date(2026,11,4):
                raise ValueError(f"Ambiguous future date: {p}")
            dates.append(date.isoformat()); values.append(value)
        out["files"].append({"file":rec["file"],"sha256":rec["sha256"],"kind":kind,
            "rows":len(rows),"observed_date_formats":dict(formats),"duplicate_literal_rows":len(rows)-len(set(map(tuple,rows))),
            "duplicate_dates":len(dates)-len(set(dates)),"min_date":min(dates),"max_date":max(dates),
            "date_semantics":"Unverified supplier date; not assumed announcement, ex-date, or payable time",
            "security_identity":"Unverified ticker label"})
        out["rows"][kind] += len(rows)
    out["rows"] = dict(out["rows"])
    return out

if __name__ == "__main__":
    result = {"status":"NOT_ADMITTED", "pitindex":archive_profile("pitindex.zip"),
              "timemachine":archive_profile("us-markets-timemachine.zip"),
              "azure_actions":actions_profile()}
    (ROOT / "profile_receipt.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"pitindex_csvs":len(result["pitindex"].get("csv_profiles",{})),
                      "timemachine_downloaded":result["timemachine"]["downloaded"],
                      "action_rows":result["azure_actions"]["rows"]}))
