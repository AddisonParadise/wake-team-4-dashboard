"""The dashboard's screens. Run it with:  streamlit run streamlit_app.py

Each screen is one function, listed in SCREENS at the bottom. Keep every query
in dashboard/metrics.py and draw every chart with dashboard/charts.py.

Rule for a public app on a shared login: no box where a viewer can type SQL.
Filters (dropdowns, sliders, dates) pass values to the queries as parameters.
"""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import charts, db, metrics

st.set_page_config(page_title="Dashboard", layout="wide")

NUMBER = st.column_config.NumberColumn


# Cached for ten minutes: every viewer shares one answer instead of each
# sending the same query to the server.
@st.cache_data(ttl=600)
def load(figure: str, *filters) -> pd.DataFrame:
    """One figure: the function of that name in dashboard/metrics.py."""
    return getattr(metrics, figure)(db.get_engine(), *filters)


@st.cache_data
def zone_outlines() -> dict:
    path = Path(__file__).parent / "data" / "taxi_zones.geojson"
    return json.loads(path.read_text(encoding="utf-8"))


def table(rows: pd.DataFrame, formats: dict) -> None:
    st.dataframe(rows, hide_index=True, width="stretch", height="content",
                 column_config=formats)


def period_words(start, end) -> str:
    """The period as captions write it: 1 Oct 2025 - 30 Sep 2026."""
    days = [pd.Timestamp(day) for day in (start, end)]
    return " - ".join(f"{day.day} {day:%b %Y}" for day in days)


# ---- Screen 2: Where --------------------------------------------------------

# Areas the city's map file draws as one (spec.md, metric 13).
MERGED_AREAS = {56: "Corona (zones 56 and 57)",
                103: "Governor's, Ellis and Liberty Islands (zones 103 to 105)"}


def where() -> None:
    # The default filters. Issues #20 and #21 turn these into controls.
    start, end = metrics.DEFAULT_START, metrics.DEFAULT_END
    trip_type = "All trips"
    filters = (start, end, trip_type)
    about = f"{period_words(start, end)} | {trip_type}"

    where_summary(filters)
    where_map(filters, about)
    where_top_zones(filters, about)
    where_by_band(filters, about)
    where_routes(filters, trip_type, about)


def zone_labels(zones: pd.DataFrame) -> pd.Series:
    """Each zone as "East Harlem North (74)"; the number keeps two Coronas apart."""
    return zones["zone_name"] + " (" + zones["zone_id"].astype(str) + ")"


def where_summary(filters: tuple) -> None:
    """The opening sentence and the three tiles."""
    pickups = load("trips_by_zone", *filters, "Pickups")
    tiles = load("where_tiles", *filters)
    if tiles.empty:
        return charts.nothing_to_show("the top zones and route with these filters")
    top = tiles.iloc[0]
    share = charts.fmt(top["trips"] / pickups["trips"].sum(), "percent")
    charts.takeaway(f"{top['name']} starts {share} of trips, so it is the first place "
                    "for drivers to wait.")

    def change(tile):
        before = tile.trips_year_earlier
        return None if pd.isna(before) else tile.trips - before

    charts.kpi_row([
        {"label": f"{tile.tile}: {tile.name}", "value": tile.trips, "kind": "count",
         "delta": change(tile), "versus": "vs a year earlier"}
        for tile in tiles.itertuples(index=False)
    ])


def where_map(filters: tuple, about: str) -> None:
    """Question 13: trips by zone, on a map.

    The Map shows switch changes the map only (spec AC-20). design.md draws it
    under the headline, but the headline names the choice, so its spot is held
    first and filled once the choice is known.
    """
    headline_spot = st.container()
    map_shows = st.radio("Map shows", ["Pickups", "Drop-offs"], horizontal=True)
    areas = load("trips_by_zone", *filters, map_shows)
    if areas["trips"].sum() == 0:  # the map lists every area, even at 0 trips
        return charts.nothing_to_show("the zone map with these filters")
    areas = areas.assign(name=areas["zone_id"].map(MERGED_AREAS).fillna(areas["zone_name"]))
    top = areas.iloc[0]
    with headline_spot:
        charts.headline(
            f"{top['name']} has the most {map_shows.lower()}, "
            f"at {charts.fmt(top['trips'], 'count')}",
            f"Trips by taxi zone | {about} | darker = more trips, each step ten times the last",
        )
    charts.show(charts.zone_map(areas, zone_outlines(), "zone_id", "name", "trips"))


