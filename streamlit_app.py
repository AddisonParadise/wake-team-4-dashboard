"""The dashboard's screens. Run it with:  streamlit run streamlit_app.py

Each screen is one function, listed in SCREENS at the bottom. Keep every query
in dashboard/metrics.py and draw every chart with dashboard/charts.py.

Rule for a public app on a shared login: no box where a viewer can type SQL.
Filters (dropdowns, sliders, dates) pass values to the queries as parameters.
"""

import calendar
import json
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import brand, charts, db, metrics

st.set_page_config(page_title="Harborline Taxi Co.", page_icon=str(brand.FAVICON),
                   layout="wide")
brand.dress()

NUMBER = st.column_config.NumberColumn


# Cached for ten minutes: every viewer shares one answer instead of each
# sending the same query to the server.
@st.cache_data(ttl=600)
def load(figure: str, *filters, **loaded) -> pd.DataFrame:
    """One figure: the function of that name in dashboard/metrics.py.

    loaded: figures already loaded that this one builds on, to save queries.
    """
    return getattr(metrics, figure)(db.get_engine(), *filters, **loaded)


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


def as_day(value) -> date:
    return pd.Timestamp(value).date()


def date_range(screen: str) -> tuple[date, date]:
    """The sidebar's Date range picker on one screen (1, 2 or 4), limited to the data.

    Each screen keeps its own picker (its own key), because spec.md says changing
    a filter changes only the screen it sits on.

    spec.md: the range cannot go outside 1 Jan 2023 - 30 Sep 2026 (AC-3) and opens
    on the latest 12 months. The limits only widen if the default itself lies
    outside the data, which happens only when tests open a screen on such a period.
    While the reader has picked a start but no end yet, the screen waits.
    """
    default = (as_day(metrics.DEFAULT_START), as_day(metrics.DEFAULT_END))
    picked = st.sidebar.date_input(
        "Date range", value=default,
        min_value=min(as_day(metrics.DATA_START), default[0]),
        max_value=max(as_day(metrics.DATA_END), default[1]),
        key=f"date_range_{screen}",
    )
    if len(picked) < 2:
        st.info("Pick an end date for the range.")
        st.stop()
    return picked[0], picked[1]


def trip_type(screen: str) -> str:
    """The sidebar's Trip type dropdown on one screen (1 or 2), under Date range.

    spec.md: opens on All trips; each screen keeps its own choice (its own key),
    because changing a filter changes only the screen it sits on.
    """
    return st.sidebar.selectbox("Trip type", metrics.TRIP_TYPES, key=f"trip_type_{screen}")


def change(value, compared_with) -> float | None:
    """A tile's change against its comparison; none when there is nothing to compare."""
    return None if pd.isna(compared_with) else value - compared_with


# ---- Screen 1: When ---------------------------------------------------------


def when() -> None:
    start, end = date_range("when")
    chosen = trip_type("when")
    filters = (start, end, chosen)
    about = f"{period_words(start, end)} | {chosen}"

    slots = load("avg_trips_per_slot", *filters)
    tiles = load("when_tiles", *filters, slots=slots,
                 curve=load("weekday_weekend_curve", *filters),
                 speeds=load("avg_speed_per_slot", *filters))
    if tiles.empty:
        return charts.nothing_to_show("these filters")
    ranked = with_hours(load("busiest_quietest_slots", *filters, slots=slots))
    busiest, quietest = (ranked[ranked["list"] == name] for name in ("Busiest", "Quietest"))

    when_summary(tiles, busiest.iloc[0], quietest.iloc[0])
    when_demand(filters, about)
    when_lists(busiest, quietest, about)
    when_curves(filters, about)
    when_speed(filters, about)


def with_hours(rows: pd.DataFrame) -> pd.DataFrame:
    """The rows with each hour also written as the reader says it ("5pm")."""
    return rows.assign(clock=rows["hour"].map(metrics.clock))


