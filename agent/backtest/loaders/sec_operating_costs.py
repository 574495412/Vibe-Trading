"""Same-annual-filing operating costs from cached SEC facts;no account NAV.

Missing-SGA-as-zero is an explicitly flagged source predictor convention,
not a statement that an issuer reported zero administrative expense.
"""

from datetime import date
from decimal import Decimal
import math

import pandas as pd

from backtest.loaders.annual_filing_inputs import _clock, _number
from backtest.loaders._fundamental_schema import SEC_CONCEPT_MAP

SGA_CONCEPTS = ("SellingGeneralAndAdministrativeExpense",)


def index_cost_facts(companyfacts):
    """Keep exact accession/period/form/unit/source rows,including conflicts."""
    result = {}
    gaap = companyfacts.get("facts", {}).get("us-gaap", {})
    for field, concepts in [("assets", ("Assets",)), ("cogs", tuple(SEC_CONCEPT_MAP["cogs"])), ("sga", SGA_CONCEPTS)]:
        for concept in concepts:
            for unit, rows in gaap.get(concept, {}).get("units", {}).items():
                for row in rows:
                    key = (field, row.get("accn"), row.get("start"), row.get("end"), row.get("form"))
                    result.setdefault(key, []).append(dict(row, concept=concept, unit=unit))
    return result


def admit_operating_costs(annual, index, *, asof, max_age_days=550):
    """Admit one immutable selected annual snapshot,without old-filing rescue."""
    now = _clock(asof)
    output = dict(
        assets=None,
        cogs=None,
        sga=None,
        strict_ratio=None,
        source_zero_ratio=None,
        assets_status="unavailable",
        cogs_status="unavailable",
        sga_status="unavailable",
        sga_imputed_for_source_formula=False,
        reason="invalid_or_unavailable_annual",
        fields={},
    )
    if isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 1:
        raise ValueError("Positive annual availability age required")
    if not isinstance(annual, dict) or not annual.get("available_at"):
        return output
    available = _clock(annual["available_at"])
    if available > now or now - available > pd.Timedelta(days=max_age_days):
        return output
    if annual.get("annual_start_conflict", True):
        return output
    start, end = annual.get("annual_start"), annual.get("period_end")
    if not start or not end:
        return output
    duration = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if not 330 <= duration <= 400 or date.fromisoformat(end) > now.date():
        return output
    accession, form = annual.get("accession"), annual.get("form")
    if not accession or form not in {"10-K", "10-K/A"}:
        return output

    def field(name, begin):
        candidates = index.get((name, accession, begin, end, form), [])
        # Future rows cannot change either a value or the historical missing state.
        known = [r for r in candidates if r.get("filed") and date.fromisoformat(r["filed"]) <= now.date()]
        usd = [r for r in known if r["unit"] == "USD"]
        status = "missing" if not known else "wrong_unit" if not usd else "known"
        values = [_number(r.get("val")) for r in usd]
        if usd and any(v is None for v in values):
            status = "invalid_value"
        elif len(set(values)) > 1:
            status = "conflict"
        value = values[0] if status == "known" else None
        return dict(status=status, value=str(value) if value is not None else None, source_rows=usd)

    extracted = {name: field(name, None if name == "assets" else start) for name in ["assets", "cogs", "sga"]}
    output.update(
        fields=extracted,
        accession=accession,
        form=form,
        annual_start=start,
        period_end=end,
        available_at=available.isoformat(),
    )
    for name, row in extracted.items():
        output[name] = row["value"]
        output[name + "_status"] = row["status"]
    assets = _number(output["assets"])
    cogs = _number(output["cogs"])
    sga = _number(output["sga"])
    # Require agreement with the audited annual skeleton's current-assets field.
    asset_field = annual.get("fields", {}).get("assets", {})
    asset_sources = asset_field.get("source_rows", [])
    if (
        assets is None
        or assets <= 0
        or asset_field.get("status") != "AVAILABLE"
        or asset_field.get("unit") != "USD"
        or asset_field.get("start") is not None
        or asset_field.get("end") != end
        or _number(asset_field.get("value")) != assets
        or not asset_sources
        or any(
            r.get("accn") != accession
            or r.get("end") != end
            or r.get("start") is not None
            or r.get("form") != form
            or _number(r.get("val")) != assets
            or not r.get("filed")
            or date.fromisoformat(r["filed"]) > now.date()
            for r in asset_sources
        )
    ):
        output["reason"] = "invalid_or_unverified_assets"
        return output
    if cogs is None:
        output["reason"] = "unknown_cogs"
        return output
    if sga is not None:
        value = float((cogs + sga) / assets)
        if math.isfinite(value):
            output.update(strict_ratio=value, source_zero_ratio=value, reason="known_strict")
        else:
            output['reason']='nonfinite_ratio'
    elif output["sga_status"] == "missing":
        value=float((cogs+Decimal(0))/assets)
        if math.isfinite(value):
            output.update(source_zero_ratio=value,sga_imputed_for_source_formula=True,reason='source_missing_sga_zero_proxy')
        else:
            output['reason']='nonfinite_ratio'
    else:
        output["reason"] = "unknown_or_conflicting_sga"
    return output
