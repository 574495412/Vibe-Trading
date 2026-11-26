"""Collect bounded OKX depth and trade prefixes and record causal features."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
from subprocess import check_output
import sys
import tarfile
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import zlib

import pandas as pd


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from crypto_panic_rebound_20261126_v1.study import AGENT, BTC, FT, checked, read, receipt, write


API = "https://www.okx.com/api/v5/public/market-data-history"
HEADERS = {"User-Agent": "Vibe-Trading archival market research", "Accept-Encoding": "identity"}
ARCHIVE = FT / "user_data/crypto_quant/nfi80_extended_windows_20261126_v1"
SIDE = {b"buy": "asks", b"sell": "bids"}
BOOK_LIMIT = 24 * 1024**2
TRADE_LIMIT = 72 * 1024**2
START_PADDING = 5000
BOOK_CUTOFF = 295000
MATCH = 100
RECOVERY = 1000
CHUNK = 256 * 1024


class SourceFailure(ValueError):
    """A sampled source cannot establish its declared input contract."""


class VerifiedPrefix:
    def __init__(self, handle, limit):
        self.handle = handle
        self.limit = limit
        self.length = 0
        self.digest = sha256()

    def read(self, size=-1):
        remaining = self.limit - self.length
        if remaining == 0:
            raise SourceFailure("Archive prefix reached its byte limit before the cutoff")
        data = self.handle.read(remaining if size < 0 else min(size, remaining))
        self.length += len(data)
        self.digest.update(data)
        return data

    def receipt(self):
        return {"transferred_bytes": self.length, "prefix_sha256": self.digest.hexdigest()}


@contextmanager
def opening(url, limit):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "static.okx.com" or parsed.query:
        raise SourceFailure("Historical archive URL is outside the public OKX catalog format")
    headers = HEADERS | {"Range": f"bytes=0-{limit - 1}"}
    with urlopen(Request(url, headers=headers), timeout=45) as f:
        response_range = f.headers.get("Content-Range")
        if urlsplit(f.geturl()).hostname != "static.okx.com":
            raise SourceFailure("Unexpected archive host after redirect")
        if f.status not in (200, 206) or (f.status == 206 and not (response_range or "").startswith("bytes 0-")):
            raise SourceFailure("Exchange did not supply the beginning of the archive")
        yield VerifiedPrefix(f, limit), response_range


def catalog(day, families, module):
    result, refs = {}, []
    clock = day if module == 4 else day - pd.Timedelta(hours=8)
    ts = int(clock.timestamp() * 1000)
    for offset in range(0, len(families), 5):
        sleep(.50)
        part = families[offset:offset + 5]
        query = {"module": module, "instType": "SWAP", "instFamilyList": ",".join(part),
                 "dateAggrType": "daily", "begin": ts, "end": ts}
        request = Request(API + "?" + urlencode(query), headers=HEADERS)
        for attempt in range(2):
            try:
                with urlopen(request, timeout=20) as f:
                    response = f.read(1_000_000)
                break
            except (URLError, TimeoutError):
                if attempt:
                    raise
                sleep(2)
        refs.append(sha256(response).hexdigest())
        reply = json.loads(response)
        if reply["code"] != "0":
            raise SourceFailure(f"Catalog API code {reply['code']}")
        for group in reply["data"]:
            for instrument in group["details"]:
                family = instrument["instFamily"]
                if family not in part or family in result:
                    raise SourceFailure("Unexpected family in archive catalog")
                file, = instrument["groupDetails"]
                name = file["filename"]
                ending = ".zip" if module == 1 else ".tar.gz"
                if not (name.startswith(family + "-SWAP-") and name.endswith(day.date().isoformat() + ending)):
                    raise SourceFailure("Unexpected archive date, family or format")
                public = urlunsplit(urlsplit(file["url"])._replace(query="", fragment=""))
                result[family] = {**file, "url": public}
    return result, refs


def zip_lines(stream, member):
    header = stream.read(30)
    if len(header) != 30:
        raise SourceFailure("Missing ZIP local header")
    magic, _, flags, codec, _, _, _, _, _, name_size, extra_size = struct.unpack("<4s5H3I2H", header)
    name = stream.read(name_size)
    stream.read(extra_size)
    if magic != b"PK\x03\x04" or flags & 1 or codec != 8 or name != member.encode():
        raise SourceFailure("Unsupported ZIP member layout")
    unpack = zlib.decompressobj(-15)
    pending = b""
    while not unpack.eof:
        block = stream.read(CHUNK)
        if not block:
            raise SourceFailure("Trade ZIP ended before a complete member")
        lines = (pending + unpack.decompress(block)).split(b"\n")
        pending = lines.pop()
        yield from lines
    if pending:
        yield pending


def trades(file, family, midnight):
    url = file["url"]
    stop = midnight + BOOK_CUTOFF - MATCH - RECOVERY
    with opening(url, TRADE_LIMIT) as (stream, content_range):
        lines = zip_lines(stream, file["filename"].removesuffix(".zip") + ".csv")
        fields = next(lines).strip().decode("utf-8-sig").split(",")
        expected = ["instrument_name", "trade_id", "side", "price", "size", "created_time"]
        if fields not in (expected, expected + ["source"]):
            raise SourceFailure("Unknown historical trade header")
        has_source = len(fields) == 7
        support = set()
        buy, sell = 0.0, 0.0
        prior = None
        matched_window_ids = set()
        inst = (family + "-SWAP").encode()
        for raw in lines:
            raw = raw.strip()
            parts = raw.rsplit(b",", 2 if has_source else 1)
            ts = int(parts[-2] if has_source else parts[-1])
            if prior is not None and ts < prior:
                raise SourceFailure("Trade clocks have moved backwards")
            prior = ts
            if ts > stop:
                break
            if ts < midnight + START_PADDING or (has_source and parts[-1] != b"0"):
                continue
            product, identifier, taker, px, qty, *_ = raw.split(b",")
            if product != inst or identifier in matched_window_ids or taker not in SIDE:
                raise SourceFailure("Invalid instrument, trade ID or taker side")
            matched_window_ids.add(identifier)
            price, size = Decimal(px.decode()), float(qty)
            if price <= 0 or size <= 0:
                raise SourceFailure("Nonpositive trade price or size")
            support.add((ts, SIDE[taker], price))
            if taker == b"buy":
                buy += float(price) * size
            else:
                sell += float(price) * size
        if prior is None or prior <= stop:
            raise SourceFailure("Trade stream does not reach the latest eligible clock")
        report = stream.receipt() | {"url": url, "range": content_range, "last_seen_ms": prior,
                                     "format": "with_source" if has_source else "legacy",
                                     "eligible_trades": len(matched_window_ids)}
    flow = (buy - sell) / (buy + sell) if buy + sell > 0 else None
    return sorted(support), flow, report


def read_book(file, family, midnight, trade_groups):
    url = file["url"]
    limit = midnight + BOOK_CUTOFF
    keys = {(side, px) for _, side, px in trade_groups}
    changes = defaultdict(list)
    books = {"asks": {}, "bids": {}}
    epoch = 0
    prior = None
    initial_clock = None
    events = 0
    with opening(url, BOOK_LIMIT) as (stream, content_range):
        with gzip.GzipFile(fileobj=stream) as gz, tarfile.open(fileobj=gz, mode="r|") as archive:
            member = next(iter(archive))
            if member.name != file["filename"].removesuffix(".tar.gz") + ".data":
                raise SourceFailure("Unexpected L2 tar member")
            with archive.extractfile(member) as lines:
                for line in lines:
                    raw = json.loads(line)
                    ts = int(raw["ts"])
                    if raw["instId"] != family + "-SWAP" or (prior is not None and ts < prior):
                        raise SourceFailure("L2 clocks or instrument do not match catalog")
                    action = raw["action"]
                    if prior is None:
                        if action != "snapshot" or not midnight <= ts < midnight + START_PADDING:
                            raise SourceFailure("L2 tape has no starting snapshot before any eligible trade")
                        initial_clock = ts
                    prior = ts
                    if ts > limit:
                        break
                    if action == "snapshot":
                        epoch += 1
                    elif action != "update":
                        raise SourceFailure("Unknown L2 message action")
                    events += 1
                    for side, book in books.items():
                        if action == "snapshot":
                            book.clear()
                        for px, quantity, *_ in raw[side]:
                            price, size = Decimal(str(px)), Decimal(str(quantity))
                            original = book.get(price, Decimal(0))
                            if price <= 0 or size < 0:
                                raise SourceFailure("Invalid book price or quantity")
                            if action == "update" and size != original and (side, price) in keys:
                                changes[(side, price)].append((ts, original, size, epoch))
                            if size:
                                book[price] = size
                            else:
                                book.pop(price, None)
                    if action == "snapshot" or events % 500 == 0:
                        if not all(books.values()) or max(books["bids"]) >= min(books["asks"]):
                            raise SourceFailure("Crossed or empty reconstructed book in validation")
        report = stream.receipt() | {"url": url, "range": content_range, "initial_snapshot_ms": initial_clock,
                                     "last_seen_ms": prior,
                                     "messages_within_cutoff": events, "snapshots": epoch}
    if prior is None or prior <= limit or events < 2:
        raise SourceFailure("L2 tape does not cover the whole observation window")
    return changes, report


def recovery(trade_groups, changes):
    clock_lists = {key: [row[0] for row in values] for key, values in changes.items()}
    used = defaultdict(set)
    outcomes = {side: Counter(total=0, recovered=0) for side in SIDE.values()}
    for clock, side, price in trade_groups:
        key = (side, price)
        tape, clocks = changes.get(key, []), clock_lists.get(key, [])
        start, stop = bisect_left(clocks, clock), bisect_right(clocks, clock + MATCH)
        picked = next((i for i in range(start, stop) if i not in used[key] and tape[i][2] < tape[i][1]), None)
        if picked is None:
            continue
        used[key].add(picked)
        event_clock, before, after, epoch = tape[picked]
        later = tape[bisect_right(clocks, event_clock):bisect_right(clocks, event_clock + RECOVERY)]
        outcomes[side]["total"] += 1
        outcomes[side]["recovered"] += any(
            after + (before - after) / 2 <= current and kept_epoch == epoch
            for _, _, current, kept_epoch in later
        )
    return outcomes


def capture(day, pair, family, trade, book):
    record = {"pair": pair, "family": family, "day": day.date().isoformat()}
    if trade is None or book is None:
        return record | {"status": "missing_catalog", "trade_listed": trade is not None, "book_listed": book is not None}
    clock = int(day.timestamp() * 1000)
    try:
        groups, flow, trades_ref = trades(trade, family, clock)
        history, book_ref = read_book(book, family, clock, groups)
        result = recovery(groups, history)
    except (HTTPError, URLError, TimeoutError, OSError, EOFError, SourceFailure, zlib.error, tarfile.TarError) as error:
        return record | {"status": "source_failed", "reason": str(error)}
    value = None
    if all(side["total"] >= 3 for side in result.values()):
        bids, asks = result["bids"], result["asks"]
        value = bids["recovered"] / bids["total"] - asks["recovered"] / asks["total"]
    return record | {"status": "ok", "book": book_ref, "trade": trades_ref, "counts": result,
                     "recovery": value, "flow": flow, "unique_trade_groups": len(groups)}


def freeze():
    source = [HERE / "protocol.json", Path(__file__), HERE / "study.py",
              HERE.parent / "crypto_depth_gradient_20261126_v1/study.py",
              HERE.parent / "crypto_depth_gradient_20261126_v1/okx_trade_match_result.json",
              HERE.parent / "crypto_depth_gradient_20261126_v1/okx_quarterly_coverage.json",
              HERE.parent / "crypto_panic_rebound_20261126_v1/study.py",
              HERE.parent / "perp_discount_reversal_20261126_v1/study.py",
              AGENT / "src/factors/registry.py", AGENT / "src/factors/factor_analysis_core.py",
              AGENT / "src/tools/factor_analysis_tool.py", *sorted((HERE / "zoo/core").glob("*.py"))]
    return {"source_files": [receipt(path) for path in source],
            "market_plans": {str(y): receipt(ARCHIVE / f"annual_{y}/registrations/original-plan.json")
                             for y in (2024, 2025)},
            "vibe_git_head": check_output(["git", "rev-parse", "HEAD"], cwd=AGENT.parent, text=True).strip(),
            "label_results_observed": False}


def dates(frozen):
    for year, source in frozen["market_plans"].items():
        plan = read(checked(source))
        schedule = read(checked(plan["historical_schedule"]))["days"]
        for month in range(1, 13):
            for number in (3, 17):
                day = pd.Timestamp(year=int(year), month=month, day=number, tz="UTC")
                record = schedule[day.date().isoformat()]
                assert len(set(record["pairs"])) == 80 and pd.Timestamp(record["latest_input_close"]) < day
                yield day, [pair for pair in record["pairs"] if pair != BTC][:24]


def main():
    frozen = freeze()
    anchor = HERE / "freeze.json"
    if anchor.exists():
        assert frozen == read(anchor)
    else:
        write(anchor, frozen)
    days = HERE / "days"
    days.mkdir(exist_ok=True)
    saved = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for day, pairs in dates(frozen):
            path = days / f"{day:%Y-%m-%d}.json"
            if not path.exists():
                family = [pair.split("/")[0] + "-USDT" for pair in pairs]
                books, book_refs = catalog(day, family, 4)
                trades_files, trade_refs = catalog(day, family, 1)
                args = [(day, pair, key, trades_files.get(key), books.get(key)) for pair, key in zip(pairs, family)]
                results = list(pool.map(lambda values: capture(*values), args))
                write(path, {"input_anchor": receipt(anchor), "book_catalog_sha256": book_refs,
                             "trade_catalog_sha256": trade_refs, "rows": results})
            else:
                prior = read(path)
                assert checked(prior["input_anchor"]) == anchor
                results = prior["rows"]
            assert pairs == [row["pair"] for row in results]
            saved[day.date().isoformat()] = receipt(path)
            print(day.date(), dict(Counter(r["status"] for r in results)),
                  "valid_scores", sum(r.get("recovery") is not None for r in results), flush=True)
    write(HERE / "inputs.json", {"frozen": receipt(anchor), "days": saved})


if __name__ == "__main__":
    main()