def when_summary(tiles: pd.DataFrame, top: pd.Series, low: pd.Series) -> None:
    """The opening sentence and the four tiles."""
    charts.takeaway("When", "Trip demand and traffic speed by day of the week and hour of the day.")
    versus = {"Busiest slot": "vs avg slot", "Quietest slot": "vs avg slot",
              "Weekday peak": "vs weekend", "Slowest slot": "vs avg speed"}

    charts.kpi_row([
        {"label": f"{tile.tile}: {tile.name}", "value": tile.value, "kind": "decimal",
         "unit": " mph" if tile.tile == "Slowest slot" else "",
         "delta": change(tile.value, tile.compared_with), "versus": versus[tile.tile],
         "neutral": True}
        for tile in tiles.itertuples(index=False)
    ])


def when_demand(filters: tuple, about: str) -> None:
    """Question 1: average trips in every day-and-hour slot."""
    slots = with_hours(load("avg_trips_per_slot", *filters))
    charts.headline(
        "Average trips per hour, by day and hour",
        f"Average trips started per hour | {about} | darker = more trips",
    )
    charts.show(charts.heat_map(slots, "clock", "day", "avg_trips"))


def when_lists(busiest: pd.DataFrame, quietest: pd.DataFrame, about: str) -> None:
    """Question 2: the 10 busiest and 10 quietest slots, side by side."""
    charts.headline(
        "The 10 busiest and 10 quietest hours of the week",
        f"Average trips per hour, 10 busiest and 10 quietest slots | {about}",
    )
    for column, title, slots in zip(
        st.columns(2), ("Busiest slots", "Quietest slots"), (busiest, quietest),
    ):
        with column:
            rows = pd.DataFrame({title: slots["day"] + " " + slots["clock"],
                                 "Trips per hour": slots["avg_trips"]})
            table(rows, {"Trips per hour": NUMBER(format="%.1f")})


def when_curves(filters: tuple, about: str) -> None:
    """Question 3: trips by hour, on a weekday and on a weekend day."""
    curves = with_hours(load("weekday_weekend_curve", *filters))
    charts.headline("Average trips by hour: weekday vs. weekend day",
                    f"Average trips per hour on a weekday and on a weekend day | {about}")
    charts.show(charts.compare_lines(curves, "clock", "avg_trips", "day_type", "Weekday",
                                     kind="decimal", mark_peaks=("Weekday", "Weekend")))


def when_speed(filters: tuple, about: str) -> None:
    """Question 14: average speed in every day-and-hour slot."""
    slots = with_hours(load("avg_speed_per_slot", *filters))
    if slots["speed_mph"].isna().all():
        return charts.nothing_to_show("trip speed with these filters")
    charts.headline(
        "Average trip speed, by day and hour",
        f"Average trip speed (miles / hours) | {about} | darker = slower; "
        "blank = no trips in that slot",
    )
    # Gray, so it cannot be mistaken for the demand map (design.md); wide range, easy to read.
    charts.show(charts.heat_map(slots, "clock", "day", "speed_mph",
                                shade="gray", dark_is_low=True))


# ---- Screen 2: Where --------------------------------------------------------

# Each time band as the reader sees it; the spec's codes stay underneath.
BAND_NAMES = {"6-10am": "Morning Rush (6am-10am)", "10am-4pm": "Midday (10am-4pm)",
              "4-8pm": "Evening Rush (4pm-8pm)", "8pm-6am": "Nighttime (8pm-6am)"}

# Areas the city's map file draws as one (spec.md, metric 13).
MERGED_AREAS = {56: "Corona (zones 56 and 57)",
                103: "Governor's, Ellis and Liberty Islands (zones 103 to 105)"}


def where() -> None:
    start, end = date_range("where")
    chosen = trip_type("where")
    filters = (start, end, chosen)
    about = f"{period_words(start, end)} | {chosen}"

    where_summary(filters)
    where_map(filters, about)
    where_top_zones(filters, about)
    where_by_band(filters, about)
    where_routes(filters, chosen, about)


