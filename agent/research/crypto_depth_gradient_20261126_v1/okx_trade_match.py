"""Check whether public OKX trades can be joined to visible depth changes."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import tarfile
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
DAY = "2026-11-03"
FAMILY = "PENGU-USDT"
API = "https://www.okx.com/api/v5/public/market-data-history"
TAKER = {"buy": "asks", "sell": "bids"}


def public_file(url, max_bytes):
    assert urlsplit(url).hostname in {"www.okx.com", "static.okx.com"}
    with urlopen(Request(url, headers={"User-Agent": "Vibe-Trading public research"}), timeout=25) as response:
        data = response.read(max_bytes + 1)
    assert 0 < len(data) <= max_bytes
    return data


def trade_tape():
    local_day = datetime.fromisoformat(DAY).replace(tzinfo=timezone(timedelta(hours=8)))
    stamp = int(local_day.timestamp() * 1000)
    params = {"module": 1, "instType": "SWAP", "instFamilyList": FAMILY,
              "dateAggrType": "daily", "begin": stamp, "end": stamp}
    catalog = public_file(API + "?" + urlencode(params), 1_000_000)
    listing = json.loads(catalog)
    assert listing["code"] == "0"
    group, = listing["data"][0]["details"]
    entry, = group["groupDetails"]
    assert entry["filename"] == f"{FAMILY}-SWAP-trades-{DAY}.zip"
    source = public_file(entry["url"], 16 * 1024**2)
    trades = set()
    ids = set()
    with ZipFile(BytesIO(source)) as archive:
        member, = archive.namelist()
        assert member == entry["filename"].removesuffix(".zip") + ".csv"
        with TextIOWrapper(archive.open(member), encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                assert row["instrument_name"] == f"{FAMILY}-SWAP"
                assert row["trade_id"] not in ids
                ids.add(row["trade_id"])
                if row["source"] == "0":
                    trades.add((TAKER[row["side"]], Decimal(row["price"]), int(row["created_time"])))
    return trades, {"url": entry["url"], "zip_sha256": sha256(source).hexdigest(),
                    "catalog_sha256": sha256(catalog).hexdigest(), "all_trade_ids": len(ids)}


def visible_updates(source):
    changes = defaultdict(list)
    books = {"asks": {}, "bids": {}}
    with tarfile.open(fileobj=BytesIO(source), mode="r:gz") as archive:
        file, = archive.getmembers()
        with archive.extractfile(file) as lines:
            events = [json.loads(lines.readline()) for _ in range(5000)]
    first, last = None, None
    for event in events:
        assert event["instId"] == f"{FAMILY}-SWAP"
        assert event["action"] in ("snapshot", "update")
        clock = int(event["ts"])
        assert last is None or clock >= last
        first = clock if first is None else first
        last = clock
        for side, state in books.items():
            if event["action"] == "snapshot":
                state.clear()
            for px, size, *_ in event[side]:
                price, current = Decimal(px), Decimal(size)
                prior = state.get(price, Decimal(0))
                if event["action"] == "update" and current != prior:
                    changes[(side, price)].append((clock, prior, current))
                if current:
                    state[price] = current
                else:
                    state.pop(price, None)
    return first, last, changes


def main():
    evidence = json.loads((HERE / "okx_l2_provenance.json").read_text())["whole_archive"]
    assert evidence["date"] == DAY and evidence["inst_family"] == FAMILY
    source = public_file(evidence["url"], 32 * 1024**2)
    assert sha256(source).hexdigest() == evidence["sha256"]
    first, last, changes = visible_updates(source)
    tape, trade_source = trade_tape()
    times = {key: [event[0] for event in rows] for key, rows in changes.items()}
    tally = {side: Counter() for side in TAKER.values()}
    for side, price, clock in sorted(tape):
        if not first <= clock <= last - 1100:
            continue
        tally[side]["normal_trade_time_price_groups"] += 1
        key = side, price
        events, clocks = changes.get(key, []), times.get(key, [])
        block = events[bisect_left(clocks, clock):bisect_right(clocks, clock + 100)]
        decrease = next((event for event in block if event[2] < event[1]), None)
        if decrease is None:
            continue
        tally[side]["paired_with_visible_decrease"] += 1
        start, prior, low = decrease
        later = events[bisect_right(clocks, start):bisect_right(clocks, start + 1000)]
        if any(q_after >= (prior + low) / 2 for _, _, q_after in later):
            tally[side]["half_size_recovery_within_1s"] += 1
    report = {"book_sha256": evidence["sha256"], "trade_source": trade_source,
              "first_book_ms": first, "last_book_ms": last, "outcomes": tally,
              "join_rule": "Group normal trades by taker side, exact price and millisecond. Match first visible size decrease at same side and price within 100 ms.",
              "limit": "Timing association only; groups can share a depth update. No attribution of intent or forward-return study.",
              "native_accounts": 0}
    with (HERE / "okx_trade_match_result.json").open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(tally, flush=True)


if __name__ == "__main__":
    main()
