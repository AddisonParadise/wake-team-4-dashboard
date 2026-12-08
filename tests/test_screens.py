"""On-screen tests: open the app as a reader does and check what it shows.

Issue #17, screen 2 (Where), and Issue #19, screen 4 (Money),, at its default filters: 1 Oct 2025 - 30 Sep 2026,
All trips, Pickups on the map, Weekday and 4-8pm for question 5. Each figure is
also checked against an independent query of the trip table (the counting
helpers in test_metrics.py, which never call dashboard/metrics.py).
"""

import base64
import json
import tomllib
from datetime import date
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text
from streamlit.testing.v1 import AppTest

from conftest import scalar
from dashboard.metrics import seasons_tiles, when_tiles, where_tiles
from test_metrics import (
    END,
    START,
    VALID,
    area_counts,
    holidays_in_data,
    independent_day_type_hours,
    independent_slots,
    independent_slots_by_type,
    independent_speeds,
    TRIP_TYPE_RULES,
    route_counts,
    zone_counts,
)

APP = Path(__file__).resolve().parent.parent / "streamlit_app.py"
YEAR_EARLIER = {"start": date(2024, 10, 1), "end": date(2025, 9, 30)}


# --- Reading the screen --------------------------------------------------------

@pytest.fixture(scope="module")
def app(engine):
    """The running app, switched to Where if it has that screen yet."""
    # Imported here: at the top of the file, pytest's inspection would load the secrets.
    from streamlit.runtime.secrets import secrets_singleton

    # test_db_settings.py runs the app on a placeholder password, which Streamlit
    # remembers; forget it so this run reads the real secrets.toml.
    secrets_singleton._reset()
    running = AppTest.from_file(str(APP), default_timeout=120).run()
    for switch in running.sidebar.radio:
        if switch.label == "Screens" and "Where" in switch.options:
            switch.set_value("Where").run()
    return running


def open_where(app):
    """Fail unless the reader is looking at the Where screen, with no error on it."""
    assert not app.exception, app.exception[0].value
    assert not app.error, app.error[0].value
    switches = [r for r in app.sidebar.radio if r.label == "Screens"]
    assert switches, "The sidebar has no Screens switch yet"
    assert switches[0].value == "Where", "There is no Where screen yet"
    return app


def numbers(values) -> list:
    """A chart's values as a list (Plotly may pack numbers as base64)."""
    if isinstance(values, dict):
        return np.frombuffer(base64.b64decode(values["bdata"]), values["dtype"]).tolist()
    return list(values)


def traces(app, kind: str) -> list[dict]:
    """Every chart trace of one kind on the screen, in page order."""
    figures = [json.loads(c.proto.spec) for c in app.get("plotly_chart")]
    return [t for f in figures for t in f["data"] if t["type"] == kind]


def bars(trace: dict) -> list[tuple[str, int]]:
    """A ranked bar chart as [(label, trips)], largest first."""
    pairs = zip(trace["y"], numbers(trace["x"]))
    return sorted(((str(y), int(x)) for y, x in pairs), key=lambda p: -p[1])


def table(app, columns: list[str]) -> pd.DataFrame:
    """The table on the screen with these column headings."""
    found = [d.value for d in app.dataframe if list(d.value.columns) == columns]
    assert len(found) == 1, f"Expected one table with columns {columns}"
    return found[0].reset_index(drop=True)


def headlines(app) -> list[str]:
    return [s.value for s in app.subheader]


def has_headline(app, *parts: str) -> bool:
    """One section headline carries every one of these parts."""
    return any(all(p in h for p in parts) for h in headlines(app))


# --- Independent answers -------------------------------------------------------

def count_trips(engine, where: str, period: dict) -> int:
    with engine.connect() as conn:
        return conn.execute(
            text(f"SELECT COUNT(*) FROM trip WHERE {VALID} AND {where}"), period
        ).scalar_one()


def weekday_4_8pm_pickups(engine) -> dict[int, float]:
    """Average weekday 4-8pm trips per day by pickup zone; weekdays counted in Python."""
    weekdays = sum(d.weekday() < 5 for d in pd.date_range(START, END))
    counts = zone_counts(
        engine, "pickup_zone_id",
        "AND TO_CHAR(pickup_at, 'ID') IN ('1','2','3','4','5') "
        "AND CAST(pickup_at AS time) >= '16:00' AND CAST(pickup_at AS time) < '20:00'",
    )
    return {zone: trips / weekdays for zone, trips in counts.items()}


