
import pandas as pd
import pytest

from app.services.chart_service import build_chart_data


def test_comparison_calculates_average_by_category():
    df = pd.DataFrame({
        "Region": ["East", "East", "West", "West", "North"],
        "Revenue": [100, 300, 1000, 1400, 120],
    })

    result = build_chart_data(
        df,
        chart_type="comparison",
        x_column="Region",
        y_column="Revenue",
    )

    assert result["chart_type"] == "comparison"
    assert result["title"] == "Average Revenue by Region"

    actual = dict(zip(result["categories"], result["values"]))

    assert actual == {
        "East": 200.0,
        "West": 1200.0,
        "North": 120.0,
    }


def test_comparison_returns_record_counts():
    df = pd.DataFrame({
        "Region": ["East", "East", "West"],
        "Revenue": [100, 300, 500],
    })

    result = build_chart_data(
        df,
        chart_type="comparison",
        x_column="Region",
        y_column="Revenue",
    )

    actual = dict(zip(result["categories"], result["counts"]))

    assert actual == {"East": 2, "West": 1}


def test_comparison_ignores_missing_and_infinite_values():
    df = pd.DataFrame({
        "Region": ["East", "East", "West", "West"],
        "Revenue": [100, float("inf"), None, 500],
    })

    result = build_chart_data(
        df,
        chart_type="comparison",
        x_column="Region",
        y_column="Revenue",
    )

    assert result["categories"] == ["East", "West"]
    assert result["values"] == [100.0, 500.0]
    assert result["counts"] == [1, 1]


def test_distribution_excludes_invalid_numeric_values():
    df = pd.DataFrame({
        "Revenue": [10, 20, None, float("inf"), 30],
    })

    result = build_chart_data(
        df,
        chart_type="distribution",
        y_column="Revenue",
    )

    assert result["chart_type"] == "distribution"
    assert result["values"] == [10.0, 20.0, 30.0]


def test_rejects_unsupported_chart_type():
    df = pd.DataFrame({"Revenue": [10, 20]})

    with pytest.raises(ValueError, match="Unsupported chart type"):
        build_chart_data(df, chart_type="pie", y_column="Revenue")


def test_rejects_missing_category_column():
    df = pd.DataFrame({"Revenue": [10, 20]})

    with pytest.raises(ValueError, match="valid category column"):
        build_chart_data(
            df,
            chart_type="comparison",
            x_column="Missing",
            y_column="Revenue",
        )


def test_rejects_same_category_and_numeric_column():
    df = pd.DataFrame({"Revenue": [10, 20]})

    with pytest.raises(ValueError, match="different category"):
        build_chart_data(
            df,
            chart_type="comparison",
            x_column="Revenue",
            y_column="Revenue",
        )


def test_rejects_empty_dataset():
    df = pd.DataFrame({"Revenue": []})

    with pytest.raises(ValueError, match="no rows"):
        build_chart_data(
            df,
            chart_type="distribution",
            y_column="Revenue",
        )


def test_comparison_limits_output_to_20_categories():
    df = pd.DataFrame({
        "Category": [f"Category {i:02}" for i in range(25)],
        "Revenue": list(range(1, 26)),
    })

    result = build_chart_data(
        df,
        chart_type="comparison",
        x_column="Category",
        y_column="Revenue",
    )

    assert len(result["categories"]) == 20
    assert len(result["values"]) == 20
    assert len(result["counts"]) == 20
