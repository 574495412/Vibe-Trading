"""Verify whole-accession rejection in post-hoc URL sensitivity."""

from research.high_quality_factors.layline_2005_url_sensitivity import archive_check, make_group


def filing(filer="100", url=None, **changes):
    accession = "0000000000-04-000001"
    out = {"URL": url or f"https://www.sec.gov/Archives/edgar/data/{filer}/000000000004000001",
           "filerCik": filer, "acceptanceDatetime": "20040601163000", "accessionNumber": accession,
           "filingDate": "20040601", "dateOfFilingDateChange": "", "issuerCIK": "100",
           "issuerCik": "0000000100", "issuerName": "EXAMPLE", "issuerTradingSymbol": "ABC"}
    out.update(changes)
    return out


def test_two_realistic_archive_paths_merge_without_losing_either():
    obs, conflict = make_group("0000000000-04-000001", [filing(), filing("200")])
    assert conflict is None and len(obs) == 1
    assert obs[0]["uncertainty_reasons"] == []
    assert len(obs[0]["urls"]) == 2 and obs[0]["filer_ciks"] == ["100", "200"]


def test_one_bad_url_or_changed_issuer_excludes_the_whole_accession():
    rows = [filing(), filing("200", url="https://www.sec.gov/Archives/edgar/data/201/000000000004000001")]
    obs, conflict = make_group("0000000000-04-000001", rows)
    assert "url_filer_mismatch" in conflict["uncertainty_reasons"]
    assert all(o["uncertainty_reasons"] for o in obs)
    obs, conflict = make_group("0000000000-04-000001", [filing(), filing("200", issuerCik="101")])
    assert "material_metadata_conflict" in conflict["uncertainty_reasons"]
    assert all(o["uncertainty_reasons"] for o in obs)


def test_changed_date_and_bad_accession_never_become_accepted():
    _, conflict = make_group("0000000000-04-000001", [filing(dateOfFilingDateChange="20040601")])
    assert "filing_date_changed" in conflict["uncertainty_reasons"]
    assert "url_accession_mismatch" in archive_check(
        "https://www.sec.gov/Archives/edgar/data/100/000000000004000002", "100", "0000000000-04-000001")
    assert "invalid_archive_url" in archive_check("https://sec.gov:bad/", "100", "0000000000-04-000001")
