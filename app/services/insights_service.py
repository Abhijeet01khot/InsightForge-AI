
import math

import numpy as np
import pandas as pd


MAX_INSIGHTS = 20
MIN_CORRELATION_ROWS = 5


def generate_insights(df: pd.DataFrame) -> dict:
    """Generate deterministic, evidence-based dataset insights."""
    if df.empty:
        raise ValueError("The dataset contains no rows to analyze.")

    insights = []

    row_count = int(len(df))
    column_count = int(len(df.columns))

    # Data quality findings
    missing_by_column = []

    for column in df.columns:
        missing_count = int(df[column].isna().sum())

        if missing_count > 0:
            missing_by_column.append({
                "column": str(column),
                "missing_count": missing_count,
                "missing_percentage": round(
                    missing_count / row_count * 100, 2
                ),
            })

    for item in sorted(
        missing_by_column,
        key=lambda value: value["missing_count"],
        reverse=True,
    ):
        insights.append({
            "category": "data_quality",
            "type": "missing_values",
            "title": f"Missing values in {item['column']}",
            "description": (
                f"{item['column']} contains {item['missing_count']:,} "
                f"missing values ({item['missing_percentage']}% of rows)."
            ),
            "evidence": item,
        })

    duplicate_count = int(df.duplicated().sum())

    if duplicate_count:
        insights.append({
            "category": "data_quality",
            "type": "duplicate_rows",
            "title": "Duplicate rows detected",
            "description": (
                f"The dataset contains {duplicate_count:,} duplicate rows "
                f"out of {row_count:,} rows."
            ),
            "evidence": {
                "duplicate_rows": duplicate_count,
                "total_rows": row_count,
                "percentage": round(
                    duplicate_count / row_count * 100, 2
                ),
            },
        })

    # Numeric column summaries and potential outliers
    numeric_columns = df.select_dtypes(include="number").columns.tolist()
    numeric_summaries = {}

    for column in numeric_columns:
        series = pd.to_numeric(df[column], errors="coerce")
        values = series.to_numpy(dtype=float, na_value=np.nan)
        finite = values[np.isfinite(values)]

        if finite.size == 0:
            continue

        minimum = float(np.min(finite))
        maximum = float(np.max(finite))
        mean = float(np.mean(finite))
        median = float(np.median(finite))

        numeric_summaries[str(column)] = {
            "valid_count": int(finite.size),
            "minimum": _safe_number(minimum),
            "maximum": _safe_number(maximum),
            "mean": _safe_number(mean),
            "median": _safe_number(median),
        }

        if minimum == maximum:
            insights.append({
                "category": "data_quality",
                "type": "constant_numeric_column",
                "title": f"{column} has no variation",
                "description": (
                    f"All finite values in {column} are equal to "
                    f"{_format_number(minimum)}."
                ),
                "evidence": {
                    "column": str(column),
                    "value": _safe_number(minimum),
                    "valid_count": int(finite.size),
                },
            })
            continue

        q1, q3 = np.percentile(finite, [25, 75])
        iqr = float(q3 - q1)

        lower_bound = float(q1 - 1.5 * iqr)
        upper_bound = float(q3 + 1.5 * iqr)

        outlier_mask = (finite < lower_bound) | (finite > upper_bound)
        outlier_count = int(np.count_nonzero(outlier_mask))

        if outlier_count:
            insights.append({
                "category": "data_quality",
                "type": "potential_outliers",
                "title": f"Potential outliers in {column}",
                "description": (
                    f"{outlier_count:,} values in {column} fall outside "
                    "the 1.5 × IQR outlier bounds. These values may be "
                    "valid and should be reviewed, not automatically removed."
                ),
                "evidence": {
                    "column": str(column),
                    "outlier_count": outlier_count,
                    "valid_count": int(finite.size),
                    "lower_bound": _safe_number(lower_bound),
                    "upper_bound": _safe_number(upper_bound),
                },
            })

    # Correlations between numeric columns
    correlation_findings = []

    if len(numeric_columns) >= 2 and row_count >= MIN_CORRELATION_ROWS:
        numeric_frame = df[numeric_columns].apply(
            pd.to_numeric, errors="coerce"
        )
        numeric_frame = numeric_frame.replace(
            [np.inf, -np.inf], np.nan
        )

        correlation_matrix = numeric_frame.corr(method="pearson")

        for i, first_column in enumerate(numeric_columns):
            for second_column in numeric_columns[i + 1:]:
                correlation = correlation_matrix.loc[
                    first_column, second_column
                ]

                if pd.isna(correlation):
                    continue

                correlation = float(correlation)

                if abs(correlation) < 0.7:
                    continue

                pair_rows = numeric_frame[
                    [first_column, second_column]
                ].dropna()

                if len(pair_rows) < MIN_CORRELATION_ROWS:
                    continue

                direction = (
                    "positive" if correlation > 0 else "negative"
                )

                finding = {
                    "category": "relationship",
                    "type": "strong_correlation",
                    "title": (
                        f"Strong {direction} correlation: "
                        f"{first_column} and {second_column}"
                    ),
                    "description": (
                        f"{first_column} and {second_column} have a "
                        f"Pearson correlation of {correlation:.2f}, "
                        f"calculated from {len(pair_rows):,} complete "
                        "pairs. Correlation does not establish causation."
                    ),
                    "evidence": {
                        "column_a": str(first_column),
                        "column_b": str(second_column),
                        "pearson_correlation": round(correlation, 4),
                        "paired_rows": int(len(pair_rows)),
                    },
                }

                correlation_findings.append(finding)

    insights.extend(correlation_findings)
    insights.extend(_revenue_findings(df, numeric_columns))
    for finding in insights[:MAX_INSIGHTS]:
        action = _suggested_action(finding)
        if action:
            finding["recommendation"] = action

    # Deterministic dataset summary
    return {
        "row_count": row_count,
        "column_count": column_count,
        "numeric_column_count": len(numeric_columns),
        "duplicate_row_count": duplicate_count,
        "missing_columns_count": len(missing_by_column),
        "numeric_summaries": numeric_summaries,
        "insights": insights[:MAX_INSIGHTS],
        "insights_truncated": len(insights) > MAX_INSIGHTS,
    }


