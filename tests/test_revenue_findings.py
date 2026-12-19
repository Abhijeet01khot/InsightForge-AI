import pandas as pd
import pytest

from app.services.insights_service import generate_insights


def findings(data):
    return generate_insights(pd.DataFrame(data))["insights"]


def test_contributions_include_unassigned_revenue_in_denominator():
    result = findings({"Region": ["West", "East", None], "Revenue": [40, 40, 20]})
    ranking = next(f["evidence"] for f in result if f["type"] == "revenue_by_category")
    assert ranking["tied_for_first"] == 2
    assert ranking["share_of_recorded_revenue_pct"] == 40


@pytest.mark.parametrize("first,expected", [(50, 100), (0, None), (-10, None)])
def test_month_comparison(first, expected):
    result = findings({"Date": ["2025-01-01", "2025-02-01"], "Revenue": [first, 100]})
    trend = next(f["evidence"] for f in result if f["type"] == "monthly_revenue_change")
    assert trend.get("growth_pct") == expected
    assert trend["change"] == 100 - first


@pytest.mark.parametrize("date", ["2025-03-01", "01/02/2025", None])
def test_skip_ambiguous_or_nonadjacent_periods(date):
    result = findings({"Date": ["2025-01-01", date], "Revenue": [50, 100]})
    assert all(f["type"] != "monthly_revenue_change" for f in result)


def test_unusual_final_month_suppresses_forecast():
    dates = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    result = findings({"Recorded": dates, "Revenue": [
        (1000 if d.month == 12 else 100) if d.day == 1 else 0 for d in dates
    ]})
    types = {f["type"] for f in result}
    assert "monthly_change_anomaly" in types
    assert "monthly_revenue_forecast" not in types