def where_top_zones(filters: tuple, about: str) -> None:
    """Question 4: the top pickup and drop-off zones."""
    zones = load("top_zones", *filters)
    if zones.empty:  # labels cannot be built from no rows
        return charts.nothing_to_show("the top 10 zones with these filters")
    zones = zones.assign(label=zone_labels(zones) + ", " + zones["borough"])
    pickups, dropoffs = (zones[zones["end"] == side] for side in ("Pickup", "Drop-off"))
    if pickups.empty or dropoffs.empty:
        return charts.nothing_to_show("the top 10 zones with these filters")
    top_pickup, top_dropoff = pickups.iloc[0], dropoffs.iloc[0]
    charts.headline(
        f"{top_pickup['zone_name']} leads pickups ({charts.fmt(top_pickup['trips'], 'count')}), "
        f"{top_dropoff['zone_name']} drop-offs ({charts.fmt(top_dropoff['trips'], 'count')})",
        f"Trips, top 10 zones at each end | {about}",
    )
    for column, title, rows in zip(st.columns(2), ("Pickups", "Drop-offs"), (pickups, dropoffs)):
        with column:
            st.markdown(f"**{title}**")
            charts.show(charts.ranked_bar(rows, "label", "trips", kind="count"))


def where_by_band(filters: tuple, about: str) -> None:
    """Question 5: where to wait, by day type and time band.

    The Day type and Time band dropdowns change this table only (spec AC-9).
    design.md draws them under the headline, but the headline names the
    choice, so its spot is held first and filled once the choice is known.
    """
    headline_spot = st.container()
    day_types, time_bands = list(metrics.DAY_TYPE_DOWS), list(metrics.TIME_BAND_HOURS)
    day_column, band_column, _ = st.columns([1, 1, 2])
    day_type = day_column.selectbox("Day type", day_types,
                                    index=day_types.index("Weekday"))
    time_band = band_column.selectbox("Time band", time_bands,
                                      index=time_bands.index("4-8pm"))

    zones = load("top_pickup_zones_by_band", *filters, day_type, time_band)
    if zones.empty:
        return charts.nothing_to_show("where to wait with these filters")
    top = zones.iloc[0]
    with headline_spot:
        charts.headline(
            f"{day_type}s {time_band}, wait in {top['zone_name']} "
            f"({charts.fmt(top['avg_trips'], 'decimal')} trips a day)",
            f"Average trips per day, top 10 pickup zones | {about} | {day_type}s {time_band}",
        )
    rows = pd.DataFrame({
        "Zone": zone_labels(zones),
        "Borough": zones["borough"],
        "Trips per day": zones["avg_trips"],
    })
    table(rows, {"Trips per day": NUMBER(format="%.1f")})


def where_routes(filters: tuple, trip_type: str, about: str) -> None:
    """Question 6: the top routes."""
    routes = load("top_routes", *filters)
    if routes.empty:
        return charts.nothing_to_show("the top routes with these filters")
    top = routes.iloc[0]
    # The share is out of the chosen trip type, so the words name it (design.md).
    base = "all trips" if trip_type == "All trips" else f"{trip_type} trips"
    charts.headline(
        f"The top route carries {charts.fmt(top['trips'], 'count')} trips, "
        f"{charts.fmt(top['share_pct'] / 100, 'percent')} of {base} with both zones known",
        f"Trips and share of {base} with both zones known, top 10 routes | {about}",
    )
    rows = routes[["pickup_zone_name", "dropoff_zone_name", "trips", "share_pct"]]
    rows = rows.set_axis(["From", "To", "Trips", "Share"], axis="columns")
    table(rows, {"Trips": NUMBER(format="localized"), "Share": NUMBER(format="%.1f%%")})


# ---- Screen 4: Money --------------------------------------------------------


def house(column: pd.Series, kind: str) -> pd.Series:
    """A table column written the house way ("$5,594,540", "49.1%")."""
    return column.map(lambda value: charts.fmt(value, kind))


def money() -> None:
    # The default period. Issue #20 turns it into a date picker.
    filters = (metrics.DEFAULT_START, metrics.DEFAULT_END)
    by_type = load("revenue_by_trip_type", *filters)
    if by_type.empty:
        return charts.nothing_to_show("this date range")
    about = period_words(*filters)

    money_summary(filters, by_type)
    money_per_hour(filters, about)
    money_shares(by_type, about)
    money_by_band(filters, about)