def zone_labels(zones: pd.DataFrame) -> pd.Series:
    """Each zone as "East Harlem North (74)"; the number keeps two Coronas apart."""
    return zones["zone_name"] + " (" + zones["zone_id"].astype(str) + ")"


def where_summary(filters: tuple) -> None:
    """The opening sentence and the three tiles."""
    tiles = load("where_tiles", *filters)
    if tiles.empty:
        return charts.nothing_to_show("the top zones and route with these filters")
    charts.takeaway("Where", "Where trips start and end, by taxi zone and route.")
    charts.kpi_row([
        {"label": f"{tile.tile}: {tile.name}", "value": tile.trips, "kind": "count",
         "delta": change(tile.trips, tile.trips_year_earlier), "versus": "vs a year earlier"}
        for tile in tiles.itertuples(index=False)
    ])


def where_map(filters: tuple, about: str) -> None:
    """Question 13: trips by zone, on a map.

    The Map shows switch changes the map only (spec AC-20). design.md draws it
    under the headline, but the headline names the choice, so its spot is held
    first and filled once the choice is known.
    """
    headline_spot = st.container()
    map_shows = st.radio("Map shows", metrics.MAP_SHOWS, horizontal=True)
    areas = load("trips_by_zone", *filters, map_shows)
    if areas["trips"].sum() == 0:  # the map lists every area, even at 0 trips
        return charts.nothing_to_show("the zone map with these filters")
    areas = areas.assign(name=areas["zone_id"].map(MERGED_AREAS).fillna(areas["zone_name"]))
    with headline_spot:
        charts.headline(
            f"{map_shows} by taxi zone",
            f"Trips by taxi zone | {about} | darker = more trips, each step ten times the last"
            " | hover a zone for its name; scroll to zoom, drag to move",
        )
    charts.show(charts.zone_map(areas, zone_outlines(), "zone_id", "name", "trips",
                                dot_says=f"Most {map_shows.lower()}"), zoomable=True)


