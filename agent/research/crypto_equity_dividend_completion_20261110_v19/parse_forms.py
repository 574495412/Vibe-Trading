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


def payment(pages):
    # A payment value can end a page before a footer and the registrar label
    # continues on the next page. Extract the labelled date, not footer prose.
    text = " ".join(" ".join(p["text"].split()) for p in pages)
    match = re.search(r"\bPayment date\s+(\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|To be announced|Not applicable)", text)
    return date(match[1]) if match else None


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
        payment_date=payment(pages))
    if "For the financial year / period end" in text:
        row["dividend_nature"] = field(text, "Dividend nature", "For the financial year / period end")
        row["financial_year_end"] = None
        row["reporting_period_end"] = date(field(text, "For the financial year / period end", "Dividend declared"))
        row["template_version"] = "1.0.0 combined financial-period label"
    row["known_date"] = max(row["document_date"], row["release_time_hk"][:10])
    assert row["stock_code"] == metadata["symbol"].split(".")[0].zfill(5)
    assert row["dividend_nature"]
    assert row["declared"] and row["declared"]["currency"] in {"RMB", "HKD", "USD"}
    row["period_key"] = ":".join([row["symbol"], row["reporting_period_end"], row["dividend_type"].lower()])
    return row


def main():
    discovery = json.loads((HERE / "source_inventory.json").read_text())
    records = {r["url"]: r for r in discovery["records"]}
    forms, unparsed, errors = [], [], []
    for receipt_file in (HERE / "sources").glob("*/receipt.json"):
        receipt = json.loads(receipt_file.read_text())
        if receipt["status"] != "captured":
            continue
        path = Path(receipt["path"])
        metadata = records.get(receipt["requested_url"])
        if metadata is None or path.suffix != ".pdf":
            continue
        try:
            row = parse(path, metadata)
            if row:
                forms.append(row)
            else:
                unparsed.append({**metadata, "local_path": str(path), "sha256": receipt["sha256"], "reason": "narrative requires source-page reconciliation"})
        except Exception as exc:
            errors.append({**metadata, "local_path": str(path), "error": str(exc)})
    unique = {(r["symbol"], r["sha256"]): r for r in forms}
    forms = sorted(unique.values(), key=lambda r: (r["symbol"], r["known_date"], r["url"]))
    (HERE / "primary_form_facts.json").write_text(json.dumps(forms, indent=2, ensure_ascii=False) + "\n")
    (HERE / "form_parse_receipt.json").write_text(json.dumps({"forms": len(forms), "errors": errors, "non_forms": unparsed,
        "admission": "primary extracted fields only; revision/event/visual QA remains"}, indent=2, ensure_ascii=False) + "\n")
    print({"unique_forms": len(forms), "errors": len(errors), "non_forms": len(unparsed)})
    for e in errors[:20]:
        print(e["symbol"], e["title"], e["error"])


if __name__ == "__main__":
    main()
