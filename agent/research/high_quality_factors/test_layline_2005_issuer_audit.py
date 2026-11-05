"""Temporal and identity boundaries on synthetic SEC-style filing records."""

from research.high_quality_factors.layline_2005_issuer_audit import classify, inspect_row, ticker_normalize


def row(**changes):
    result = {"URL": "https://www.sec.gov/Archives/edgar/data/100/0000000000-04-000001",
              "acceptanceDatetime": "20040601163000", "accessionNumber": "0000000000-04-000001",
              "filingDate": "20040601", "dateOfFilingDateChange": "", "issuerCIK": "0000000100",
              "issuerCik": "100", "issuerName": "EXAMPLE", "issuerTradingSymbol": ' "ABC" '}
    result.update(changes)
    return result


def test_cik_dates_and_matching_quote_pair_are_normalized_conservatively():
    parsed, reasons = inspect_row(row())
    assert reasons == ()
    assert parsed["ticker"] == "ABC" and parsed["issuer_cik"] == "0000000100"
    assert ticker_normalize('"ABC') == '"ABC'
    assert ticker_normalize('ABC"') == 'ABC"'
    assert ticker_normalize('""ABC""') == '"ABC"'


def test_changed_and_conflicting_cik_are_retained_as_uncertainty():
    parsed, reasons = inspect_row(row(dateOfFilingDateChange="20050602", issuerCIK="101",
                                      acceptanceDatetime="20040602163000"))
    assert parsed["issuer_cik"] == "0000000100"
    assert set(reasons) == {"filing_date_changed", "issuer_cik_conflict", "acceptance_filing_date_disagreement"}
    _, missing = inspect_row(row(acceptanceDatetime="", issuerCik="not-a-number"))
    assert "invalid_acceptance_datetime" in missing and "invalid_xml_issuer_cik" in missing


def test_strict_prior_date_and_trailing_window_preserve_distinct_ciks():
    pairs = [{"signal_date": "2005-06-30", "source_label": "ABC-200801", "candidate": "ABC"}]
    obs = []
    for i, (day, cik, reasons) in enumerate([
        ("2004-06-29", "0000000001", []),  # before lower bound
        ("2004-06-30", "0000000002", []),  # lower bound included
        ("2005-06-29", "0000000003", ["filing_date_changed"]),
        ("2005-06-30", "0000000004", []),  # signal day excluded
    ]):
        obs.append({"ticker": "ABC", "filing_date": day, "issuer_cik": cik,
                    "accession": f"0000000000-04-{i:06d}", "uncertainty_reasons": reasons})
    result = classify(pairs, obs)[0]
    assert result["category"] == "ONE_ISSUER_OBSERVED"
    assert result["issuer_ciks"] == ["0000000002"]
    assert result["unique_uncertain_filings"] == 1
    obs.append({"ticker": "ABC", "filing_date": "2005-01-10", "issuer_cik": "0000000005",
                "accession": "0000000000-04-000005", "uncertainty_reasons": []})
    assert classify(pairs, obs)[0]["category"] == "MULTIPLE_ISSUERS_OBSERVED"
