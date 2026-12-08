"""The dashboard's screens. Run it with:  streamlit run streamlit_app.py

Each screen is drawn in design.md. Every query lives in dashboard/metrics.py
and every headline, tile and chart goes through dashboard/charts.py.

Rule for a public app on a shared login: no box where a viewer can type SQL.
Filters (dropdowns, sliders, dates) pass values to the queries as parameters.
"""

import pandas as pd
import streamlit as st

from dashboard import charts, db, metrics

st.set_page_config(page_title="NYC taxi dashboard", layout="wide")

# Open the connection first, whichever screen is chosen: with the password not
# yet pasted into secrets.toml, this shows how to fix it and stops the page.
db.get_engine()


# --- Loaders: cached for ten minutes, so every viewer shares one answer --------


@st.cache_data(ttl=600)
def load_revenue_by_trip_type(start: str, end: str) -> pd.DataFrame:
    return metrics.revenue_by_trip_type(db.get_engine(), start, end)


@st.cache_data(ttl=600)
def load_revenue_per_trip_and_hour(start: str, end: str) -> pd.DataFrame:
    return metrics.revenue_per_trip_and_hour(db.get_engine(), start, end)


@st.cache_data(ttl=600)
def load_revenue_per_trip_hour_by_band(start: str, end: str) -> pd.DataFrame:
    return metrics.revenue_per_trip_hour_by_band(db.get_engine(), start, end)


# --- Small helpers ---------------------------------------------------------------


def period_label(start: str, end: str) -> str:
    """'1 Oct 2025 - 30 Sep 2026', for captions."""
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    return f"{first.day} {first:%b %Y} - {last.day} {last:%b %Y}"


def house(column: pd.Series, kind: str) -> pd.Series:
    """A table column written the house way ("$5,594,540", "49.1%")."""
    return column.map(lambda value: charts.fmt(value, kind))


def year_earlier(day: str) -> str:
    return (pd.Timestamp(day) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")


# --- Screen 4: Money by trip type (Issue #19) ------------------------------------


def money_screen(start: str = metrics.DEFAULT_START, end: str = metrics.DEFAULT_END) -> None:
    by_type = load_revenue_by_trip_type(start, end)
    rates = load_revenue_per_trip_and_hour(start, end)
    by_band = load_revenue_per_trip_hour_by_band(start, end)
    if by_type.empty:
        charts.nothing_to_show("this date range")
        return
    before = load_revenue_by_trip_type(year_earlier(start), year_earlier(end))

    shares = by_type.set_index("trip_type")["share"]
    best = rates.iloc[0]  # highest revenue per trip hour
    largest = by_type.iloc[0]  # largest share of revenue
    period = period_label(start, end)

    # All trips together: total revenue over total trip hours, where each
    # type's trip hours are its revenue divided by its revenue per trip hour.
    revenue = by_type.set_index("trip_type")["revenue"]
    hours = revenue / rates.set_index("trip_type")["revenue_per_trip_hour"]
    all_trips_per_hour = revenue.sum() / hours.sum()

    best_share = charts.fmt(shares[best["trip_type"]], "percent")
    if best["trip_type"] == largest["trip_type"]:
        contrast = f"and bring in the most revenue, {best_share}."
    else:
        contrast = f"but bring in only {best_share} of revenue."
    charts.takeaway(
        f"{best['trip_type']} trips pay best for the time, at "
        f"{charts.fmt(best['revenue_per_trip_hour'], 'cents')} per trip hour, {contrast}"
    )

    # Year-earlier comparisons; none when the data do not reach back that far.
    revenue_change = revenue.sum() - before["revenue"].sum() if not before.empty else None
    share_before = before.set_index("trip_type")["share"].get(largest["trip_type"])
    share_change = largest["share"] - share_before if share_before is not None else None

    charts.kpi_row([
        {"label": "Total revenue", "value": revenue.sum(), "kind": "money",
         "delta": revenue_change, "versus": "vs a year earlier"},
        {"label": f"Best per trip hour: {best['trip_type']}",
         "value": best["revenue_per_trip_hour"], "kind": "cents",
         "delta": best["revenue_per_trip_hour"] - all_trips_per_hour,
         "versus": "vs all trips"},
        {"label": f"Largest share: {largest['trip_type']}", "value": largest["share"],
         "kind": "percent", "delta": share_change,
         "versus": "vs a year earlier", "neutral": True},
    ])

    # Question 10: revenue per trip hour and per trip, side by side.
    st.divider()
    charts.headline(
        f"{best['trip_type']} trips earn {charts.fmt(best['revenue_per_trip_hour'], 'cents')} "
        "per trip hour, the most of any type",
        f"Revenue excludes tips | {period}",
    )
    st.info(
        "Counts only time with a rider aboard. It leaves out waiting for fares and "
        "empty drives back, so it is not earnings per shift hour."
    )
    left, right = st.columns(2)
    with left:
        st.markdown("**Revenue per trip hour**")
        charts.show(charts.ranked_bar(rates, "trip_type", "revenue_per_trip_hour",
                                      kind="cents", highlight=best["trip_type"]))
    with right:
        st.markdown("**Revenue per trip**")
        charts.show(charts.ranked_bar(rates, "trip_type", "revenue_per_trip",
                                      kind="cents", highlight=best["trip_type"]))

    # Question 9: share of revenue by trip type, then the exact figures.
    st.divider()
    charts.headline(
        f"{largest['trip_type']} trips bring in {charts.fmt(largest['share'], 'percent')} of revenue",
        f"Share of revenue by trip type, excluding tips | {period}",
    )
    charts.show(charts.ranked_bar(by_type, "trip_type", "share", kind="percent"))
    st.dataframe(
        pd.DataFrame({
            "Trip type": by_type["trip_type"],
            "Trips": house(by_type["trips"], "count"),
            "Revenue": house(by_type["revenue"], "money"),
            "Share": house(by_type["share"], "percent"),
        }),
        hide_index=True,
    )

    # Question 11: revenue per trip hour by trip type and time band.
    st.divider()
    top = by_band.iloc[0]
    charts.headline(
        f"{top['trip_type']} trips pay most at {top['time_band']}, at "
        f"{charts.fmt(top['revenue_per_trip_hour'], 'cents')} per trip hour",
        f"Revenue per trip hour by trip type and time band, excluding tips | {period}",
    )
    st.dataframe(
        pd.DataFrame({
            "Trip type": by_band["trip_type"],
            "Time band": by_band["time_band"],
            "Revenue per trip hour": house(by_band["revenue_per_trip_hour"], "cents"),
        }),
        hide_index=True,
    )


# --- Page ------------------------------------------------------------------------

# Screens still to be built show where they are coming from.
NOT_BUILT = {"When": 16, "Where": 17, "Seasons": 18}

screen = st.sidebar.radio("Screens", ["When", "Where", "Seasons", "Money"])

if screen == "Money":
    money_screen()
else:
    st.info(f"The {screen} screen is coming in Issue #{NOT_BUILT[screen]}.")
