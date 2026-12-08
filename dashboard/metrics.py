"""The data layer: one function for each figure the dashboard shows.

Each function takes the database engine and returns a small DataFrame. The
heavy work (joining, filtering, adding up) happens in SQL on the server, so
only the finished numbers travel to the app. Queries on the course server
stop after 30 seconds; aggregating in SQL keeps them well under that.

The screens in streamlit_app.py call these functions; the tests in tests/
call the same functions and check their answers against the database.

Add one function here for each figure your spec defines.
"""

import calendar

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


def clock(hour: int) -> str:
    """An hour as the reader says it: 0 is "12am", 17 is "5pm"."""
    return f"{hour % 12 or 12}{'am' if hour < 12 else 'pm'}"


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


# All 168 day-and-hour slots, for LEFT JOINs that must keep slots with no trips.
ALL_SLOTS = """
    SELECT dow, hour
    FROM generate_series(1, 7) AS dow CROSS JOIN generate_series(0, 23) AS hour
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
        slots AS ({ALL_SLOTS}),  -- so a slot with no trips shows 0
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
    *,
    slots: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Metric 2: metric 1 ranked, the 10 busiest and the 10 quietest slots.

    20 rows, columns: list ("Busiest" or "Quietest"), rank (1-10, 1 = most
    extreme), dow, day, hour, avg_trips. Pass slots (metric 1 for the same
    filters) if it is already loaded, to save running its query again.
    """
    if slots is None:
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


def avg_speed_per_slot(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 14: average trip speed (mph) in each day-and-hour slot.

    Total miles divided by total trip hours over speed trips (valid trips with
    distance_miles > 0) started in the slot; not an average of each trip's
    speed. One row per slot (168 rows), columns: dow (1 = Monday ... 7 =
    Sunday), day (full name), hour (0-23), speed_mph (unrounded; missing when
    the slot has no trips, never 0).
    """
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH slots AS ({ALL_SLOTS}),  -- so a slot with no trips shows blank
        totals AS (       -- speed trips only: valid trips that moved
            SELECT EXTRACT(ISODOW FROM t.pickup_at)::int AS dow,
                   EXTRACT(HOUR FROM t.pickup_at)::int AS hour,
                   SUM(t.distance_miles) AS miles,
                   EXTRACT(EPOCH FROM SUM(t.dropoff_at - t.pickup_at)) / 3600 AS hours
            FROM trip t {joins}
            WHERE {where} AND t.distance_miles > 0
            GROUP BY 1, 2
        )
        SELECT s.dow, s.hour,
               (c.miles / NULLIF(c.hours, 0))::float AS speed_mph
        FROM slots s
        LEFT JOIN totals c USING (dow, hour)
        ORDER BY s.dow, s.hour
    """
    df = read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})
    df.insert(1, "day", df["dow"].map(DAY_NAMES))
    return df


def day_type(timestamp: str) -> str:
    """SQL for 'Weekday' (Mon-Fri) or 'Weekend' (Sat-Sun) of a date or timestamp."""
    return f"CASE WHEN EXTRACT(ISODOW FROM {timestamp}) >= 6 THEN 'Weekend' ELSE 'Weekday' END"


def weekday_weekend_curve(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 3: average trips per hour on a weekday vs a weekend day, and each peak.

    Valid trips started in the hour on weekdays (Mon-Fri), or on weekends
    (Sat-Sun), divided by the number of weekday (or weekend) dates in the
    period. Peak hour = the hour with the highest value in each day type.

    48 rows, columns: day_type ("Weekday" or "Weekend"), hour (0-23),
    avg_trips (unrounded), is_peak (True on exactly one row per day type).
    Weekday rows first, each in hour order.
    """
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH dates AS (   -- calendar dates in the period, per day type
            SELECT {day_type('d')} AS day_type,
                   COUNT(*) AS n_dates
            FROM generate_series(CAST(:start AS date), CAST(:end AS date),
                                 INTERVAL '1 day') AS d
            GROUP BY 1
        ),
        hours AS (        -- all 48 day-type hours, so an hour with no trips shows 0
            SELECT day_type, hour
            FROM (VALUES ('Weekday'), ('Weekend')) AS v(day_type)
            CROSS JOIN generate_series(0, 23) AS hour
        ),
        counts AS (
            SELECT {day_type('t.pickup_at')} AS day_type,
                   EXTRACT(HOUR FROM t.pickup_at)::int AS hour,
                   COUNT(*) AS trips
            FROM trip t {joins}
            WHERE {where}
            GROUP BY 1, 2
        )
        SELECT h.day_type, h.hour,
               COALESCE(c.trips, 0)::float / d.n_dates AS avg_trips
        FROM hours h
        JOIN dates d USING (day_type)
        LEFT JOIN counts c USING (day_type, hour)
        ORDER BY h.day_type, h.hour
    """
    df = read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})
    # Peak: the first hour with the day type's highest average (ties go to the earlier hour).
    peak_rows = df.groupby("day_type")["avg_trips"].idxmax()
    df["is_peak"] = df.index.isin(peak_rows)
    return df


