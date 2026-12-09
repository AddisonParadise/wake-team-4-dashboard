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

from dashboard import brand

# The accent marks what the headline is about; everything else is neutral.
# Red is kept for a loss or a miss. The accent matches primaryColor in
# .streamlit/config.toml.
# The accent is fresh asphalt and the neutral is worn asphalt; cab yellow is the
# paint on top, never the only thing telling two items apart (it is too pale on white).
ACCENT = brand.INK
NEUTRAL = "#8E8B84"
YELLOW = brand.YELLOW
NEGATIVE = "#B23B3B"
TEXT = brand.INK
# A map with nothing on it but the page color.
PAPER_MAP = {"version": 8, "sources": {}, "layers": [
    {"id": "page", "type": "background", "paint": {"background-color": "#FFFDF7"}}]}
FONT = "Overpass, sans-serif"
DEMAND = [[0, "#FFF0C4"], [0.5, YELLOW], [1, ACCENT]]  # pale, cab yellow, asphalt
# Speed: near-white to near-black in even steps, so close values still look different.
GRAYS = [[0, "#F7F6F3"], [0.25, "#D2D0CB"], [0.5, "#9C9A95"], [0.75, "#5E6166"],
         [1, "#1E2227"]]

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


def takeaway(name: str, sentence: str) -> None:
    """A screen's name, then the one sentence it opens with."""
    st.title(name, anchor=False)
    st.header(_text(sentence), anchor=False)


