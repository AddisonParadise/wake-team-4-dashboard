"""Make it yours, screen 6: Recommendations.

Every move the other screens recommend, on one screen, at their opening
filters: 1 Oct 2025 - 30 Sep 2026, All trips. Each number is checked against
an independent query of the trip table (the helpers in test_metrics.py and
test_screens.py, which never call dashboard/metrics.py).
"""

from functools import cache

from conftest import scalar
from test_metrics import (
    independent_band_pay,
    independent_day_type_hours,
    independent_money,
    independent_speeds,
    route_counts,
    zone_counts,
)
from test_screens import (
    CLOCK,
    expected_seasons_tiles,
    has_headline,
    open_screen,
    slot_averages,
    slot_name,
    weekday_4_8pm_pickups,
)

IN_WORDS = {"Airport": "airport trips", "Within Manhattan": "Manhattan trips",
            "Outer boroughs": "outer-borough trips"}


@cache
def screen6():
    """Recommendations at its defaults. Opened inside each test, so a missing screen fails it."""
    at = open_screen("Recommendations")
    assert not at.error, at.error[0].value
    return at


def zone_name(engine, zone_id: int) -> str:
    return scalar(engine, "SELECT zone_name FROM zone WHERE zone_id = :z", {"z": zone_id})


def best(values: dict):
    return max(values, key=values.get)


def test_takeaways_comes_last_after_the_evidence():
    at = screen6()
    screens = [r for r in at.sidebar.radio if r.label == "Screens"][0]
    assert list(screens.options) == ["The brief", "When", "Where", "Seasons", "Revenue",
                                     "Recommendations"]
    assert "Recommendations" in at.title[0].value
    # No filters here: the sidebar says which period and trips the moves cover.
    note = " ".join(c.value for c in at.sidebar.caption)
    assert "1 Oct 2025 - 30 Sep 2026" in note and "All trips" in note


def test_the_cover_leads_to_the_takeaways():
    at = open_screen("The brief")
    found = [b for b in at.button if "recommendations" in b.label.lower()]
    assert found, "The cover has no button to the recommendations"
    found[0].click().run()
    assert not at.exception
    assert [r for r in at.sidebar.radio if r.label == "Screens"][0].value == "Recommendations"


def test_takeaways_link_to_every_screen():
    labels = [b.label for b in screen6().button]
    for screen in ("When", "Where", "Seasons", "Revenue"):
        assert any(screen in label for label in labels), screen


def test_when_moves(engine):
    """Busiest and quietest slot, the weekday and weekend peaks, the slowest slot."""
    at = screen6()
    slots = slot_averages(engine)
    top, low = best(slots), min(slots, key=slots.get)
    assert has_headline(at, "Add cabs", slot_name(top), f"{slots[top]:.1f}",
                        "Cut", slot_name(low), f"{slots[low]:.1f}")

    hours = independent_day_type_hours(engine)
    weekday = best({h: hours.get(("Weekday", h), 0) for h in range(24)})
    weekend = best({h: hours.get(("Weekend", h), 0) for h in range(24)})
    assert has_headline(at, f"weekdays {CLOCK[weekday]}", f"{hours['Weekday', weekday]:.1f}",
                        f"weekends {CLOCK[weekend]}", f"{hours['Weekend', weekend]:.1f}")

    speeds = independent_speeds(engine)
    slowest = min(speeds, key=speeds.get)
    assert has_headline(at, "Allow extra time", slot_name(slowest),
                        f"{speeds[slowest]:.1f} miles per hour")


def test_where_moves(engine):
    """The top pickup zone and its share, where to wait weekdays 4-8pm, the top route."""
    at = screen6()
    pickups = zone_counts(engine, "pickup_zone_id")
    top = best(pickups)
    share = pickups[top] / sum(pickups.values())
    assert has_headline(at, f"Wait in {zone_name(engine, top)} first", f"{share:.1%}")

    band = weekday_4_8pm_pickups(engine)
    top = best(band)
    assert has_headline(at, "4-8pm", f"wait in {zone_name(engine, top)}", f"{band[top]:.1f}")

    routes = route_counts(engine)
    start, end = best(routes)
    assert has_headline(at, "Busiest route", zone_name(engine, start),
                        zone_name(engine, end), f"{routes[start, end]:,}")


def test_seasons_moves(engine):
    """2025's busiest month and its biggest holiday drop."""
    at = screen6()
    expected = expected_seasons_tiles(engine)
    month, busiest, _ = expected["Busiest month of 2025"]
    holiday, drop, _ = expected["Biggest holiday drop of 2025"]
    assert has_headline(at, "Staff up", month, f"{busiest:,.0f}")
    assert has_headline(at, "Run fewer cabs", holiday, f"{abs(drop):.1f}%")


def test_money_moves(engine):
    """The trip type and the time band that pay most per trip hour."""
    at = screen6()
    money = independent_money(engine)
    per_hour = {t: m["revenue"] / m["hours"] for t, m in money.items()}
    top = best(per_hour)
    assert has_headline(at, f"Chase {IN_WORDS[top]}", f"${per_hour[top]:,.2f}")

    bands = independent_band_pay(engine)
    trip_type, band = best(bands)
    assert has_headline(at, "Best paying window", IN_WORDS[trip_type], band,
                        f"${bands[trip_type, band]:,.2f}")
