"""Every headline, number tile, and chart on the dashboard, in one house style.

design.md states the style rules in words; this module is where they live in
code. Views call these helpers instead of drawing charts directly, so a view
built by any teammate, in any session, looks like the rest of the dashboard.
To change the look, change the rule in design.md and the matching line here
(and the theme in .streamlit/config.toml), never one view at a time.
In Make it yours the look is the team's to change: change it here and in
design.md in the same commit.

Number kinds: "money" ($1,234, or $5.65 under $10), "count" (1,234),
"percent" (12.3%, from a fraction such as 0.123), "cents" ($42.64, for revenue
per trip and per trip hour), "decimal" (132.9, for averages and speeds).
"""

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# The accent marks what the headline is about; everything else is neutral.
# Red is kept for a loss or a miss. The accent matches primaryColor in
# .streamlit/config.toml.
ACCENT = "#1F5FA8"
NEUTRAL = "#B4BAC1"
NEGATIVE = "#B23B3B"
TEXT = "#1F2933"

# d3 formats for chart labels, Python formats for headline numbers. Money
# under $10 keeps its cents: a $5.65 average order must not read as $6.
_D3 = {"money": "$,.0f", "count": ",.0f", "percent": ".1%", "cents": "$,.2f", "decimal": ",.1f"}
_PY = {
    "money": "${:,.0f}", "count": "{:,.0f}", "percent": "{:.1%}",
    "cents": "${:,.2f}", "decimal": "{:,.1f}",
}


def _kind(kind: str, largest: float) -> str:
    return "cents" if kind == "money" and abs(largest) < 10 else kind


def fmt(value, kind: str) -> str:
    """One number written the house way, for headlines and captions."""
    return _PY[_kind(kind, float(value))].format(float(value))


def _text(words: str) -> str:
    """Keep dollar signs as dollar signs (Streamlit reads a pair as a formula)."""
    return words.replace("$", "\\$")


def takeaway(sentence: str) -> None:
    """The one sentence a screen opens with."""
    st.header(_text(sentence))


def headline(takeaway: str, note: str = "") -> None:
    """A section's headline: the takeaway as a sentence, then what it measures.

    takeaway: the answer, with its number ("The South earns 35% of sales").
    note: the metric, its period, and its filters, from the spec.
    """
    st.subheader(_text(takeaway))
    if note:
        st.caption(_text(note))


def kpi_row(tiles: list[dict]) -> None:
    """A row of headline numbers, each against a comparison.

    Each tile is {"label", "value", "kind"} plus, optionally, "delta" (the
    change against the comparison, same kind, written to the same precision
    as the value) and "versus" (what it is compared with, such as "vs last
    year"). A fall shows in red, as a loss; a rise in gray, since design.md
    allows no other color. "neutral": True shows any change in gray, for a
    comparison that is neither good nor bad.
    "delta_kind": "points" writes a change in a share as percentage points
    (0.04 -> "+4.0 pts"), since 45.1% to 49.1% is not a 4.0% rise.
    "unit" is written after the value and the change (" mph").
    "note" takes the place of the change, in gray with no arrow, for a value
    that is already a comparison ("vs same weekday").
    """
    for column, tile in zip(st.columns(len(tiles)), tiles):
        delta = tile.get("note")
        is_loss = tile.get("delta") is not None and float(tile["delta"]) < 0
        if tile.get("delta") is not None:
            sign = "+" if float(tile["delta"]) >= 0 else "-"
            if tile.get("delta_kind") == "points":
                delta = sign + f"{abs(float(tile['delta'])) * 100:.1f} pts"
            else:
                precision = _kind(tile["kind"], float(tile["value"]))
                delta = sign + _PY[precision].format(abs(float(tile["delta"])))
                delta += tile.get("unit", "")
            if tile.get("versus"):
                delta += f" {tile['versus']}"
        column.metric(
            tile["label"], fmt(tile["value"], tile["kind"]) + tile.get("unit", ""), delta,
            # "normal" draws a fall in red; "off" draws it in gray.
            delta_color="normal" if is_loss and not tile.get("neutral") else "off",
            delta_arrow="off" if tile.get("note") else "auto",
        )


