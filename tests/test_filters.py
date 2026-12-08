"""Filter tests: change a control as a reader does and check what moves.

Issue #22: the Day type and Time band dropdowns on screen 2 (Where). They sit
at the top of the question 5 section (design.md) and change that table only
(spec.md, AC-9). The table is checked against an independent count of the trip
table (band_pickup_counts in test_metrics.py, which never calls
dashboard/metrics.py).
"""

import json
import math
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from test_metrics import (TRIP_TYPE_RULES, area_counts, band_pickup_counts, day_type_dates,
                          independent_slots_by_type, independent_speeds, zone_counts)
from test_screens import (APP, bars, biggest, count_trips, grid, has_headline, headlines,
                          heat_maps, number, numbers, open_screen, open_where, screen3,
                          slot_name, table, table_with, traces)

Q5_COLUMNS = ["Zone", "Borough", "Trips per day"]
ROUTE_COLUMNS = ["From", "To", "Trips", "Share"]


@pytest.fixture
def where_app(engine):
    """A fresh run of the app on the Where screen; each test may change its filters."""
    from streamlit.runtime.secrets import secrets_singleton

    secrets_singleton._reset()
    running = AppTest.from_file(str(APP), default_timeout=120).run()
    for switch in running.sidebar.radio:
        if switch.label == "Screens" and "Where" in switch.options:
            switch.set_value("Where").run()
    return open_where(running)


def dropdown(at, label: str):
    found = [s for s in at.selectbox if s.label == label]
    assert found, f"Screen 2 has no {label} dropdown yet"
    return found[0]


def everything_but_question5(at) -> dict:
    """Every other figure on screen 2: tiles, question 4 bars, map, routes, headlines."""
    def is_q5(words: str) -> bool:
        return words.startswith(("Weekdays", "Weekends")) or "top 10 pickup zones" in words

    return {
        "tiles": [(m.label, m.value) for m in at.metric],
        "q4 bars": json.dumps(traces(at, "bar"), sort_keys=True),
        "map": json.dumps(traces(at, "choroplethmap"), sort_keys=True),
        "q6 routes": table(at, ROUTE_COLUMNS).to_dict("list"),
        "headlines": [h for h in headlines(at) if not is_q5(h)],
        "captions": [c.value for c in at.caption if not is_q5(c.value)],
    }


def check_question5(at, engine, day_type: str, band: str) -> None:
    """The table shows the ten busiest pickup zones for this day type and band."""
    rows = table(at, Q5_COLUMNS)
    counts = band_pickup_counts(engine, day_type, band)
    n_dates = day_type_dates(day_type)
    top10 = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]

    zone_ids = [int(label.rsplit("(", 1)[1].rstrip(")")) for label in rows["Zone"]]
    assert zone_ids == [zone for zone, _ in top10]
    assert [round(float(v), 1) for v in rows["Trips per day"]] == [
        round(trips / n_dates, 1) for _, trips in top10]
    assert has_headline(at, f"{day_type}s {band}")


def test_ac9_only_question5_table_changes(where_app, engine):
    at = where_app
    day_type, time_band = dropdown(at, "Day type"), dropdown(at, "Time band")

    # spec.md screen 2: the choices, and the defaults the screen opens on.
    assert list(day_type.options) == ["Weekday", "Weekend"]
    assert list(time_band.options) == ["6-10am", "10am-4pm", "4-8pm", "8pm-6am"]
    assert (day_type.value, time_band.value) == ("Weekday", "4-8pm")
    check_question5(at, engine, "Weekday", "4-8pm")
    before = everything_but_question5(at)
    opening_table = table(at, Q5_COLUMNS)

    # Change Time band alone: the table follows it, nothing else moves.
    dropdown(at, "Time band").set_value("6-10am").run()
    open_where(at)
    check_question5(at, engine, "Weekday", "6-10am")
    assert not table(at, Q5_COLUMNS).equals(opening_table)
    assert everything_but_question5(at) == before

    # Then Day type: the table follows it too, nothing else moves.
    dropdown(at, "Day type").set_value("Weekend").run()
    open_where(at)
    check_question5(at, engine, "Weekend", "6-10am")
    assert everything_but_question5(at) == before


