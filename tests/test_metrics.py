"""Tests for Issue #5: metrics 1 and 2 (average trips per hour slot; busiest
and quietest slots).

Reconciliation tests check each figure against an independent SQL answer that
reaches it another way. Acceptance tests check the Issue's AC lines.
"""

import calendar
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

from conftest import scalar
from dashboard.metrics import (
    avg_speed_per_slot,
    avg_trips_per_day_by_month,
    avg_trips_per_slot,
    busiest_quietest_slots,
    holiday_effect,
    money_tiles,
    revenue_by_trip_type,
    revenue_per_trip_and_hour,
    revenue_per_trip_hour_by_band,
    top_pickup_zones_by_band,
    top_routes,
    top_zones,
    weekday_weekend_curve,
    trips_by_zone,
)

START, END = date(2025, 10, 1), date(2026, 9, 30)  # spec: default 12-month period

# Valid-trip rule from spec.md, written out independently of dashboard/metrics.py.
VALID = """
    total_amount > 0
    AND dropoff_at - pickup_at BETWEEN INTERVAL '1 minute' AND INTERVAL '3 hours'
    AND distance_miles <= 300
    AND pickup_at >= :start AND pickup_at < CAST(:end AS date) + 1
"""


def dates_per_weekday(start: date, end: date) -> dict[int, int]:
    """Calendar dates in the period for each ISO weekday (1 = Monday), counted in Python."""
    days = pd.date_range(start, end, freq="D")
    return (days.day_of_week + 1).value_counts().to_dict()


def independent_slots(engine) -> pd.DataFrame:
    """Metric 1 by a simpler road: raw counts per slot, divided by weekdays counted in Python."""
    with engine.connect() as conn:
        counts = pd.read_sql(
            text(
                f"""SELECT EXTRACT(ISODOW FROM pickup_at)::int AS dow,
                           EXTRACT(HOUR FROM pickup_at)::int AS hour,
                           COUNT(*) AS trips
                    FROM trip WHERE {VALID}
                    GROUP BY 1, 2"""
            ),
            conn,
            params={"start": START, "end": END},
        )
    n = dates_per_weekday(START, END)
    counts["avg_trips"] = counts["trips"] / counts["dow"].map(n)
    return counts


# --- Reconciliation -----------------------------------------------------------


def test_metric1_reconciles(engine):
    """Average per slot x number of those weekdays, summed over all 168 slots,
    equals the plain count of valid trips in the period."""
    slots = avg_trips_per_slot(engine, START, END, "All trips")
    n = dates_per_weekday(START, END)
    rebuilt_total = (slots["avg_trips"] * slots["dow"].map(n)).sum()
    independent = scalar(
        engine, f"SELECT COUNT(*) FROM trip WHERE {VALID}", {"start": START, "end": END}
    )
    assert round(float(rebuilt_total)) == int(independent)


def test_metric2_reconciles(engine):
    """The busiest and quietest lists match ranking the independent slot averages."""
    ind = independent_slots(engine)
    ind["key"] = list(zip(ind["dow"], ind["hour"]))
    top = ind.nlargest(10, "avg_trips")
    bottom = ind.nsmallest(10, "avg_trips")

    result = busiest_quietest_slots(engine, START, END, "All trips")
    busiest = result[result["list"] == "Busiest"].sort_values("rank")
    quietest = result[result["list"] == "Quietest"].sort_values("rank")

    assert set(zip(busiest["dow"], busiest["hour"])) == set(top["key"])
    assert set(zip(quietest["dow"], quietest["hour"])) == set(bottom["key"])
    assert round(float(busiest["avg_trips"].iloc[0]), 1) == round(float(top["avg_trips"].iloc[0]), 1)
    assert round(float(quietest["avg_trips"].iloc[0]), 1) == round(float(bottom["avg_trips"].iloc[0]), 1)


# --- Issue #29: metric 1 slot by slot, every trip type --------------------------

# Trip-type rule from spec.md, written out independently of TRIP_TYPE_CASE in
# dashboard/metrics.py: one plain condition per type, boroughs looked up with
# IN (subquery) rather than a join, and no CASE expression.
AIRPORT = "(pickup_zone_id IN (1, 132, 138) OR dropoff_zone_id IN (1, 132, 138))"
BOTH_MANHATTAN = """(
    pickup_zone_id IN (SELECT zone_id FROM zone WHERE borough = 'Manhattan')
    AND dropoff_zone_id IN (SELECT zone_id FROM zone WHERE borough = 'Manhattan')
)"""
TYPE_RULE = {
    "Airport": AIRPORT,
    "Within Manhattan": f"NOT {AIRPORT} AND {BOTH_MANHATTAN}",
    "Outer boroughs": f"NOT {AIRPORT} AND NOT {BOTH_MANHATTAN}",
}
BOTH_ZONES_KNOWN = "pickup_zone_id NOT IN (264, 265) AND dropoff_zone_id NOT IN (264, 265)"


def independent_slots_by_type(engine, trip_type: str) -> pd.DataFrame:
    """Metric 1 for one trip type by a simpler road: raw counts per slot under the
    spec's trip-type rule, divided by weekdays counted in Python."""
    with engine.connect() as conn:
        counts = pd.read_sql(
            text(
                f"""SELECT EXTRACT(ISODOW FROM pickup_at)::int AS dow,
                           EXTRACT(HOUR FROM pickup_at)::int AS hour,
                           COUNT(*) AS trips
                    FROM trip
                    WHERE {VALID} AND {BOTH_ZONES_KNOWN} AND {TYPE_RULE[trip_type]}
                    GROUP BY 1, 2"""
            ),
            conn,
            params={"start": START, "end": END},
        )
    n = dates_per_weekday(START, END)
    counts["avg_trips"] = counts["trips"] / counts["dow"].map(n)
    return counts


