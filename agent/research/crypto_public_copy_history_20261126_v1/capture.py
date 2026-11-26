"""Paginate the documented public records of the already archived OKX profiles."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from statistics import median
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import pandas as pd


HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "apex_volume_crypto_native_20261126_v1/okx_lead_sample.json"
ENDPOINT = "https://www.okx.com/api/v5/copytrading/public-subpositions-history"
PAGE_LIMIT = 20


def load(path):
    return json.loads(path.read_text())


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def digest(path):
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def fetch(rank, unique_code, root):
    rows, pages = [], []
    after = None
    terminal = "request_limit"
    for page in range(1, PAGE_LIMIT + 1):
        params = {"instType": "SWAP", "uniqueCode": unique_code, "limit": 100}
        if after is not None:
            params["after"] = after
        sleep(.5)
        try:
            with urlopen(f"{ENDPOINT}?{urlencode(params)}", timeout=12) as response:
                body, status = response.read(), response.status
        except HTTPError as error:
            terminal = f"http_{error.code}"
            break
        except (OSError, URLError) as error:
            terminal = f"transport_{type(error).__name__}"
            break
        path = root / f"profile-{rank:02d}-page-{page:02d}.json"
        path.write_bytes(body)
        document = load(path)
        code = document["code"]
        payload = document.get("data") or []
        pages.append({"receipt": digest(path), "request_cursor": after, "http_status": status,
                      "api_code": code, "rows": len(payload)})
        if code != "0":
            terminal = f"api_{code}"
            break
        if not payload:
            terminal = "empty_page"
            break
        indexes = [int(row["subPosId"]) for row in payload]
        assert all(row["uniqueCode"] == unique_code and row["instType"] == "SWAP" for row in payload)
        if len(indexes) != len(set(indexes)) or indexes != sorted(indexes, reverse=True):
            terminal = "non_unique_or_unsorted_page"
            break
        if after is not None and indexes[0] >= int(after):
            terminal = "cursor_did_not_advance"
            break
        rows.extend(payload)
        after = payload[-1]["subPosId"]
    assert len(rows) == len({row["subPosId"] for row in rows})
    return rows, pages, terminal


def report(rows, earlier):
    keys = ("instId", "posSide", "mgnMode", "lever", "margin", "pnl", "pnlRatio", "openTime", "closeTime")
    old = Counter(tuple(record[key] for key in keys) for record in earlier)
    new = Counter(tuple(record[key] for key in keys) for record in rows)
    common = sum((old & new).values())
    if not rows:
        return {"rows": 0, "prior_exposed_rows_matched": common}
    closed = [pd.Timestamp(int(row["closeTime"]), unit="ms", tz="UTC") for row in rows]
    opened = [pd.Timestamp(int(row["openTime"]), unit="ms", tz="UTC") for row in rows]
    assert all(a <= b for a, b in zip(opened, closed, strict=True))
    eligible = [row for row in rows if row["ccy"] == "USDT" and row["posSide"] in ("long", "short")
                and all(row[key] and float(row[key]) > 0 for key in ("openAvgPx", "closeAvgPx", "margin", "lever"))]
    price, proxy, capitals, cash_pnl = [], [], [], []
    for row in eligible:
        exposure = float(row["margin"]) * float(row["lever"])
        gross = (float(row["closeAvgPx"]) / float(row["openAvgPx"]) - 1)
        cash = float(row["pnl"])
        price.append(gross if row["posSide"] == "long" else -gross)
        proxy.append(cash / exposure)
        capitals.append(exposure)
        cash_pnl.append(cash)
    pnl = [float(row["pnl"]) for row in rows if row["ccy"] == "USDT"]
    wins = sorted(x for x in pnl if x > 0)
    return {
        "rows": len(rows), "prior_exposed_rows_matched": common,
        "open_clock_min": min(opened).isoformat(), "closed_clock_min": min(closed).isoformat(),
        "closed_clock_max": max(closed).isoformat(), "closed_span_days": float((max(closed) - min(closed)).total_seconds() / 86400),
        "directions": dict(Counter(row["posSide"] for row in rows)), "instruments": dict(Counter(row["instId"] for row in rows)),
        "fields_union": sorted(set().union(*(row.keys() for row in rows))),
        "visible_usdt_positive_pnl_records": len(wins),
        "visible_usdt_negative_pnl_records": sum(x < 0 for x in pnl),
        "top_five_pnl_fraction_of_visible_gross_pnl": fsum(wins[-5:]) / fsum(wins) if wins else None,
        "eligible_price_and_exposure_records": len(eligible),
        "mean_directional_gross_price_return": fsum(price) / len(price) if price else None,
        "median_directional_gross_price_return": median(price) if price else None,
        "mean_per_record_pnl_over_reported_margin_times_leverage": fsum(proxy) / len(proxy) if proxy else None,
        "position_exposure_weighted_pnl_proxy": fsum(cash_pnl) / fsum(capitals) if capitals else None,
    }


def main():
    source = digest(OLD)
    protocol = digest(HERE / "protocol.json")
    fixed = load(OLD)["selected"]
    assert [row["rank"] for row in fixed] == [1, 2, 3]
    raw = HERE / "raw"
    raw.mkdir()
    start = datetime.now(timezone.utc).isoformat()
    targets = []
    for row in fixed:
        rank = row["rank"]
        records, pages, reason = fetch(rank, row["public_unique_code"], raw)
        targets.append({"archive_rank": rank, "stop": reason, "pages": pages, "profile": report(records, row["observations"])})
        print(rank, len(records), reason, flush=True)
    write(HERE / "capture.json", {"source": digest(Path(__file__)), "protocol": protocol, "prior_snapshot": source,
                                  "started_utc": start, "ended_utc": datetime.now(timezone.utc).isoformat(),
                                  "targets": targets, "funded_accounts": 0, "orders_enabled": False})


if __name__ == "__main__":
    main()
