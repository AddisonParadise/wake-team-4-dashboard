"""A clickable mockup of the four screens in design.md, with made-up numbers.

Run it with:  streamlit run mockup.py

It never connects to the database. The figures spec.md promises are typed in;
the rest are invented. The date range and trip type change the captions only.
"""

import datetime as dt
import json
import random
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import charts

st.set_page_config(page_title="Mockup", layout="wide", initial_sidebar_state=340)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOURS = [f"{h % 12 or 12}{'am' if h < 12 else 'pm'}" for h in range(24)]
BANDS = ["6-10am", "10am-4pm", "4-8pm", "8pm-6am"]
TYPES = ["All trips", "Airport", "Within Manhattan", "Outer boroughs"]
FIRST, LAST = dt.date(2023, 1, 1), dt.date(2026, 9, 30)

NUMBER = st.column_config.NumberColumn
ONE_DECIMAL = NUMBER(format="%.1f")
COUNT = NUMBER(format="localized")
SHARE = NUMBER(format="%.1f%%")
CENTS = NUMBER(format="$%.2f")


def table(rows, **columns):
    st.dataframe(rows, hide_index=True, width="stretch", height="content",
                 column_config={k.replace("_", " "): v for k, v in columns.items()})


def date_filter(screen):
    """The date range, written out for captions."""
    picked = st.sidebar.date_input(
        "Date range", (dt.date(2025, 10, 1), LAST), min_value=FIRST, max_value=LAST,
        format="MM/DD/YYYY", key=f"dates_{screen}",
    )
    ends = list(picked) if isinstance(picked, (tuple, list)) else [picked]
    return " - ".join(f"{d.day} {d:%b %Y}" for d in ends)


def type_filter(screen):
    return st.sidebar.selectbox("Trip type", TYPES, key=f"type_{screen}")


# ---- Made-up numbers -------------------------------------------------------

WEEKDAY = [13, 8, 5, 3.2, 4, 8, 22, 46, 62, 66, 68, 71,
           76, 80, 90, 108, 117, 122.1, 112, 88, 66, 50, 37, 25]
WEEKEND = [34, 27, 20, 13, 10, 8, 11, 18, 29, 42, 54, 63,
           69, 73, 77, 80, 81.2, 80, 77, 70, 62, 56, 50, 43]
DAY_WEIGHT = [0.92, 1.0, 1.02, 132.9 / 122.1, 2.06 - 132.9 / 122.1, 1.1, 0.9]
THREE_AM = [3.4, 2.7, 2.9, 3.3, 3.7]
SPEED = [15.8, 16.6, 17.5, 18.4, 19.0, 18.5, 15.6, 12.4, 11.2, 11.1, 11.0, 10.9,
         10.8, 10.7, 10.3, 10.1, 9.9, 10.0, 10.5, 11.4, 12.5, 13.4, 14.2, 15.0]
DAY_SPEED = [0.3, 0.0, -0.3, -0.2, 0.0, 0.8, 1.2]


def slots():
    rows = []
    for d, day in enumerate(DAYS):
        for h, hour in enumerate(HOURS):
            trips = (WEEKDAY if d < 5 else WEEKEND)[h] * DAY_WEIGHT[d]
            if d < 5 and h == 3:
                trips = THREE_AM[d]
            speed = SPEED[h] + DAY_SPEED[d]
            if (d, h) == (2, 4):
                speed = 20.6
            rows.append((day, hour, f"{day} {hour}", round(trips, 1), round(speed, 1)))
    return pd.DataFrame(rows, columns=["Day", "Hour", "Slot", "Trips per hour", "Speed"])


@st.cache_data
def outlines():
    path = Path(__file__).parent / "data" / "taxi_zones.geojson"
    return json.loads(path.read_text(encoding="utf-8"))


PICKUPS = {74: 134715, 75: 96200, 41: 28900, 166: 27400, 95: 22100,
           82: 20800, 97: 16900, 42: 13200, 43: 11800, 244: 9700}
DROPOFFS = {75: 30067, 74: 25600, 236: 23900, 238: 18700, 41: 17900,
            42: 17100, 263: 15800, 166: 14200, 141: 12600, 237: 12100}
MERGED = {56: "Corona (zones 56 and 57)",
          103: "Governor's, Ellis and Liberty Islands (zones 103 to 105)"}


