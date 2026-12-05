"""Collect public HYPEUSDT Level 1 around UTC five-minute order decisions."""

from argparse import ArgumentParser
from asyncio import TimeoutError, run, sleep, wait_for
from datetime import UTC, datetime
import gzip
import json
from pathlib import Path
from time import time_ns

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

URL = "wss://fstream.binance.com/public/ws/hypeusdt@bookTicker"
CONTRACT = "HYPEUSDT"
INTERVAL_US = 300_000_000
MINUTE_US = 60_000_000
LEAD_US = 8_000_000
TAIL_US = 12_000_000


def clock_us():
    return time_ns() // 1000


def stamp(us):
    return datetime.fromtimestamp(us / 1_000_000, UTC).isoformat()


def write_packet(root, key, rows):
    if not rows:
        return
    final = root / f"{key}.jsonl.gz"
    stage = root / f"{key}.partial"
    with gzip.open(stage, "wt", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    stage.replace(final)
    print(f"{stamp(key)} {len(rows)} quote observations", flush=True)


async def archive(root, minutes, continuous=False):
    root.mkdir(parents=True, exist_ok=False)
    started = clock_us()
    deadline = started + minutes * 60_000_000
    meta = {"symbol": CONTRACT, "url": URL, "capture_started_utc": stamp(started),
            "planned_stop_utc": stamp(deadline)}
    if continuous:
        meta["continuous_shard_seconds"] = 60
    else:
        meta.update(pre_boundary_seconds=8, post_boundary_seconds=12)
    (root / "capture.json").write_text(json.dumps(meta, indent=2) + "\n")
    rows = []
    bucket = None
    session = 0
    count = 0
    with (root / "sessions.jsonl").open("x") as log:
        def log_event(message):
            log.write(json.dumps({"timestamp": stamp(clock_us()), "session": session, **message}) + "\n")
            log.flush()

        try:
            while clock_us() < deadline:
                try:
                    async with connect(URL, open_timeout=6, close_timeout=2) as socket:
                        session += 1
                        log_event({"status": "connected"})
                        print(f"Connected to {CONTRACT} book stream", flush=True)
                        prior_sequence = -1
                        while clock_us() < deadline:
                            waiting = min((deadline - clock_us()) / 1_000_000, 8)
                            if waiting <= 0:
                                break
                            try:
                                payload = json.loads(await wait_for(socket.recv(), timeout=waiting))
                            except TimeoutError:
                                if clock_us() < deadline:
                                    raise
                                break
                            received = clock_us()
                            if payload.get("e") != "bookTicker" or payload.get("s") != CONTRACT:
                                log_event({"status": "unexpected_message", "keys": sorted(payload)})
                                continue
                            sequence = payload["u"]
                            if sequence <= prior_sequence:
                                log_event({"status": "nonincreasing_update", "update_id": sequence})
                                continue
                            prior_sequence = sequence
                            count += 1
                            if continuous:
                                when = received // MINUTE_US * MINUTE_US
                                in_window = True
                            else:
                                when = (received + LEAD_US) // INTERVAL_US * INTERVAL_US
                                in_window = -LEAD_US <= received - when <= TAIL_US
                            if bucket is not None and (when != bucket or not in_window):
                                write_packet(root, bucket, rows)
                                bucket, rows = None, []
                            if in_window:
                                bucket = when
                                rows.append({"received_us": received, "session": session,
                                             "update_id": sequence, "transaction_ms": payload["T"],
                                             "published_ms": payload["E"], "bid": payload["b"],
                                             "ask": payload["a"], "bid_qty": payload["B"], "ask_qty": payload["A"]})
                except (OSError, WebSocketException, TimeoutError) as exc:
                    log_event({"status": "disconnect", "error": str(exc)})
                    if clock_us() < deadline:
                        await sleep(2)
        finally:
            if bucket is not None:
                write_packet(root, bucket, rows)
            log_event({"status": "stopped", "messages_seen": count})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--continuous", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.minutes <= 180:
        parser.error("Use a bounded 1–180 minute public capture")
    run(archive(args.output, args.minutes, args.continuous))
