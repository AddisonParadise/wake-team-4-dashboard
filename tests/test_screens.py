"""On-screen tests: open the app as a reader does and check what it shows.

Issue #17, screen 2 (Where), at its default filters: 1 Oct 2025 - 30 Sep 2026,
All trips, Pickups on the map, Weekday and 4-8pm for question 5. Each figure is
also checked against an independent query of the trip table (the counting
helpers in test_metrics.py, which never call dashboard/metrics.py).
"""

import base64
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text
from streamlit.testing.v1 import AppTest

from dashboard.metrics import where_tiles
from test_metrics import END, START, VALID, area_counts, route_counts, zone_counts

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