def assert_every_slot_matches(on_screen: pd.DataFrame, independent: pd.DataFrame) -> None:
    """All 168 slots on screen equal the independent averages; a slot the
    independent query has no trips for must show 0."""
    grid = pd.MultiIndex.from_product([range(1, 8), range(24)], names=["dow", "hour"])
    screen = on_screen.set_index(["dow", "hour"])["avg_trips"].astype(float)
    assert len(screen) == 168 and screen.index.is_unique, "expected 168 distinct slots"
    screen = screen.reindex(grid)  # a missing slot becomes NaN and fails below
    ind = independent.set_index(["dow", "hour"])["avg_trips"].astype(float)
    ind = ind.reindex(grid, fill_value=0.0)
    diff = (screen - ind).abs()
    bad = diff[~(diff <= 1e-6)]
    assert bad.empty, f"{len(bad)} of 168 slots differ, e.g. {bad.head().to_dict()}"


def test_metric1_every_slot_reconciles_all_trips(engine):
    """Every heat map cell for All trips equals the independent slot average."""
    on_screen = avg_trips_per_slot(engine, START, END, "All trips")
    assert_every_slot_matches(on_screen, independent_slots(engine))


@pytest.mark.parametrize("trip_type", ["Airport", "Within Manhattan", "Outer boroughs"])
def test_metric1_every_slot_reconciles_by_trip_type(engine, trip_type):
    """Every heat map cell for each Trip type choice equals an independent
    count that writes the spec's trip-type rule out itself."""
    on_screen = avg_trips_per_slot(engine, START, END, trip_type)
    assert_every_slot_matches(on_screen, independent_slots_by_type(engine, trip_type))


# --- Acceptance ---------------------------------------------------------------


def _slot(df: pd.DataFrame, day: str, hour: int) -> float:
    row = df[(df["day"] == day) & (df["hour"] == hour)]
    assert len(row) == 1, f"expected one {day} {hour}:00 slot, got {len(row)}"
    return round(float(row["avg_trips"].iloc[0]), 1)


def test_ac1_slot_grid_168_thu_5pm_132_9(engine):
    """AC-1: All trips, 12 months -> 168 slots; Thursday 5pm = 132.9."""
    slots = avg_trips_per_slot(engine, START, END, "All trips")
    assert len(slots) == 168
    assert slots[["dow", "hour"]].drop_duplicates().shape[0] == 168
    assert _slot(slots, "Thursday", 17) == 132.9


def test_ac2_airport_thu_5pm_10_8_busiest(engine):
    """AC-2: Airport, 12 months -> Thursday 5pm = 10.8 and is the busiest slot."""
    slots = avg_trips_per_slot(engine, START, END, "Airport")
    assert _slot(slots, "Thursday", 17) == 10.8
    top = slots.sort_values("avg_trips", ascending=False).iloc[0]
    assert (top["day"], int(top["hour"])) == ("Thursday", 17)


def test_ac4_busiest_and_quietest_slots(engine):
    """AC-4: All trips, 12 months -> 10 busiest headed by Thursday 5pm (132.9),
    10 quietest headed by Tuesday 3am (2.7)."""
    result = busiest_quietest_slots(engine, START, END, "All trips")
    busiest = result[result["list"] == "Busiest"].sort_values("rank")
    quietest = result[result["list"] == "Quietest"].sort_values("rank")

    assert len(busiest) == 10 and len(quietest) == 10
    assert list(busiest["rank"]) == list(range(1, 11))
    assert list(quietest["rank"]) == list(range(1, 11))

    b1, q1 = busiest.iloc[0], quietest.iloc[0]
    assert (b1["day"], int(b1["hour"]), round(float(b1["avg_trips"]), 1)) == ("Thursday", 17, 132.9)
    assert (q1["day"], int(q1["hour"]), round(float(q1["avg_trips"]), 1)) == ("Tuesday", 3, 2.7)


# --- Issue #8: metric 4, top pickup and drop-off zones ------------------------

AIRPORT = "(pickup_zone_id IN (1, 132, 138) OR dropoff_zone_id IN (1, 132, 138))"
BOTH_KNOWN = "pickup_zone_id NOT IN (264, 265) AND dropoff_zone_id NOT IN (264, 265)"
# Manhattan zones by ID, so the trip-type rule needs no join to the zone table.
MANHATTAN = "(SELECT zone_id FROM zone WHERE borough = 'Manhattan')"
BOTH_MANHATTAN = f"(pickup_zone_id IN {MANHATTAN} AND dropoff_zone_id IN {MANHATTAN})"
# Each trip type's rule from spec.md, written out independently of dashboard/metrics.py.
TRIP_TYPE_RULES = {
    "Airport": f"AND {BOTH_KNOWN} AND {AIRPORT}",
    "Within Manhattan": f"AND {BOTH_KNOWN} AND NOT {AIRPORT} AND {BOTH_MANHATTAN}",
    "Outer boroughs": f"AND {BOTH_KNOWN} AND NOT {AIRPORT} AND NOT {BOTH_MANHATTAN}",
}


