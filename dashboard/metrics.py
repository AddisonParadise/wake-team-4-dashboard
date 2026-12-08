"""The data layer: one function for each figure the dashboard shows.

Each function takes the database engine and returns a small DataFrame. The
heavy work (joining, filtering, adding up) happens in SQL on the server, so
only the finished numbers travel to the app. Queries on the course server
stop after 30 seconds; aggregating in SQL keeps them well under that.

The screens in streamlit_app.py call these functions; the tests in tests/
call the same functions and check their answers against the database.

Add one function here for each figure your spec defines.
"""

import pandas as pd
import sqlalchemy
from sqlalchemy import text


def read_sql(engine: sqlalchemy.Engine, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run one read-only query and hand back the rows.

    Values from filters go in `params` (written `:name` in the SQL), never
    pasted into the SQL text.
    """
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def about(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """What this database is, in one row. Every course database has it."""
    return read_sql(engine, "SELECT display_name, description, granularity FROM meta.about")


# --- Screen 1: when (Issue #5) -------------------------------------------------
#
# Shared rules from spec.md, reused by every later metric: a valid trip, the
# period (start and end dates, inclusive), and the trip-type filter
# ("All trips", "Airport", "Within Manhattan", "Outer boroughs").

DEFAULT_START = "2025-10-01"
DEFAULT_END = "2026-09-30"
TRIP_TYPES = ("All trips", "Airport", "Within Manhattan", "Outer boroughs")


def avg_trips_per_slot(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 1: average valid trips started in each day-and-hour slot.

    Valid trips started in the slot divided by the number of calendar dates in
    the period with that day of week. One row per slot (168 rows), columns:
    dow (1 = Monday ... 7 = Sunday), day (full name, e.g. "Thursday"),
    hour (0-23), avg_trips (unrounded).
    """
    raise NotImplementedError("Issue #5")


def busiest_quietest_slots(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 2: metric 1 ranked, the 10 busiest and the 10 quietest slots.

    20 rows, columns: list ("Busiest" or "Quietest"), rank (1-10, 1 = most
    extreme), dow, day, hour, avg_trips.
    """
    raise NotImplementedError("Issue #5")
