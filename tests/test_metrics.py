"""Tests for Issue #5: metrics 1 and 2 (average trips per hour slot; busiest
and quietest slots).

Reconciliation tests check each figure against an independent SQL answer that
reaches it another way. Acceptance tests check the Issue's AC lines.
"""

import calendar
from datetime import date

import pandas as pd
from sqlalchemy import text

from conftest import scalar
from dashboard.metrics import (
    avg_trips_per_day_by_month,
    avg_trips_per_slot,
    busiest_quietest_slots,
    revenue_by_trip_type,
    revenue_per_trip_and_hour,
    top_pickup_zones_by_band,
    top_routes,
    top_zones,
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