def zone_counts(engine, column: str, extra: str = "") -> dict[int, int]:
    """Valid trips per zone, from the trip table alone (no zone join), known zones only."""
    sql = f"""
        SELECT {column} AS zone_id, COUNT(*) AS trips FROM trip
        WHERE {VALID} AND {column} NOT IN (264, 265) {extra}
        GROUP BY 1
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": START, "end": END}).all()
    return {int(z): int(n) for z, n in rows}


def check_top10(on_screen: pd.DataFrame, independent: dict[int, int]) -> None:
    """The screen's 10 rows are the 10 largest independent counts, zone by zone."""
    assert list(on_screen["rank"]) == list(range(1, 11))
    assert list(on_screen["trips"]) == sorted(independent.values(), reverse=True)[:10]
    for zone_id, trips in zip(on_screen["zone_id"], on_screen["trips"]):
        assert independent[int(zone_id)] == int(trips)


def test_metric4_reconciles(engine):
    df = top_zones(engine, START, END)
    assert len(df) == 20
    assert list(df["end"]) == ["Pickup"] * 10 + ["Drop-off"] * 10
    check_top10(df[df["end"] == "Pickup"], zone_counts(engine, "pickup_zone_id"))
    check_top10(df[df["end"] == "Drop-off"], zone_counts(engine, "dropoff_zone_id"))

    # Zone name and borough come from the zone table, looked up one by one.
    for row in df.itertuples():
        name, borough = scalar(
            engine, "SELECT ARRAY[zone_name, borough] FROM zone WHERE zone_id = :z",
            {"z": int(row.zone_id)})
        assert (row.zone_name, row.borough) == (name, borough)

    # Every other Trip type choice, each rule written out here.
    for trip_type, extra in TRIP_TYPE_RULES.items():
        typed = top_zones(engine, START, END, trip_type)
        check_top10(typed[typed["end"] == "Pickup"],
                    zone_counts(engine, "pickup_zone_id", extra))
        check_top10(typed[typed["end"] == "Drop-off"],
                    zone_counts(engine, "dropoff_zone_id", extra))


def test_ac6_top_pickup_74_top_dropoff_75(engine):
    df = top_zones(engine, START, END, "All trips")
    top_pickup = df[df["end"] == "Pickup"].iloc[0]
    top_dropoff = df[df["end"] == "Drop-off"].iloc[0]
    assert (top_pickup["zone_id"], top_pickup["zone_name"], top_pickup["borough"],
            top_pickup["trips"]) == (74, "East Harlem North", "Manhattan", 134_715)
    assert (top_dropoff["zone_id"], top_dropoff["zone_name"],
            top_dropoff["trips"]) == (75, "East Harlem South", 30_067)
    assert not set(df["zone_id"]) & {264, 265}


def test_ac7_airport_top_pickup_82(engine):
    df = top_zones(engine, START, END, "Airport")
    top_pickup = df[df["end"] == "Pickup"].iloc[0]
    assert (top_pickup["zone_id"], top_pickup["trips"]) == (82, 5_052)


# --- Issue #10: metric 6, top routes ------------------------------------------

def route_counts(engine, extra: str = "") -> dict[tuple[int, int], int]:
    """Valid trips per (pickup, drop-off) zone pair, both zones known, trip table alone."""
    sql = f"""
        SELECT pickup_zone_id, dropoff_zone_id, COUNT(*) FROM trip
        WHERE {VALID} AND {BOTH_KNOWN} {extra}
        GROUP BY 1, 2
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": START, "end": END}).all()
    return {(int(p), int(d)): int(n) for p, d, n in rows}


def check_top_routes(on_screen: pd.DataFrame, independent: dict) -> None:
    """The 10 rows are the 10 largest routes; share is of all trips with both zones known."""
    total = sum(independent.values())
    assert list(on_screen["rank"]) == list(range(1, 11))
    assert list(on_screen["trips"]) == sorted(independent.values(), reverse=True)[:10]
    for row in on_screen.itertuples():
        route = (int(row.pickup_zone_id), int(row.dropoff_zone_id))
        assert independent[route] == int(row.trips)
        assert abs(float(row.share_pct) - 100 * independent[route] / total) < 1e-9


def test_metric6_reconciles(engine):
    df = top_routes(engine, START, END)
    assert len(df) == 10
    check_top_routes(df, route_counts(engine))

    # Zone names come from the zone table, looked up one by one.
    for row in df.itertuples():
        for zone_id, name in ((row.pickup_zone_id, row.pickup_zone_name),
                              (row.dropoff_zone_id, row.dropoff_zone_name)):
            assert name == scalar(engine, "SELECT zone_name FROM zone WHERE zone_id = :z",
                                  {"z": int(zone_id)})

    # Every other Trip type choice, each rule written out here.
    for trip_type, extra in TRIP_TYPE_RULES.items():
        check_top_routes(top_routes(engine, START, END, trip_type),
                         route_counts(engine, extra))


def test_ac10_top_route_74_to_75(engine):
    top = top_routes(engine, START, END, "All trips").iloc[0]
    assert (top["pickup_zone_id"], top["dropoff_zone_id"], top["trips"]) == (74, 75, 21_312)
    assert round(float(top["share_pct"]), 1) == 4.2


# --- Issue #12: metric 7, average trips per day by month ----------------------

def months_2023_to_sep_2026() -> list[tuple[int, int]]:
    """Every (year, month) from January 2023 to September 2026, in order."""
    return [(y, m) for y in range(2023, 2027) for m in range(1, 13)
            if (y, m) <= (2026, 9)]


def test_metric7_reconciles(engine):
    df = avg_trips_per_day_by_month(engine)
    months = months_2023_to_sep_2026()
    assert [(int(y), int(m)) for y, m in zip(df["year"], df["month"])] == months

    # Valid trips per month, whole data range, counted straight from the trip table.
    sql = f"""
        SELECT EXTRACT(YEAR FROM pickup_at), EXTRACT(MONTH FROM pickup_at), COUNT(*)
        FROM trip WHERE {VALID} GROUP BY 1, 2
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": date(2023, 1, 1),
                                        "end": date(2026, 9, 30)}).all()
    trips = {(int(y), int(m)): int(n) for y, m, n in rows}

    for row in df.itertuples():
        y, m = int(row.year), int(row.month)
        days = calendar.monthrange(y, m)[1]
        assert int(row.days) == days
        assert int(row.trips) == trips.get((y, m), 0)
        assert abs(float(row.avg_trips_per_day) - trips.get((y, m), 0) / days) < 1e-9


