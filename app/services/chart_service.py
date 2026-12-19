
import math

import pandas as pd


def build_chart_data(
    df: pd.DataFrame,
    chart_type: str,
    x_column: str | None = None,
    y_column: str | None = None,
) -> dict:
    """Build validated chart data from a dataset."""

    if df.empty:
        raise ValueError("The dataset has no rows to visualize.")

    if chart_type not in {"distribution", "comparison", "totals", "trend"}:
        raise ValueError("Unsupported chart type.")

    if chart_type == "distribution":
        if not y_column or y_column not in df.columns:
            raise ValueError("Choose a valid numeric column.")

        numeric = pd.to_numeric(df[y_column], errors="coerce")
        values = numeric.dropna()
        values = values[values.map(math.isfinite)]

        if values.empty:
            raise ValueError("The selected column has no valid numeric values.")

        return {
            "chart_type": "distribution",
            "title": f"Distribution of {y_column}",
            "x_label": y_column,
            "y_label": "Number of records",
            "values": [float(value) for value in values.tolist()],
        }

    if not x_column or x_column not in df.columns:
        raise ValueError("Choose a valid category column.")

    if not y_column or y_column not in df.columns:
        raise ValueError("Choose a valid numeric column.")

    if x_column == y_column:
        raise ValueError("Choose different category and numeric columns.")

    if not pd.api.types.is_numeric_dtype(df[y_column]):
        raise ValueError("The comparison measure must be numeric.")

    numeric = pd.to_numeric(df[y_column], errors="coerce")
    valid = df[[x_column]].copy()
    valid["_chart_value"] = numeric
    valid = valid.dropna(subset=[x_column, "_chart_value"])
    valid = valid[valid["_chart_value"].map(math.isfinite)]

    if valid.empty:
        raise ValueError("No valid category and numeric value pairs were found.")

    if chart_type in {"totals", "trend"}:
        keys = valid[x_column]
        if chart_type == "trend":
            dates = pd.to_datetime(keys.astype("string"), format="ISO8601", errors="coerce", utc=True)
            if dates.isna().any():
                raise ValueError("Choose a column of ISO dates for a monthly trend.")
            keys = dates.dt.strftime("%Y-%m")
        grouped = valid["_chart_value"].astype(float).groupby(keys).agg(["sum", "count"])
        if not grouped["sum"].map(math.isfinite).all():
            raise ValueError("Group totals exceed the supported numeric range.")
        if chart_type == "totals":
            grouped = grouped.nlargest(20, "sum")
        return {"chart_type": chart_type, "title": f"Total {y_column} by " + ("month" if chart_type == "trend" else x_column),
                "x_label": "Month" if chart_type == "trend" else x_column, "y_label": f"Total {y_column}",
                "categories": grouped.index.astype(str).tolist(), "values": grouped["sum"].tolist(),
                "counts": grouped["count"].tolist()}

    # Limit the chart to the 20 categories with the largest record counts.
    grouped = (
        valid.groupby(x_column, dropna=True)["_chart_value"]
        .agg(["mean", "count"])
        .sort_values("count", ascending=False)
        .head(20)
        .reset_index()
    )

    categories = grouped[x_column].astype(str).tolist()
    means = [float(value) for value in grouped["mean"].tolist()]
    counts = [int(value) for value in grouped["count"].tolist()]

    return {
        "chart_type": "comparison",
        "title": f"Average {y_column} by {x_column}",
        "x_label": x_column,
        "y_label": f"Average {y_column}",
        "categories": categories,
        "values": means,
        "counts": counts,
    }