def headline(takeaway: str, note: str = "") -> None:
    """A section's headline: the takeaway as a sentence, then what it measures.

    takeaway: the answer, with its number ("The South earns 35% of sales").
    note: the metric, its period, and its filters, from the spec.
    """
    st.subheader(_text(takeaway), anchor=False)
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
    """Items ranked by size: horizontal bars drawn as roads, largest at the top.

    The road is exactly as long as the value. Only the largest road carries a
    cab, so the eye goes to the leader and the other roads stay plain.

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
        hovertemplate=f"%{{y}}: %{{x:{d3}}}<extra></extra>",
    )
    longest, row = float(data[value].max()), 64  # row: pixels per bar
    road, cab = 30 / row, 32 / row  # heights, as shares of a row
    shared = {"xref": "x", "yref": "y", "yanchor": "middle", "layer": "above",
              "sizing": "stretch"}
    leader = data.iloc[0][label]
    for name, amount in zip(data[label], data[value].astype(float)):
        lines = (ACCENT, YELLOW) if name == focus else (NEUTRAL, "#FFFFFF")
        fig.add_layout_image(source=brand.road(*lines), x=0, y=name, xanchor="left",
                             sizex=amount, sizey=road, **shared)
        # On a road too short to hold it, the cab would hide the road's length,
        # so it has just driven off the end instead.
        short = amount < 0.22 * longest
        if name == leader:
            fig.add_layout_image(source=brand.CAB_AT_START if short else brand.CAB_AT_END,
                                 x=amount, y=name, xanchor="left" if short else "right",
                                 sizex=longest, sizey=cab, **shared)
        fig.add_annotation(x=amount, y=name, showarrow=False, xanchor="left",
                           xshift=cab * row * brand.CAB_ASPECT + 6
                           if short and name == leader else 6,
                           text=f"<b>{fmt(amount, _kind(kind, longest))}</b>")
        # Names sit above the roads, so the roads get the chart's full width.
        fig.add_annotation(x=0, y=name, showarrow=False, xanchor="left", yanchor="bottom",
                           yshift=15, xshift=-3, text=name)
    fig.update_yaxes(categoryorder="total ascending", title=None, showticklabels=False,
                     showgrid=False, range=[-0.35, len(data) - 0.3])
    fig.update_xaxes(visible=False, range=[0, longest * 1.22 or 1])
    fig.update_layout(bargap=1 - road)
    return _house(fig, height=row * len(data) + 10).update_layout(
        margin={"l": 4, "r": 0, "t": 5, "b": 5})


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
    fig.update_yaxes(title=None, tickformat=d3, gridcolor="#EDE6D3")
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
    # Where each line's name goes: pixels up or down, so close neighbors do not overlap.
    ends = sorted(((data[x].iloc[-1], data[value].iloc[-1], name)
                   for name, data in df.groupby(group, sort=False)), key=lambda end: end[1])
    nudge = {name: 0 for _, _, name in ends}
    for (x_low, low, below), (x_high, high, above) in zip(ends, ends[1:]):
        if x_low == x_high and high - low < 0.07 * df[value].max():
            nudge[below], nudge[above] = nudge[below] - 9, nudge[above] + 9
    for name, data in df.groupby(group, sort=False):
        focus = name == highlight
        color = ACCENT if focus else NEUTRAL
        words = ACCENT if focus else "#6B6860"
        fig.add_scatter(
            x=data[x], y=data[value], mode="lines", name=str(name),
            line={"color": color, "width": 8 if focus else 2.5},
            hovertemplate=f"{name}, %{{x}}: %{{y:{d3}}}<extra></extra>",
        )
        if focus:  # the yellow line down the middle of the road
            fig.add_scatter(
                x=data[x], y=data[value], mode="lines", name=str(name), hoverinfo="skip",
                line={"color": YELLOW, "width": 2, "dash": "8px,7px"},
            )
        last = data.iloc[-1]
        fig.add_annotation(
            x=last[x], y=last[value], text=str(name), showarrow=False,
            xanchor="left", xshift=10,
            # A line that stops early drops its name below the lines that carry on.
            yshift=nudge[name] - (0 if len(data) == df[x].nunique() else 14),
            font={"color": words, "size": 14},
        )
        if name in mark_peaks:
            peak = data.loc[data[value].idxmax()]
            # With another line close above, the label goes below.
            gaps = df.loc[df[x] == peak[x], value] - peak[value]
            crowded = ((gaps > 0) & (gaps < 0.15 * df[value].max())).any()
            fig.add_annotation(
                x=peak[x], y=peak[value], text=f"{peak[x]}: {fmt(peak[value], kind)}",
                showarrow=False, yshift=-20 if crowded else 18, font={"color": words, "size": 14},
            )
    fig.update_xaxes(
        showgrid=False, categoryorder="array", categoryarray=list(dict.fromkeys(df[x])),
        ticklabelstandoff=6,
    )
    fig.update_yaxes(tickformat=_D3["count"], gridcolor="#EDE6D3", rangemode="tozero",
                     ticklabelstandoff=6)
    return _house(fig, height=340).update_layout(margin={"l": 0, "r": 90, "t": 20, "b": 0})


def heat_map(
    df: pd.DataFrame, x: str, y: str, value: str, kind: str = "decimal",
    shade: str | None = None, dark_is_low: bool = False,
) -> go.Figure:
    """A grid, darker for more (or, with dark_is_low, for less).

    Rows come in the order they are drawn, top first.

    A missing value stays blank. shade="gray" runs from near-white to near-black
    in even steps, so neighboring blocks are easy to tell apart; unless named,
    the grid runs from pale through cab yellow to asphalt.
    A gap separates Friday from Saturday, weekdays from the weekend.
    """
    across, down = list(dict.fromkeys(df[x])), list(dict.fromkeys(df[y]))
    grid = df.pivot(index=y, columns=x, values=value).loc[down, across]
    fig = go.Figure(go.Heatmap(
        z=grid.to_numpy(dtype=float), x=across, y=down, xgap=2, ygap=2,
        colorscale=GRAYS if shade else DEMAND, reversescale=dark_is_low, hoverongaps=False,
        colorbar={"thickness": 12, "outlinewidth": 0},
        hovertemplate=f"%{{y}} %{{x}}: %{{z:{_D3[kind]}}}<extra></extra>",
    ))
    if "Friday" in down and "Saturday" in down:  # a band of page color between them
        middle = (down.index("Friday") + down.index("Saturday")) / 2
        fig.add_shape(type="line", xref="paper", x0=0, x1=1, yref="y", y0=middle, y1=middle,
                      line={"color": "#FFFDF7", "width": 8}, layer="above")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False)
    return _house(fig, height=320)


def zone_map(
    df: pd.DataFrame, zones: dict, zone_id: str, label: str, value: str,
    dot_says: str = "Most trips",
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
        colorscale=DEMAND, zmin=0,
        marker={"line": {"color": "white", "width": 0.5}},
        colorbar={"thickness": 12, "outlinewidth": 0, "title": "Trips",
                  "tickvals": [math.log10(t) for t in ticks],
                  "ticktext": [f"{t:,}" for t in ticks]},
        hovertemplate="%{customdata[0]}: %{customdata[1]:,.0f}<extra></extra>",
    ))
    zoom, center = 9.55, {"lat": 40.71, "lon": -73.97}
    # The busiest zone carries a yellow dot ringed in ink, a point on the map,
    # so it stays on its zone when the reader drags or zooms. Its name and count
    # go in the caption, where they are easy to read (map text cannot be).
    top = df.loc[df[value].idxmax()]
    lon, lat = _middle(areas[int(top[zone_id])])
    dot = f"{dot_says}: {top[label]}, {fmt(top[value], 'count')}"
    # Hovering a zone names it, with its count: an unseen point in each zone's
    # middle carries the label (the shaded areas alone do not answer hover).
    rest = df[df[zone_id] != top[zone_id]]
    rest = rest[rest[zone_id].astype(int).isin(areas)]
    middles = [_middle(areas[int(z)]) for z in rest[zone_id]]
    fig.add_trace(go.Scattermap(
        lon=[m[0] for m in middles], lat=[m[1] for m in middles], mode="markers",
        marker={"size": 22, "color": "rgba(0,0,0,0)"},
        customdata=rest[[label, value]],
        hovertemplate="%{customdata[0]}: %{customdata[1]:,.0f}<extra></extra>",
    ))
    for size, color in ((18, TEXT), (11, YELLOW)):
        fig.add_trace(go.Scattermap(lon=[lon], lat=[lat], mode="markers",
                                    marker={"size": size, "color": color},
                                    hovertemplate=f"Yellow dot = {dot}<extra></extra>"))
    fig.update_layout(hoverlabel={"bgcolor": "#FFFDF7", "bordercolor": TEXT,
                                  "font": {"color": TEXT, "size": 14, "family": FONT}})
    fig.update_layout(dragmode="pan", map={"style": PAPER_MAP, "zoom": zoom, "center": center})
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


def show(fig: go.Figure, zoomable: bool = False) -> None:
    """Put a chart on the page, full width, without the toolbar.

    zoomable (maps only): the mouse wheel or a trackpad pinch zooms the map,
    and double-click resets it.
    """
    config = {"displayModeBar": False, "scrollZoom": zoomable}
    st.plotly_chart(fig, width="stretch", theme=None, config=config)


def nothing_to_show(what: str = "these filters") -> None:
    """The note shown when a filter leaves no rows."""
    st.info(f"No data for {what}. Widen the filters to see results.")


def _house(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 0, "r": 60, "t": 10, "b": 0},
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": TEXT, "size": 14, "family": FONT},
        showlegend=False,
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    return fig