def biggest(counts: dict, n: int = 10) -> list:
    return sorted(counts.values(), reverse=True)[:n]


# --- Issue #17: screen 2, Where ------------------------------------------------

def test_screen2_ac6_top_zones(app, engine):
    """Question 4: two sets of ten bars, led by zones 74 and 75, no unknown zones."""
    open_where(app)
    charts = traces(app, "bar")
    assert len(charts) == 2
    pickups, dropoffs = bars(charts[0]), bars(charts[1])

    # spec question 4: each zone is shown with its name and borough.
    label, trips = pickups[0]
    assert "East Harlem North" in label and "Manhattan" in label
    assert trips == 134_715
    label, trips = dropoffs[0]
    assert "East Harlem South" in label and "Manhattan" in label
    assert trips == 30_067
    assert has_headline(app, "East Harlem North", "134,715", "30,067")

    # Ten bars each, equal to the ten largest known-zone counts, so 264 and 265 are out.
    assert [n for _, n in pickups] == biggest(zone_counts(engine, "pickup_zone_id"))
    assert [n for _, n in dropoffs] == biggest(zone_counts(engine, "dropoff_zone_id"))
    for label, _ in pickups + dropoffs:
        assert not any(name in label for name in ("Unknown", "N/A", "Outside of NYC"))


def test_screen2_ac8_weekday_4_8pm_pickups(app, engine):
    """Question 5: the table opens on weekdays 4-8pm, zone 74 (84.8) then 75 (83.7)."""
    open_where(app)
    rows = table(app, ["Zone", "Borough", "Trips per day"])
    assert len(rows) == 10
    assert rows["Zone"][0] == "East Harlem North (74)"
    assert rows["Zone"][1] == "East Harlem South (75)"
    assert list(rows["Borough"][:2]) == ["Manhattan", "Manhattan"]
    assert [round(float(v), 1) for v in rows["Trips per day"][:2]] == [84.8, 83.7]
    assert has_headline(app, "Weekdays 4-8pm", "East Harlem North", "84.8")

    independent = biggest(weekday_4_8pm_pickups(engine))
    assert [round(float(v), 1) for v in rows["Trips per day"]] == [
        round(v, 1) for v in independent]


def test_screen2_ac10_top_routes(app, engine):
    """Question 6: the route table is headed by 74 to 75, 21,312 trips, 4.2%."""
    open_where(app)
    rows = table(app, ["From", "To", "Trips", "Share"])
    assert len(rows) == 10
    assert "East Harlem North" in rows["From"][0]
    assert "East Harlem South" in rows["To"][0]
    assert int(rows["Trips"][0]) == 21_312
    assert round(float(rows["Share"][0]), 1) == 4.2  # percentage points

    # design.md: the headline and caption name what the share is out of.
    assert has_headline(app, "21,312", "4.2% of all trips with both zones known")
    assert any("share of all trips with both zones known" in c.value for c in app.caption)

    routes = route_counts(engine)
    assert [int(n) for n in rows["Trips"]] == biggest(routes)
    for trips, share in zip(rows["Trips"], rows["Share"]):
        assert round(float(share), 1) == round(100 * int(trips) / sum(routes.values()), 1)


def test_screen2_ac19_pickup_map(app, engine):
    """Question 13: 260 shaded areas, 506,609 pickups, zone 74 the darkest."""
    open_where(app)
    maps = traces(app, "choroplethmap")
    assert len(maps) == 1
    zones = [int(z) for z in numbers(maps[0]["locations"])]
    shade = numbers(maps[0]["z"])
    trips = {z: int(row[1]) for z, row in zip(zones, maps[0]["customdata"])}  # hover count

    assert len(zones) == len(trips) == 260
    assert sum(trips.values()) == 506_609
    assert zones[shade.index(max(shade))] == 74
    assert shade.count(max(shade)) == 1
    assert trips[74] == 134_715
    assert trips[56] == 611  # Corona, zones 56 and 57 together
    assert not set(zones) & {57, 264, 265}
    assert has_headline(app, "East Harlem North has the most pickups", "134,715")

    assert trips == area_counts(engine, "pickup_zone_id")


# --- The opening sentence and tiles design.md draws on screen 2 ------------------