def test_ac11_45_months_jan_2025_1498(engine):
    df = avg_trips_per_day_by_month(engine)
    assert len(df) == 45
    jan_2025 = df[(df["year"] == 2025) & (df["month"] == 1)].iloc[0]
    assert round(float(jan_2025["avg_trips_per_day"])) == 1_498


# --- Issue #13: metric 8, holiday effect ---------------------------------------

def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The nth given weekday (0 = Monday) of a month; n = -1 for the last one."""
    days = [d for d in calendar.Calendar().itermonthdates(year, month)
            if d.month == month and d.weekday() == weekday]
    return days[n]


def holidays_in_data() -> list[tuple[str, date]]:
    """The six spec holidays on their actual dates, Jan 2023 to Sep 2026, by date."""
    out = []
    for y in range(2023, 2027):
        out += [("New Year's Day", date(y, 1, 1)),
                ("Memorial Day", nth_weekday(y, 5, 0, -1)),
                ("Independence Day", date(y, 7, 4)),
                ("Labor Day", nth_weekday(y, 9, 0, 0)),
                ("Thanksgiving", nth_weekday(y, 11, 3, 3)),
                ("Christmas", date(y, 12, 25))]
    return sorted((h for h in out if h[1] <= date(2026, 9, 30)), key=lambda h: h[1])


def test_metric8_reconciles(engine):
    df = holiday_effect(engine)
    expected = holidays_in_data()
    assert len(df) == len(expected) == 22
    assert [(h, pd.Timestamp(d).date()) for h, d in zip(df["holiday"], df["holiday_date"])] \
        == expected

    # Valid trips per calendar date, straight from the trip table; the
    # same-weekday comparison is built in Python from the calendar.
    sql = f"SELECT CAST(pickup_at AS date), COUNT(*) FROM trip WHERE {VALID} GROUP BY 1"
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": date(2023, 1, 1),
                                        "end": date(2026, 9, 30)}).all()
    per_day = {d: int(n) for d, n in rows}

    for row, (_, hday) in zip(df.itertuples(), expected):
        others = [d for d in calendar.Calendar().itermonthdates(hday.year, hday.month)
                  if d.month == hday.month and d.weekday() == hday.weekday() and d != hday]
        avg = sum(per_day.get(d, 0) for d in others) / len(others)
        trips = per_day.get(hday, 0)
        assert row.weekday == calendar.day_name[hday.weekday()]
        assert int(row.trips) == trips
        assert abs(float(row.comparison_avg) - avg) < 1e-9
        assert abs(float(row.pct_diff) - (trips - avg) / avg * 100) < 1e-9


def test_ac13_july4_and_christmas_2025(engine):
    df = holiday_effect(engine)
    df["holiday_date"] = pd.to_datetime(df["holiday_date"]).dt.date
    by_date = df.set_index("holiday_date")
    july4 = by_date.loc[date(2025, 7, 4)]
    xmas = by_date.loc[date(2025, 12, 25)]
    assert (july4["holiday"], july4["weekday"]) == ("Independence Day", "Friday")
    assert (xmas["holiday"], xmas["weekday"]) == ("Christmas", "Thursday")
    assert round(float(july4["pct_diff"]), 1) == -39.7
    assert round(float(xmas["pct_diff"]), 1) == -61.6


# --- Issue #6: metric 3, weekday vs weekend hourly curve ----------------------


def independent_day_type_hours(engine, extra: str = "") -> dict[tuple[str, int], float]:
    """Metric 3 by another road: counts per (day type, hour) straight from the
    trip table, divided by weekday and weekend dates counted in Python."""
    sql = f"""
        SELECT CASE WHEN EXTRACT(DOW FROM pickup_at) IN (0, 6)
                    THEN 'Weekend' ELSE 'Weekday' END,
               EXTRACT(HOUR FROM pickup_at)::int, COUNT(*)
        FROM trip WHERE {VALID} {extra}
        GROUP BY 1, 2
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": START, "end": END}).all()
    n = dates_per_weekday(START, END)
    dates = {"Weekday": sum(n[d] for d in range(1, 6)),
             "Weekend": n[6] + n[7]}
    return {(t, int(h)): int(c) / dates[t] for t, h, c in rows}


