
import pandas as pd

from app.services.profiler import profile_dataset


def test_profile_calculates_expected_statistics():
    df = pd.DataFrame({
        "Product": ["Laptop", "Monitor", "Keyboard"],
        "Region": ["West", "East", "North"],
        "Revenue": [1200, 450, 120],
    })

    result = profile_dataset(df)

    assert result["row_count"] == 3
    assert result["column_count"] == 3
    assert result["duplicate_rows"] == 0

    revenue = next(
        column for column in result["columns"]
        if column["name"] == "Revenue"
    )

    summary = revenue["numeric_summary"]

    assert summary["minimum"] == 120
    assert summary["maximum"] == 1200
    assert summary["mean"] == 590
    assert summary["median"] == 450
    assert summary["outlier_count"] == 0


def test_profile_counts_missing_values():
    df = pd.DataFrame({"Revenue": [100, None, 300]})

    result = profile_dataset(df)
    revenue = result["columns"][0]

    assert revenue["missing_count"] == 1
    assert revenue["missing_percentage"] == 33.33


def test_profile_detects_duplicate_rows():
    df = pd.DataFrame({
        "Product": ["Laptop", "Monitor", "Laptop"],
        "Revenue": [100, 200, 100],
    })

    result = profile_dataset(df)

    assert result["duplicate_rows"] == 1


def test_profile_detects_constant_columns():
    df = pd.DataFrame({
        "Region": ["West", "West", "West"],
        "Revenue": [100, 200, 300],
    })

    result = profile_dataset(df)

    region = next(
        column for column in result["columns"]
        if column["name"] == "Region"
    )

    revenue = next(
        column for column in result["columns"]
        if column["name"] == "Revenue"
    )

    assert region["constant"] is True
    assert revenue["constant"] is False


def test_profile_detects_extreme_numeric_outlier():
    df = pd.DataFrame({
        "Revenue": [10, 11, 12, 10, 11, 12, 1000],
    })

    result = profile_dataset(df)
    summary = result["columns"][0]["numeric_summary"]

    assert summary["outlier_count"] == 1
    assert summary["outlier_upper_bound"] is not None
    assert summary["maximum"] == 1000