# The trips behind each tile, counted straight from the trip table.
TILE_RULES = {
    "Top pickup zone": "pickup_zone_id = 74",
    "Top drop-off zone": "dropoff_zone_id = 75",
    "Top route": "pickup_zone_id = 74 AND dropoff_zone_id = 75",
}


def test_where_tiles_reconcile(engine):
    """Each tile's trips, now and a year earlier, equal a direct count."""
    tiles = where_tiles(engine, START, END, "All trips").set_index("tile")
    assert list(tiles.index) == list(TILE_RULES)
    for tile, rule in TILE_RULES.items():
        assert tiles.loc[tile, "trips"] == count_trips(
            engine, rule, {"start": START, "end": END})
        assert tiles.loc[tile, "trips_year_earlier"] == count_trips(
            engine, rule, YEAR_EARLIER)


def test_where_tiles_have_no_comparison_before_the_data_starts(engine):
    """The data starts 1 Jan 2023, so a 2023 period has no year earlier to show."""
    tiles = where_tiles(engine, date(2023, 1, 1), date(2023, 12, 31), "All trips")
    assert len(tiles) == 3
    assert tiles["trips_year_earlier"].isna().all()


def test_screen2_opening_sentence_and_tiles(app, engine):
    """The screen opens with zone 74's share of pickups and three tiles vs a year earlier."""
    open_where(app)
    pickups = zone_counts(engine, "pickup_zone_id")
    share = 100 * pickups[74] / sum(pickups.values())
    assert "East Harlem North" in app.header[0].value
    assert f"{share:.1f}%" in app.header[0].value

    assert len(app.metric) == 3
    for shown, (tile, rule) in zip(app.metric, TILE_RULES.items()):
        now = count_trips(engine, rule, {"start": START, "end": END})
        before = count_trips(engine, rule, YEAR_EARLIER)
        assert shown.label.startswith(tile)
        assert shown.value == f"{now:,}"
        assert shown.delta == f"{now - before:+,} vs a year earlier"


# --- Dane's review of #39: no-trips notes and the top route's short label ---------

def where_over(monkeypatch, start: date, end: date):
    """The Where screen opened on another period."""
    monkeypatch.setattr("dashboard.metrics.DEFAULT_START", start)
    monkeypatch.setattr("dashboard.metrics.DEFAULT_END", end)
    running = AppTest.from_file(str(APP), default_timeout=120).run()
    for switch in running.sidebar.radio:
        if switch.label == "Screens":
            switch.set_value("Where").run()
    return open_where(running)


def test_screen2_no_trips_shows_notes(app, monkeypatch):
    """Before the data starts there are no trips: a note per section, no error or chart."""
    empty = where_over(monkeypatch, date(2022, 1, 1), date(2022, 1, 31))
    assert len(empty.info) == 5
    assert all("No data" in note.value for note in empty.info)
    assert not empty.metric and not empty.dataframe and not empty.get("plotly_chart")


def test_screen2_one_empty_section_leaves_the_rest(app, monkeypatch):
    """One Saturday has no weekday trips: only question 5's table becomes a note."""
    saturday = where_over(monkeypatch, date(2026, 9, 26), date(2026, 9, 26))
    assert len(saturday.info) == 1
    assert len(saturday.metric) == 3
    table(saturday, ["From", "To", "Trips", "Share"])
    assert len(saturday.get("plotly_chart")) == 3


def test_screen2_top_route_tile_uses_zone_numbers(app):
    """design.md writes the route as "74 to 75", so the label fits its tile."""
    open_where(app)
    assert app.metric[2].label == "Top route: 74 to 75"


# ============ Issue #19: screen 4, Money ============

# --- Opening a screen ----------------------------------------------------------


ROOT = APP.parent
SECRETS = ROOT / ".streamlit" / "secrets.toml"


def open_screen(name: str):
    """Run the app at its defaults and choose `name` under Screens in the sidebar.

    Streamlit is imported here, not at the top of the file: imported while
    tests are collected, it fixes where it looks for secrets.toml too early
    for test_db_settings.py, which runs the app from an empty folder.
    """
    import streamlit as st
    from streamlit.runtime.secrets import secrets_singleton
    from streamlit.testing.v1 import AppTest

    if not SECRETS.is_file():
        pytest.skip("No .streamlit/secrets.toml yet: copy secrets.toml.example and fill it in")
    # Start from nothing remembered: an earlier test (test_db_settings.py) runs
    # the app on a dummy secrets file, and Streamlit keeps both those secrets
    # and the connection it built from them for the rest of the test run.
    secrets_singleton._reset()
    st.cache_resource.clear()
    st.cache_data.clear()
    at = AppTest.from_file(str(APP), default_timeout=180)
    at.secrets.update(tomllib.loads(SECRETS.read_text(encoding="utf-8")))
    at.run()
    assert not at.exception, at.exception
    for radio in at.sidebar.radio:
        if name in radio.options:
            radio.set_value(name).run()
            assert not at.exception, at.exception
            return at
    raise AssertionError(f"No {name!r} choice under Screens in the sidebar: the screen is not built yet")


