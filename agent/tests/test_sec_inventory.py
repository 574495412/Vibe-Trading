from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from backtest.loaders.sec_inventory import index_inventory_facts, admit_annual_inventory
from src.factors.registry import Registry


def fixture():
    gaap = {}
    for tag, values in [("Assets", [100, 80]), ("InventoryNet", [20, 10])]:
        rows = [dict(accn="A", end=end, form="10-K", filed="2024-03-15", val=value)
                for end, value in zip(["2023-12-31", "2022-12-31"], values, strict=True)]
        gaap[tag] = dict(units={"USD": rows})
    annual = dict(accession="A", form="10-K", available_at="2024-03-15T20:00:00Z",
                  annual_start="2023-01-01", period_end="2023-12-31", annual_start_conflict=False, fields={})
    for name, value, row in zip(["assets", "previous_assets"], [100, 80], gaap["Assets"]["units"]["USD"], strict=True):
        annual["fields"][name] = dict(status="AVAILABLE", unit="USD", value=str(value), start=None, end=row["end"], source_rows=[dict(row)])
    return annual, dict(facts={"us-gaap": gaap})


def admit(annual, facts, asof="2024-03-31T20:00:00Z"):
    return admit_annual_inventory(annual, index_inventory_facts(facts), asof=asof)


def test_same_filing_fiscal_endpoints_and_registry_formula():
    annual, facts = fixture()
    state = admit(annual, facts)
    assert state["status"] == "KNOWN_FIELDS" and state["previous_end"] == "2022-12-31"
    names = dict(annual_inventory="inventory", previous_annual_inventory="previous_inventory", annual_assets="assets", previous_annual_assets="previous_assets")
    frames = {"fund:" + key: pd.DataFrame(float(state["fields"][name]["value"]), index=[pd.Timestamp("2024-03-31")], columns=["STOCK"])
              for key, name in names.items()}
    observed = Registry().compute("core_neg_inventory_change_assets", frames)
    assert observed.iloc[0, 0] == pytest.approx(-10/90)


def test_missing_zero_and_zero_change_are_distinct():
    annual, facts = fixture()
    inventory = facts["facts"]["us-gaap"]["InventoryNet"]["units"]["USD"]
    inventory[0]["val"] = inventory[1]["val"] = 0
    assert admit(annual, facts)["status"] == "KNOWN_FIELDS"
    inventory.pop()
    state = admit(annual, facts)
    assert state["status"] == "UNKNOWN" and state["fields"]["previous_inventory"]["value"] is None


def test_conflicting_alias_components_and_wrong_unit_never_rescue():
    annual, facts = fixture()
    inventory = facts["facts"]["us-gaap"]["InventoryNet"]["units"]["USD"]
    inventory.append(dict(inventory[0], val=21))
    assert admit(annual, facts)["fields"]["inventory"]["status"] == "conflict"
    inventory.pop()
    facts["facts"]["us-gaap"]["InventoryFinishedGoodsNetOfReserves"] = deepcopy(facts["facts"]["us-gaap"]["InventoryNet"])
    facts["facts"]["us-gaap"]["InventoryNet"]["units"] = {"EUR": inventory}
    assert admit(annual, facts)["fields"]["inventory"]["status"] == "wrong_unit"
    del facts["facts"]["us-gaap"]["InventoryNet"]
    assert admit(annual, facts)["status"] == "UNKNOWN"


def test_future_filing_rows_cannot_change_old_input():
    annual, facts = fixture()
    before = admit(annual, facts)
    rows = facts["facts"]["us-gaap"]["InventoryNet"]["units"]["USD"]
    rows.append(dict(rows[0], filed="2025-03-15", val=900))
    assert admit(annual, facts) == before
    assert admit(annual, facts, asof="2025-03-31T20:00:00Z")["status"] == "UNKNOWN"


def test_new_amendment_missing_fields_invalidates_original():
    annual, facts = fixture()
    assert admit(annual, facts)["status"] == "KNOWN_FIELDS"
    annual.update(accession="AMENDMENT", form="10-K/A", available_at="2024-03-20T20:00:00Z")
    assert admit(annual, facts)["status"] == "UNKNOWN"


@pytest.mark.parametrize("change", [
    lambda annual: annual.update(available_at="2024-04-01T20:00:00Z"),
    lambda annual: annual.update(available_at="2020-04-01T20:00:00Z"),
    lambda annual: annual.update(annual_start_conflict=True),
    lambda annual: annual.update(annual_start="2023-10-01"),
    lambda annual: annual["fields"]["previous_assets"].update(value="81"),
])
def test_unavailable_stale_or_mismatched_annual_rejects(change):
    annual, facts = fixture()
    change(annual)
    assert admit(annual, facts)["status"] == "UNKNOWN"


@pytest.mark.parametrize("tag,value", [("InventoryNet", -1), ("Assets", 0), ("Assets", np.inf)])
def test_invalid_balances_reject(tag, value):
    annual, facts = fixture()
    facts["facts"]["us-gaap"][tag]["units"]["USD"][0]["val"] = value
    assert admit(annual, facts)["status"] == "UNKNOWN"


def test_leap_year_comparator_uses_fiscal_start_minus_one_day():
    annual, facts = fixture()
    annual.update(annual_start="2020-03-01", period_end="2021-02-28", available_at="2021-03-15T20:00:00Z")
    for tag in ["Assets", "InventoryNet"]:
        for row, end in zip(facts["facts"]["us-gaap"][tag]["units"]["USD"], ["2021-02-28", "2020-02-29"], strict=True):
            row.update(end=end, filed="2021-03-15")
    for name, end in [("assets", "2021-02-28"), ("previous_assets", "2020-02-29")]:
        annual["fields"][name]["end"] = end
        annual["fields"][name]["source_rows"][0].update(end=end, filed="2021-03-15")
    assert admit(annual, facts, asof="2021-03-31T20:00:00Z")["previous_end"] == "2020-02-29"


def test_clock_and_age_contracts_reject_ambiguous_inputs():
    annual, facts = fixture()
    with pytest.raises(ValueError, match="timezone"):
        admit(annual, facts, asof="2024-03-31")
    with pytest.raises(ValueError, match="integer"):
        admit_annual_inventory(annual, index_inventory_facts(facts), asof="2024-03-31T20:00:00Z", max_age_days=True)