def money_summary(filters: tuple, by_type: pd.DataFrame) -> None:
    """The opening sentence and the three tiles."""
    tiles = load("money_tiles", *filters).set_index("tile")
    total, best, largest = (tiles.loc[t] for t in
                            ("Total revenue", "Best per trip hour", "Largest share"))
    best_share = charts.fmt(by_type.set_index("trip_type").loc[best["name"], "share"], "percent")
    if best["name"] == largest["name"]:
        contrast = f"and bring in the most revenue, {best_share}."
    else:
        contrast = f"but bring in only {best_share} of revenue."
    charts.takeaway(f"{best['name']} trips pay best for the time, at "
                    f"{charts.fmt(best['value'], 'cents')} per trip hour, {contrast}")

    def change(tile):
        return None if pd.isna(tile["compared_with"]) else tile["value"] - tile["compared_with"]

    charts.kpi_row([
        {"label": "Total revenue", "value": total["value"], "kind": "money",
         "delta": change(total), "versus": "vs a year earlier"},
        {"label": f"Best per trip hour: {best['name']}", "value": best["value"],
         "kind": "cents", "delta": change(best), "versus": "vs all trips"},
        {"label": f"Largest share: {largest['name']}", "value": largest["value"],
         "kind": "percent", "delta": change(largest), "delta_kind": "points",
         "versus": "vs a year earlier", "neutral": True},
    ])


def money_per_hour(filters: tuple, about: str) -> None:
    """Question 10: revenue per trip hour and per trip, side by side."""
    rates = load("revenue_per_trip_and_hour", *filters)
    best = rates.iloc[0]  # highest revenue per trip hour
    charts.headline(
        f"{best['trip_type']} trips earn {charts.fmt(best['revenue_per_trip_hour'], 'cents')} "
        "per trip hour, the most of any type",
        f"Revenue excludes tips | {about}",
    )
    st.info("Counts only time with a rider aboard. It leaves out waiting for fares and "
            "empty drives back, so it is not earnings per shift hour.")
    # Both charts give the best-paying type the accent, so it keeps one color.
    for column, title, value in zip(
        st.columns(2), ("Revenue per trip hour", "Revenue per trip"),
        ("revenue_per_trip_hour", "revenue_per_trip"),
    ):
        with column:
            st.markdown(f"**{title}**")
            charts.show(charts.ranked_bar(rates, "trip_type", value, kind="cents",
                                          highlight=best["trip_type"]))


def money_shares(by_type: pd.DataFrame, about: str) -> None:
    """Question 9: share of revenue by trip type, then the exact figures."""
    largest = by_type.iloc[0]
    charts.headline(
        f"{largest['trip_type']} trips bring in {charts.fmt(largest['share'], 'percent')} "
        "of revenue",
        f"Share of revenue by trip type, excluding tips | {about}",
    )
    charts.show(charts.ranked_bar(by_type, "trip_type", "share", kind="percent"))
    table(pd.DataFrame({
        "Trip type": by_type["trip_type"],
        "Trips": house(by_type["trips"], "count"),
        "Revenue": house(by_type["revenue"], "money"),
        "Share": house(by_type["share"], "percent"),
    }), {})


def money_by_band(filters: tuple, about: str) -> None:
    """Question 11: revenue per trip hour by trip type and time band, highest first."""
    by_band = load("revenue_per_trip_hour_by_band", *filters)
    top = by_band.iloc[0]
    charts.headline(
        f"{top['trip_type']} trips pay most at {top['time_band']}, at "
        f"{charts.fmt(top['revenue_per_trip_hour'], 'cents')} per trip hour",
        f"Revenue per trip hour by trip type and time band, excluding tips | {about}",
    )
    table(pd.DataFrame({
        "Trip type": by_band["trip_type"],
        "Time band": by_band["time_band"],
        "Revenue per trip hour": house(by_band["revenue_per_trip_hour"], "cents"),
    }), {})


# ---- The sidebar ------------------------------------------------------------

# Every screen built so far, in design.md's order: When, Where, Seasons, Money.
SCREENS = {"Where": where, "Money": money}

SCREENS[st.sidebar.radio("Screens", list(SCREENS))]()
