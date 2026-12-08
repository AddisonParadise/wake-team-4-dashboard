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
    # The default filters. Issues #20 to #23 turn these into controls.
    start, end = metrics.DEFAULT_START, metrics.DEFAULT_END
    trip_type, map_shows = "All trips", "Pickups"
    day_type, time_band = "Weekday", "4-8pm"
    filters = (start, end, trip_type)
    about = f"{period_words(start, end)} | {trip_type}"

    where_summary(filters)
    where_map(filters, map_shows, about)
    where_top_zones(filters, about)
    where_by_band(filters, day_type, time_band, about)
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


def where_map(filters: tuple, map_shows: str, about: str) -> None:
    """Question 13: trips by zone, on a map."""
    areas = load("trips_by_zone", *filters, map_shows)
    if areas["trips"].sum() == 0:  # the map lists every area, even at 0 trips
        return charts.nothing_to_show("the zone map with these filters")
    areas = areas.assign(name=areas["zone_id"].map(MERGED_AREAS).fillna(areas["zone_name"]))
    top = areas.iloc[0]
    charts.headline(
        f"{top['name']} has the most {map_shows.lower()}, at {charts.fmt(top['trips'], 'count')}",
        f"Trips by taxi zone | {about} | darker = more trips, each step ten times the last",
    )
    charts.show(charts.zone_map(areas, zone_outlines(), "zone_id", "name", "trips"))


def where_top_zones(filters: tuple, about: str) -> None:
    """Question 4: the top pickup and drop-off zones."""
    zones = load("top_zones", *filters)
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


def where_by_band(filters: tuple, day_type: str, time_band: str, about: str) -> None:
    """Question 5: where to wait, by day type and time band."""
    zones = load("top_pickup_zones_by_band", *filters, day_type, time_band)
    if zones.empty:
        return charts.nothing_to_show("where to wait with these filters")
    top = zones.iloc[0]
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


# ---- The sidebar ------------------------------------------------------------

# Every screen built so far, in design.md's order: When, Where, Seasons, Money.
SCREENS = {"Where": where}

SCREENS[st.sidebar.radio("Screens", list(SCREENS))]()
