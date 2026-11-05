"""Synthetic structural and exact-text checks; no SEC data is required."""
from io import BytesIO
from zipfile import ZipFile

import pytest

from research.high_quality_factors.sec_ftd_2005_identity_audit import HEADER, classify, read_month


def monthly(rows):
    total = sum(int(row.split("|")[3]) for row in rows)
    return (HEADER + "\n" + "".join(row + "\n" for row in rows)
            + f"Trailer record count {len(rows)}\nTrailer total quantity of shares {total}\n").encode()


def test_standard_and_structurally_allowed_seven_field_rows():
    rows = ["20050104|ABCDEF123|ABC|10000|synthetic|.",
            "20050104|ABCDEF124|DEF|10001|split|description|."]
    parsed = list(read_month(BytesIO(monthly(rows)), "200501", True))
    assert parsed == [("ABC", "2005-01-04", 9, False), ("DEF", "2005-01-04", 9, True)]
    with pytest.raises(ValueError, match="field count"):
        list(read_month(BytesIO(monthly(rows)), "200501", False))


@pytest.mark.parametrize("mutation", [
    lambda x: x.replace(b"Trailer record count 1", b"Trailer record count 2"),
    lambda x: x.replace(b"Trailer total quantity of shares 10000", b"Trailer total quantity of shares 9999"),
    lambda x: x + b"20050105|ABCDEF123|ABC|1|synthetic|.\n",
    lambda x: x.replace(b"synthetic", b"synth\x00etic"),
])
def test_malformed_trailer_or_control_character_fails_closed(mutation):
    content = monthly(["20050104|ABCDEF123|ABC|10000|synthetic|."])
    with pytest.raises(ValueError):
        list(read_month(BytesIO(mutation(content)), "200501", True))


def test_713_exact_target_classifications_preserve_duplicates_and_missing(tmp_path):
    archive = tmp_path / "cnsp_sec_fails_2005q1.zip"
    special = [f"20050104|SYNTH{i:04d}|X{i}|10000|left|right|." for i in range(18)]
    rows = ["20050104|ABCDEF123|ONE|10000|test|.",
            "20050104|ABC|SHORT|10000|test|.",
            "20050104|ABCDEF125|MULTI|10000|test|.",
            "20050104|ABCDEF125|MULTI|10000|test|."] + special
    with ZipFile(archive, "w") as z:
        z.writestr("cnsp_sec_fails_200501.txt", monthly(rows))
        z.writestr("cnsp_sec_fails_200502.txt", monthly([]))
        z.writestr("cnsp_sec_fails_200503.txt", monthly([]))
    names = ["ONE", "SHORT", "MULTI"] + [f"MISSING{i}" for i in range(710)]
    targets = [{"signal_date": "2005-01-03", "source_label": f"source{i}",
                "candidate": name, "next_session": "2005-01-04"} for i, name in enumerate(names)]
    result = classify(targets, [archive])
    assert result["counts"] == {"no_exact_match": 710, "one_nine_character_cusip": 1,
                                "one_missing_or_other_length_cusip": 1, "multiple_rows": 1}
    assert result["nonstandard_rows"] == 18 and result["records_scanned"] == 22
    assert all("cusip" not in row and "price" not in row for row in result["pairs"])