def check_curve(on_screen: pd.DataFrame, independent: dict) -> None:
    """All 48 hours match the independent averages; hours with no trips show 0."""
    assert len(on_screen) == 48
    assert list(on_screen["day_type"]) == ["Weekday"] * 24 + ["Weekend"] * 24
    assert list(on_screen["hour"]) == list(range(24)) * 2
    for row in on_screen.itertuples():
        expected = independent.get((row.day_type, int(row.hour)), 0.0)
        assert abs(float(row.avg_trips) - expected) < 1e-9, (row.day_type, row.hour)


def test_metric3_reconciles(engine):
    check_curve(weekday_weekend_curve(engine, START, END, "All trips"),
                independent_day_type_hours(engine))
    # Every other Trip type choice, each rule written out here.
    for trip_type, extra in TRIP_TYPE_RULES.items():
        check_curve(weekday_weekend_curve(engine, START, END, trip_type),
                    independent_day_type_hours(engine, extra))


def test_ac5_weekday_peak_5pm_weekend_peak_4pm(engine):
    """AC-5: All trips, 12 months -> weekday peaks at 5pm (122.1),
    weekend peaks at 4pm (81.2)."""
    df = weekday_weekend_curve(engine, START, END, "All trips")
    peaks = df[df["is_peak"]]
    assert list(peaks["day_type"]) == ["Weekday", "Weekend"]
    weekday, weekend = peaks.iloc[0], peaks.iloc[1]
    assert (int(weekday["hour"]), round(float(weekday["avg_trips"]), 1)) == (17, 122.1)
    assert (int(weekend["hour"]), round(float(weekend["avg_trips"]), 1)) == (16, 81.2)
    # The flagged peak really is the highest hour of each curve.
    for day_type, row in (("Weekday", weekday), ("Weekend", weekend)):
        assert row["avg_trips"] == df[df["day_type"] == day_type]["avg_trips"].max()


# --- Issue #11: metric 13, trips by zone for the map ----------------------------

ZONE_MAP = Path(__file__).resolve().parent.parent / "data" / "taxi_zones.geojson"
# spec: zones the boundary file cannot tell apart, and the area each is drawn in.
MERGED_AREAS = {57: 56, 104: 103, 105: 103}


def map_file_areas() -> set[int]:
    """The zone numbers the map file has outlines for."""
    features = json.loads(ZONE_MAP.read_text(encoding="utf-8"))["features"]
    return {int(f["properties"]["locationid"]) for f in features}


def area_counts(engine, column: str, extra: str = "") -> dict[int, int]:
    """Independent trips per map area: every outline in the map file starts at 0,
    then plain per-zone counts from the trip table are added in Python."""
    areas = dict.fromkeys(map_file_areas(), 0)
    for zone_id, trips in zone_counts(engine, column, extra).items():
        areas[MERGED_AREAS.get(zone_id, zone_id)] += trips
    return areas


def by_area(df: pd.DataFrame) -> dict[int, int]:
    """The screen's counts as {area: trips}; fails if an area appears twice."""
    assert df["zone_id"].is_unique
    return {int(z): int(n) for z, n in zip(df["zone_id"], df["trips"])}


def test_metric13_reconciles(engine):
    """Every map area's count equals the independent count, for pickups and
    drop-offs and every Trip type choice."""
    for map_shows, column in (("Pickups", "pickup_zone_id"),
                              ("Drop-offs", "dropoff_zone_id")):
        for trip_type, extra in {"All trips": "", **TRIP_TYPE_RULES}.items():
            on_screen = trips_by_zone(engine, START, END, trip_type, map_shows)
            assert by_area(on_screen) == area_counts(engine, column, extra)


def test_ac19_map_pickups_260_areas(engine):
    df = trips_by_zone(engine, START, END, "All trips", "Pickups")
    areas = by_area(df)
    assert len(df) == 260
    assert set(areas) == map_file_areas()  # every area has an outline to shade
    assert df["trips"].sum() == 506_609
    darkest = df.loc[df["trips"].idxmax()]
    assert (darkest["zone_id"], darkest["zone_name"], darkest["borough"],
            darkest["trips"]) == (74, "East Harlem North", "Manhattan", 134_715)
    assert areas[56] == 611  # Corona, zones 56 and 57 together
    assert not set(areas) & {57, 104, 105, 264, 265}


def test_ac20_map_dropoffs_totals(engine):
    """The data half of AC-20; "no other figure changes" is a screen test (#23)."""
    df = trips_by_zone(engine, START, END, "All trips", "Drop-offs")
    areas = by_area(df)
    assert len(df) == 260
    assert df["trips"].sum() == 502_568
    darkest = df.loc[df["trips"].idxmax()]
    assert (darkest["zone_id"], darkest["zone_name"],
            darkest["trips"]) == (75, "East Harlem South", 30_067)
    assert areas[56] == 1_870  # Corona, zones 56 and 57 together
    assert not set(areas) & {57, 104, 105, 264, 265}


# --- Issue #14: metrics 9 and 10, revenue by trip type ------------------------
#
# Independent road: no zone join and no CASE expression. Each trip type is
# counted on its own with the rules written out in TRIP_TYPE_RULES, and revenue
# is summed as two separate totals, SUM(total_amount) - SUM(tip_amount).