def zones(top, total, corona):
    """Trips for every map area: the top zones as typed, the rest shared out."""
    rows = {int(f["properties"]["locationid"]): f["properties"] for f in outlines()["features"]}
    rng = random.Random(len(top) + total)
    rest = [z for z in rows if z not in top and z != 56]
    weight = {z: rng.random() ** 3 + 0.002 for z in rest}
    left = (total - sum(top.values()) - corona) / sum(weight.values())
    limit = min(top.values()) * 0.9
    trips = {**{z: int(min(w * left, limit)) for z, w in weight.items()}, **top, 56: corona}
    return pd.DataFrame([
        {"id": z, "Zone": MERGED.get(z, f"{p['zone']} ({z})"), "Borough": p["borough"],
         "Trips": trips[z]}
        for z, p in rows.items()
    ])


# ---- Screens ---------------------------------------------------------------

def when():
    period, trip_type = date_filter("when"), type_filter("when")
    about = f"{period} | {trip_type}"
    data = slots()
    trips = data["Trips per hour"]
    top = data.nlargest(10, "Trips per hour")
    low = data.nsmallest(10, "Trips per hour")

    charts.takeaway("Demand peaks Thursday at 5pm, at 132.9 trips per hour; "
                    "the quietest slot is Tuesday at 3am, at 2.7.")
    charts.kpi_row([
        {"label": "Busiest: Thursday 5pm", "value": 132.9, "kind": "decimal",
         "delta": 132.9 - trips.mean(), "versus": "vs average slot", "neutral": True},
        {"label": "Quietest: Tuesday 3am", "value": 2.7, "kind": "decimal",
         "delta": 2.7 - trips.mean(), "versus": "vs average slot", "neutral": True},
        {"label": "Weekday peak: 5pm", "value": 122.1, "kind": "decimal",
         "delta": 122.1 - 81.2, "versus": "vs weekend peak", "neutral": True},
        {"label": "Slowest (mph): Wednesday 4pm", "value": 9.6, "kind": "decimal",
         "delta": 9.6 - 11.8, "versus": "vs average speed", "neutral": True},
    ])

    charts.headline("Thursday 5pm is the busiest hour, at 132.9 trips",
                    f"Average trips started per hour | {about} | darker = more trips")
    charts.show(charts.heat_map(data, "Hour", "Day", "Trips per hour"))

    charts.headline("Add drivers Thursday 5pm (132.9); cut first Tuesday 3am (2.7)",
                    f"Average trips per hour, 10 busiest and 10 quietest slots | {about}")
    left, right = st.columns(2)
    for column, name, rows in ((left, "Busiest slots", top), (right, "Quietest slots", low)):
        with column:
            table(rows[["Slot", "Trips per hour"]].rename(columns={"Slot": name}),
                  Trips_per_hour=ONE_DECIMAL)

    charts.headline("Weekdays peak at 5pm (122.1 trips); weekends at 4pm (81.2)",
                    f"Average trips per hour on a weekday and on a weekend day | {about}")
    curves = pd.DataFrame(
        [(h, "Weekday", v) for h, v in zip(HOURS, WEEKDAY)]
        + [(h, "Weekend", v) for h, v in zip(HOURS, WEEKEND)],
        columns=["Hour", "Day type", "Trips"])
    charts.show(charts.compare_lines(curves, "Hour", "Trips", "Day type", "Weekday",
                                     kind="decimal", mark_peaks=("Weekday", "Weekend")))

    charts.headline("Traffic is slowest Wednesday at 4pm, at 9.6 miles per hour",
                    f"Average trip speed (miles / hours) | {about} | darker = slower; "
                    "blank = no trips in that slot")
    charts.show(charts.heat_map(data, "Hour", "Day", "Speed", shade="#4A525B",
                                dark_is_low=True))


