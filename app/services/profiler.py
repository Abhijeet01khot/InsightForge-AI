
import math

import numpy as np
import pandas as pd


def profile_dataset(df: pd.DataFrame) -> dict:
    """Calculate deterministic data-quality and numeric summary statistics."""

    if len(df.columns) == 0:
        raise ValueError("The dataset contains no columns.")

    row_count = int(len(df))
    column_count = int(len(df.columns))
    duplicate_rows = int(df.duplicated().sum())

    columns = []

    for name in df.columns:
        series = df[name]
        missing_count = int(series.isna().sum())
        missing_percentage = (
            round(missing_count / row_count * 100, 2)
            if row_count > 0
            else 0.0
        )
        unique_count = int(series.nunique(dropna=True))

        item = {
            "name": str(name),
            "data_type": str(series.dtype),
            "missing_count": missing_count,
            "missing_percentage": missing_percentage,
            "unique_count": unique_count,
            "constant": unique_count == 1,
        }

        if pd.api.types.is_numeric_dtype(series):
            # Exclude missing and non-finite values from numeric calculations.
            numeric = pd.to_numeric(series, errors="coerce")
            finite_values = numeric[
                np.isfinite(numeric.to_numpy(dtype=float, na_value=np.nan))
            ]

            summary = {
                "minimum": None,
                "maximum": None,
                "mean": None,
                "median": None,
                "outlier_count": 0,
                "outlier_lower_bound": None,
                "outlier_upper_bound": None,
            }

            if not finite_values.empty:
                q1 = finite_values.quantile(0.25)
                q3 = finite_values.quantile(0.75)
                iqr = q3 - q1

                lower_bound = q1 - 1.5 * iqr
                upper_bound = q3 + 1.5 * iqr

                outliers = finite_values[
                    (finite_values < lower_bound)
                    | (finite_values > upper_bound)
                ]

                summary.update({
                    "minimum": _safe_number(finite_values.min()),
                    "maximum": _safe_number(finite_values.max()),
                    "mean": _safe_number(finite_values.mean()),
                    "median": _safe_number(finite_values.median()),
                    "outlier_count": int(len(outliers)),
                    "outlier_lower_bound": _safe_number(lower_bound),
                    "outlier_upper_bound": _safe_number(upper_bound),
                })

            item["numeric_summary"] = summary

        columns.append(item)

    return {
        "row_count": row_count,
        "column_count": column_count,
        "duplicate_rows": duplicate_rows,
        "columns": columns,
    }


def _safe_number(value):
    """Convert numeric values to JSON-safe Python values."""
    if pd.isna(value):
        return None

    result = value.item() if hasattr(value, "item") else value

    if isinstance(result, (int, float)) and not isinstance(result, bool):
        if not math.isfinite(result):
            return None

    return result