def independent_money(engine, start: date = START, end: date = END) -> dict[str, dict]:
    """Trips, revenue and trip hours for each trip type, one query per type."""
    out = {}
    for trip_type, extra in TRIP_TYPE_RULES.items():
        sql = f"""
            SELECT COUNT(*) AS trips,
                   SUM(total_amount) - SUM(tip_amount) AS revenue,
                   EXTRACT(EPOCH FROM SUM(dropoff_at - pickup_at)) / 3600 AS hours
            FROM trip WHERE {VALID} {extra}
        """
        with engine.connect() as conn:
            row = conn.execute(text(sql), {"start": start, "end": end}).one()
        out[trip_type] = {"trips": int(row.trips), "revenue": float(row.revenue),
                          "hours": float(row.hours)}
    return out


def _by_type(df: pd.DataFrame) -> dict[str, pd.Series]:
    assert sorted(df["trip_type"]) == sorted(TRIP_TYPE_RULES), df["trip_type"].tolist()
    return {r["trip_type"]: r for _, r in df.iterrows()}


def test_metric9_reconciles(engine):
    """Each type's trips and revenue match the independent per-type totals, and
    each share is its revenue over the three types' revenue."""
    ind = independent_money(engine)
    total_revenue = sum(v["revenue"] for v in ind.values())
    rows = _by_type(revenue_by_trip_type(engine, START, END))
    for trip_type, v in ind.items():
        r = rows[trip_type]
        assert int(r["trips"]) == v["trips"]
        assert round(float(r["revenue"]), 2) == round(v["revenue"], 2)
        assert round(float(r["share"]), 6) == round(v["revenue"] / total_revenue, 6)


def test_metric10_reconciles(engine):
    """Revenue per trip and per trip hour match the independent totals divided out."""
    ind = independent_money(engine)
    rows = _by_type(revenue_per_trip_and_hour(engine, START, END))
    for trip_type, v in ind.items():
        r = rows[trip_type]
        assert round(float(r["revenue_per_trip"]), 4) == round(v["revenue"] / v["trips"], 4)
        assert round(float(r["revenue_per_trip_hour"]), 4) == round(v["revenue"] / v["hours"], 4)


def test_ac14_revenue_by_trip_type(engine):
    """AC-14: 12 months -> 502,155 trips in all; trips, revenue and share per type."""
    df = revenue_by_trip_type(engine, START, END)
    assert len(df) == 3
    assert int(df["trips"].sum()) == 502_155
    rows = _by_type(df)
    expected = {
        "Outer boroughs": (208_921, 5_594_540, 49.1),
        "Within Manhattan": (275_352, 5_026_516, 44.2),
        "Airport": (17_882, 762_420, 6.7),
    }
    for trip_type, (trips, revenue, share_pct) in expected.items():
        r = rows[trip_type]
        assert (int(r["trips"]), round(float(r["revenue"])),
                round(float(r["share"]) * 100, 1)) == (trips, revenue, share_pct), trip_type


def test_ac15_2024_trip_counts(engine):
    """AC-15: 1 Jan to 31 Dec 2024 -> Airport 26,268; Outer boroughs 249,299;
    Within Manhattan 355,410 trips."""
    rows = _by_type(revenue_by_trip_type(engine, date(2024, 1, 1), date(2024, 12, 31)))
    assert {t: int(r["trips"]) for t, r in rows.items()} == {
        "Airport": 26_268, "Outer boroughs": 249_299, "Within Manhattan": 355_410}


def test_ac16_revenue_per_trip_and_hour(engine):
    """AC-16: 12 months -> revenue per trip $42.64 / $18.25 / $26.78 and per trip
    hour $119.88 / $81.44 / $74.11 (Airport / Within Manhattan / Outer boroughs)."""
    rows = _by_type(revenue_per_trip_and_hour(engine, START, END))
    expected = {
        "Airport": (42.64, 119.88),
        "Within Manhattan": (18.25, 81.44),
        "Outer boroughs": (26.78, 74.11),
    }
    for trip_type, (per_trip, per_hour) in expected.items():
        r = rows[trip_type]
        assert (round(float(r["revenue_per_trip"]), 2),
                round(float(r["revenue_per_trip_hour"]), 2)) == (per_trip, per_hour), trip_type


# --- Issue #9: metric 5, top pickup zones by day type and time band -----------

# Day types and time bands from spec.md, written out independently of
# dashboard/metrics.py. Day type uses Postgres DOW (0 = Sunday, 6 = Saturday).
DAY_TYPE_RULES = {
    "Weekday": "EXTRACT(DOW FROM pickup_at) BETWEEN 1 AND 5",
    "Weekend": "EXTRACT(DOW FROM pickup_at) IN (0, 6)",
}
BAND_HOURS = {
    "6-10am": (6, 7, 8, 9),
    "10am-4pm": (10, 11, 12, 13, 14, 15),
    "4-8pm": (16, 17, 18, 19),
    "8pm-6am": (20, 21, 22, 23, 0, 1, 2, 3, 4, 5),
}


def day_type_dates(day_type: str) -> int:
    """Dates of the day type in the period, counted in Python."""
    days = pd.date_range(START, END, freq="D")
    weekend = days.day_of_week >= 5
    return int((weekend if day_type == "Weekend" else ~weekend).sum())


