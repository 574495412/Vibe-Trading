import json
import numpy as np
import pandas as pd
import pytest

from src.factors.factor_analysis_core import compute_group_equity
from src.tools.factor_analysis_tool import FactorAnalysisTool


def sample():
    index = pd.date_range("2023-01-01", periods=3)
    columns = list("ABCDEF")
    factor = pd.DataFrame([[0., 0., 0., 0., 1., 1.]]*3, index=index, columns=columns)
    returns = pd.DataFrame([[-.1, -.1, -.1, -.1, .1, .1]]*3, index=index, columns=columns)
    return factor, returns


def test_discrete_values_never_split_ties_or_depend_on_column_order():
    f, r = sample(); actual = compute_group_equity(f, r, 2, group_values=[0., 1.])
    np.testing.assert_allclose(actual.iloc[-1], [.9**3, 1.1**3])
    pd.testing.assert_frame_equal(actual, compute_group_equity(f.iloc[:, ::-1], r.iloc[:, ::-1], 2, group_values=[0., 1.]))
    assert actual.iloc[0, 1] != compute_group_equity(f, r, 2).iloc[0, 1]
    pd.testing.assert_frame_equal(compute_group_equity(f, r, 2), compute_group_equity(f, r, 2, group_values=None))


def test_missing_entire_class_drops_date_instead_of_cash_or_mixed_group():
    f, r = sample(); r.iloc[1, 4:] = np.nan
    actual = compute_group_equity(f, r, 2, group_values=[0., 1.])
    assert list(actual.index) == [f.index[0], f.index[2]]
    np.testing.assert_allclose(actual.iloc[-1], [.9**2, 1.1**2])


@pytest.mark.parametrize("values", [[1., 0.], [0., 0.], [0.], [0., float("inf")], [False, 1.]])
def test_invalid_discrete_group_contract_rejected(values):
    f, r = sample()
    with pytest.raises(ValueError): compute_group_equity(f, r, 2, group_values=values)


def test_foreign_factor_value_rejected_and_tool_uses_declared_groups(tmp_path):
    f, r = sample(); bad = f.copy(); bad.iloc[0, 0] = 2.
    with pytest.raises(ValueError): compute_group_equity(bad, r, 2, group_values=[0., 1.])
    f.to_csv(tmp_path / "factor.csv"); r.to_csv(tmp_path / "returns.csv")
    output = json.loads(FactorAnalysisTool().execute(factor_csv=str(tmp_path/"factor.csv"), return_csv=str(tmp_path/"returns.csv"),
                        output_dir=str(tmp_path/"out"), n_groups=2, group_values=[0., 1.]))
    assert output["status"] == "ok" and output["grouping"] == "declared_values" and output["group_date_count"] == 3
    equity = pd.read_csv(tmp_path / "out/group_equity.csv", index_col=0)
    np.testing.assert_allclose(equity.iloc[-1], [.9**3, 1.1**3])