# --- Reading what is on screen -------------------------------------------------


def number(value) -> float:
    """A cell as a number, whether it holds 5594540 or "$5,594,540"."""
    if isinstance(value, str):
        return float(value.replace("$", "").replace(",", "").replace("%", ""))
    return float(value)


def shown(value, kind: str) -> str:
    """A cell as the reader sees it, written the house way."""
    from dashboard.charts import fmt

    return value if isinstance(value, str) else fmt(value, kind)


def table_with(at, *columns: str) -> pd.DataFrame:
    """The one table on screen that has all of these column labels."""
    found = [df.value for df in at.dataframe if set(columns) <= set(df.value.columns)]
    assert len(found) == 1, f"expected one table with columns {columns}, found {len(found)}"
    return found[0].reset_index(drop=True)


def _array(values) -> list:
    """A Plotly array, plain or packed as typed binary ({"dtype", "bdata"})."""
    if isinstance(values, dict) and "bdata" in values:
        return np.frombuffer(base64.b64decode(values["bdata"]), dtype=values["dtype"]).tolist()
    return list(values)


def bar_charts(at) -> list[dict]:
    """Every horizontal bar chart on screen, as {label: value}."""
    charts = []
    for element in at.get("plotly_chart"):
        for trace in json.loads(element.proto.spec)["data"]:
            if trace.get("type") == "bar" and trace.get("orientation") == "h":
                charts.append(dict(zip(_array(trace["y"]), _array(trace["x"]))))
    return charts


def has_bar_chart(at, expected: dict, decimals: int) -> bool:
    return any(
        {label: round(float(v), decimals) for label, v in chart.items()} == expected
        for chart in bar_charts(at)
    )


# --- Screen 4: Money by trip type (Issue #19) ----------------------------------


@pytest.fixture(scope="module")
def screen4():
    return open_screen("Money")


def test_screen4_ac14(screen4):
    """AC-14: 12 months -> the three trip types total 502,155 trips, and the
    table shows each type's trips, revenue and share of revenue."""
    table = table_with(screen4, "Trip type", "Trips", "Revenue", "Share")
    assert len(table) == 3
    assert sum(number(t) for t in table["Trips"]) == 502_155
    rows = {row["Trip type"]: row for _, row in table.iterrows()}
    expected = {
        "Outer boroughs":   ("208,921", "$5,594,540", "49.1%"),
        "Within Manhattan": ("275,352", "$5,026,516", "44.2%"),
        "Airport":          ("17,882",  "$762,420",   "6.7%"),
    }
    for trip_type, (trips, revenue, share) in expected.items():
        row = rows[trip_type]
        assert (shown(row["Trips"], "count"), shown(row["Revenue"], "money"),
                shown(row["Share"], "percent")) == (trips, revenue, share), trip_type


def test_screen4_ac16(screen4):
    """AC-16: 12 months -> revenue per trip and per trip hour, in cents, for
    each trip type, each as its own set of ranked bars."""
    per_trip_hour = {"Airport": 119.88, "Within Manhattan": 81.44, "Outer boroughs": 74.11}
    per_trip = {"Airport": 42.64, "Within Manhattan": 18.25, "Outer boroughs": 26.78}
    assert has_bar_chart(screen4, per_trip_hour, 2), "no bars of revenue per trip hour"
    assert has_bar_chart(screen4, per_trip, 2), "no bars of revenue per trip"