# --- Issue #23: the Map shows switch on screen 2 -------------------------------
#
# design.md draws Map shows as a radio, (o) Pickups ( ) Drop-offs, beside the
# map; spec.md screen 2 says it changes the map only (AC-20). The map is checked
# against area_counts in test_metrics.py, an independent per-zone count of the
# trip table that never calls dashboard/metrics.py.

def map_switch(at):
    found = [r for r in at.radio if r.label == "Map shows"]
    assert found, "Screen 2 has no Map shows switch yet"
    return found[0]


def map_areas(at) -> tuple[list[int], list[float], dict[int, int]]:
    """The one map on screen: its areas, their shading, and each area's hover count."""
    maps = traces(at, "choroplethmap")
    assert len(maps) == 1
    zones = [int(z) for z in numbers(maps[0]["locations"])]
    shade = numbers(maps[0]["z"])
    trips = {z: int(row[1]) for z, row in zip(zones, maps[0]["customdata"])}
    return zones, shade, trips


def everything_but_the_map(at) -> dict:
    """Every other figure on screen 2: tiles, question 4 bars, question 5 table,
    routes, and every headline and note except the map's own."""
    def is_map(words: str) -> bool:
        return " has the most " in words or words.startswith("Trips by taxi zone")

    return {
        "tiles": [(m.label, m.value) for m in at.metric],
        "q4 bars": json.dumps(traces(at, "bar"), sort_keys=True),
        "q5 table": table(at, Q5_COLUMNS).to_dict("list"),
        "q6 routes": table(at, ROUTE_COLUMNS).to_dict("list"),
        "headlines": [h for h in headlines(at) if not is_map(h)],
        "captions": [c.value for c in at.caption if not is_map(c.value)],
    }


def test_ac20_map_switch_to_dropoffs(where_app, engine):
    at = where_app
    switch = map_switch(at)

    # spec.md screen 2: the two choices, and Pickups as the opening choice.
    assert list(switch.options) == ["Pickups", "Drop-offs"]
    assert switch.value == "Pickups"
    before = everything_but_the_map(at)

    map_switch(at).set_value("Drop-offs").run()
    open_where(at)
    zones, shade, trips = map_areas(at)

    # AC-20: the map totals 502,568 drop-offs, zone 75 is darkest, Corona 1,870.
    assert len(zones) == 260
    assert sum(trips.values()) == 502_568
    assert zones[shade.index(max(shade))] == 75
    assert shade.count(max(shade)) == 1
    assert trips[75] == 30_067
    assert trips[56] == 1_870  # Corona, zones 56 and 57 together
    assert not set(zones) & {57, 104, 105, 264, 265}
    assert has_headline(at, "East Harlem South has the most drop-offs", "30,067")

    # Reconciliation: every area equals an independent drop-off count.
    assert trips == area_counts(engine, "dropoff_zone_id")

    # AC-20: no other figure on screen 2 changes.
    assert everything_but_the_map(at) == before


# --- Issue #20: the Date range picker on screens 1, 2 and 4 -----------------------
#
# spec.md screens: screens 1, 2 and 4 have a Date range filter (default
# 1 Oct 2025 - 30 Sep 2026) that cannot go outside 1 Jan 2023 - 30 Sep 2026;
# screen 3 has no filters. design.md draws the picker in the sidebar.


DATA_FIRST, DATA_LAST = date(2023, 1, 1), date(2026, 9, 30)
YEAR_2024 = (date(2024, 1, 1), date(2024, 12, 31))


def date_picker(at):
    found = [d for d in at.sidebar.date_input if d.label == "Date range"]
    assert found, "The sidebar has no Date range picker yet"
    return found[0]


def as_date(proto_value: str) -> date:
    """A date as Streamlit stores a picker's limits ("2023/01/01")."""
    return date.fromisoformat(proto_value[:10].replace("/", "-"))


def go_to(at, screen: str):
    for radio in at.sidebar.radio:
        if radio.label == "Screens":
            radio.set_value(screen).run()
    assert not at.exception, at.exception
    return at


