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
DAY_NAMES = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday",
             5: "Friday", 6: "Saturday", 7: "Sunday"}

# A valid trip in the period. Needs :start and :end; the end date is inclusive.
VALID_TRIP = """
    t.total_amount > 0
    AND t.dropoff_at - t.pickup_at BETWEEN INTERVAL '1 minute' AND INTERVAL '3 hours'
    AND t.distance_miles <= 300
    AND t.pickup_at >= CAST(:start AS date)
    AND t.pickup_at < CAST(:end AS date) + 1
"""

# Trip type of trip t, given its pickup zone pz and drop-off zone dz.
TRIP_TYPE_CASE = """
    CASE WHEN t.pickup_zone_id IN (1, 132, 138) OR t.dropoff_zone_id IN (1, 132, 138)
              THEN 'Airport'
         WHEN pz.borough = 'Manhattan' AND dz.borough = 'Manhattan'
              THEN 'Within Manhattan'
         ELSE 'Outer boroughs' END
"""


def trip_filter(trip_type: str) -> tuple[str, str]:
    """The joins and WHERE clause for valid trips of one trip type.

    "All trips" applies no trip-type rule (and needs no zone join). Any other
    type keeps only trips with both zones known (not 264 or 265) and of that
    type; the query must then pass :trip_type.
    """
    if trip_type not in TRIP_TYPES:
        raise ValueError(f"Unknown trip type: {trip_type!r}")
    if trip_type == "All trips":
        return "", VALID_TRIP
    joins = """
        JOIN zone pz ON pz.zone_id = t.pickup_zone_id
        JOIN zone dz ON dz.zone_id = t.dropoff_zone_id
    """
    where = f"""{VALID_TRIP}
        AND t.pickup_zone_id NOT IN (264, 265)
        AND t.dropoff_zone_id NOT IN (264, 265)
        AND {TRIP_TYPE_CASE} = :trip_type
    """
    return joins, where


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
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH dates AS (   -- calendar dates in the period, per day of week
            SELECT EXTRACT(ISODOW FROM d)::int AS dow, COUNT(*) AS n_dates
            FROM generate_series(CAST(:start AS date), CAST(:end AS date),
                                 INTERVAL '1 day') AS d
            GROUP BY 1
        ),
        slots AS (        -- all 168 slots, so a slot with no trips shows 0
            SELECT dow, hour
            FROM generate_series(1, 7) AS dow CROSS JOIN generate_series(0, 23) AS hour
        ),
        counts AS (
            SELECT EXTRACT(ISODOW FROM t.pickup_at)::int AS dow,
                   EXTRACT(HOUR FROM t.pickup_at)::int AS hour,
                   COUNT(*) AS trips
            FROM trip t {joins}
            WHERE {where}
            GROUP BY 1, 2
        )
        SELECT s.dow, s.hour,
               COALESCE(c.trips, 0)::float / d.n_dates AS avg_trips
        FROM slots s
        JOIN dates d USING (dow)
        LEFT JOIN counts c USING (dow, hour)
        ORDER BY s.dow, s.hour
    """
    df = read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})
    df.insert(1, "day", df["dow"].map(DAY_NAMES))
    return df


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
    slots = avg_trips_per_slot(engine, start, end, trip_type)

    def ranked_list(name: str, top10: pd.DataFrame) -> pd.DataFrame:
        return top10.assign(list=name, rank=range(1, 11))[
            ["list", "rank", "dow", "day", "hour", "avg_trips"]
        ]

    return pd.concat(
        [ranked_list("Busiest", slots.nlargest(10, "avg_trips")),
         ranked_list("Quietest", slots.nsmallest(10, "avg_trips"))],
        ignore_index=True,
    )


# --- Screen 2: where (Issue #8) ------------------------------------------------


def top_zones(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 4: the 10 busiest pickup zones and the 10 busiest drop-off zones.

    Count of valid trips in the period by pickup_zone_id, and separately by
    dropoff_zone_id, grouped by zone ID (never by name). The end being counted
    must be a known zone (not 264 Unknown or 265 Outside of NYC); a trip type
    other than "All trips" also needs both zones known, as trip_filter does.

    20 rows, columns: end ("Pickup" or "Drop-off"), rank (1-10, 1 = most
    trips), zone_id, zone_name, borough, trips. Pickup rows first, each list
    ordered by rank.
    """
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH valid AS (
            SELECT t.pickup_zone_id, t.dropoff_zone_id
            FROM trip t {joins}
            WHERE {where}
        ),
        counts AS (   -- the end being counted must be a known zone
            SELECT 'Pickup' AS "end", pickup_zone_id AS zone_id, COUNT(*) AS trips
            FROM valid WHERE pickup_zone_id NOT IN (264, 265) GROUP BY 2
            UNION ALL
            SELECT 'Drop-off', dropoff_zone_id, COUNT(*)
            FROM valid WHERE dropoff_zone_id NOT IN (264, 265) GROUP BY 2
        ),
        ranked AS (   -- ties broken by zone ID, so the order is stable
            SELECT "end", zone_id, trips,
                   ROW_NUMBER() OVER (PARTITION BY "end"
                                      ORDER BY trips DESC, zone_id) AS rank
            FROM counts
        )
        SELECT r."end", r.rank, r.zone_id, z.zone_name, z.borough, r.trips
        FROM ranked r
        JOIN zone z ON z.zone_id = r.zone_id
        WHERE r.rank <= 10
        ORDER BY r."end" = 'Drop-off', r.rank
    """
    return read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})


# Day types and time bands from spec.md. Days use ISO numbering
# (1 = Monday ... 7 = Sunday); bands are by pickup hour.
DAY_TYPE_DOWS = {"Weekday": (1, 2, 3, 4, 5), "Weekend": (6, 7)}
TIME_BAND_HOURS = {
    "6-10am": (6, 7, 8, 9),
    "10am-4pm": (10, 11, 12, 13, 14, 15),
    "4-8pm": (16, 17, 18, 19),
    "8pm-6am": (20, 21, 22, 23, 0, 1, 2, 3, 4, 5),
}


def top_pickup_zones_by_band(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
    day_type: str = "Weekday",
    time_band: str = "4-8pm",
) -> pd.DataFrame:
    """Metric 5: the 10 busiest pickup zones for one day type and time band.

    Valid trips in the period whose pickup falls on the chosen day type
    ("Weekday" = Monday to Friday, "Weekend" = Saturday and Sunday) and in the
    chosen time band by pickup hour ("6-10am" = hours 6-9, "10am-4pm" = 10-15,
    "4-8pm" = 16-19, "8pm-6am" = 20-23 and 0-5), counted by pickup_zone_id
    (grouped by zone ID, never by name). The pickup zone must be known (not
    264 Unknown or 265 Outside of NYC); a trip type other than "All trips"
    also needs both zones known, as trip_filter does. Average trips per day =
    that count / the number of dates of that day type in the period.

    10 rows, columns: rank (1-10, 1 = most trips, ties broken by zone ID),
    zone_id, zone_name, borough, trips, avg_trips. Ordered by rank.
    """
    if day_type not in DAY_TYPE_DOWS:
        raise ValueError(f"Unknown day type: {day_type!r}")
    if time_band not in TIME_BAND_HOURS:
        raise ValueError(f"Unknown time band: {time_band!r}")
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH n_dates AS (   -- dates of the chosen day type in the period
            SELECT COUNT(*) AS n
            FROM generate_series(CAST(:start AS date), CAST(:end AS date),
                                 INTERVAL '1 day') AS d
            WHERE EXTRACT(ISODOW FROM d)::int = ANY(:dows)
        ),
        counts AS (         -- the pickup zone must be known
            SELECT t.pickup_zone_id AS zone_id, COUNT(*) AS trips
            FROM trip t {joins}
            WHERE {where}
              AND t.pickup_zone_id NOT IN (264, 265)
              AND EXTRACT(ISODOW FROM t.pickup_at)::int = ANY(:dows)
              AND EXTRACT(HOUR FROM t.pickup_at)::int = ANY(:hours)
            GROUP BY 1
        ),
        ranked AS (         -- ties broken by zone ID, so the order is stable
            SELECT zone_id, trips,
                   ROW_NUMBER() OVER (ORDER BY trips DESC, zone_id) AS rank
            FROM counts
        )
        SELECT r.rank, r.zone_id, z.zone_name, z.borough, r.trips,
               r.trips::float / n.n AS avg_trips
        FROM ranked r
        JOIN zone z ON z.zone_id = r.zone_id
        CROSS JOIN n_dates n
        WHERE r.rank <= 10
        ORDER BY r.rank
    """
    return read_sql(engine, sql, {
        "start": start, "end": end, "trip_type": trip_type,
        "dows": list(DAY_TYPE_DOWS[day_type]),
        "hours": list(TIME_BAND_HOURS[time_band]),
    })
