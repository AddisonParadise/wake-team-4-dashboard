"""Tests for Issue #5: metrics 1 and 2 (average trips per hour slot; busiest
and quietest slots).

Reconciliation tests check each figure against an independent SQL answer that
reaches it another way. Acceptance tests check the Issue's AC lines.
"""

from datetime import date

import pandas as pd
from sqlalchemy import text

from conftest import scalar
from dashboard.metrics import avg_trips_per_slot, busiest_quietest_slots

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