def band_pickup_counts(engine, day_type: str, band: str, extra: str = "") -> dict[int, int]:
    """Valid trips per known pickup zone in one day type and time band, trip table alone."""
    hours = ", ".join(str(h) for h in BAND_HOURS[band])
    sql = f"""
        SELECT pickup_zone_id, COUNT(*) FROM trip
        WHERE {VALID} AND pickup_zone_id NOT IN (264, 265)
          AND {DAY_TYPE_RULES[day_type]}
          AND EXTRACT(HOUR FROM pickup_at) IN ({hours}) {extra}
        GROUP BY 1
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": START, "end": END}).all()
    return {int(z): int(n) for z, n in rows}


def check_band_top10(on_screen: pd.DataFrame, independent: dict[int, int], n_dates: int) -> None:
    """The 10 rows are the 10 largest counts; each average is count / dates of the day type."""
    check_top10(on_screen, independent)
    for row in on_screen.itertuples():
        assert abs(float(row.avg_trips) - independent[int(row.zone_id)] / n_dates) < 1e-9


def test_metric5_reconciles(engine):
    # Every day type and time band, All trips.
    for day_type in DAY_TYPE_RULES:
        for band in BAND_HOURS:
            df = top_pickup_zones_by_band(engine, START, END, "All trips", day_type, band)
            assert len(df) == 10
            check_band_top10(df, band_pickup_counts(engine, day_type, band),
                             day_type_dates(day_type))

    # Zone name and borough come from the zone table, looked up one by one.
    for row in df.itertuples():
        name, borough = scalar(
            engine, "SELECT ARRAY[zone_name, borough] FROM zone WHERE zone_id = :z",
            {"z": int(row.zone_id)})
        assert (row.zone_name, row.borough) == (name, borough)

    # Every other Trip type choice, at the screen's default Weekday 4-8pm.
    for trip_type, extra in TRIP_TYPE_RULES.items():
        check_band_top10(
            top_pickup_zones_by_band(engine, START, END, trip_type, "Weekday", "4-8pm"),
            band_pickup_counts(engine, "Weekday", "4-8pm", extra),
            day_type_dates("Weekday"))


def test_ac8_weekday_4_8pm_top_zones(engine):
    df = top_pickup_zones_by_band(engine, START, END, "All trips", "Weekday", "4-8pm")
    first, second = df.iloc[0], df.iloc[1]
    assert (int(first["zone_id"]), round(float(first["avg_trips"]), 1)) == (74, 84.8)
    assert (int(second["zone_id"]), round(float(second["avg_trips"]), 1)) == (75, 83.7)


# --- Issue #15: metric 11, revenue per trip hour by time band -----------------

def independent_band_pay(engine, start: date = START, end: date = END) -> dict[tuple, float]:
    """Metric 11 by another road: one query per trip type (no zone join) totals
    revenue and trip hours for each pickup hour, and Python adds the hours into bands."""
    out = {}
    for trip_type, extra in TRIP_TYPE_RULES.items():
        sql = f"""
            SELECT EXTRACT(HOUR FROM pickup_at)::int AS hour,
                   SUM(total_amount) - SUM(tip_amount) AS revenue,
                   EXTRACT(EPOCH FROM SUM(dropoff_at - pickup_at)) / 3600 AS trip_hours
            FROM trip WHERE {VALID} {extra}
            GROUP BY 1
        """
        with engine.connect() as conn:
            rows = conn.execute(text(sql), {"start": start, "end": end}).all()
        by_hour = {r.hour: (float(r.revenue), float(r.trip_hours)) for r in rows}
        for band, hours in BAND_HOURS.items():
            in_band = [by_hour[h] for h in hours if h in by_hour]
            out[trip_type, band] = sum(r for r, _ in in_band) / sum(t for _, t in in_band)
    return out


def test_metric11_reconciles(engine):
    """All 12 figures match the independent ones, highest pay first, for the
    default 12 months and for another period (so the date filter counts too)."""
    for start, end in [(START, END), (date(2024, 1, 1), date(2024, 12, 31))]:
        ind = independent_band_pay(engine, start, end)
        df = revenue_per_trip_hour_by_band(engine, start, end)
        pay = df["revenue_per_trip_hour"].astype(float).tolist()
        on_screen = dict(zip(zip(df["trip_type"], df["time_band"]), pay))
        assert len(df) == len(on_screen) == 12
        assert on_screen.keys() == ind.keys()
        for key, expected in ind.items():
            assert abs(on_screen[key] - expected) < 1e-4, (start, key)
        assert pay == sorted(pay, reverse=True)  # design.md: highest pay first


def test_ac17_12_rows_airport_6_10am_best(engine):
    """AC-17: 12 months -> 12 rows (3 trip types x 4 time bands); Airport's highest
    band is 6-10am at $134.20 per trip hour."""
    df = revenue_per_trip_hour_by_band(engine, START, END)
    assert len(df) == 12
    assert set(zip(df["trip_type"], df["time_band"])) == {
        (trip_type, band) for trip_type in TRIP_TYPE_RULES for band in BAND_HOURS}
    airport = df[df["trip_type"] == "Airport"].set_index("time_band")["revenue_per_trip_hour"]
    airport = airport.astype(float)
    assert airport.idxmax() == "6-10am"
    assert round(airport["6-10am"], 2) == 134.20


# --- Issue #7: metric 14, average trip speed by hour slot ---------------------


def independent_speeds(engine, extra: str = "") -> dict[tuple[int, int], float]:
    """Metric 14 by another road: total miles and total hours per slot straight
    from the trip table (no zone join), over valid trips with distance > 0.
    Only slots that have trips appear."""
    sql = f"""SELECT EXTRACT(ISODOW FROM pickup_at)::int AS dow,
                     EXTRACT(HOUR FROM pickup_at)::int AS hour,
                     SUM(distance_miles) AS miles,
                     EXTRACT(EPOCH FROM SUM(dropoff_at - pickup_at)) / 3600 AS hours
              FROM trip WHERE {VALID} AND distance_miles > 0 {extra}
              GROUP BY 1, 2"""
    with engine.connect() as conn:
        rows = conn.execute(text(sql), {"start": START, "end": END}).all()
    return {(int(d), int(h)): float(m) / float(hr) for d, h, m, hr in rows}


def _speed(df: pd.DataFrame, day: str, hour: int) -> float:
    row = df[(df["day"] == day) & (df["hour"] == hour)]
    assert len(row) == 1, f"expected one {day} {hour}:00 slot, got {len(row)}"
    return float(row["speed_mph"].iloc[0])


def test_metric14_reconciles(engine):
    """Every slot's speed equals the independent miles / hours, for every Trip
    type choice; a slot with no trips is blank (missing), never 0."""
    for trip_type, extra in {"All trips": "", **TRIP_TYPE_RULES}.items():
        df = avg_speed_per_slot(engine, START, END, trip_type)
        assert len(df) == 168
        independent = independent_speeds(engine, extra)
        for row in df.itertuples():
            key = (int(row.dow), int(row.hour))
            if key in independent:
                assert abs(float(row.speed_mph) - independent[key]) < 1e-9, (trip_type, key)
            else:
                assert pd.isna(row.speed_mph), (trip_type, key)


def test_ac21_speed_grid_slowest_fastest(engine):
    """AC-21: All trips, 12 months -> 168 slots; slowest Wednesday 4pm at 9.6 mph,
    fastest Wednesday 4am at 20.6 mph; Thursday 5pm 9.8 mph."""
    df = avg_speed_per_slot(engine, START, END, "All trips")
    assert len(df) == 168
    assert df[["dow", "hour"]].drop_duplicates().shape[0] == 168
    slowest = df.loc[df["speed_mph"].idxmin()]
    fastest = df.loc[df["speed_mph"].idxmax()]
    assert (slowest["day"], int(slowest["hour"]), round(float(slowest["speed_mph"]), 1)) == ("Wednesday", 16, 9.6)
    assert (fastest["day"], int(fastest["hour"]), round(float(fastest["speed_mph"]), 1)) == ("Wednesday", 4, 20.6)
    assert round(_speed(df, "Thursday", 17), 1) == 9.8


def test_ac22_airport_speed_blank_slot(engine):
    """AC-22: Airport, 12 months -> Thursday 5pm 16.3 mph; the one slot with no
    airport trips is blank, not 0."""
    df = avg_speed_per_slot(engine, START, END, "Airport")
    assert len(df) == 168
    assert round(_speed(df, "Thursday", 17), 1) == 16.3
    assert int(df["speed_mph"].isna().sum()) == 1
    assert not (df["speed_mph"] == 0).any()


# --- Issue #19: screen 4's tiles, against a year earlier and all trips ---------


def test_money_tiles_reconcile(engine):
    """Total revenue against a year earlier, the best revenue per trip hour
    against all trips, and the largest share against the same type's share a
    year earlier all match the independent per-type totals."""
    now = independent_money(engine)
    before = independent_money(engine, date(2024, 10, 1), date(2025, 9, 30))
    total = sum(v["revenue"] for v in now.values())
    total_before = sum(v["revenue"] for v in before.values())
    best = max(now, key=lambda t: now[t]["revenue"] / now[t]["hours"])
    largest = max(now, key=lambda t: now[t]["revenue"])

    tiles = money_tiles(engine, START, END).set_index("tile")
    assert list(tiles.index) == ["Total revenue", "Best per trip hour", "Largest share"]
    assert round(float(tiles.loc["Total revenue", "value"]), 2) == round(total, 2)
    assert round(float(tiles.loc["Total revenue", "compared_with"]), 2) == round(total_before, 2)

    assert tiles.loc["Best per trip hour", "name"] == best
    assert round(float(tiles.loc["Best per trip hour", "value"]), 4) == round(
        now[best]["revenue"] / now[best]["hours"], 4)
    all_hours = sum(v["hours"] for v in now.values())
    assert round(float(tiles.loc["Best per trip hour", "compared_with"]), 4) == round(
        total / all_hours, 4)

    assert tiles.loc["Largest share", "name"] == largest
    assert round(float(tiles.loc["Largest share", "value"]), 6) == round(
        now[largest]["revenue"] / total, 6)
    assert round(float(tiles.loc["Largest share", "compared_with"]), 6) == round(
        before[largest]["revenue"] / total_before, 6)


def test_money_tiles_have_no_year_earlier_before_the_data_starts(engine):
    """A range in 2023 has no year before it in the data: no comparison, not a
    comparison with a partial year."""
    tiles = money_tiles(engine, date(2023, 1, 1), date(2023, 12, 31)).set_index("tile")
    assert pd.isna(tiles.loc["Total revenue", "compared_with"])
    assert pd.isna(tiles.loc["Largest share", "compared_with"])
    assert not pd.isna(tiles.loc["Best per trip hour", "compared_with"])
