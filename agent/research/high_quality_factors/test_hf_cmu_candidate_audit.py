import numpy as np
import pandas as pd

from research.high_quality_factors.hf_cmu_candidate_audit import compare_rows, positive


def frame(*rows):
    return pd.DataFrame(rows, columns=["open", "volume"])


def test_missing_invalid_and_duplicate_are_never_counted_as_agreement():
    assert compare_rows(frame(), True, True, 10.)["status"] == "hf_missing"
    assert compare_rows(frame((10., 3.), (10., 3.)), True, True, 10.)["status"] == "hf_duplicate"
    assert compare_rows(frame((10., 0.)), True, True, 10.)["status"] == "hf_invalid"
    assert compare_rows(frame((True, 2.)), True, True, 10.)["status"] == "hf_invalid"
    assert positive(np.bool_(True)) is None and positive(complex(10, 3)) is None


def test_archive_absence_and_invalid_price_are_distinct():
    rows = frame((10., 2.))
    assert compare_rows(rows, False, False, None)["status"] == "cmu_file_missing"
    assert compare_rows(rows, True, False, None)["status"] == "cmu_date_missing"
    assert compare_rows(rows, True, True, None)["status"] == "cmu_invalid"


def test_fixed_absolute_or_relative_tolerance_and_no_imputation():
    result = compare_rows(frame((100., 10.)), True, True, 101.)
    assert result["status"] == "agree"
    assert result["hf_over_cmu"] == 100. / 101.
    assert compare_rows(frame((100., 10.)), True, True, 102.)["status"] == "disagree"
    assert compare_rows(frame((0.50, 10.)), True, True, 0.509)["status"] == "agree"
    assert compare_rows(frame((10., 10.)), True, False, None)["cmu_open"] is None
