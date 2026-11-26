"""Cross-check observed dividend leads and declared payment dates against Nasdaq."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup

from capture_forward_sources import capture
from preflight_forward_sources import ANCHOR, verify_capture
from run_native import ROOT, read, save, sha


def iso_date(value):
    try:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
    except (TypeError, ValueError):
        return None


def parse_amount(value):
    try:
        return Decimal(value.replace("$", "").replace(",", ""))
    except (AttributeError, InvalidOperation):
        return Decimal("NaN")


def reconcile(symbol, leads, published, through, *, require_declaration=True):
    expected = {row["session"]: Decimal(str(row["amount"])) for row in leads}
    if len(expected) != len(leads):
        raise ValueError(f"duplicate vendor ex-date: {symbol}")
    in_scope = {}
    for row in published:
        day = iso_date(row.get("exOrEffDate"))
        if day and str(ANCHOR.date()) < day <= through:
            in_scope.setdefault(day, []).append(row)
    results = []
    for day in sorted(expected.keys() | in_scope.keys()):
        rows = in_scope.get(day, [])
        amounts = [parse_amount(row.get("amount")) for row in rows]
        cash = all(
            row.get("type") == "Cash" and row.get("currency") in (None, "USD") and amount.is_finite() and amount > 0
            for row, amount in zip(rows, amounts, strict=True)
        )
        dates = [iso_date(row.get("paymentDate")) for row in rows]
        declared = [iso_date(row.get("declarationDate")) for row in rows]
        if day not in expected:
            status = "nasdaq_only"
        elif not rows:
            status = "no_published_event"
        elif not cash or len({(amount, pay) for amount, pay in zip(amounts, dates, strict=True)}) != len(rows):
            status = "ambiguous_distribution"
        elif abs(sum(amounts) - expected[day]) > Decimal("0.0005"):
            status = "amount_mismatch"
        elif not all(date and date >= day for date in dates) or (
            require_declaration and not all(date and date <= day for date in declared)
        ):
            status = "timing_unverified"
        else:
            status = "matched_declared_terms" if require_declaration else "matched_secondary_publisher"
        results.append({
            "symbol": f"{symbol}.US", "ex_date": day,
            "quote_vendor_amount": str(expected[day]) if day in expected else None,
            "published_rows": rows, "status": status,
        })
    return results


def publisher_rows(path):
    document = BeautifulSoup(path.read_bytes(), "html.parser")
    table = next((t for t in document.select("table") if "Pay Date" in t.get_text(" ", strip=True)), None)
    if table is None:
        return []
    rows = []
    for tr in table.select("tbody tr"):
        cells = [cell.get_text(" ", strip=True) for cell in tr.find_all("td", recursive=False)]
        if len(cells) != 4:
            continue
        try:
            ex, amount, record, pay = cells
            dates = [datetime.strptime(date, "%b %d, %Y").strftime("%m/%d/%Y") for date in (ex, record, pay)]
        except ValueError:
            continue
        rows.append({
            "exOrEffDate": dates[0], "amount": amount, "recordDate": dates[1], "paymentDate": dates[2],
            "type": "Cash", "currency": "USD",
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--nasdaq-review", type=Path, help="Try Stock Analysis for the remaining Nasdaq gaps")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "agent"))
    from backtest.loaders.yahoo_client import map_symbol

    inventory_path = args.inventory.resolve()
    inventory = read(inventory_path)
    through = inventory["through"]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    captured, results = {}, []
    previous = read(args.nasdaq_review) if args.nasdaq_review else None
    if previous and previous["inventory_sha256"] != sha(inventory_path):
        raise ValueError("Nasdaq receipt uses a different source window")
    prior_matches = {}
    if previous:
        for row in previous["records"]:
            if row["status"] == "matched_declared_terms":
                prior_matches[(row["symbol"], row["ex_date"])] = row
    for ticker, evidence in sorted(inventory["evidence"].items()):
        chart = evidence["chart"]
        leads = [row for row in chart.get("vendor_action_leads", {}).get("dividends", ()) if row["session"] <= through]
        if not leads:
            continue
        if chart["receipt"] != verify_capture(Path(chart["path"])):
            raise ValueError(f"quote receipt changed: {ticker}")
        current = map_symbol(chart["quote_meta"]["symbol"] + ".US")
        if previous:
            reused = previous["sources"][ticker]
            if verify_capture(Path(reused["path"])) != reused:
                raise ValueError(f"prior Nasdaq receipt changed: {ticker}")
            unmatched = [r for r in leads if (f"{ticker}.US", r["session"]) not in prior_matches]
            results.extend(prior_matches[f"{ticker}.US", r["session"]] for r in leads if r not in unmatched)
            if not unmatched:
                captured[ticker] = reused
                continue
            market = "etf" if ticker == "SPY" else "stocks"
            path = output / f"{ticker}.html"
            receipt = capture(
                path, f"https://stockanalysis.com/{market}/{current.lower()}/dividend/",
                host_key="stockanalysis-dividends", min_interval=0.4,
            )
            captured[ticker] = receipt
            rows = publisher_rows(path) if receipt["http_status"] == 200 else []
            for result in reconcile(ticker, leads, rows, through, require_declaration=False):
                if (result["symbol"], result["ex_date"]) not in prior_matches:
                    results.append({
                        **result, "source": "Stock Analysis", "published_sha256": receipt["sha256"],
                        "quote_sha256": chart["receipt"]["sha256"],
                    })
            continue
        path = output / f"{ticker}.json"
        receipt = capture(
            path, f"https://api.nasdaq.com/api/quote/{current}/dividends",
            host_key="nasdaq-dividends", min_interval=0.4,
            params={"assetclass": "etf" if ticker == "SPY" else "stocks"},
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Referer": "https://www.nasdaq.com/"},
        )
        captured[ticker] = receipt
        try:
            payload = read(path) if receipt["http_status"] == 200 else {}
        except json.JSONDecodeError:
            payload = {}
        data = (payload.get("data") or {}).get("dividends") or {}
        rows = data.get("rows") or []
        for result in reconcile(ticker, leads, rows, through):
            results.append({
                **result, "source": "Nasdaq", "published_sha256": receipt["sha256"],
                "quote_sha256": chart["receipt"]["sha256"],
            })
    counts = Counter(row["status"] for row in results)
    save(output / "review.json", {
        "through": through, "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "inventory": str(inventory_path), "inventory_sha256": sha(inventory_path),
        "counts": dict(counts), "records": results, "sources": captured,
        "nasdaq_review_sha256": sha(args.nasdaq_review) if args.nasdaq_review else None,
        "source_scope": "Names with quote-vendor dividend leads, with publisher-only dates retained for those names.",
        "broker_cash_reconciled": False, "execution_admitted": False,
    })
    print(dict(counts))


if __name__ == "__main__":
    main()