def when_tiles(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
    *,
    slots: pd.DataFrame | None = None,
    curve: pd.DataFrame | None = None,
    speeds: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Screen 1's tiles: the busiest, quietest and slowest slots, and the weekday peak.

    4 rows, columns: tile ("Busiest slot", "Quietest slot", "Weekday peak",
    "Slowest slot", in that order), name ("Thu 5pm", or just "5pm" for the
    weekday peak), value (average trips per hour; miles per hour for the
    slowest slot), compared_with. The busiest and quietest slots compare with
    the plain average of the period's slots; the weekday peak with the weekend
    peak (metric 3); the slowest slot with the average speed (total miles /
    total trip hours over speed trips). Values are unrounded. No rows when the period has no trips.
    A period with no weekday, or no moving trip, leaves out that tile's row.

    Pass slots, curve and speeds (metrics 1, 3 and 14 for the same filters) if
    they are already loaded, to save running their queries again.
    """
    filters = (start, end, trip_type)
    if slots is None:
        slots = avg_trips_per_slot(engine, *filters)
    if slots["avg_trips"].sum() == 0:
        return pd.DataFrame(columns=["tile", "name", "value", "compared_with"])
    average_slot = slots["avg_trips"].mean()

    def slot_name(slot) -> str:
        return f"{slot['day'][:3]} {clock(slot['hour'])}"

    rows = []
    for tile, row in (("Busiest slot", slots["avg_trips"].idxmax()),
                      ("Quietest slot", slots["avg_trips"].idxmin())):
        slot = slots.loc[row]
        rows.append((tile, slot_name(slot), slot["avg_trips"], average_slot))

    # A short period may hold no weekday (no tile) or no weekend (no comparison).
    if curve is None:
        curve = weekday_weekend_curve(engine, *filters)
    peaks = curve[curve["is_peak"]].set_index("day_type")
    if "Weekday" in peaks.index:
        peak = peaks.loc["Weekday"]
        weekend_peak = peaks["avg_trips"].get("Weekend")
        rows.append(("Weekday peak", clock(peak["hour"]), peak["avg_trips"], weekend_peak))

    if speeds is None:
        speeds = avg_speed_per_slot(engine, *filters)
    speeds = speeds.dropna(subset=["speed_mph"])
    if not speeds.empty:
        slowest = speeds.loc[speeds["speed_mph"].idxmin()]
        rows.append(("Slowest slot", slot_name(slowest), slowest["speed_mph"],
                     average_speed(engine, *filters)))
    return pd.DataFrame(rows, columns=["tile", "name", "value", "compared_with"])


def average_speed(engine: sqlalchemy.Engine, start, end, trip_type: str) -> float:
    """Average speed (mph) over the period: all speed trips' miles / trip hours."""
    joins, where = trip_filter(trip_type)
    sql = f"""
        SELECT (SUM(t.distance_miles)
                / (EXTRACT(EPOCH FROM SUM(t.dropoff_at - t.pickup_at)) / 3600))::float AS mph
        FROM trip t {joins}
        WHERE {where} AND t.distance_miles > 0
    """
    params = {"start": start, "end": end, "trip_type": trip_type}
    return read_sql(engine, sql, params)["mph"].iloc[0]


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


def top_routes(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Metric 6: the 10 most frequent zone-to-zone routes and their share of trips.

    Count of valid trips in the period by (pickup_zone_id, dropoff_zone_id),
    both zones known (not 264 Unknown or 265 Outside of NYC). Share is route
    trips divided by all valid trips with both zones known in the period (of
    the chosen trip type), times 100.

    10 rows, columns: rank (1-10, 1 = most trips), pickup_zone_id,
    pickup_zone_name, dropoff_zone_id, dropoff_zone_name, trips, share_pct.
    """
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH routes AS (
            SELECT t.pickup_zone_id, t.dropoff_zone_id, COUNT(*) AS trips
            FROM trip t {joins}
            WHERE {where}
              AND t.pickup_zone_id NOT IN (264, 265)
              AND t.dropoff_zone_id NOT IN (264, 265)
            GROUP BY 1, 2
        ),
        ranked AS (   -- ties broken by zone IDs, so the order is stable
            SELECT pickup_zone_id, dropoff_zone_id, trips,
                   100.0 * trips / SUM(trips) OVER () AS share_pct,
                   ROW_NUMBER() OVER (ORDER BY trips DESC, pickup_zone_id,
                                      dropoff_zone_id) AS rank
            FROM routes
        )
        SELECT r.rank, r.pickup_zone_id, pz.zone_name AS pickup_zone_name,
               r.dropoff_zone_id, dz.zone_name AS dropoff_zone_name,
               r.trips, CAST(r.share_pct AS double precision) AS share_pct
        FROM ranked r
        JOIN zone pz ON pz.zone_id = r.pickup_zone_id
        JOIN zone dz ON dz.zone_id = r.dropoff_zone_id
        WHERE r.rank <= 10
        ORDER BY r.rank
    """
    return read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})