def where():
    period, trip_type = date_filter("where"), type_filter("where")
    about = f"{period} | {trip_type}"
    pickups, dropoffs = zones(PICKUPS, 506609, 611), zones(DROPOFFS, 502568, 1870)
    name = dict(zip(pickups["id"], pickups["Zone"]))

    charts.takeaway("East Harlem North starts 26.6% of trips, so it is the first place "
                    "for drivers to wait.")
    charts.kpi_row([
        {"label": "Top pickup zone: East Harlem North", "value": 134715, "kind": "count",
         "delta": 4210, "versus": "vs a year earlier"},
        {"label": "Top drop-off zone: East Harlem South", "value": 30067, "kind": "count",
         "delta": -1240, "versus": "vs a year earlier"},
        {"label": "Top route: East Harlem North to South", "value": 21312, "kind": "count",
         "delta": -380, "versus": "vs a year earlier"},
    ])

    words = st.empty()
    shown = st.radio("Map shows", ["Pickups", "Drop-offs"], horizontal=True)
    chosen = pickups if shown == "Pickups" else dropoffs
    most = chosen.loc[chosen["Trips"].idxmax()]
    with words.container():
        charts.headline(
            f"{most['Zone']} has the most {shown.lower()}, at {charts.fmt(most['Trips'], 'count')}",
            f"Trips by taxi zone | {about} | darker = more trips, each step ten times the last")
    charts.show(charts.zone_map(chosen, outlines(), "id", "Zone", "Trips"))

    charts.headline("East Harlem North leads pickups (134,715), South drop-offs (30,067)",
                    f"Trips, top 10 zones at each end | {about}")
    left, right = st.columns(2)
    for column, title, rows in ((left, "Pickups", pickups), (right, "Drop-offs", dropoffs)):
        with column:
            st.markdown(f"**{title}**")
            charts.show(charts.ranked_bar(rows, "Zone", "Trips", kind="count"))

    words = st.empty()
    left, right = st.columns(2)
    day_type = left.selectbox("Day type", ["Weekday", "Weekend"])
    band = right.selectbox("Time band", BANDS, index=2)
    scale = (1 if day_type == "Weekday" else 0.7) * dict(zip(BANDS, [0.6, 1.3, 1, 0.5]))[band]
    daily = [84.8, 83.7, 19.6, 17.9, 14.8, 13.1, 11.4, 9.2, 8.5, 6.9]
    boroughs = dict(zip(pickups["id"], pickups["Borough"]))
    rows = pd.DataFrame([
        {"Zone": name[z], "Borough": boroughs[z], "Trips per day": round(v * scale, 1)}
        for z, v in zip(PICKUPS, daily)])
    with words.container():
        charts.headline(f"{day_type}s {band}, wait in East Harlem North "
                        f"({rows['Trips per day'][0]} trips a day)",
                        f"Average trips per day, top 10 pickup zones | {about}")
    table(rows, Trips_per_day=ONE_DECIMAL)

    charts.headline("The top route carries 21,312 trips, 4.2% of the total",
                    f"Trips and share of trips with both zones known, top 10 routes | {about}")
    routes = [(74, 75, 21312), (75, 74, 14200), (74, 42, 11900), (75, 236, 11400),
              (74, 41, 10800), (75, 263, 9600), (74, 236, 9100), (74, 263, 7300),
              (74, 238, 6800), (75, 238, 6100)]
    table(pd.DataFrame([{"From": name[a], "To": name[b], "Trips": n, "Share": n / 502155 * 100}
                        for a, b, n in routes]), Trips=COUNT, Share=SHARE)


def seasons():
    st.sidebar.caption("No filters: always 1 Jan 2023 - 30 Sep 2026.")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    years = {
        "2023": [2180, 2260, 2290, 2230, 2280, 2240, 2020, 1990, 2150, 2240, 2180, 2110],
        "2024": [1790, 1840, 1860, 1840, 1910, 1800, 1640, 1620, 1780, 1810, 1740, 1730],
        "2025": [1498, 1560, 1590, 1600, 1655, 1570, 1440, 1410, 1520, 1550, 1490, 1480],
        "2026": [1330, 1370, 1410, 1420, 1450, 1390, 1270, 1250, 1360],
    }
    this, last = sum(years["2026"]) / 9, sum(years["2025"][:9]) / 9

    charts.takeaway(f"2026 is running at {charts.fmt(this, 'count')} trips a day, "
                    f"{charts.fmt(1 - this / last, 'percent')} below the same months of 2025; "
                    "the biggest holiday drop is Christmas 2025, at 61.6%.")
    charts.kpi_row([
        {"label": "2026 trips per day", "value": this, "kind": "count",
         "delta": this - last, "versus": "vs same months of 2025"},
        {"label": "Busiest month of 2025: May", "value": 1655, "kind": "count",
         "delta": 1655 - sum(years["2025"]) / 12, "versus": "vs 2025 average",
         "neutral": True},
        {"label": "Biggest drop: Christmas 2025 vs other Thursdays", "value": -0.616,
         "kind": "percent"},
    ])

    charts.headline("May is the busiest month of 2025, at 1,655 trips a day",
                    "Average trips per day by month | Jan 2023 - Sep 2026 (45 months)")
    lines = pd.DataFrame([(m, y, v) for y, vs in years.items() for m, v in zip(months, vs)],
                         columns=["Month", "Year", "Trips"])
    charts.show(charts.compare_lines(lines, "Month", "Trips", "Year", "2025",
                                     mark_peaks=("2025",)))

    charts.headline("Christmas 2025 cut trips by 61.6%",
                    "Trips against the same weekday that month | blank = not yet in the data")
    holidays = {"New Year's Day": [-34.2, -31.0, -36.5, -33.8],
                "Memorial Day": [-29.4, -27.8, -31.1, -30.2],
                "Independence Day": [-36.1, -38.4, -39.7, -21.5],
                "Labor Day": [-28.0, -30.6, -29.9, -31.3],
                "Thanksgiving": [-49.5, -51.2, -52.8, None],
                "Christmas": [-58.3, -60.1, -61.6, None]}
    table(pd.DataFrame([
        {"Holiday": h, **{y: "" if v is None else f"{v:.1f}%" for y, v in zip(years, vs)}}
        for h, vs in holidays.items()]),
        **{y: st.column_config.TextColumn(alignment="right") for y in years})


