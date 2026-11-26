"""Read observed pairs and actual header dates from dated official releases."""
from datetime import datetime, timedelta
from decimal import Decimal
import re

from bs4 import BeautifulSoup

from common import HERE, read, save, sha


def parse(receipt):
    assert sha(receipt["path"]) == receipt["sha256"]
    soup = BeautifulSoup(open(receipt["path"], "rb").read(), "html.parser")
    text = soup.get_text(" ", strip=True)
    match = re.search(r"Release Date:\s*(\w+\s+\d+,\s*\d{4})", text)
    assert match, "missing explicit release header"
    release = datetime.strptime(match.group(1), "%B %d, %Y").date()
    update = re.search(r"Last Update:\s*(\w+\s+\d+,\s*\d{4})", text)
    update = datetime.strptime(update.group(1), "%B %d, %Y").date() if update else None
    tables = [t for t in soup.select("table") if "HONG KONG" in t.get_text() and "CHINA, P.R." in t.get_text()]
    assert len(tables) == 1, "ambiguous FX table"
    table = tables[0]
    rows = table.select("tr")
    headers = [h.get_text(" ", strip=True) for h in rows[0].select("th,td")]
    assert len(headers) == 7 and headers[:2] == ["COUNTRY", "CURRENCY"], headers
    dates = []
    for label in headers[2:]:
        month, day = label.replace(".", "").split()
        month_number = datetime.strptime(month[:3], "%b").month
        year = release.year - (month_number > release.month)
        observed = datetime(year, month_number, int(day)).date()
        # Corrections can retain a historical observation week while moving
        # the explicit release header much later. Preserve, then quarantine
        # unsuitable vintages rather than assigning their URL's earlier day.
        assert 0 < (release - observed).days <= 365, (release, observed)
        dates.append(observed.isoformat())
    selected = {}
    for row in rows[1:]:
        cells = [c.get_text(" ", strip=True) for c in row.select("th,td")]
        if cells and cells[0] in {"HONG KONG", "CHINA, P.R."}:
            assert len(cells) == 7
            assert cells[1] == ("DOLLAR" if cells[0] == "HONG KONG" else "YUAN")
            selected[cells[0]] = cells[2:]
    assert set(selected) == {"HONG KONG", "CHINA, P.R."}
    data = []
    for i, day in enumerate(dates):
        hkd, cny = selected["HONG KONG"][i], selected["CHINA, P.R."][i]
        for currency, raw in [("USD", hkd), ("CNY", cny)]:
            if raw == "ND" or hkd == "ND":
                data.append({"currency": currency, "date": day, "status": "not_available_in_release",
                             "raw_hkd_per_usd": hkd, "raw_cny_per_usd": cny})
                continue
            hkd_number = Decimal(hkd)
            assert hkd_number > 0
            if currency == "CNY":
                cny_number = Decimal(cny)
                assert cny_number > 0
                value = hkd_number / cny_number
            else:
                value = hkd_number
            data.append({"currency": currency, "date": day, "status": "observed_pair",
                "hkd_per_unit": float(value), "hkd_per_unit_decimal": str(value),
                "raw_hkd_per_usd": hkd, "raw_cny_per_usd": cny,
                "formula": "HKD/USD" if currency == "USD" else "(HKD/USD)/(CNY/USD)"})
    return {"archive_key": receipt["archive_key"], "url": receipt["url"], "path": receipt["path"],
        "sha256": receipt["sha256"], "release_date_ny": release.isoformat(),
        "last_update_date": update.isoformat() if update else None, "headers": headers,
        "data": data}


def main():
    results, errors = [], []
    for receipt in read(HERE / "release_capture_receipts.json"):
        try:
            assert receipt["status"] == "captured", receipt
            results.append(parse(receipt))
        except Exception as exc:
            errors.append({"archive_key": receipt["archive_key"], "error": str(exc), "type": type(exc).__name__})
    save(HERE / "parsed_releases.json", results)
    save(HERE / "parse_receipt.json", {"parsed": len(results), "errors": errors})
    print({"parsed": len(results), "errors": errors})


if __name__ == "__main__":
    main()