def test_screen4_ac17(screen4):
    """AC-17: 12 months -> the revenue-per-hour table has 12 rows (every trip
    type in every time band), and Airport pays most at 6-10am, $134.20."""
    table = table_with(screen4, "Trip type", "Time band", "Revenue per trip hour")
    assert len(table) == 12
    assert set(zip(table["Trip type"], table["Time band"])) == {
        (t, b)
        for t in ("Airport", "Within Manhattan", "Outer boroughs")
        for b in ("6-10am", "10am-4pm", "4-8pm", "8pm-6am")
    }
    airport = table[table["Trip type"] == "Airport"]
    best = airport.loc[airport["Revenue per trip hour"].map(number).idxmax()]
    assert best["Time band"] == "6-10am"
    assert shown(best["Revenue per trip hour"], "cents") == "$134.20"


# ============ Issue #16: screen 1, When ============

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CLOCK = [f"{hour % 12 or 12}{'am' if hour < 12 else 'pm'}" for hour in range(24)]  # 12am ... 11pm


@cache
def screen1():
    """Screen 1 at its defaults. Opened inside each test, so a missing screen fails it."""
    at = open_screen("When")
    assert not at.error, at.error[0].value
    return at


def heat_maps(at) -> list[dict]:
    """The two heat maps in page order: demand (question 1), then speed (question 14)."""
    maps = traces(at, "heatmap")
    assert len(maps) == 2, "expected a demand heat map and a speed heat map"
    return maps


def grid(trace: dict) -> dict[tuple[int, int], float]:
    """A heat map as {(day, hour): value}: day 1 = Monday, hour 0-23, read from its labels."""
    assert [str(y)[:3] for y in trace["y"]] == [day[:3] for day in DAYS]  # Monday at the top
    assert list(trace["x"]) == CLOCK  # 12am at the left
    z = trace["z"]
    values = numbers(z) if isinstance(z, dict) else [v for row in z for v in row]
    slots = [(day, hour) for day in range(1, 8) for hour in range(24)]
    assert len(values) == len(slots) == 168
    return dict(zip(slots, values))


def slot_name(slot: tuple[int, int]) -> str:
    """(4, 17) as "Thursday 5pm"."""
    return f"{DAYS[slot[0] - 1]} {CLOCK[slot[1]]}"


def slot_averages(engine, trip_type: str = "All trips") -> dict[tuple[int, int], float]:
    """Independent average trips per slot, all 168. Every slot has trips at the
    default filters; under a trip type, a slot with no trips counts as 0."""
    if trip_type == "All trips":
        rows = independent_slots(engine)
    else:
        rows = independent_slots_by_type(engine, trip_type)
    found = {(int(r.dow), int(r.hour)): float(r.avg_trips) for r in rows.itertuples()}
    if trip_type == "All trips":
        assert len(found) == 168
    return {(day, hour): found.get((day, hour), 0.0)
            for day in range(1, 8) for hour in range(24)}


def test_screen1_ac1(engine):
    """Question 1: a heat map of all 168 slots; Thursday 5pm shows 132.9."""
    at = screen1()
    on_screen = grid(heat_maps(at)[0])
    assert round(on_screen[4, 17], 1) == 132.9
    assert has_headline(at, "Thursday 5pm", "132.9")
    assert any("1 Oct 2025 - 30 Sep 2026 | All trips" in c.value for c in at.caption)

    for slot, trips in slot_averages(engine).items():
        assert on_screen[slot] == pytest.approx(trips), slot_name(slot)


def test_screen1_ac4(engine):
    """Question 2: ten busiest slots, led by Thursday 5pm (132.9), and ten quietest,
    led by Tuesday 3am (2.7)."""
    at = screen1()
    busiest = table(at, ["Busiest slots", "Trips per hour"])
    quietest = table(at, ["Quietest slots", "Trips per hour"])
    assert has_headline(at, "Thursday 5pm (132.9)", "Tuesday 3am (2.7)")

    averages = {slot_name(slot): trips for slot, trips in slot_averages(engine).items()}
    ranked = sorted(averages.values())
    for rows, column, first, best in (
        (busiest, "Busiest slots", ("Thursday 5pm", 132.9), ranked[::-1][:10]),
        (quietest, "Quietest slots", ("Tuesday 3am", 2.7), ranked[:10]),
    ):
        names = list(rows[column])
        trips = [round(number(v), 1) for v in rows["Trips per hour"]]
        assert len(names) == len(set(names)) == 10
        assert (names[0], trips[0]) == first
        assert trips == [round(v, 1) for v in best]
        assert trips == [round(averages[name], 1) for name in names]


