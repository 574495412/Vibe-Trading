"""Same-filing annual inventory and assets, not factor selection or NAV.

This reuses the audited annual skeleton and its selected accession/clock.
Missing new disclosures invalidate earlier values. SEC current companyfacts
and reconstructed acceptance clocks do not certify historical API vintages.
"""
from datetime import date, timedelta

import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock, _number


def index_inventory_facts(companyfacts):
    index = {}
    gaap = companyfacts.get("facts", {}).get("us-gaap", {})
    for name, tag in [("inventory", "InventoryNet"), ("assets", "Assets")]:
        for unit, rows in gaap.get(tag, {}).get("units", {}).items():
            for row in rows:
                key = (name, row.get("accn"), row.get("start"), row.get("end"), row.get("form"))
                index.setdefault(key, []).append(dict(row, tag=tag, unit=unit))
    return index


def admit_annual_inventory(annual, index, *, asof, max_age_days=550):
    now = _clock(asof)
    if type(max_age_days) is not int or max_age_days < 1:
        raise ValueError("Positive integer annual availability age required")
    output = dict(status="UNKNOWN", reason="invalid_or_unavailable_annual", fields={})
    if not isinstance(annual, dict) or not annual.get("available_at"):
        return output
    available = _clock(annual["available_at"])
    if available > now or now - available > pd.Timedelta(days=max_age_days):
        return output
    start, end = annual.get("annual_start"), annual.get("period_end")
    if annual.get("annual_start_conflict", True) or not start or not end:
        return output
    duration = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if not 330 <= duration <= 400 or date.fromisoformat(end) > now.date():
        return output
    previous = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    accession, form = annual.get("accession"), annual.get("form")
    if not accession or form not in {"10-K", "10-K/A"}:
        return output
    output.update(accession=accession, form=form, available_at=available.isoformat(), annual_start=start, period_end=end, previous_end=previous)

    for name, field, endpoint in [("inventory", "inventory", end), ("previous_inventory", "inventory", previous),
                                   ("assets", "assets", end), ("previous_assets", "assets", previous)]:
        candidates = index.get((field, accession, None, endpoint, form), [])
        known = [r for r in candidates if r.get("filed") and date.fromisoformat(r["filed"]) <= now.date()]
        usd = [r for r in known if r["unit"] == "USD"]
        values = [_number(r.get("val")) for r in usd]
        status = "missing" if not known else "wrong_unit" if not usd else "known"
        if usd and any(v is None for v in values):
            status = "invalid_value"
        elif len(set(values)) > 1:
            status = "conflict"
        value = values[0] if status == "known" else None
        if value is not None and (value < 0 if field == "inventory" else value <= 0):
            status, value = "invalid_balance", None
        output["fields"][name] = dict(status=status, value=str(value) if value is not None else None, unit="USD", end=endpoint, source_rows=usd)
    for name, endpoint in [("assets", end), ("previous_assets", previous)]:
        row = annual.get("fields", {}).get(name, {})
        value = _number(output["fields"][name]["value"])
        sources = row.get("source_rows", [])
        if (value is None or row.get("status") != "AVAILABLE" or row.get("unit") != "USD"
                or row.get("start") is not None or row.get("end") != endpoint
                or _number(row.get("value")) != value or not sources
                or any(r.get("accn") != accession or r.get("start") is not None or r.get("end") != endpoint
                       or r.get("form") != form or _number(r.get("val")) != value
                       or not r.get("filed") or date.fromisoformat(r["filed"]) > now.date() for r in sources)):
            output["reason"] = "invalid_or_unverified_" + name
            return output
    if not all(r["status"] == "known" for r in output["fields"].values()):
        output["reason"] = "missing_or_conflicting_inventory"
        return output
    output.update(status="KNOWN_FIELDS", reason="same_filing_annual_comparatives")
    return output