MAP_SHOWS = ("Pickups", "Drop-offs")


def trips_by_zone(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
    map_shows: str = "Pickups",
) -> pd.DataFrame:
    """Metric 13: valid trips starting (or ending) in each area of the zone map.

    Count of valid trips in the period by pickup_zone_id ("Pickups") or by
    dropoff_zone_id ("Drop-offs"). The end being counted must be a known zone
    (not 264 Unknown or 265 Outside of NYC); a trip type other than "All trips"
    also needs both zones known, as trip_filter does. Any other map_shows
    raises ValueError.

    Zones 56 and 57 are one area, shown as 56; zones 103, 104 and 105 are one
    area, shown as 103. Those are the numbers data/taxi_zones.geojson uses
    (its `locationid`). An area with no trips shows 0.

    260 rows, most trips first, columns: zone_id (the area's `locationid`),
    zone_name, borough, trips.
    """
    if map_shows not in MAP_SHOWS:
        raise ValueError(f"Unknown map choice: {map_shows!r}")
    column = "pickup_zone_id" if map_shows == "Pickups" else "dropoff_zone_id"
    joins, where = trip_filter(trip_type)
    sql = f"""
        WITH counts AS (
            SELECT t.{column} AS zone_id, COUNT(*) AS trips
            FROM trip t {joins}
            WHERE {where}
            GROUP BY 1
        ),
        areas AS (   -- every known zone, so an area with no trips shows 0; zones the
                     -- map file draws under one number (56, 103) are added together
            SELECT CASE WHEN z.zone_id = 57 THEN 56
                        WHEN z.zone_id IN (104, 105) THEN 103
                        ELSE z.zone_id END AS zone_id,
                   CAST(SUM(COALESCE(c.trips, 0)) AS bigint) AS trips
            FROM zone z
            LEFT JOIN counts c ON c.zone_id = z.zone_id
            WHERE z.zone_id NOT IN (264, 265)
            GROUP BY 1
        )
        SELECT a.zone_id, z.zone_name, z.borough, a.trips
        FROM areas a
        JOIN zone z ON z.zone_id = a.zone_id
        ORDER BY a.trips DESC, a.zone_id
    """
    return read_sql(engine, sql, {"start": start, "end": end, "trip_type": trip_type})