def test_screen1_ac5(engine):
    """Question 3: weekdays peak at 5pm (122.1) and weekends at 4pm (81.2)."""
    at = screen1()
    lines = {t["name"]: t for t in traces(at, "scatter")}
    assert set(lines) == {"Weekday", "Weekend"}
    independent = independent_day_type_hours(engine)
    for name, peak in (("Weekday", ("5pm", 122.1)), ("Weekend", ("4pm", 81.2))):
        assert list(lines[name]["x"]) == CLOCK
        trips = numbers(lines[name]["y"])
        assert (CLOCK[trips.index(max(trips))], round(max(trips), 1)) == peak
        for hour in range(24):
            assert trips[hour] == pytest.approx(independent[name, hour]), (name, CLOCK[hour])
    assert has_headline(at, "5pm (122.1", "4pm (81.2")

    # design.md labels both peaks on the chart itself.
    figures = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]
    labels = " ".join(
        str(note.get("text", "")) for f in figures if any(t["type"] == "scatter" for t in f["data"])
        for note in f["layout"].get("annotations", []))
    assert "122.1" in labels and "81.2" in labels


def test_screen1_ac21(engine):
    """Question 14: a speed map of all 168 slots, slowest Wednesday 4pm (9.6), fastest
    Wednesday 4am (20.6), Thursday 5pm 9.8; in another color, and darker for slower."""
    at = screen1()
    demand, speed = heat_maps(at)
    on_screen = grid(speed)
    slowest, fastest = min(on_screen, key=on_screen.get), max(on_screen, key=on_screen.get)
    assert (slot_name(slowest), round(on_screen[slowest], 1)) == ("Wednesday 4pm", 9.6)
    assert (slot_name(fastest), round(on_screen[fastest], 1)) == ("Wednesday 4am", 20.6)
    assert round(on_screen[4, 17], 1) == 9.8
    assert has_headline(at, "Wednesday", "4pm", "9.6 miles per hour")
    assert speed.get("reversescale") and not demand.get("reversescale")
    assert speed["colorscale"] != demand["colorscale"]

    independent = independent_speeds(engine)
    assert len(independent) == 168
    for slot, mph in independent.items():
        assert on_screen[slot] == pytest.approx(mph), slot_name(slot)


# --- The opening sentence and tiles design.md draws on screen 1 ------------------


def overall_speed(engine, extra: str = "") -> float:
    """Average speed over the period: all speed trips' miles / hours, not split by slot."""
    sql = f"""SELECT SUM(distance_miles)
                     / (SUM(EXTRACT(EPOCH FROM dropoff_at) - EXTRACT(EPOCH FROM pickup_at)) / 3600)
              FROM trip WHERE {VALID} AND distance_miles > 0 {extra}"""
    return float(scalar(engine, sql, {"start": START, "end": END}))


def expected_when_tiles(engine, trip_type: str = "All trips") -> dict[str, tuple]:
    """Each tile's name, value and comparison, from independent counts."""
    extra = TRIP_TYPE_RULES.get(trip_type, "")
    slots = slot_averages(engine, trip_type)
    hours = independent_day_type_hours(engine, extra)
    hours = {(day_type, h): hours.get((day_type, h), 0.0)
             for day_type in ("Weekday", "Weekend") for h in range(24)}
    speeds = independent_speeds(engine, extra)
    average = sum(slots.values()) / len(slots)
    average_speed = overall_speed(engine, extra)

    def short(slot):
        return f"{DAYS[slot[0] - 1][:3]} {CLOCK[slot[1]]}"

    busiest, quietest = max(slots, key=slots.get), min(slots, key=slots.get)
    slowest = min(speeds, key=speeds.get)
    weekday = max(range(24), key=lambda h: hours["Weekday", h])
    weekend_peak = max(hours["Weekend", h] for h in range(24))
    return {
        "Busiest slot": (short(busiest), slots[busiest], average),
        "Quietest slot": (short(quietest), slots[quietest], average),
        "Weekday peak": (CLOCK[weekday], hours["Weekday", weekday], weekend_peak),
        "Slowest slot": (short(slowest), speeds[slowest], average_speed),
    }


def test_when_tiles_reconcile(engine):
    """Each tile's slot, number and comparison equal the independent counts."""
    tiles = when_tiles(engine, START, END, "All trips").set_index("tile")
    expected = expected_when_tiles(engine)
    assert list(tiles.index) == list(expected)
    for tile, (name, value, compared_with) in expected.items():
        assert tiles.loc[tile, "name"] == name
        assert float(tiles.loc[tile, "value"]) == pytest.approx(value)
        assert float(tiles.loc[tile, "compared_with"]) == pytest.approx(compared_with)


