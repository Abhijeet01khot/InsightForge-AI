
import pandas as pd
import pytest

from app.services.insights_service import generate_insights


def test_reports_missing_values():
    df = pd.DataFrame({
        "Revenue": [100, None, 300, None],
        "Region": ["East", "West", "East", "West"],
    })

    result = generate_insights(df)

    finding = next(
        item for item in result["insights"]
        if item["type"] == "missing_values"
    )

    assert finding["evidence"]["column"] == "Revenue"
    assert finding["evidence"]["missing_count"] == 2
    assert finding["evidence"]["missing_percentage"] == 50.0


def test_reports_duplicate_rows():
    df = pd.DataFrame({
        "Region": ["East", "East", "West"],
        "Revenue": [100, 100, 200],
    })

    result = generate_insights(df)

    assert result["duplicate_row_count"] == 1
    assert any(
        item["type"] == "duplicate_rows"
        for item in result["insights"]
    )


def test_reports_potential_outliers():
    df = pd.DataFrame({
        "Revenue": [10, 11, 12, 13, 14, 15, 1000],
    })

    result = generate_insights(df)

    finding = next(
        item for item in result["insights"]
        if item["type"] == "potential_outliers"
    )

    assert finding["evidence"]["column"] == "Revenue"
    assert finding["evidence"]["outlier_count"] == 1


def test_reports_strong_positive_correlation():
    df = pd.DataFrame({
        "Advertising": [1, 2, 3, 4, 5, 6],
        "Sales": [2, 4, 6, 8, 10, 12],
    })

    result = generate_insights(df)

    finding = next(
        item for item in result["insights"]
        if item["type"] == "strong_correlation"
    )

    assert finding["evidence"]["pearson_correlation"] == 1.0
    assert finding["evidence"]["paired_rows"] == 6


def test_does_not_report_correlation_for_too_few_rows():
    df = pd.DataFrame({
        "A": [1, 2, 3, 4],
        "B": [2, 4, 6, 8],
    })

    result = generate_insights(df)

    assert not any(
        item["type"] == "strong_correlation"
        for item in result["insights"]
    )


def test_reports_constant_numeric_column():
    df = pd.DataFrame({"Score": [5, 5, 5, 5]})

    result = generate_insights(df)

    assert any(
        item["type"] == "constant_numeric_column"
        for item in result["insights"]
    )


def test_rejects_empty_dataset():
    with pytest.raises(ValueError, match="no rows"):
        generate_insights(pd.DataFrame())


def test_returns_expected_summary():
    df = pd.DataFrame({
        "Revenue": [100, 200, 300],
        "Region": ["East", "West", "East"],
    })

    result = generate_insights(df)

    assert result["row_count"] == 3
    assert result["column_count"] == 2
    assert result["numeric_column_count"] == 1
    assert result["duplicate_row_count"] == 0