def _suggested_action(finding):
    if finding["type"] == "missing_values":
        return "Missing entries can affect summaries. Inspect the source records and confirm why the field is blank before filling it."
    if finding["type"] == "duplicate_rows":
        return "Repeated rows can inflate totals. Compare transaction identifiers before deciding whether to remove records."
    if finding["type"] == "potential_outliers":
        return "Extreme values can influence averages. Check the source records and retain genuine unusual transactions."
    if finding["type"] == "revenue_by_category" and finding["evidence"].get("share_of_recorded_revenue_pct", 0) > 50:
        return "More than half of recorded revenue falls in one group. Review exposure to that group across other periods before making a planning decision."
    return None


def _revenue_findings(df, numeric_columns):
    for column in numeric_columns:
        if str(column).strip().casefold() != "revenue":
            continue
        values = df[column].astype(float).replace([np.inf, -np.inf], np.nan).dropna()
        total = float(values.sum())
        if values.empty or not math.isfinite(total):
            continue
        yield {
            "category": "business",
            "type": "total_revenue",
            "title": "Total recorded revenue",
            "description": f"Revenue totals {_format_number(total)} across {len(values):,} rows with finite revenue.",
            "evidence": {"column": str(column), "total": total, "valid_rows": len(values)},
        }
        for dimension in df.columns:
            if (pd.api.types.is_datetime64_any_dtype(df[dimension])
                    or df[dimension].dropna().astype("string").head(10).str.fullmatch(
                        r"\d{4}-\d{2}-\d{2}(?:[ T].*)?"
                    ).all()):
                yield from _monthly_revenue(values, df[dimension])
            if str(dimension).strip().casefold() not in {"product", "region", "department", "segment"}:
                continue
            grouped = values.groupby(df[dimension], observed=True).sum().sort_values(ascending=False)
            if len(grouped) < 2 or not np.isfinite(grouped).all():
                continue
            leader = str(grouped.index[0])
            highest = float(grouped.iloc[0])
            tied = int((grouped == highest).sum())
            description = f"{leader} recorded {_format_number(highest)}, the highest total among named groups."
            if tied > 1:
                description += f" {tied} groups share this total."
            evidence = {"dimension": str(dimension), "group": leader, "revenue": highest,
                        "groups": len(grouped), "tied_for_first": tied}
            lowest = float(grouped.iloc[-1])
            evidence.update(lowest_group=str(grouped.index[-1]), lowest_total=lowest,
                            tied_for_last=int((grouped == lowest).sum()))
            description += f" The lowest named group total was {_format_number(lowest)} ({grouped.index[-1]})."
            description += " A bar chart can compare group totals."
            if total > 0 and values.min() >= 0:
                share = round(highest / total * 100, 2)
                evidence["share_of_recorded_revenue_pct"] = share
                description += f" This represents {share}% of all recorded revenue."
            yield {"category": "business", "type": "revenue_by_category",
                   "title": f"Leading revenue group by {dimension}", "description": description,
                   "evidence": evidence}