def seasons_figures(at) -> dict:
    """Everything screen 3 shows: tiles, charts, tables, headlines and notes."""
    return {
        "tiles": [(m.label, m.value, m.delta) for m in at.metric],
        "charts": [c.proto.spec for c in at.get("plotly_chart")],
        "tables": [d.value.to_dict("list") for d in at.dataframe],
        "headlines": [s.value for s in at.subheader],
        "notes": [c.value for c in at.caption],
    }


def test_ac3_date_picker_limits():
    at = open_screen("When")
    picker = date_picker(at)

    # AC-3: no date before 1 Jan 2023 or after 30 Sep 2026 can be picked.
    assert picker.proto.is_range
    assert as_date(picker.proto.min) == DATA_FIRST
    assert as_date(picker.proto.max) == DATA_LAST
    # spec.md screen 1: opens on the latest 12 months.
    assert tuple(picker.value) == (date(2025, 10, 1), date(2026, 9, 30))


def test_ac12_screen3_ignores_filters():
    """AC-12, date range half (the Trip type half is test_ac12_screen3_ignores_trip_type)."""
    untouched = seasons_figures(screen3())

    at = open_screen("When")
    for screen in ("When", "Where", "Money"):
        go_to(at, screen)
        date_picker(at).set_value(YEAR_2024).run()
        assert not at.exception, at.exception

        go_to(at, "Seasons")
        # Screen 3 has no filters of its own ...
        assert not at.date_input, "Screen 3 shows a date picker"
        assert not at.sidebar.selectbox, "Screen 3 shows a filter dropdown"
        # ... and the range chosen on screen 1, 2 or 4 does not move any figure.
        assert seasons_figures(at) == untouched, f"Seasons changed after a range on {screen}"


def test_ac15_2024_range_on_screen4(engine):
    at = open_screen("Money")
    date_picker(at).set_value(YEAR_2024).run()
    assert not at.exception, at.exception

    rows = table_with(at, "Trip type", "Trips")
    on_screen = {row["Trip type"]: int(number(row["Trips"])) for _, row in rows.iterrows()}

    # AC-15: the 2024 trip counts by type.
    assert on_screen == {"Airport": 26_268, "Outer boroughs": 249_299,
                         "Within Manhattan": 355_410}
    # Reconciliation: each equals an independent count of the trip table for 2024.
    period = {"start": YEAR_2024[0], "end": YEAR_2024[1]}
    for trip_type, extra in TRIP_TYPE_RULES.items():
        assert on_screen[trip_type] == count_trips(engine, f"TRUE {extra}", period), trip_type


def test_date_range_changes_only_its_own_screen():
    """spec.md: "Changing a filter changes only the screen it sits on." A range
    picked on one screen leaves the other screens on the default 12 months.
    Added after Dane Stewart's review of #48, with Addison Paradise's approval."""
    default = (date(2025, 10, 1), date(2026, 9, 30))
    at = open_screen("When")
    date_picker(at).set_value(YEAR_2024).run()
    assert tuple(date_picker(at).value) == YEAR_2024

    for screen in ("Where", "Money"):
        go_to(at, screen)
        assert tuple(date_picker(at).value) == default, f"{screen} took When's range"
        assert any("1 Oct 2025 - 30 Sep 2026" in c.value for c in at.caption), screen
        assert not any("1 Jan 2024" in c.value for c in at.caption), screen


# --- Issue #21: the Trip type dropdown on screens 1 and 2 ------------------------
#
# spec.md screens: screens 1 and 2 have a Trip type filter (All trips, Airport,
# Within Manhattan, Outer boroughs; default All trips); screens 3 and 4 do not.
# design.md draws it in the sidebar under Date range. Figures are checked against
# independent counts in test_metrics.py that write the trip-type rule out
# themselves (TRIP_TYPE_RULES) and never call dashboard/metrics.py.

TRIP_TYPES = ["All trips", "Airport", "Within Manhattan", "Outer boroughs"]


def trip_type(at):
    found = [s for s in at.sidebar.selectbox if s.label == "Trip type"]
    assert found, "The sidebar has no Trip type dropdown yet"
    return found[0]


