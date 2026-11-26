from copy import deepcopy

import pytest

from backtest.loaders.sec_operating_costs import index_cost_facts, admit_operating_costs


def fixture():
    def row(value, start=None, **extra):
        return dict(accn="a", start=start, end="2023-12-31", form="10-K", filed="2024-02-01", val=value, **extra)

    annual = dict(
        accession="a",
        form="10-K",
        annual_start="2023-01-01",
        period_end="2023-12-31",
        annual_start_conflict=False,
        available_at="2024-02-01T22:00Z",
        fields={
            "assets": dict(
                status="AVAILABLE", unit="USD", start=None, end="2023-12-31", value="100", source_rows=[row(100)]
            )
        },
    )
    facts = {
        "facts": {
            "us-gaap": {
                name: {"units": {"USD": [r]}}
                for name, r in [
                    ("Assets", row(100)),
                    ("CostOfRevenue", row(40, "2023-01-01")),
                    ("SellingGeneralAndAdministrativeExpense", row(10, "2023-01-01")),
                ]
            }
        }
    }
    return annual, facts


def admit(annual, facts, asof="2024-03-31T20:05Z"):
    return admit_operating_costs(annual, index_cost_facts(facts), asof=asof)


def test_same_annual_values_and_explicit_source_missing_sga_proxy():
    annual, facts = fixture()
    out = admit(annual, facts)
    assert out["strict_ratio"] == out["source_zero_ratio"] == 0.5
    del facts["facts"]["us-gaap"]["SellingGeneralAndAdministrativeExpense"]
    out = admit(annual, facts)
    assert out["sga"] is None and out["strict_ratio"] is None and out["source_zero_ratio"] == 0.4
    assert out["sga_imputed_for_source_formula"] and out["sga_status"] == "missing"


@pytest.mark.parametrize(
    "change", ["wrong_period", "wrong_accession", "wrong_form", "wrong_unit", "conflict", "invalid"]
)
def test_no_other_period_or_filing_and_no_conflict_rescue(change):
    annual, facts = fixture()
    gaap = facts["facts"]["us-gaap"]
    row = gaap["CostOfRevenue"]["units"]["USD"][0]
    if change == "wrong_period":
        row["start"] = "2023-10-01"
    if change == "wrong_accession":
        row["accn"] = "b"
    if change == "wrong_form":
        row["form"] = "10-Q"
    if change == "wrong_unit":
        gaap["CostOfRevenue"]["units"] = {"EUR": [row]}
    if change == "conflict":
        gaap["CostOfGoodsSold"] = {"units": {"USD": [dict(row, val=41)]}}
    if change == "invalid":
        row["val"] = "NaN"
    out = admit(annual, facts)
    assert out["strict_ratio"] is None and out["source_zero_ratio"] is None


def test_conflicting_sga_is_not_source_zero_and_known_zero_is_strict():
    annual, facts = fixture()
    rows = facts["facts"]["us-gaap"]["SellingGeneralAndAdministrativeExpense"]["units"]["USD"]
    rows.append(dict(rows[0], val=11))
    assert admit(annual, facts)["source_zero_ratio"] is None
    rows.pop()
    rows[0]["val"] = 0
    out = admit(annual, facts)
    assert out["strict_ratio"] == 0.4 and not out["sga_imputed_for_source_formula"]


def test_future_facts_and_future_values_cannot_revise_past_missing_state():
    annual, facts = fixture()
    del facts["facts"]["us-gaap"]["SellingGeneralAndAdministrativeExpense"]
    before = admit(annual, facts)
    facts["facts"]["us-gaap"]["SellingGeneralAndAdministrativeExpense"] = {
        "units": {
            "USD": [dict(accn="a", form="10-K", start="2023-01-01", end="2023-12-31", filed="2024-05-01", val=999)]
        }
    }
    after = admit(annual, facts)
    assert before == after
    assert admit(annual, facts, asof="2024-06-01T20:05Z")["strict_ratio"] == 10.39


@pytest.mark.parametrize("change", ["unavailable", "stale", "annual_conflict", "zero_assets", "skeleton_conflict"])
def test_annual_contract_unknown_does_not_resurrect_previous_filing(change):
    annual, facts = fixture()
    if change == "unavailable":
        annual["available_at"] = "2024-04-01T22:00Z"
    if change == "stale":
        annual["available_at"] = "2020-01-01T22:00Z"
    if change == "annual_conflict":
        annual["annual_start_conflict"] = True
    if change == "zero_assets":
        facts["facts"]["us-gaap"]["Assets"]["units"]["USD"][0]["val"] = 0
    if change == "skeleton_conflict":
        annual["fields"]["assets"]["value"] = "101"
    out = admit(annual, facts)
    assert out["strict_ratio"] is None and out["source_zero_ratio"] is None


def test_caller_source_not_mutated_and_invalid_naive_clock_rejects():
    annual, facts = fixture()
    before = deepcopy(facts)
    admit(annual, facts)
    assert facts == before
    with pytest.raises(ValueError):
        admit(annual, facts, asof="2024-03-31")
