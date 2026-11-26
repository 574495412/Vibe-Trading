"""Protect the unconditional denominator and missing-session contract."""
import numpy as np
import pandas as pd

from src.factors.zoo.core.equity_low_downside_rms_63 import compute as downside
from src.factors.zoo.core.equity_low_return_rms_63 import compute as rms


def test_signs_and_complete_windows():
    returns = pd.DataFrame({"A": [0.04] * 62 + [-0.08, 0.03, np.nan, 0.01],
                            "B": [0.05] * 66})
    panel = {"session_return": returns}
    a, b = downside(panel), rms(panel)
    assert a.iloc[:62].isna().all().all()
    np.testing.assert_allclose(a.loc[62, "A"], -0.08 / np.sqrt(63))
    np.testing.assert_allclose(b.loc[62, "A"], -np.sqrt((62 * .04 ** 2 + .08 ** 2) / 63))
    assert a.loc[62, "B"] == 0
    assert a.loc[64:, "A"].isna().all() and b.loc[64:, "A"].isna().all()


def test_future_changes_leave_completed_window_intact():
    returns = pd.DataFrame({"A": np.linspace(-0.05, 0.04, 95)})
    changed = returns.copy()
    changed.loc[80:, "A"] *= -10
    for calculate in (downside, rms):
        pd.testing.assert_frame_equal(calculate({"session_return": returns}).loc[:79],
                                      calculate({"session_return": changed}).loc[:79])