def ranked_bar(
    df: pd.DataFrame,
    label: str,
    value: str,
    kind: str = "money",
    highlight: str | None = None,
    top: int = 10,
) -> go.Figure:
    """Items ranked by size: horizontal bars, largest at the top.

    The highlighted item (the largest, unless named) gets the accent color;
    the rest stay neutral. Each bar carries its value, so the chart needs no
    axis numbers or gridlines.
    """
    data = df.nlargest(top, value)
    focus = highlight if highlight is not None else data.iloc[0][label]
    colors = [ACCENT if item == focus else NEUTRAL for item in data[label]]
    d3 = _D3[_kind(kind, data[value].abs().max())]
    fig = px.bar(data, x=value, y=label, orientation="h")
    fig.update_traces(
        marker_color=colors,
        texttemplate=f"%{{x:{d3}}}",
        textposition="outside",
        cliponaxis=False,
        hovertemplate=f"%{{y}}: %{{x:{d3}}}<extra></extra>",
    )
    fig.update_yaxes(categoryorder="total ascending", title=None)
    fig.update_xaxes(visible=False, rangemode="tozero")
    return _house(fig, height=max(240, 34 * len(data) + 60))


def trend_line(df: pd.DataFrame, date: str, value: str, kind: str = "money") -> go.Figure:
    """Change over time: one line in the accent color, the latest value labeled."""
    data = df.sort_values(date)
    d3 = _D3[_kind(kind, data[value].abs().max())]
    fig = px.line(data, x=date, y=value)
    fig.update_traces(
        line={"color": ACCENT, "width": 3},
        hovertemplate=f"%{{x}}: %{{y:{d3}}}<extra></extra>",
    )
    last = data.iloc[-1]
    fig.add_annotation(
        x=last[date], y=last[value], text=fmt(last[value], kind),
        showarrow=False, xanchor="left", xshift=8, font={"color": ACCENT, "size": 14},
    )
    fig.update_xaxes(title=None, showgrid=False)
    fig.update_yaxes(title=None, tickformat=d3, gridcolor="#ECEEF1")
    return _house(fig, height=320)


def compare_lines(
    df: pd.DataFrame, x: str, value: str, group: str, highlight: str,
    kind: str = "count", mark_peaks: tuple = (),
) -> go.Figure:
    """A few groups over time: one line each, named at its right-hand end.

    Rows come in the order they are drawn. The highlighted group gets the
    accent color. mark_peaks names the groups whose highest point is labeled.
    """
    d3 = _D3[_kind(kind, df[value].abs().max())]
    fig = go.Figure()
    for name, data in df.groupby(group, sort=False):
        focus = name == highlight
        color = ACCENT if focus else NEUTRAL
        words = ACCENT if focus else "#66707A"
        fig.add_scatter(
            x=data[x], y=data[value], mode="lines", name=str(name),
            line={"color": color, "width": 3 if focus else 2},
            hovertemplate=f"{name}, %{{x}}: %{{y:{d3}}}<extra></extra>",
        )
        last = data.iloc[-1]
        fig.add_annotation(
            x=last[x], y=last[value], text=str(name), showarrow=False,
            xanchor="left", xshift=8, font={"color": words, "size": 14},
        )
        if name in mark_peaks:
            peak = data.loc[data[value].idxmax()]
            fig.add_annotation(
                x=peak[x], y=peak[value], text=f"{peak[x]}: {fmt(peak[value], kind)}",
                showarrow=False, yshift=14, font={"color": words, "size": 14},
            )
    fig.update_xaxes(
        showgrid=False, categoryorder="array", categoryarray=list(dict.fromkeys(df[x])),
    )
    fig.update_yaxes(tickformat=_D3["count"], gridcolor="#ECEEF1", rangemode="tozero")
    return _house(fig, height=340).update_layout(margin={"l": 0, "r": 90, "t": 20, "b": 0})


