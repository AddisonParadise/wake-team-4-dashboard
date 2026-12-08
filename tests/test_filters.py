"""Filter tests: change a control as a reader does and check what moves.

Issue #22: the Day type and Time band dropdowns on screen 2 (Where). They sit
at the top of the question 5 section (design.md) and change that table only
(spec.md, AC-9). The table is checked against an independent count of the trip
table (band_pickup_counts in test_metrics.py, which never calls
dashboard/metrics.py).
"""

import json

import pytest
from streamlit.testing.v1 import AppTest

from test_metrics import band_pickup_counts, day_type_dates
from test_screens import APP, has_headline, headlines, open_where, table, traces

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
