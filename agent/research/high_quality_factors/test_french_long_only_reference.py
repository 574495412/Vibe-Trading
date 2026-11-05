import io
import zipfile
from decimal import Decimal

import pytest

from research.high_quality_factors import french_long_only_reference as ref


def archive(rows, header=None):
    header = header or "," + ",".join(ref.COLUMNS)
    text = ("Average Equal Weighted Returns -- Monthly\n" + header + "\n" + rows +
            "\n\nAverage Value Weighted Returns -- Annual\n")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("10_Portfolios_Prior_12_2.csv", text)
    return out.getvalue()


def test_published_winner_and_decile_average_use_same_paired_months():
    values = ",".join(str(x) for x in range(1, 11))
    panel = ref.parse(archive("200501," + values))
    result = ref.calculate(panel)
    month, year = result["months"][0], result["years"]["2005"]
    assert month["winner_percent"] == 10.0
    assert month["decile_average_percent"] == 5.5
    assert month["winner_minus_decile_average_pp"] == 4.5
    assert year["paired_months"] == 1 and year["expected_months"] == 12
    assert year["winner_arithmetic_annual_percent"] == 120
    assert year["difference_arithmetic_annual_pp"] == 54


def test_missing_decile_blocks_comparator_and_winner_pair_without_zero_fill():
    panel = ref.parse(archive("200501,-99.99,2,3,4,5,6,7,8,9,10"))
    result = ref.calculate(panel)
    assert result["months"][0]["missing_deciles"] == ["Lo PRIOR"]
    assert result["months"][0]["source_deciles_percent"]["Hi PRIOR"] == 10
    assert result["months"][0]["winner_percent"] is None
    assert result["years"]["2005"]["winner_arithmetic_annual_percent"] is None


@pytest.mark.parametrize("rows", [
    "200501,1,2,3,4,5,6,7,8,9,10\n200501,1,2,3,4,5,6,7,8,9,10",
    "200502,1,2,3,4,5,6,7,8,9,10\n200501,1,2,3,4,5,6,7,8,9,10",
    "200513,1,2,3,4,5,6,7,8,9,10",
    "200501,1,2,3,4,5,6,7,8,9,NaN",
    "200501,1,2,3,4,5,6,7,8,9,",
])
def test_rejects_duplicate_invalid_date_and_bad_numeric(rows):
    with pytest.raises(ValueError):
        ref.parse(archive(rows))


def test_absent_month_and_empty_panel_are_unknown():
    result = ref.calculate({"200501": [Decimal("1")] * 10})
    assert result["months"][1]["missing_deciles"] == ref.COLUMNS
    assert result["years"]["2005"]["paired_months"] == 1
    assert result["years"]["2006"]["paired_months"] == 0
    assert result["years"]["2006"]["winner_strictly_higher_fraction"] is None


def test_rejects_incorrect_decile_header():
    with pytest.raises(ValueError, match="header"):
        ref.parse(archive("200501,1,2,3,4,5,6,7,8,9,10", header=",wrong"))