def choose_trip_type(at, choice: str):
    picker = trip_type(at)
    assert list(picker.options) == TRIP_TYPES
    assert picker.value == "All trips"  # spec.md: the screen opens on All trips
    picker.set_value(choice).run()
    assert not at.exception, at.exception
    return at


def is_blank(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def test_ac2_airport_filter_screen1(engine):
    at = choose_trip_type(open_screen("When"), "Airport")
    on_screen = grid(heat_maps(at)[0])

    # AC-2: Thursday 5pm shows 10.8 and is the busiest slot.
    assert round(on_screen[4, 17], 1) == 10.8
    busiest = max(on_screen.values())
    assert on_screen[4, 17] == busiest
    assert list(on_screen.values()).count(busiest) == 1
    assert has_headline(at, "Thursday 5pm", "10.8")
    assert any("1 Oct 2025 - 30 Sep 2026 | Airport" in c.value for c in at.caption)

    # Reconciliation: every slot equals the independent Airport average (0 if none).
    rows = independent_slots_by_type(engine, "Airport")
    independent = {(int(r.dow), int(r.hour)): float(r.avg_trips) for r in rows.itertuples()}
    for slot, value in on_screen.items():
        assert value == pytest.approx(independent.get(slot, 0.0)), slot_name(slot)


def test_ac22_airport_speed_blank_slot_on_screen(engine):
    at = choose_trip_type(open_screen("When"), "Airport")
    on_screen = grid(heat_maps(at)[1])

    # AC-22: Thursday 5pm shows 16.3 mph.
    assert round(on_screen[4, 17], 1) == 16.3

    # AC-22: the one slot with no airport trips is blank, never 0.
    independent = independent_speeds(engine, TRIP_TYPE_RULES["Airport"])
    empty = [slot for slot in on_screen if slot not in independent]
    assert len(empty) == 1, f"expected one slot with no airport trips, got {empty}"
    assert is_blank(on_screen[empty[0]]), f"{slot_name(empty[0])} shows {on_screen[empty[0]]}"
    assert 0 not in on_screen.values()

    # Reconciliation: every other slot equals the independent miles / hours.
    for slot, mph in independent.items():
        assert on_screen[slot] == pytest.approx(mph), slot_name(slot)


def test_ac7_airport_filter_screen2(where_app, engine):
    at = choose_trip_type(where_app, "Airport")
    open_where(at)
    pickups, dropoffs = (bars(t) for t in traces(at, "bar"))

    # AC-7: the top pickup zone is zone 82, with 5,052 trips.
    label, trips = pickups[0]
    assert "Elmhurst" in label and trips == 5_052
    assert any("1 Oct 2025 - 30 Sep 2026 | Airport" in c.value for c in at.caption)

    # Reconciliation: both sets of ten bars equal independent Airport counts.
    rule = TRIP_TYPE_RULES["Airport"]
    assert [n for _, n in pickups] == biggest(zone_counts(engine, "pickup_zone_id", rule))
    assert [n for _, n in dropoffs] == biggest(zone_counts(engine, "dropoff_zone_id", rule))


def test_ac12_screen3_ignores_trip_type():
    """AC-12, Trip type half: a trip type chosen on screen 1 or 2 leaves screen 3 alone."""
    untouched = seasons_figures(screen3())

    at = open_screen("When")
    for screen in ("When", "Where"):
        go_to(at, screen)
        trip_type(at).set_value("Airport").run()
        assert not at.exception, at.exception

        go_to(at, "Seasons")
        assert not at.sidebar.selectbox, "Screen 3 shows a filter dropdown"
        assert seasons_figures(at) == untouched, f"Seasons changed after Airport on {screen}"


def test_trip_type_changes_only_its_own_screen():
    """spec.md: "Changing a filter changes only the screen it sits on." Airport on
    screen 1 leaves screen 2 on All trips; screen 4 has no Trip type filter."""
    at = choose_trip_type(open_screen("When"), "Airport")

    go_to(at, "Where")
    assert trip_type(at).value == "All trips", "Where took When's trip type"
    assert not any("| Airport" in c.value for c in at.caption)

    go_to(at, "Money")
    assert not [s for s in at.sidebar.selectbox if s.label == "Trip type"]
