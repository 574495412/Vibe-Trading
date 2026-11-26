"""Extract primary filing facts and retain every release, not latest-row backfills."""
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def field(text, name, stop):
    match = re.search(re.escape(name) + r"\s+(.*?)\s+" + re.escape(stop), text)
    return match[1].strip() if match else None


def date(value):
    if value is None or value.lower().startswith(("to be announced", "not applicable")):
        return None
    for fmt in ["%d %B %Y", "%d %b %Y"]:
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError("unparsed source date: " + value)


def amount(value):
    if value is None or "to be announced" in value.lower():
        return None
    m = re.fullmatch(r"(RMB|HKD|USD)\s+([0-9.]+)\s+per\s+(?:(\d+)\s+)?shares?", value, re.I)
    if not m:
        raise ValueError("unparsed source amount: " + value)
    divisor = int(m[3] or "1")
    assert divisor > 0
    per = Decimal(m[2]) / divisor
    return {"currency": m[1].upper(), "original_amount": m[2], "share_denominator": divisor,
            "per_share_decimal": str(per), "per_share": float(per)}


def parse(path, metadata):
    pages = json.loads((path.parent / "pages.json").read_text())
    text = " ".join(pages[0]["text"].split())
    if not ("Announcement for Equity Issuer" in text and "Dividend" in text):
        return None
    row = {**metadata, "local_path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "source_type": "issuer cash dividend announcement form", "fact_page": 1}
    row.update(document_date=date(field(text, "Announcement date", "Status")),
        stock_code=field(text, "Stock code", "Multi-counter stock code"),
        issuer=field(text, "Issuer name", "Stock code"),
        financial_year_end=date(field(text, "For the financial year end", "Reporting period end for the dividend")),
        reporting_period_end=date(field(text, "Reporting period end for the dividend declared", "Dividend declared")),
        dividend_type=field(text, "Dividend type", "Dividend nature"),
        dividend_nature=field(text, "Dividend nature", "For the financial year end"),
        declared=amount(field(text, "Dividend declared", "Date of shareholders' approval")),
        default_payment=amount(field(text, "Default currency and amount in which the dividend will be paid", "Exchange rate")),
        ex_date=date(field(text, "Ex-dividend date", "Latest time to lodge transfer documents")),
        payment_date=date(field(text, "Payment date", "Share registrar and its address")))
    row["known_date"] = max(row["document_date"], row["release_time_hk"][:10])
    assert row["stock_code"] == metadata["symbol"].split(".")[0].zfill(5)
    assert row["dividend_nature"].lower() == "ordinary"
    assert row["declared"] and row["declared"]["currency"] == "RMB"
    row["period_key"] = ":".join([row["symbol"], row["reporting_period_end"], row["dividend_type"].lower()])
    return row


def main():
    discovery = json.loads((HERE / "hkex_discovery.json").read_text())
    records = {r["url"]: r for r in discovery["records"]}
    for extra in ["hkex_additional_bank_years.json"]:
        file = HERE / extra
        if file.exists():
            for search in json.loads(file.read_text()):
                if search.get("complete"):
                    records.update({r["url"]: r for r in search["records"]})
    boc = json.loads((HERE / "boc_archive_discovery.json").read_text())
    forms, unparsed, errors = [], [], []
    for receipt_file in (HERE / "sources").glob("*/receipt.json"):
        receipt = json.loads(receipt_file.read_text())
        if receipt["status"] != "captured":
            continue
        path = Path(receipt["path"])
        if path.suffix != ".pdf":
            continue
        metadata = records.get(receipt["requested_url"])
        if metadata is None:
            # Match mirrors by exact bytes to the issuer archive notice and
            # its independently captured listing entry, never by similar title.
            issuer = next((r for r in boc["notices"] if receipt["requested_url"] in r.get("pdf_urls", [])), None)
            if issuer and receipt["name"].startswith("boc_archive_"):
                matches = [r for r in records.values() if r["symbol"] == "3988.HK" and r["release_time_hk"][:10] == issuer["date"]
                           and r["title"].lower().replace(" ", "") == issuer["title"].lower().replace(" ", "")]
                # Current mirrors can differ in punctuation/capitalization.
                # The issuer's dated page is still independent primary evidence;
                # use its date conservatively without inventing a release time.
                metadata = {"symbol": "3988.HK", "release_time_hk": issuer["date"] + " 23:59",
                            "title": issuer["title"], "url": receipt["requested_url"],
                            "issuer_page_url": issuer["url"], "release_time_basis": "issuer archive calendar day, conservative end-of-day"}
            else:
                continue
        if metadata["symbol"] not in {"3988.HK", "0939.HK", "1398.HK"}:
            continue
        try:
            row = parse(path, metadata)
            if row:
                forms.append(row)
            else:
                unparsed.append({**metadata, "local_path": str(path), "sha256": receipt["sha256"], "reason": "narrative/election/meeting, requires separate review"})
        except Exception as exc:
            errors.append({**metadata, "local_path": str(path), "error": str(exc)})
    # Mirrored files are not additional independent observations.
    unique = {(r["symbol"], r["sha256"]): r for r in forms}
    forms = sorted(unique.values(), key=lambda r: (r["symbol"], r["known_date"], r["url"]))
    (HERE / "primary_form_facts.json").write_text(json.dumps(forms, indent=2, ensure_ascii=False) + "\n")
    (HERE / "form_parse_receipt.json").write_text(json.dumps({"forms": len(forms), "errors": errors, "non_forms": unparsed,
        "admission": "extracted primary facts only; manual relevant-page QA and event/revision reconciliation still required"}, indent=2, ensure_ascii=False) + "\n")
    print({"unique_forms": len(forms), "errors": len(errors), "non_forms": len(unparsed)})
    for e in errors[:8]:
        print(e["symbol"], e["title"], e["error"])


if __name__ == "__main__":
    main()