def where_top_zones(filters: tuple, about: str) -> None:
    """Question 4: the top pickup and drop-off zones."""
    zones = load("top_zones", *filters)
    if zones.empty:  # labels cannot be built from no rows
        return charts.nothing_to_show("the top 10 zones with these filters")
    zones = zones.assign(label=zone_labels(zones) + ", " + zones["borough"])
    pickups, dropoffs = (zones[zones["end"] == side] for side in ("Pickup", "Drop-off"))
    if pickups.empty or dropoffs.empty:
        return charts.nothing_to_show("the top 10 zones with these filters")
    charts.headline(
        "Top 10 pickup and drop-off zones",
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
                                      index=time_bands.index("4-8pm"),
                                      format_func=BAND_NAMES.get)

    zones = load("top_pickup_zones_by_band", *filters, day_type, time_band)
    if zones.empty:
        return charts.nothing_to_show("where to wait with these filters")
    with headline_spot:
        charts.headline(
            f"Top 10 pickup zones: {day_type}s, {BAND_NAMES[time_band]}",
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
    # The share is out of the chosen trip type, so the words name it (design.md).
    base = "all trips" if trip_type == "All trips" else f"{trip_type} trips"
    charts.headline(
        "Top 10 routes",
        f"Trips and share of {base} with both zones known, top 10 routes | {about}",
    )
    rows = routes[["pickup_zone_name", "dropoff_zone_name", "trips", "share_pct"]]
    rows = rows.set_axis(["From", "To", "Trips", "Share"], axis="columns")
    table(rows, {"Trips": NUMBER(format="localized"), "Share": NUMBER(format="%.1f%%")})


# ---- Screen 3: Seasons ------------------------------------------------------


def points(pct: float) -> str:
    """A percentage stored in points, as metric 8 is (-61.6), written the house way."""
    return charts.fmt(pct / 100, "percent")


def seasons() -> None:
    st.sidebar.caption("Filters: none. Always "
                       f"{period_words(metrics.DATA_START, metrics.DATA_END)}.")
    months = load("avg_trips_per_day_by_month")
    holidays = load("holiday_effect")
    tiles = load("seasons_tiles", months=months, holidays=holidays).set_index("tile")
    so_far = tiles.loc["2026 trips per day"]
    busiest = tiles.loc["Busiest month of 2025"]
    drop = tiles.loc["Biggest holiday drop of 2025"]

    seasons_summary(so_far, busiest, drop)
    seasons_months(months, busiest)
    seasons_holidays(holidays, drop)


def seasons_summary(so_far: pd.Series, busiest: pd.Series, drop: pd.Series) -> None:
    """The opening sentence and the three tiles."""
    charts.takeaway("Seasons", "Trips across the year: demand by month since 2023, "
                    "and the change on each holiday.")
    charts.kpi_row([
        {"label": "2026 trips per day", "value": so_far["value"], "kind": "count",
         "delta": change(so_far["value"], so_far["compared_with"]),
         "versus": "vs same months 2025"},
        {"label": f"Busiest month of 2025: {busiest['name']}", "value": busiest["value"],
         "kind": "count", "delta": change(busiest["value"], busiest["compared_with"]),
         "versus": "vs 2025 average", "neutral": True},
        # The drop is itself a comparison, so the note says with what.
        {"label": f"Biggest holiday drop of 2025: {drop['name']}",
         "value": drop["value"] / 100, "kind": "percent", "note": "vs same weekday"},
    ])


def seasons_months(months: pd.DataFrame, busiest: pd.Series) -> None:
    """Question 7: average trips per day by month, one line per year."""
    charts.headline(
        "Average trips per day, by month and year",
        f"Average trips per day by month | Jan 2023 - Sep 2026 ({len(months)} months)",
    )
    lines = months.assign(
        year=months["year"].astype(str),
        month=months["month"].map(lambda month: calendar.month_abbr[month]),
    )
    charts.show(charts.compare_lines(lines, "month", "avg_trips_per_day", "year", "2025",
                                     mark_peaks=("2025",)))


def seasons_holidays(holidays: pd.DataFrame, drop: pd.Series) -> None:
    """Question 8: each holiday against the same weekday that month, by year."""
    charts.headline(
        "Change in trips on each holiday vs. the same weekday that month",
        "Change in trips on each holiday against the same weekday that month | "
        f"{period_words(metrics.DATA_START, metrics.DATA_END)} | blank = not yet in the data",
    )
    by_year = holidays.assign(year=pd.to_datetime(holidays["holiday_date"]).dt.year.astype(str))
    grid = by_year.pivot(index="holiday", columns="year", values="pct_diff")
    grid = grid.loc[holidays["holiday"].unique()]  # calendar order, not A to Z
    rows = grid.map(lambda pct: "" if pd.isna(pct) else points(pct))
    table(rows.rename_axis("Holiday").reset_index(), {})


# ---- Screen 4: Revenue ------------------------------------------------------


def house(column: pd.Series, kind: str) -> pd.Series:
    """A table column written the house way ("$5,594,540", "49.1%")."""
    return column.map(lambda value: charts.fmt(value, kind))


# Each trip type as a headline says it.
IN_WORDS = {"Airport": "airport trips", "Within Manhattan": "Manhattan trips",
            "Outer boroughs": "outer-borough trips"}


def money() -> None:
    filters = date_range("money")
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
    charts.takeaway("Revenue", "Revenue by trip type and time band, excluding tips.")

    charts.kpi_row([
        {"label": "Total revenue", "value": total["value"], "kind": "money",
         "delta": change(total["value"], total["compared_with"]), "versus": "vs a year earlier"},
        {"label": f"Best per trip hour: {best['name']}", "value": best["value"],
         "kind": "cents", "delta": change(best["value"], best["compared_with"]),
         "versus": "vs all trips"},
        {"label": f"Largest share: {largest['name']}", "value": largest["value"],
         "kind": "percent", "delta": change(largest["value"], largest["compared_with"]),
         "delta_kind": "points", "versus": "vs a year earlier", "neutral": True},
    ])


def money_per_hour(filters: tuple, about: str) -> None:
    """Question 10: revenue per trip hour and per trip, side by side."""
    rates = load("revenue_per_trip_and_hour", *filters)
    best = rates.iloc[0]  # highest revenue per trip hour
    charts.headline(
        "Revenue per trip hour and per trip, by trip type",
        f"Revenue per trip hour and per trip, by trip type, excluding tips | {about}",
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
    charts.headline(
        "Share of revenue, by trip type",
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
    charts.headline(
        "Revenue per trip hour, by trip type and time band",
        f"Revenue per trip hour by trip type and time band, excluding tips | {about}",
    )
    table(pd.DataFrame({
        "Trip type": by_band["trip_type"],
        "Time band": by_band["time_band"].map(BAND_NAMES),
        "Revenue per trip hour": house(by_band["revenue_per_trip_hour"], "cents"),
    }), {})


# ---- Screen 6: Recommendations ---------------------------------------------
# Every move the other screens recommend, on one page, at their opening filters,
# so an operator can see what to do without reading every chart.


def takeaways() -> None:
    period = (as_day(metrics.DEFAULT_START), as_day(metrics.DEFAULT_END))
    filters = (*period, "All trips")
    about = f"{period_words(*period)} | All trips"
    st.sidebar.caption(f"Filters: none. Always {about}, as each screen opens.")
    charts.takeaway("Recommendations",
                    "Our insights from working with the data: ten moves, gathered from "
                    "every screen.")

    top_row, bottom_row = st.columns(2), st.columns(2)
    with top_row[0]:
        move_card("When", "When to roll", takeaways_when(filters, about))
    with top_row[1]:
        move_card("Where", "Where to wait", takeaways_where(filters, about))
    with bottom_row[0]:
        move_card("Seasons", "Busy months, dead days", takeaways_seasons())
    with bottom_row[1]:
        move_card("Revenue", "Revenue", takeaways_money(period))


def move_card(screen: str, name: str, moves: list[tuple[str, str]]) -> None:
    """One screen's moves in a box, each a headline with its note, then a way there."""
    with st.container(border=True):
        st.markdown(f"**{name.upper()}**")
        for move, note in moves:
            charts.headline(move, note)
        st.button(f"See {screen}", on_click=go_to, args=(screen,), key=f"see_{screen}",
                  icon=":material/arrow_forward:")


def takeaways_when(filters: tuple, about: str) -> list[tuple[str, str]]:
    ranked = with_hours(load("busiest_quietest_slots", *filters,
                             slots=load("avg_trips_per_slot", *filters)))
    top = ranked[ranked["list"] == "Busiest"].iloc[0]
    low = ranked[ranked["list"] == "Quietest"].iloc[0]
    curves = with_hours(load("weekday_weekend_curve", *filters))
    peak = {row.day_type: row for row in curves[curves["is_peak"]].itertuples()}
    speeds = with_hours(load("avg_speed_per_slot", *filters))
    slow = speeds.loc[speeds["speed_mph"].idxmin()]
    return [
        (f"Add cabs {top['day']} {top['clock']} ({charts.fmt(top['avg_trips'], 'decimal')} "
         f"trips per hour). Cut them {low['day']} {low['clock']} "
         f"({charts.fmt(low['avg_trips'], 'decimal')}).",
         f"Busiest and quietest hour of the week, average trips | {about}"),
        (f"Build shifts around the peaks: weekdays {peak['Weekday'].clock} "
         f"({charts.fmt(peak['Weekday'].avg_trips, 'decimal')} trips per hour), "
         f"weekends {peak['Weekend'].clock} "
         f"({charts.fmt(peak['Weekend'].avg_trips, 'decimal')}).",
         f"Peak hour on a weekday and on a weekend day | {about}"),
        (f"Allow extra time {slow['day']} {slow['clock']}: traffic crawls at "
         f"{charts.fmt(slow['speed_mph'], 'decimal')} miles per hour.",
         f"Slowest hour of the week, average trip speed | {about}"),
    ]


def takeaways_where(filters: tuple, about: str) -> list[tuple[str, str]]:
    pickups = load("trips_by_zone", *filters, "Pickups")
    top = load("where_tiles", *filters).iloc[0]
    share = charts.fmt(top["trips"] / pickups["trips"].sum(), "percent")
    wait = load("top_pickup_zones_by_band", *filters, "Weekday", "4-8pm").iloc[0]
    route = load("top_routes", *filters).iloc[0]
    return [
        (f"Wait in {top['name']} first: {share} of trips start there.",
         f"Top pickup zone, share of all pickups | {about}"),
        (f"Weekday evenings, 4-8pm: wait in {wait['zone_name']}, "
         f"{charts.fmt(wait['avg_trips'], 'decimal')} trips per day.",
         f"Top pickup zone, average trips per day | {about} | Weekdays 4-8pm"),
        (f"Busiest route: {route['pickup_zone_name']} to {route['dropoff_zone_name']}, "
         f"{charts.fmt(route['trips'], 'count')} trips.",
         f"Top route, trips | {about}"),
    ]


def takeaways_seasons() -> list[tuple[str, str]]:
    tiles = load("seasons_tiles", months=load("avg_trips_per_day_by_month"),
                 holidays=load("holiday_effect")).set_index("tile")
    busiest = tiles.loc["Busiest month of 2025"]
    drop = tiles.loc["Biggest holiday drop of 2025"]
    return [
        (f"Staff up for {busiest['name']}: 2025's busiest month, "
         f"{charts.fmt(busiest['value'], 'count')} trips per day.",
         "Average trips per day by month, 2025"),
        (f"Run fewer cabs on {drop['name']}: trips fell {points(abs(drop['value']))} in 2025.",
         "Change in trips against the same weekday that month, 2025"),
    ]


def takeaways_money(period: tuple) -> list[tuple[str, str]]:
    about = period_words(*period)
    best = load("revenue_per_trip_and_hour", *period).iloc[0]
    window = load("revenue_per_trip_hour_by_band", *period).iloc[0]
    return [
        (f"Chase {IN_WORDS[best['trip_type']]}: "
         f"{charts.fmt(best['revenue_per_trip_hour'], 'cents')} per trip hour, "
         "more than any other trip type.",
         f"Revenue per trip hour, rider aboard only, excluding tips | {about}"),
        (f"Best paying window: {IN_WORDS[window['trip_type']]}, {window['time_band']}, "
         f"at {charts.fmt(window['revenue_per_trip_hour'], 'cents')} per trip hour.",
         f"Revenue per trip hour by trip type and time band, excluding tips | {about}"),
    ]


# ---- The cover and the sidebar -----------------------------------------------


def go_to(screen: str) -> None:
    st.session_state["screen"] = screen


def cover() -> None:
    brand.banner()
    _, left, right, _ = st.columns([1, 1, 1, 1])
    left.button("See when to roll", on_click=go_to, args=("When",), type="primary",
                icon=":material/local_taxi:", width="stretch")
    right.button("See the recommendations", on_click=go_to, args=("Recommendations",),
                 icon=":material/checklist:", width="stretch")
    brand.brief()


# The app opens on the cover, then the four screens of data in design.md's
# order; our recommendations come last, after the evidence.
SCREENS = {"The brief": cover, "When": when, "Where": where, "Seasons": seasons,
           "Revenue": money, "Recommendations": takeaways}

db.get_engine()  # a connection problem shows at once, even on the cover
st.sidebar.image(str(brand.LOGO), width=80)
chosen_screen = st.sidebar.radio("Screens", list(SCREENS), key="screen", width="stretch")
SCREENS[chosen_screen]()
# Recommendations sits at the foot of the sidebar, below any filters: the data
# comes first. (The Screens list keeps it as its hidden last choice.)
st.sidebar.button("Our recommendations", key="to_recommendations", on_click=go_to,
                  args=("Recommendations",), icon=":material/checklist:",
                  type="primary" if chosen_screen == "Recommendations" else "secondary")
