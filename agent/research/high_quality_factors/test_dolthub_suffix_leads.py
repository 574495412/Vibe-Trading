from research.high_quality_factors.dolthub_suffix_leads import bare


def test_only_ascii_six_digit_final_suffix_is_removed():
    assert bare("AGN-201503") == "AGN"
    assert bare("BRK-B-201503") == "BRK-B"
    assert bare("BRK-B") == "BRK-B"
    assert bare("X-20151") == "X-20151"
    assert bare("X-201503-other") == "X-201503-other"
    assert bare("X-２０１５０３") == "X-２０１５０３"
