"""Check missing-source classification without network or market data."""
from research.high_quality_factors.dolthub_open_gaps import classify, sql_for


def cached(day, names, rows, status="Success"):
    query = sql_for(day, names)
    return {"sql": query, "http_status": 200,
            "response": {"query_execution_status":status, "sql_query":query,
                         "schema":[{"columnName":"date"}, {"columnName":"act_symbol"}, {"columnName":"open"}],
                         "rows":rows}}


def test_successful_empty_query_and_unavailable_query_are_distinct():
    day, names = "2022-02-01", ["A", "B"]
    result, error = classify(day, names, cached(day, names, []))
    assert error is None and {v["category"] for v in result.values()} == {"no_exact_row"}
    result, error = classify(day, names, cached(day, names, [], "RowLimit"))
    assert error and {v["category"] for v in result.values()} == {"query_unavailable"}


def test_duplicate_unexpected_and_wrong_date_are_not_silent_absences():
    day, names = "2022-02-01", ["A"]
    good = {"date":day, "act_symbol":"A", "open":"5.25"}
    for rows in ([good, good], [{**good, "act_symbol":"B"}], [{**good, "date":"2022-02-02"}]):
        result, error = classify(day, names, cached(day, names, rows))
        assert error and result["A"]["category"] == "query_unavailable"


def test_positive_finite_open_and_invalid_value_do_not_imply_executability():
    day, names = "2022-02-01", ["A", "B", "C"]
    rows = [{"date":day,"act_symbol":"A","open":"5.25"},
            {"date":day,"act_symbol":"B","open":"NaN"},
            {"date":day,"act_symbol":"C","open":True}]
    result, error = classify(day, names, cached(day, names, rows))
    assert error is None
    assert [result[n]["category"] for n in names] == ["unique_positive_open", "invalid_open", "invalid_open"]


def test_sql_quotes_exact_source_label():
    query = sql_for("2022-02-01", ["O'X"])
    assert "'O''X'" in query and " AS OF '7r5hhqcc65mufo48tlpr29bbts05pu3m' " in query