def money():
    period = date_filter("money")
    kinds = pd.DataFrame({
        "Trip type": ["Outer boroughs", "Within Manhattan", "Airport"],
        "Trips": [208921, 275352, 17882],
        "Revenue": [5594540, 5026516, 762420],
        "Share": [0.491, 0.442, 0.067],
        "Per trip": [26.78, 18.25, 42.64],
        "Per hour": [74.11, 81.44, 119.88],
    })

    charts.takeaway("Airport trips pay best for the time, at $119.88 per trip hour, "
                    "but bring in only 6.7% of revenue.")
    charts.kpi_row([
        {"label": "Total revenue", "value": 11383476, "kind": "money",
         "delta": -916524, "versus": "vs a year earlier"},
        {"label": "Best per trip hour: Airport", "value": 119.88, "kind": "cents",
         "delta": 40.59, "versus": "vs all trips", "neutral": True},
        {"label": "Largest share: Outer boroughs", "value": 0.491, "kind": "percent",
         "delta": 0.013, "versus": "of revenue vs a year earlier", "neutral": True},
    ])

    charts.headline("Airport trips earn $119.88 per trip hour, the most of any type",
                    f"Revenue excludes tips | {period}")
    st.info("Counts only time with a rider aboard. It leaves out waiting for fares and empty "
            "drives back, so it is not earnings per shift hour.")
    left, right = st.columns(2)
    for column, title, value in ((left, "Revenue per trip hour", "Per hour"),
                                 (right, "Revenue per trip", "Per trip")):
        with column:
            st.markdown(f"**{title}**")
            charts.show(charts.ranked_bar(kinds, "Trip type", value, kind="cents",
                                          highlight="Airport"))

    charts.headline("Outer-borough trips bring in 49.1% of revenue",
                    f"Share of revenue by trip type, excluding tips | {period}")
    charts.show(charts.ranked_bar(kinds, "Trip type", "Share", kind="percent"))
    rows = kinds[["Trip type", "Trips", "Revenue"]].assign(
        Revenue=[charts.fmt(v, "money") for v in kinds["Revenue"]], Share=kinds["Share"] * 100)
    table(rows, Trips=COUNT, Share=SHARE,
          Revenue=st.column_config.TextColumn(alignment="right"))

    charts.headline("Airport trips pay most at 6-10am, at $134.20 per trip hour",
                    f"Revenue per trip hour by trip type and time band, excluding tips | {period}")
    hourly = {"Airport": [134.20, 112.45, 108.30, 128.75],
              "Within Manhattan": [80.15, 78.60, 79.90, 88.35],
              "Outer boroughs": [72.40, 70.85, 73.20, 82.10]}
    table(pd.DataFrame([
        {"Trip type": t, "Time band": b, "Revenue per trip hour": v}
        for t, vs in hourly.items() for b, v in zip(BANDS, vs)
    ]).sort_values("Revenue per trip hour", ascending=False),
        Revenue_per_trip_hour=CENTS)


SCREENS = {"When": when, "Where": where, "Seasons": seasons, "Money": money}

st.warning("Mockup: made-up numbers")
screen = st.sidebar.radio("Screens", list(SCREENS))
st.sidebar.subheader("Filters")
SCREENS[screen]()