def test_screen1_opening_sentence_and_tiles(engine):
    """The screen opens with the busiest and quietest slots, then four tiles."""
    at = screen1()
    opening = at.header[0].value
    for words in ("Thursday", "5pm", "132.9", "Tuesday", "3am", "2.7"):
        assert words in opening

    versus = {"Busiest slot": "vs avg slot", "Quietest slot": "vs avg slot",
              "Weekday peak": "vs weekend", "Slowest slot": "vs avg speed"}
    expected = expected_when_tiles(engine)
    assert len(at.metric) == 4
    for tile, (label, (name, value, compared_with)) in zip(at.metric, expected.items()):
        assert tile.label == f"{label}: {name}"
        assert tile.value.startswith(f"{value:.1f}")
        unit = " mph" if label == "Slowest slot" else ""
        assert tile.delta == f"{value - compared_with:+.1f}{unit} {versus[label]}"


def test_screen1_no_trips_shows_notes(monkeypatch):
    """Before the data starts there are no trips: notes, and no error, number or chart."""
    monkeypatch.setattr("dashboard.metrics.DEFAULT_START", date(2022, 1, 1))
    monkeypatch.setattr("dashboard.metrics.DEFAULT_END", date(2022, 1, 31))
    empty = open_screen("When")
    assert not empty.error
    assert empty.info and all("No data" in note.value for note in empty.info)
    assert not empty.metric and not empty.dataframe and not empty.get("plotly_chart")


# ============ Issue #18: screen 3, Seasons and holidays ============

YEARS = ["2023", "2024", "2025", "2026"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@cache
def screen3():
    """Screen 3. Opened inside each test, so a missing screen fails it."""
    at = open_screen("Seasons")
    assert not at.error, at.error[0].value
    return at


@cache
def trips_by_date(engine) -> pd.Series:
    """Valid trips on every date in the data, counted straight from the trip table."""
    sql = f"SELECT CAST(pickup_at AS date), COUNT(*) FROM trip WHERE {VALID} GROUP BY 1"
    whole_range = {"start": date(2023, 1, 1), "end": date(2026, 9, 30)}
    with engine.connect() as conn:
        counts = {pd.Timestamp(day): int(n) for day, n in conn.execute(text(sql), whole_range)}
    days = pd.date_range(whole_range["start"], whole_range["end"])
    return pd.Series([counts.get(day, 0) for day in days], index=days)


def month_averages(engine, year: int) -> dict[str, float]:
    """Independent average trips per day for each month of a year ({"Jan": ...})."""
    days = trips_by_date(engine)
    days = days[days.index.year == year]
    return {MONTHS[m - 1]: float(v) for m, v in days.groupby(days.index.month).mean().items()}


def holiday_changes(engine) -> dict[tuple[str, str], float]:
    """Independent % change for each (holiday, year) against that month's same weekdays."""
    days = trips_by_date(engine)
    changes = {}
    for name, day in holidays_in_data():
        day = pd.Timestamp(day)
        others = days[(days.index.year == day.year) & (days.index.month == day.month)
                      & (days.index.dayofweek == day.dayofweek) & (days.index != day)]
        changes[name, str(day.year)] = float((days[day] - others.mean()) / others.mean() * 100)
    return changes


def expected_seasons_tiles(engine) -> dict[str, tuple]:
    """Each tile's name, value and comparison, from independent daily counts."""
    days = trips_by_date(engine)
    averages = month_averages(engine, 2025)
    busiest = max(averages, key=averages.get)
    drops = {h: pct for (h, year), pct in holiday_changes(engine).items() if year == "2025"}
    deepest = min(drops, key=drops.get)
    return {
        "2026 trips per day": ("", days["2026-01-01":"2026-09-30"].mean(),
                               days["2025-01-01":"2025-09-30"].mean()),
        "Busiest month of 2025": (busiest, averages[busiest],
                                  days["2025-01-01":"2025-12-31"].mean()),
        "Biggest holiday drop of 2025": (deepest, drops[deepest], None),
    }


def test_screen3_ac11(engine):
    """Question 7: one line per year, 45 months in all, January 2025 at 1,498 trips a
    day; 2025 stands out and its busiest month is labeled."""
    at = screen3()
    figures = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]
    charts = [f for f in figures if any(t["type"] == "scatter" for t in f["data"])]
    assert len(charts) == 1, "expected one line chart"
    lines = {t["name"]: t for t in charts[0]["data"]}
    assert list(lines) == YEARS

    on_screen = {(year, month): value for year, line in lines.items()
                 for month, value in zip(line["x"], numbers(line["y"]), strict=True)}
    assert len(on_screen) == 45
    assert round(on_screen["2025", "Jan"]) == 1_498
    for year in YEARS:
        independent = month_averages(engine, int(year))
        assert list(lines[year]["x"]) == list(independent)  # Jan first; 2026 stops at Sep
        for month, value in independent.items():
            assert on_screen[year, month] == pytest.approx(value), (year, month)

    colors = {year: line["line"]["color"] for year, line in lines.items()}
    assert colors["2023"] == colors["2024"] == colors["2026"] != colors["2025"]
    labels = " ".join(str(n.get("text", "")) for n in charts[0]["layout"].get("annotations", []))
    assert "May" in labels and "1,701" in labels
    assert has_headline(at, "May", "2025", "1,701")