def where_tiles(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
    trip_type: str = "All trips",
) -> pd.DataFrame:
    """Screen 2's tiles: the top pickup zone, drop-off zone and route, against a year earlier.

    The top zones and route are those of top_zones and top_routes in the
    period. trips_year_earlier counts the same zone (or route), by the same
    rules, over the same dates one year earlier; it is empty (NaN) when any of
    those dates fall before 1 Jan 2023, where the data starts.

    3 rows, columns: tile ("Top pickup zone", "Top drop-off zone", "Top
    route", in that order), name (the zone's name, or its zone numbers,
    "74 to 75", for the route), trips, trips_year_earlier.
    """
    zones = top_zones(engine, start, end, trip_type)
    pickup = zones[zones["end"] == "Pickup"].head(1)
    dropoff = zones[zones["end"] == "Drop-off"].head(1)
    route = top_routes(engine, start, end, trip_type).head(1)
    columns = ["tile", "name", "trips", "trips_year_earlier"]
    if pickup.empty or dropoff.empty or route.empty:
        return pd.DataFrame(columns=columns)  # no trips in the period
    pickup, dropoff, route = pickup.iloc[0], dropoff.iloc[0], route.iloc[0]

    before_start, before_end = (
        (pd.Timestamp(day) - pd.DateOffset(years=1)).date() for day in (start, end)
    )
    before = [float("nan")] * 3
    if before_start >= pd.Timestamp(DATA_START).date():
        joins, where = trip_filter(trip_type)
        sql = f"""
            SELECT COUNT(*) FILTER (WHERE t.pickup_zone_id = :pickup) AS pickup,
                   COUNT(*) FILTER (WHERE t.dropoff_zone_id = :dropoff) AS dropoff,
                   COUNT(*) FILTER (WHERE t.pickup_zone_id = :route_from
                                      AND t.dropoff_zone_id = :route_to) AS route
            FROM trip t {joins}
            WHERE {where}
        """
        before = read_sql(engine, sql, {
            "start": before_start, "end": before_end, "trip_type": trip_type,
            "pickup": int(pickup["zone_id"]), "dropoff": int(dropoff["zone_id"]),
            "route_from": int(route["pickup_zone_id"]),
            "route_to": int(route["dropoff_zone_id"]),
        }).iloc[0].tolist()

    route_name = f"{route['pickup_zone_id']} to {route['dropoff_zone_id']}"
    return pd.DataFrame([
        ("Top pickup zone", pickup["zone_name"], pickup["trips"], before[0]),
        ("Top drop-off zone", dropoff["zone_name"], dropoff["trips"], before[1]),
        ("Top route", route_name, route["trips"], before[2]),
    ], columns=columns)


# The whole data range: metric 7 and 8 ignore the period filter (spec AC-12).
DATA_START = "2023-01-01"
DATA_END = "2026-09-30"


