"""Second, independent exact-text counter over the SEC archive; no price use."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parent
data = root / "data" / "sec_ftd_2005_identity"
target_path = root / "data" / "hf_cmu_candidate" / "pairs.json"
target_sha = "0f0bce846d18765c553dc4341004cd1c604ea18ffc69623ba7c34cb41303414b"
receipt = json.loads((root / "SEC_FTD_2005_IDENTITY_RECEIPT.json").read_text())


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


if digest(target_path) != target_sha or receipt["target_sha256"] != target_sha:
    raise ValueError("target hash mismatch")
targets = json.loads(target_path.read_text())
details = json.loads((data / "pairs.json").read_text())
detail_hash = digest(data / "pairs.json")
if detail_hash != receipt["detail_sha256"] or len(targets) != 713 or len(details) != 713:
    raise ValueError("target or detail mismatch")
queries = {(r["candidate"].encode("ascii"), r["next_session"].replace("-", "").encode("ascii")) for r in targets}
observed = defaultdict(list)
scanned, nonstandard, months = 0, 0, 0
for filename, expected in sorted(receipt["archive_sha256"].items()):
    path = data / filename
    if digest(path) != expected:
        raise ValueError("archive hash mismatch")
    with ZipFile(path) as archive:
        for info in archive.infolist():
            months += 1
            with archive.open(info) as stream:
                header = next(stream).rstrip(b"\r\n")
                if header != b"SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE":
                    raise ValueError("header mismatch")
                count, quantity = 0, 0
                for raw in stream:
                    line = raw.rstrip(b"\r\n")
                    if line.startswith(b"Trailer record count "):
                        if int(line.rsplit(b" ", 1)[-1]) != count:
                            raise ValueError("record trailer mismatch")
                        line2 = next(stream).rstrip(b"\r\n")
                        if (not line2.startswith(b"Trailer total quantity of shares ")
                                or int(line2.rsplit(b" ", 1)[-1]) != quantity
                                or stream.read(1)):
                            raise ValueError("quantity trailer mismatch")
                        break
                    count += 1
                    fields = line.split(b"|")
                    if len(fields) not in (6, 7):
                        raise ValueError("field-count mismatch")
                    nonstandard += len(fields) == 7
                    quantity += int(fields[3])
                    query = (fields[2], fields[0])
                    if query in queries:
                        observed[query].append(len(fields[1]))
                else:
                    raise ValueError("trailers absent")
                scanned += count
if months != 15 or nonstandard != 18 or scanned != receipt["records_scanned"]:
    raise ValueError("archive structure mismatch")

by_key = {(r["signal_date"], r["source_label"], r["candidate"], r["next_session"]): r["category"] for r in details}
if len(by_key) != 713:
    raise ValueError("duplicate detail keys")
totals = Counter()
for row in targets:
    values = observed[(row["candidate"].encode("ascii"), row["next_session"].replace("-", "").encode("ascii"))]
    category = ("no_exact_match" if len(values) == 0 else "multiple_rows" if len(values) > 1 else
                "one_nine_character_cusip" if values[0] == 9 else "one_missing_or_other_length_cusip")
    key = (row["signal_date"], row["source_label"], row["candidate"], row["next_session"])
    if by_key.get(key) != category:
        raise ValueError("per-pair category mismatch")
    totals[category] += 1
for category, value in receipt["counts"].items():
    if totals[category] != value:
        raise ValueError("category total mismatch")
print("independent exact-text check:", dict(sorted(totals.items())), "pairs:", len(targets), "rows:", scanned)