def test_screen3_ac13(engine):
    """Question 8: all 22 holiday dates in a table of holidays by year; Independence Day
    2025 is -39.7%, Christmas 2025 is -61.6%, and a holiday not yet reached is blank."""
    at = screen3()
    rows = table(at, ["Holiday", *YEARS]).set_index("Holiday")
    assert list(rows.index) == ["New Year's Day", "Memorial Day", "Independence Day",
                                "Labor Day", "Thanksgiving", "Christmas"]
    assert number(rows.loc["Independence Day", "2025"]) == pytest.approx(-39.7, abs=0.051)
    assert number(rows.loc["Christmas", "2025"]) == pytest.approx(-61.6, abs=0.051)

    independent = holiday_changes(engine)
    assert len(independent) == 22
    for holiday in rows.index:
        for year in YEARS:
            cell = rows.loc[holiday, year]
            if (holiday, year) in independent:
                assert number(cell) == pytest.approx(independent[holiday, year], abs=0.051), \
                    (holiday, year)
            else:
                assert pd.isna(cell) or cell == "", (holiday, year)
    assert has_headline(at, "Christmas 2025", "61.6%")


def test_seasons_tiles_reconcile(engine):
    """Each tile's name, number and comparison equal the independent daily counts."""
    tiles = seasons_tiles(engine).set_index("tile")
    expected = expected_seasons_tiles(engine)
    assert list(tiles.index) == list(expected)
    for tile, (name, value, compared_with) in expected.items():
        assert tiles.loc[tile, "name"] == name
        assert float(tiles.loc[tile, "value"]) == pytest.approx(value)
        if compared_with is None:
            assert pd.isna(tiles.loc[tile, "compared_with"])
        else:
            assert float(tiles.loc[tile, "compared_with"]) == pytest.approx(compared_with)


def test_screen3_opening_sentence_and_tiles(engine):
    """The screen opens with 2026 against 2025 and 2025's biggest holiday drop (the
    Design Lead's choice: the drop is 2025's, not all years'), then three tiles."""
    at = screen3()
    expected = expected_seasons_tiles(engine)
    _, this_year, last_year = expected["2026 trips per day"]
    month, busiest, average = expected["Busiest month of 2025"]
    holiday, drop, _ = expected["Biggest holiday drop of 2025"]

    opening = at.header[0].value
    for words in (f"{this_year:,.0f}", f"{abs(this_year / last_year - 1):.1%}",
                  holiday, "2025", f"{abs(drop):.1f}%"):
        assert words in opening

    assert len(at.metric) == 3
    so_far, peak, deepest = at.metric
    assert (so_far.label, so_far.value) == ("2026 trips per day", f"{this_year:,.0f}")
    assert so_far.delta == f"{this_year - last_year:+,.0f} vs same months 2025"
    assert (peak.label, peak.value) == (f"Busiest month of 2025: {month}", f"{busiest:,.0f}")
    assert peak.delta == f"{busiest - average:+,.0f} vs 2025 average"
    assert deepest.label.startswith(f"Biggest holiday drop of 2025: {holiday}")
    assert deepest.value == f"{drop:.1f}%"
    assert "vs same weekday" in f"{deepest.label} {deepest.delta}"
