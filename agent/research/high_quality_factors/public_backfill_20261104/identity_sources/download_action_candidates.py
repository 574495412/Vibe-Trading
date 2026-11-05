"""Cache exact-filename action leads for the existing missing-open candidate labels.

Ticker equality and supplied date/value pairs are not admitted security identities
or cash-replay events. The caller never executes downloaded content.
"""
from __future__ import annotations
import concurrent.futures
import csv
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
BASE = "https://finstorage6ef5xpkr7mo3s.blob.core.windows.net/finance"

def fetch(name):
    url = BASE + "/" + urllib.parse.quote(name)
    dest = ROOT / "raw" / "azure_actions" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    rec = {"source_name": name, "url": url, "file": str(dest.relative_to(ROOT)),
           "checked_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        if dest.exists():
            body = dest.read_bytes()
            rec["reused_local"] = True
        else:
            with urllib.request.urlopen(url, timeout=45) as r:
                body = r.read(2_000_001)
                if len(body) > 2_000_000:
                    raise ValueError("Unexpected file > 2 MB")
                rec.update(retrieved_at=rec["checked_at"],status=r.status, etag=r.headers.get("ETag"),
                           last_modified=r.headers.get("Last-Modified"))
            dest.write_bytes(body)
        rec.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), downloaded=True)
    except Exception as e:
        rec.update(downloaded=False,error=f"{type(e).__name__}: {e}")
    return rec

if __name__ == "__main__":
    target_file = ROOT.parents[1] / "data/public_backfill_20261104/inventory/missing_open_pairs.csv"
    with target_file.open() as stream:
        labels = {r["ticker"] for r in csv.DictReader(stream)}
    # Search candidates only. Removing the provider suffix DOES NOT verify identity.
    targets = {re.sub(r"-\d{6}$", "", label) for label in labels}
    selected = []
    listings = []
    coverage = {}
    for kind in ["StockDividend", "StockSplit", "IndexChange"]:
        p = ROOT / "raw" / ("azure_"+kind+"_listing.xml")
        b = p.read_bytes()
        tree = ET.fromstring(b)
        names = [x.findtext("Name") for x in tree.findall(".//Blob")]
        if tree.findtext("NextMarker"):
            raise ValueError("Listing is paginated; incomplete source inventory")
        matched = [n for n in names if kind == "IndexChange" or
                   Path(n).stem.removesuffix("_divs") in targets]
        selected += matched
        coverage[kind] = {"listed_files":len(names), "selected_files":len(matched)}
        listings.append({"file":str(p.relative_to(ROOT)),"sha256":hashlib.sha256(b).hexdigest(),
                         "url":BASE+"?restype=container&comp=list&maxresults=5000&prefix=FirstRate_"+kind+"/"})
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        receipts = list(pool.map(fetch, selected))
    result = {"status":"NOT_ADMITTED", "target_labels":sorted(targets),
              "original_source_labels":sorted(labels),
              "target_file":str(target_file), "target_sha256":hashlib.sha256(target_file.read_bytes()).hexdigest(),
              "selection":"exact filename stem equals a source label after stripping only a trailing hyphen plus six digits; search candidates only, identity unverified",
              "coverage":coverage, "listings":listings, "files":receipts,
              "rights":"Third-party data in public Azure storage; redistributable license not established. Local inspection only."}
    (ROOT / "azure_actions_manifest.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"targets":len(targets),"coverage":coverage,"downloads":len(receipts),
                      "success":sum(r['downloaded'] for r in receipts),"bytes":sum(r.get('bytes',0) for r in receipts)}))