def _monthly_revenue(values, dates):
    # Use unambiguous ISO dates and Excel datetime values only.
    dates = dates.loc[values.index].astype("string").str.strip()
    parsed = pd.to_datetime(dates, format="ISO8601", errors="coerce", utc=True)
    if parsed.isna().any():
        return
    months = parsed.dt.tz_localize(None).dt.to_period("M")
    totals = values.groupby(months).sum().sort_index()
    if len(totals) < 2 or totals.index[-2] + 1 != totals.index[-1]:
        return
    previous, current = map(float, totals.iloc[-2:])
    if not all(map(math.isfinite, (previous, current, current - previous))):
        return
    start, end = map(str, totals.index[-2:])
    evidence = {"date_column": str(dates.name), "previous_month": start, "month": end,
                "previous_total": previous, "total": current, "change": current - previous}
    description = f"Recorded revenue was {_format_number(previous)} in {start} and {_format_number(current)} in {end}."
    if previous > 0:
        growth = (current - previous) / previous * 100
        if math.isfinite(growth):
            evidence["growth_pct"] = round(growth, 2)
            description += f" The change was {growth:+.2f}%."
    yield {"category": "business", "type": "monthly_revenue_change",
           "title": "Monthly revenue comparison", "evidence": evidence,
           "description": description + " These months may have partial coverage. Use a line chart to inspect the trend."}

    # Forecast only from consecutive months with observed coverage at both ends.
    if len(totals) < 12 or not np.all(np.diff(totals.index.asi8) == 1):
        return
    if parsed.min().day != 1 or not parsed.max().is_month_end:
        return
    series = totals.to_numpy(dtype=float)
    changes = np.diff(series)
    if not np.isfinite(changes).all():
        return
    baseline = float(np.median(changes[:-1]))
    deviation = float(np.median(np.abs(changes[:-1] - baseline)))
    if abs(changes[-1] - baseline) > 3.5 * 1.4826 * deviation:
        yield {"category": "business", "type": "monthly_change_anomaly",
               "title": "Unusual monthly revenue change",
               "description": f"The change in {end} differs from the historical median change of {_format_number(baseline)}. Review coverage and transaction records.",
               "evidence": {"month": end, "change": float(changes[-1]), "median_change": baseline,
                            "median_absolute_deviation": deviation}}
        return
    # Evaluate three one-step predictions using only data available at each origin.
    errors = [abs(changes[i] - np.median(changes[:i])) for i in range(len(changes)-3, len(changes))]
    mae = float(np.mean(errors))
    forecast = float(series[-1] + np.median(changes))
    if not math.isfinite(forecast) or mae >= np.mean(np.abs(changes[-3:])):
        return
    month = str(totals.index[-1] + 1)
    yield {"category": "business", "type": "monthly_revenue_forecast",
           "title": "Next-month revenue estimate",
           "description": f"Estimated recorded revenue for {month} is {_format_number(forecast)} if the median monthly change continues. Three historical one-month checks had mean absolute error {_format_number(mae)}. Coverage and seasonality can affect the estimate.",
           "evidence": {"month": month, "estimate": forecast, "months_used": len(series),
                        "backtest_mean_absolute_error": mae}}


def _safe_number(value: float) -> float | None:
    if not math.isfinite(value):
        return None
    return float(value)


def _format_number(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")
