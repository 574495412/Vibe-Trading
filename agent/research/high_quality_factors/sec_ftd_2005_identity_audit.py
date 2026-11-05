"""Exact-text SEC FTD coverage diagnostic; never builds an account or signal."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "sec_ftd_2005_identity"
TARGETS = ROOT / "data" / "hf_cmu_candidate" / "pairs.json"
PROTOCOL = ROOT / "SEC_FTD_2005_IDENTITY_PROTOCOL.md"
ADDENDUM = ROOT / "SEC_FTD_2005_PARSER_ADDENDUM.md"
TARGET_SHA = "0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b"
PROTOCOL_SHA = "51d5201bdfd9f6a97e7f5d149c2aafc9b7314864273329f8994033d44f26c846"
ADDENDUM_SHA = "e02852f52c8194b65d419b69da3c8765582e5bacdd2b5d2be0276b38bffb44bf"
ARCHIVES = {
    "cnsp_sec_fails_2005q1.zip": "be1cfab10802554d98f46845c2bb5c3e76d02cce26c0ca88053651082935c206",
    "cnsp_sec_fails_2005q2.zip": "628da8aec42a7d56d17d13de8c17e88eb5bfd7b824daef05303620ef50360dd9",
    "cnsp_sec_fails_2005q3.zip": "d5f5ed6d14db41b67ed720841ae38324d214c214fa820da4fbd2a56f285b69af",
    "cnsp_sec_fails_2005q4.zip": "2e62ba4cc86de6b8107c10825683ac855a0bfd4e09377981e9bb503fe6ee9e87",
    "cnsp_sec_fails_2006q1.zip": "1c29ce603d0b210eab2dca18d0f1123bfde4a3dabf1961028d15a8460aae4600",
}
HEADER = "SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE"
CATEGORIES = ("no_exact_match", "one_nine_character_cusip", "one_missing_or_other_length_cusip", "multiple_rows")


def digest(path):
    h = sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_month(stream, month, allow_seven):
    """Yield only date, symbol, CUSIP length and row-shape; verify both trailers."""
    if stream.readline().decode("ascii").rstrip("\r\n") != HEADER:
        raise ValueError("unexpected SEC header")
    count, quantity, trailer = 0, 0, 0
    for line in stream:
        raw = line.rstrip(b"\r\n")
        if any(value < 32 for value in raw):
            raise ValueError("unexpected control character")
        text = raw.decode("ascii")
        if text.startswith("Trailer record count "):
            value = text.removeprefix("Trailer record count ")
            if trailer != 0 or not value.isdigit() or int(value) != count:
                raise ValueError("record-count trailer mismatch")
            trailer = 1
            continue
        if text.startswith("Trailer total quantity of shares "):
            value = text.removeprefix("Trailer total quantity of shares ")
            if trailer != 1 or not value.isdigit() or int(value) != quantity:
                raise ValueError("quantity trailer mismatch")
            trailer = 2
            continue
        if trailer:
            raise ValueError("unexpected row after trailer")
        fields = text.split("|")
        extra = len(fields) == 7
        if len(fields) != 6 and not (extra and allow_seven and fields[-1] == "."
                                    and fields[4] and fields[5]):
            raise ValueError("invalid SEC field count")
        day, cusip, symbol, amount = fields[:4]
        if (len(day) != 8 or not day.isdigit() or not day.startswith(month)
                or not symbol or not amount.isdigit() or (extra and len(cusip) != 9)):
            raise ValueError("invalid SEC date, symbol, quantity or nonstandard CUSIP")
        date = datetime.strptime(day, "%Y%m%d").strftime("%Y-%m-%d")
        count += 1
        quantity += int(amount)
        yield symbol, date, len(cusip), extra
    if trailer != 2:
        raise ValueError("missing SEC trailers")


def classify(targets, archives):
    """Count exact candidate/settlement matches; never return CUSIPs or prices."""
    if len(targets) != 713:
        raise ValueError("expected the fixed 713 target observations")
    keys = [(r["signal_date"], r["source_label"], r["candidate"], r["next_session"]) for r in targets]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate target keys")
    for sig, label, ticker, date in keys:
        if (not all(isinstance(x, str) and x for x in (sig, label, ticker, date))
                or datetime.strptime(sig, "%Y-%m-%d").strftime("%Y-%m-%d") != sig
                or datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d") != date
                or not ("2005-01-01" <= sig <= "2005-12-31")
                or not ("2005-01-01" <= date <= "2006-03-31")):
            raise ValueError("invalid target observation")
    wanted = {(ticker, date) for _, _, ticker, date in keys}
    matches = defaultdict(list)
    records, nonstandard = 0, 0
    for archive_path in archives:
        name = Path(archive_path).name
        parts = name.removeprefix("cnsp_sec_fails_").removesuffix(".zip")
        if len(parts) != 6 or parts[4] != "q" or not parts[:4].isdigit() or parts[5] not in "1234":
            raise ValueError("unexpected archive name")
        year, quarter = int(parts[:4]), int(parts[5])
        expected = {f"cnsp_sec_fails_{year}{month:02}.txt" for month in range((quarter-1)*3+1, quarter*3+1)}
        with ZipFile(archive_path) as archive:
            members = archive.infolist()
            if len(members) != 3 or {item.filename for item in members} != expected:
                raise ValueError("unexpected or duplicate monthly ZIP members")
            for item in members:
                if item.is_dir() or item.file_size > 15_000_000:
                    raise ValueError("invalid monthly archive member")
                month = item.filename[-10:-4]
                with archive.open(item) as stream:
                    for symbol, date, cusip_length, extra in read_month(stream, month, name == "cnsp_sec_fails_2005q1.zip"):
                        records += 1
                        nonstandard += extra
                        if (symbol, date) in wanted:
                            matches[(symbol, date)].append(cusip_length)
    if nonstandard != 18:
        raise ValueError("unexpected count of nonstandard 2005 Q1 rows")
    details, total, months = [], Counter(), defaultdict(Counter)
    for sig, label, ticker, date in sorted(keys):
        lengths = matches[(ticker, date)]
        category = ("no_exact_match" if not lengths else "multiple_rows" if len(lengths) > 1 else
                    "one_nine_character_cusip" if lengths[0] == 9 else "one_missing_or_other_length_cusip")
        total[category] += 1
        months[sig][category] += 1
        details.append({"signal_date": sig, "source_label": label, "candidate": ticker,
                        "next_session": date, "category": category})
    return {"pairs": details, "records_scanned": records, "nonstandard_rows": nonstandard,
            "counts": {c: total[c] for c in CATEGORIES},
            "months": {day: {c: counts[c] for c in CATEGORIES} for day, counts in sorted(months.items())}}


def main(detail_output, summary_output):
    expected = {TARGETS: TARGET_SHA, PROTOCOL: PROTOCOL_SHA, ADDENDUM: ADDENDUM_SHA,
                **{DATA / k: v for k, v in ARCHIVES.items()}}
    code = Path(__file__).resolve()
    code_hash = digest(code)
    if any(digest(path) != expected_hash for path, expected_hash in expected.items()):
        raise ValueError("fixed input hash mismatch")
    download_path = DATA / "download_receipt.json"
    download_hash = digest(download_path)
    download = json.loads(download_path.read_text())
    if (download.get("status") != "DOWNLOADED_UNVERIFIED"
            or len(download.get("records", [])) != len(ARCHIVES)):
        raise ValueError("incomplete download receipt")
    for record in download["records"]:
        name = record["url"].rsplit("/", 1)[-1]
        if (name not in ARCHIVES or record["sha256"] != ARCHIVES[name]
                or record["http_status"] != 200 or record["bytes"] != (DATA / name).stat().st_size):
            raise ValueError("download receipt mismatch")
    result = classify(json.loads(TARGETS.read_text()), [DATA / k for k in ARCHIVES])
    if (any(digest(path) != h for path, h in expected.items()) or digest(code) != code_hash
            or digest(download_path) != download_hash):
        raise ValueError("source changed during diagnostic")
    detail_bytes = (json.dumps(result["pairs"], indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode()
    with Path(detail_output).open("xb") as out:
        out.write(detail_bytes)
    summary = {"status": "POST_HOC_NOT_ADMITTED", "target_sha256": TARGET_SHA,
               "protocol_sha256": PROTOCOL_SHA, "addendum_sha256": ADDENDUM_SHA, "code_sha256": code_hash,
               "archive_sha256": ARCHIVES, "download_receipt_sha256": download_hash,
               "detail_sha256": sha256(detail_bytes).hexdigest(),
               "target_pairs": len(result["pairs"]), "records_scanned": result["records_scanned"],
               "nonstandard_rows": result["nonstandard_rows"],
               "counts": result["counts"], "months": result["months"],
               "limits": ["SEC settlement date is not the publication date or execution date.",
                          "Pre-2008 source excludes FTD balances below 10,000 shares.",
                          "Exact text and nine-character CUSIP do not establish security identity.",
                          "Prior-day close is not examined; no source or account is admitted."]}
    with Path(summary_output).open("x") as out:
        out.write(json.dumps(summary, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
    print(json.dumps(summary["counts"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("detail_output", type=Path)
    parser.add_argument("summary_output", type=Path)
    args = parser.parse_args()
    main(args.detail_output, args.summary_output)