def heat_map(
    df: pd.DataFrame, x: str, y: str, value: str, kind: str = "decimal",
    shade: str = ACCENT, dark_is_low: bool = False,
) -> go.Figure:
    """A grid, darker for more (or, with dark_is_low, for less).

    Rows come in the order they are drawn, top first.

    A missing value stays blank. shade is the darkest color.
    """
    across, down = list(dict.fromkeys(df[x])), list(dict.fromkeys(df[y]))
    grid = df.pivot(index=y, columns=x, values=value).loc[down, across]
    fig = go.Figure(go.Heatmap(
        z=grid.to_numpy(dtype=float), x=across, y=down, xgap=2, ygap=2,
        colorscale=[[0, "#EEF1F4"], [1, shade]], reversescale=dark_is_low, hoverongaps=False,
        colorbar={"thickness": 12, "outlinewidth": 0},
        hovertemplate=f"%{{y}} %{{x}}: %{{z:{_D3[kind]}}}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False)
    return _house(fig, height=320)


def zone_map(
    df: pd.DataFrame, zones: dict, zone_id: str, label: str, value: str,
) -> go.Figure:
    """Trips by taxi zone, darker for more, with the busiest zone labeled.

    zones is the city's boundary file, loaded from data/taxi_zones.geojson.
    Shading runs on a x10 scale: one zone has so many trips that on an even
    scale every other zone would look empty. Hovering shows the real count.
    """
    # The file repeats a few zone numbers; join their outlines into one area.
    areas = {}
    for shape in zones["features"]:
        key = int(shape["properties"]["locationid"])
        geometry = shape["geometry"]
        parts = geometry["coordinates"]
        areas.setdefault(key, []).extend(
            parts if geometry["type"] == "MultiPolygon" else [parts]
        )
    outlines = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": key, "properties": {},
         "geometry": {"type": "MultiPolygon", "coordinates": parts}}
        for key, parts in areas.items()
    ]}
    ticks = [1, 10, 100, 1_000, 10_000, 100_000]
    fig = go.Figure(go.Choroplethmap(
        geojson=outlines, locations=df[zone_id],
        z=[math.log10(max(float(v), 1)) for v in df[value]],
        customdata=df[[label, value]],
        colorscale=[[0, "#EEF1F4"], [1, ACCENT]], zmin=0,
        marker={"line": {"color": "white", "width": 0.5}},
        colorbar={"thickness": 12, "outlinewidth": 0, "title": "Trips",
                  "tickvals": [math.log10(t) for t in ticks],
                  "ticktext": [f"{t:,}" for t in ticks]},
        hovertemplate="%{customdata[0]}: %{customdata[1]:,.0f}<extra></extra>",
    ))
    zoom, center = 9.55, {"lat": 40.71, "lon": -73.97}
    # The label sits a fixed number of pixels from the map's center, so the
    # map does not drag or zoom (which also leaves the wheel free to scroll).
    top = df.loc[df[value].idxmax()]
    right, up = _pixels_from(center, _middle(areas[int(top[zone_id])]), zoom)
    fig.add_annotation(
        x=0.5, y=0.5, xref="paper", yref="paper", xshift=right, yshift=up,
        text=f"<b>{top[label]}</b><br>{fmt(top[value], 'count')} trips",
        ax=-130, ay=-40, xanchor="right", align="right",
        arrowhead=2, arrowcolor=TEXT, bgcolor="white", font={"color": TEXT, "size": 15},
    )
    fig.update_layout(dragmode=False, map={"style": "white-bg", "zoom": zoom, "center": center})
    return _house(fig, height=730)


def _middle(parts: list) -> tuple[float, float]:
    """The middle (longitude, latitude) of a zone's largest outline."""
    best = (0.0, 0.0, 0.0)
    for part in parts:
        ring = part[0]
        area = lon = lat = 0.0
        x0, y0 = ring[0][:2]
        for a, b in zip(ring, ring[1:]):
            ax, ay, bx, by = a[0] - x0, a[1] - y0, b[0] - x0, b[1] - y0
            cross = ax * by - bx * ay
            area += cross / 2
            lon += (ax + bx) * cross / 6
            lat += (ay + by) * cross / 6
        if abs(area) > best[0]:
            best = (abs(area), x0 + lon / area, y0 + lat / area)
    return best[1], best[2]


def _pixels_from(center: dict, point: tuple[float, float], zoom: float) -> tuple[float, float]:
    """How far right of and above the map's center a point is drawn."""
    world = 512 * 2 ** zoom

    def height(lat: float) -> float:
        return math.asinh(math.tan(math.radians(lat))) / (2 * math.pi) * world

    right = (point[0] - center["lon"]) / 360 * world
    return right, height(point[1]) - height(center["lat"])


def show(fig: go.Figure) -> None:
    """Put a chart on the page, full width, without the toolbar."""
    st.plotly_chart(fig, width="stretch", config={
        "displayModeBar": False, "scrollZoom": False,
    })


def nothing_to_show(what: str = "these filters") -> None:
    """The note shown when a filter leaves no rows."""
    st.info(f"No data for {what}. Widen the filters to see results.")


def _house(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 0, "r": 60, "t": 10, "b": 0},
        plot_bgcolor="white",
        paper_bgcolor="white",
        font={"color": TEXT, "size": 14},
        showlegend=False,
    )
    return fig
