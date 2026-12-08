"""On-screen acceptance tests: open the real app the way a viewer does and
check what each screen shows.

The numbers behind each screen already reconcile in test_metrics.py; these
tests prove the screen puts the right ones in front of the reader. Tables
hold numbers (shares as fractions, 0.491) or text already written the house
way ("$5,594,540"); either reads the same here.
"""

import base64
import json
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "streamlit_app.py"
SECRETS = ROOT / ".streamlit" / "secrets.toml"


# --- Opening a screen ----------------------------------------------------------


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