def avg_trips_per_day_by_month(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """Metric 7: average valid trips per day for each month of the data range.

    Valid trips started in the month divided by the calendar days in the
    month, January 2023 to September 2026. It takes no period or trip type:
    screen 3 has no filters. A month with no trips would show 0.

    45 rows in month order, columns: year, month (1-12), days, trips,
    avg_trips_per_day.
    """
    sql = f"""
        WITH months AS (
            SELECT CAST(m AS date) AS month_start
            FROM generate_series(CAST(:start AS date), CAST(:end AS date),
                                 INTERVAL '1 month') AS m
        ),
        counts AS (
            SELECT CAST(date_trunc('month', t.pickup_at) AS date) AS month_start,
                   COUNT(*) AS trips
            FROM trip t
            WHERE {VALID_TRIP}
            GROUP BY 1
        )
        SELECT CAST(EXTRACT(YEAR FROM m.month_start) AS int) AS year,
               CAST(EXTRACT(MONTH FROM m.month_start) AS int) AS month,
               CAST(EXTRACT(DAY FROM m.month_start + INTERVAL '1 month - 1 day')
                    AS int) AS days,
               COALESCE(c.trips, 0) AS trips,
               CAST(COALESCE(c.trips, 0) AS double precision)
                 / EXTRACT(DAY FROM m.month_start + INTERVAL '1 month - 1 day')
                 AS avg_trips_per_day
        FROM months m
        LEFT JOIN counts c ON c.month_start = m.month_start
        ORDER BY m.month_start
    """
    return read_sql(engine, sql, {"start": DATA_START, "end": DATA_END})


def holiday_effect(engine: sqlalchemy.Engine) -> pd.DataFrame:
    """Metric 8: how each major holiday's trips compare with a normal same weekday.

    For every holiday in the data range (New Year's Day, Memorial Day,
    Independence Day, Labor Day, Thanksgiving, Christmas, on the actual date):
    (valid trips on the holiday - average valid trips on the other calendar
    dates with the same day of week in the same month and year) / that
    average * 100. Whole data range; no period or trip type (screen 3 has no
    filters). 22 rows, Jan 2023 to Sep 2026, in date order.

    Columns: holiday (name), holiday_date, weekday (e.g. 'Friday'), trips,
    comparison_avg, pct_diff.
    """
    # Floating holidays from the 1st of their month (ISODOW: 1 = Monday):
    # first Monday = 1st + (8 - dow) % 7; first Thursday = 1st + (11 - dow) % 7.
    sql = f"""
        WITH years AS (
            SELECT y FROM generate_series(
                EXTRACT(YEAR FROM CAST(:start AS date))::int,
                EXTRACT(YEAR FROM CAST(:end AS date))::int) AS y
        ),
        holidays AS (
            SELECT 'New Year''s Day' AS holiday, make_date(y, 1, 1) AS day FROM years
            UNION ALL   -- last Monday in May: back from 31 May to a Monday
            SELECT 'Memorial Day', make_date(y, 5, 31)
                   - (EXTRACT(ISODOW FROM make_date(y, 5, 31))::int - 1) FROM years
            UNION ALL
            SELECT 'Independence Day', make_date(y, 7, 4) FROM years
            UNION ALL   -- first Monday in September
            SELECT 'Labor Day', make_date(y, 9, 1)
                   + (8 - EXTRACT(ISODOW FROM make_date(y, 9, 1))::int) % 7 FROM years
            UNION ALL   -- fourth Thursday in November: first Thursday + 21 days
            SELECT 'Thanksgiving', make_date(y, 11, 1)
                   + (11 - EXTRACT(ISODOW FROM make_date(y, 11, 1))::int) % 7 + 21
            FROM years
            UNION ALL
            SELECT 'Christmas', make_date(y, 12, 25) FROM years
        ),
        in_range AS (
            SELECT holiday, day FROM holidays
            WHERE day BETWEEN CAST(:start AS date) AND CAST(:end AS date)
        ),
        daily AS (      -- valid trips per date, whole range; filtering to
                        -- holiday months here was ~10x slower (PR #43)
            SELECT CAST(t.pickup_at AS date) AS day, COUNT(*) AS trips
            FROM trip t
            WHERE {VALID_TRIP}
            GROUP BY 1
        ),
        comparison AS ( -- the other same-weekday dates in the holiday's month
            SELECT h.holiday, h.day,
                   AVG(COALESCE(d.trips, 0))::float AS comparison_avg
            FROM in_range h
            CROSS JOIN LATERAL generate_series(
                date_trunc('month', h.day),
                date_trunc('month', h.day) + INTERVAL '1 month - 1 day',
                INTERVAL '1 day') AS g(ts)
            LEFT JOIN daily d ON d.day = CAST(g.ts AS date)
            WHERE EXTRACT(ISODOW FROM g.ts) = EXTRACT(ISODOW FROM h.day)
              AND CAST(g.ts AS date) <> h.day
            GROUP BY h.holiday, h.day
        )
        SELECT c.holiday,
               c.day AS holiday_date,
               to_char(c.day, 'FMDay') AS weekday,
               COALESCE(d.trips, 0) AS trips,
               c.comparison_avg,
               (COALESCE(d.trips, 0) - c.comparison_avg)
                 / NULLIF(c.comparison_avg, 0) * 100   -- blank, not an error
                 AS pct_diff
        FROM comparison c
        LEFT JOIN daily d ON d.day = c.day
        ORDER BY c.day
    """
    return read_sql(engine, sql, {"start": DATA_START, "end": DATA_END})


def seasons_tiles(
    engine: sqlalchemy.Engine,
    *,
    months: pd.DataFrame | None = None,
    holidays: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Screen 3's tiles: 2026 so far, and 2025's busiest month and biggest holiday drop.

    3 rows, columns: tile ("2026 trips per day", "Busiest month of 2025",
    "Biggest holiday drop of 2025", in that order), name ("" for the first,
    then "May" and "Christmas"), value, compared_with. Values are unrounded.
    The first two are average trips per day (trips / calendar days): January
    to September 2026 compares with the same months of 2025, and the busiest
    month with all of 2025. The holiday drop is metric 8's pct_diff (-61.6
    means 61.6% below), already a comparison, so its compared_with is blank.

    Pass months and holidays (metrics 7 and 8) if they are already loaded, to
    save running their queries again.
    """
    if months is None:
        months = avg_trips_per_day_by_month(engine)
    if holidays is None:
        holidays = holiday_effect(engine)

    def trips_per_day(rows: pd.DataFrame) -> float:
        return rows["trips"].sum() / rows["days"].sum()

    this_year, last_year = (months[months["year"] == year] for year in (2026, 2025))
    same_months = last_year[last_year["month"].isin(this_year["month"])]
    busiest = last_year.loc[last_year["avg_trips_per_day"].idxmax()]
    in_2025 = holidays[pd.to_datetime(holidays["holiday_date"]).dt.year == 2025]
    biggest_drop = in_2025.loc[in_2025["pct_diff"].idxmin()]
    return pd.DataFrame([
        ("2026 trips per day", "", trips_per_day(this_year), trips_per_day(same_months)),
        ("Busiest month of 2025", calendar.month_abbr[int(busiest["month"])],
         busiest["avg_trips_per_day"], trips_per_day(last_year)),
        ("Biggest holiday drop of 2025", biggest_drop["holiday"],
         biggest_drop["pct_diff"], float("nan")),
    ], columns=["tile", "name", "value", "compared_with"])


# --- Screen 4: money by trip type (Issue #14) ----------------------------------
#
# Valid trips in the period with both zones known, one row per trip, tagged
# with its trip type, its revenue (everything paid except tips, which are
# never recorded for cash), its length in hours and the hour (0-23) it started.
# Needs :start and :end.

TYPED_TRIPS = f"""
    SELECT {TRIP_TYPE_CASE} AS trip_type,
           t.total_amount - t.tip_amount AS revenue,
           EXTRACT(EPOCH FROM t.dropoff_at - t.pickup_at) / 3600 AS hours,
           EXTRACT(HOUR FROM t.pickup_at)::int AS pickup_hour
    FROM trip t
    JOIN zone pz ON pz.zone_id = t.pickup_zone_id
    JOIN zone dz ON dz.zone_id = t.dropoff_zone_id
    WHERE {VALID_TRIP}
      AND t.pickup_zone_id NOT IN (264, 265)
      AND t.dropoff_zone_id NOT IN (264, 265)
"""


def revenue_by_trip_type(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
) -> pd.DataFrame:
    """Metric 9: trips, revenue and share of revenue for each trip type.

    Valid trips in the period with both zones known (not 264 or 265), grouped
    by trip type (Airport, Within Manhattan, Outer boroughs). Revenue is
    total_amount - tip_amount. Share is the type's revenue divided by the
    revenue of all three types, as a fraction (0.491 = 49.1%).

    3 rows, ordered by revenue, largest first. Columns: trip_type, trips,
    revenue (unrounded), share (unrounded fraction).
    """
    sql = f"""
        WITH typed AS ({TYPED_TRIPS})
        SELECT trip_type,
               COUNT(*) AS trips,
               SUM(revenue)::float AS revenue,
               (SUM(revenue) / SUM(SUM(revenue)) OVER ())::float AS share
        FROM typed
        GROUP BY trip_type
        ORDER BY revenue DESC
    """
    return read_sql(engine, sql, {"start": start, "end": end})


def revenue_per_trip_and_hour(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
) -> pd.DataFrame:
    """Metric 10: revenue per trip and per trip hour for each trip type.

    Same trips as metric 9. Revenue per trip = total revenue / trip count;
    revenue per trip hour = total revenue / total trip hours, where trip hours
    are (dropoff_at - pickup_at) in hours.

    3 rows, ordered by revenue per trip hour, largest first. Columns:
    trip_type, revenue_per_trip, revenue_per_trip_hour (both unrounded).
    """
    sql = f"""
        WITH typed AS ({TYPED_TRIPS})
        SELECT trip_type,
               (SUM(revenue) / COUNT(*))::float AS revenue_per_trip,
               (SUM(revenue) / SUM(hours))::float AS revenue_per_trip_hour
        FROM typed
        GROUP BY trip_type
        ORDER BY revenue_per_trip_hour DESC
    """
    return read_sql(engine, sql, {"start": start, "end": end})


def money_tiles(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
) -> pd.DataFrame:
    """Screen 4's tiles, each with the figure it is compared with.

    Same trips as metric 9. Total revenue against the same dates a year
    earlier; the best revenue per trip hour (metric 10) against all trips
    together (total revenue / total trip hours); the largest share of revenue
    (metric 9) against that type's share a year earlier. A year-earlier
    comparison is NaN when those dates start before 1 Jan 2023, where the
    data starts.

    3 rows, columns: tile ("Total revenue", "Best per trip hour", "Largest
    share", in that order), name (the trip type, or "" for the total), value,
    compared_with. Empty when the period has no trips.
    """
    sql = f"""
        WITH typed AS ({TYPED_TRIPS})
        SELECT trip_type, SUM(revenue)::float AS revenue, SUM(hours)::float AS hours
        FROM typed
        GROUP BY trip_type
    """
    columns = ["tile", "name", "value", "compared_with"]
    now = read_sql(engine, sql, {"start": start, "end": end}).set_index("trip_type")
    if now.empty:
        return pd.DataFrame(columns=columns)

    before_start, before_end = (
        (pd.Timestamp(day) - pd.DateOffset(years=1)).date() for day in (start, end)
    )
    if before_start >= pd.Timestamp(DATA_START).date():
        before = read_sql(engine, sql, {"start": before_start, "end": before_end})
        before = before.set_index("trip_type")["revenue"]
    else:
        before = pd.Series(dtype=float)  # no year before in the data

    total = now["revenue"].sum()
    per_hour = now["revenue"] / now["hours"]
    best, largest = per_hour.idxmax(), now["revenue"].idxmax()
    total_before = before.sum() if not before.empty else float("nan")
    share_before = before.get(largest, float("nan")) / total_before

    return pd.DataFrame([
        ("Total revenue", "", total, total_before),
        ("Best per trip hour", best, per_hour[best], total / now["hours"].sum()),
        ("Largest share", largest, now.loc[largest, "revenue"] / total, share_before),
    ], columns=columns)


# --- Screen 2: question 5 (Issue #9) -----------------------------------------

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


# --- Screen 4: question 11 (Issue #15) ---------------------------------------

# The time band of each pickup hour, as SQL built from TIME_BAND_HOURS.
TIME_BAND_CASE = "CASE " + " ".join(
    f"WHEN pickup_hour IN ({', '.join(map(str, hours))}) THEN '{band}'"
    for band, hours in TIME_BAND_HOURS.items()
) + " END"


def revenue_per_trip_hour_by_band(
    engine: sqlalchemy.Engine,
    start=DEFAULT_START,
    end=DEFAULT_END,
) -> pd.DataFrame:
    """Metric 11: revenue per trip hour for each trip type and time band.

    Same trips as metric 9, split by time band of the pickup hour
    (TIME_BAND_HOURS). Revenue per trip hour = total revenue / total trip
    hours within each trip type and time band.

    12 rows, ordered by revenue per trip hour, largest first. Columns:
    trip_type, time_band, revenue_per_trip_hour (unrounded).
    """
    sql = f"""
        WITH typed AS ({TYPED_TRIPS})
        SELECT trip_type,
               {TIME_BAND_CASE} AS time_band,
               (SUM(revenue) / SUM(hours))::float AS revenue_per_trip_hour
        FROM typed
        GROUP BY 1, 2
        ORDER BY revenue_per_trip_hour DESC
    """
    return read_sql(engine, sql, {"start": start, "end": end})
