"""The yellow-cab look: the logo, the artwork on the charts, and the cover page.

The colors and fonts are in .streamlit/config.toml; the chart rules are in
dashboard/charts.py. This module holds what neither can: drawings and CSS.
"""

import base64
from html import escape
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "assets" / "logo.webp"
FAVICON = ROOT / "assets" / "favicon.png"
BRIEF = ROOT / "briefs" / "stakeholder-email.md"
DATABASE = "streetfare"

YELLOW = "#FFC520"
INK = "#23221F"
CHECKER = f"repeating-conic-gradient({INK} 0 25%, #FFFDF7 0 50%) 0 0 / 16px 16px"


def _uri(kind: str, data: bytes) -> str:
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


# ---- Artwork for the road bars ----------------------------------------------

# These drawings have no size of their own: each fills whatever box the chart
# gives it, and the inner drawing says which edge it keeps to.
CAB_ASPECT = 120 / 62


def _cab(edge: str) -> str:
    """One banana-driven cab, heading right, at the left ("xMin") or right ("xMax") of its box."""
    return _uri("svg+xml", f"""<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">
<svg width="100%" height="100%" viewBox="0 0 120 62" preserveAspectRatio="{edge}YMid meet">
<g stroke="{INK}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round">
<rect x="45" y="2" width="22" height="9" rx="2" fill="#FFF8E1"/>
<path d="M28 31 L38 13 Q39.5 10.500 43 10.500 L70 10.500 Q73 10.500 75 13 L88 31 Z" fill="{YELLOW}"/>
<path d="M35 30 L42 16 L54 16 L54 30 Z" fill="#CFE6F5" stroke-width="2"/>
<path d="M59 30 L59 16 L69 16 Q71 16 72 17.500 L81 30 Z" fill="#CFE6F5" stroke-width="2"/>
<path d="M62 30 Q61 22 64 18 L65 14.500 L68 14.500 L68.500 18 Q74 23 72.500 30 Z" fill="#FFE04A" stroke-width="1.6"/>
<path d="M2 47 L2 35 Q2 30 8 30 L88 30 Q106 31 114 36 Q118.500 39 118.500 47 Q118.500 50 115 50 L5 50 Q2 50 2 47 Z" fill="{YELLOW}"/>
<circle cx="30" cy="50" r="9.500" fill="{INK}"/><circle cx="92" cy="50" r="9.500" fill="{INK}"/>
</g>
<g fill="{INK}"><circle cx="66" cy="22" r="1.100"/><circle cx="70" cy="22" r="1.100"/>
<path d="M65.500 25 Q68.500 28 71 25" fill="none" stroke="{INK}" stroke-width="1.300" stroke-linecap="round"/>
{"".join(f'<rect x="{42 + 4 * i}" y="{38 + 3.5 * (i % 2)}" width="4" height="3.5"/>' for i in range(10))}</g>
<circle cx="30" cy="50" r="4" fill="#E9E4D6"/><circle cx="92" cy="50" r="4" fill="#E9E4D6"/>
<ellipse cx="113" cy="41" rx="3" ry="3.600" fill="#FFF8E1" stroke="{INK}" stroke-width="1.600"/>
<text x="56" y="9.200" font-family="Arial Black,Arial" font-weight="900" font-size="7" text-anchor="middle" fill="{INK}">TAXI</text>
</svg></svg>""".encode())


CAB_AT_END, CAB_AT_START = _cab("xMax"), _cab("xMin")


def road(asphalt: str, line: str) -> str:
    """A stretch of road seen from above, lane lines drawn to size however long it is."""
    return _uri("svg+xml", f"""<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">
<rect width="100%" height="100%" fill="{asphalt}"/>
<rect y="2" width="100%" height="1.4" fill="#fff" opacity=".7"/>
<rect y="100%" transform="translate(0 -3.4)" width="100%" height="1.4" fill="#fff" opacity=".7"/>
<line x1="8" x2="100%" y1="50%" y2="50%" stroke="{line}" stroke-width="3" stroke-dasharray="18 13"/>
</svg>""".encode())


# ---- The page ---------------------------------------------------------------

CSS = f"""<style>
.block-container {{ padding-top: 3.2rem; max-width: 1240px; }}
/* The door stripe of a checker cab, across the top of the page. */
[data-testid="stHeader"] {{ background: {CHECKER}; background-repeat: repeat-x; pointer-events: none; }}
[data-testid="stHeader"] button, [data-testid="stHeader"] a {{ pointer-events: auto; }}
[data-testid="stToolbar"] {{ top: 12px; position: relative; }}
/* Screen names in painted slab letters; sentences in road-sign letters. */
h1 {{ letter-spacing: -.01em; line-height: 1.05 !important; padding-bottom: .2rem !important; }}
h2, h3 {{ font-family: Overpass, sans-serif !important; letter-spacing: -.01em; }}
h2 {{ line-height: 1.3 !important; max-width: 46rem; padding-top: .5rem !important; }}
h3 {{ margin-top: 1.6rem; padding-top: 1.5rem !important; border-top: 2px solid {INK}; }}
/* Number tiles: a fare meter's black window with lit digits. */
[data-testid="stMetricLabel"] {{ min-height: 2.8rem; align-items: flex-end; }}
[data-testid="stMetricLabel"] * {{ white-space: normal !important; overflow: visible !important;
  font-weight: 600; line-height: 1.25; }}
[data-testid="stMetricValue"] {{ background: {INK}; color: {YELLOW}; border-radius: 6px;
  border: 3px solid #4A4842; padding: .3rem .7rem .15rem; font-weight: 800;
  font-variant-numeric: tabular-nums; letter-spacing: .03em; margin: .25rem 0 .4rem; }}
/* Sidebar */
[data-testid="stSidebar"] {{ border-right: 3px solid {INK}; }}
/* Screens: each a full-width button, no radio dot; the open one in ink.
   The list's last choice, Recommendations, is hidden here: its own button
   sits at the bottom of the sidebar, below the filters. */
[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stWidgetLabel"] {{ display: none; }}
[data-testid="stSidebar"] [data-testid="stRadio"],
[data-testid="stSidebar"] [data-testid="stRadio"] > div {{ width: 100%; }}
[data-testid="stSidebar"] [data-testid="stRadioGroup"] {{ display: flex; flex-direction: column;
  gap: .45rem; width: 100%; }}
[data-testid="stSidebar"] [data-testid="stRadioGroup"] > * {{ width: 100%; margin: 0; }}
[data-testid="stSidebar"] [data-testid="stRadioGroup"] > *:last-child {{ display: none; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] {{ display: flex; width: 100%;
  box-sizing: border-box; margin: 0; padding: .6rem .9rem; border: 2px solid {INK};
  border-radius: 6px; background: #FFFDF7; cursor: pointer; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] p {{ font-weight: 700; font-size: 1rem; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover {{ background: #FFF0C4; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child {{ display: none; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div {{ padding: 0; flex: 1;
  display: flex; justify-content: center; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] * {{ text-align: center; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] {{ justify-content: center; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {{ background: {INK}; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] * {{ color: {YELLOW}; }}
/* The Recommendations button, pushed to the foot of the sidebar. */
[data-testid="stSidebar"] .st-key-to_recommendations {{ margin-top: 3rem;
  padding-top: 1rem; border-top: 2px solid {INK}; }}
[data-testid="stSidebar"] .st-key-to_recommendations button {{ width: 100%;
  border: 2px solid {INK}; font-weight: 700; }}
[data-testid="stSidebar"] [data-testid="stElementToolbar"] {{ display: none; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: {INK}; opacity: 1; }}
[data-testid="stSidebar"] [data-testid="stDateInput"] * {{ font-size: .78rem; }}
/* Cover */
.cover {{ background: {YELLOW}; border: 3px solid {INK}; border-radius: 10px; overflow: hidden;
  display: flex; flex-wrap: wrap; align-items: center; gap: 1.5rem 2.5rem; padding: 1.6rem 2.4rem 2.6rem;
  position: relative; }}
.cover::after {{ content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 16px;
  background: {CHECKER}; border-top: 3px solid {INK}; }}
.cover img {{ width: 240px; max-width: 100%; }}
.cover .name {{ font-family: 'Alfa Slab One', serif; font-size: clamp(2.6rem, 6vw, 5rem); line-height: 1; }}
.cover .sub {{ font-size: 1.25rem; font-weight: 700; margin-top: .7rem; }}
.letter {{ background: #fff; border: 2px solid {INK}; border-radius: 4px; max-width: 48rem;
  margin: 1.8rem auto 1rem; padding: 2.2rem clamp(1.2rem, 5vw, 3.4rem) 2.4rem; font-size: 1.05rem; line-height: 1.6; }}
.letter p {{ margin: 0 0 .9rem; }}
.letter .head {{ margin: 0; }}
.letter .subject {{ font-size: 1.3rem; font-weight: 800; border-bottom: 2px solid {INK};
  margin: .7rem 0 1.3rem; padding-bottom: .9rem; }}
.letter .ask {{ font-weight: 700; margin: 0; padding: .55rem 0; border-bottom: 1px solid #E3DAC4; }}
.letter .ask + p:not(.ask) {{ margin-top: 1.4rem; }}
.letter .issue {{ font-weight: 800; margin: 1.5rem 0 .1rem; }}
</style>"""


def dress() -> None:
    """Put the look on the page."""
    st.html(CSS)


def letter(brief: str) -> str:
    """The brief as a letter. Every word is the brief's own; only the type varies.

    A short line that ends without a full stop is a heading (one of Dana's
    data warnings), and the lines ending "?" after "questions" are the asks.
    """
    out = []
    for line in filter(None, (line.strip() for line in brief.splitlines())):
        if line.startswith(("To:", "From:")):
            style = "head"
        elif line.startswith("Subject:"):
            style = "subject"
        elif line.endswith("?"):
            style = "ask"
        elif len(line) < 60 and line[-1].isalnum() and line != "Dana Reyes":
            style = "issue"
        else:
            style = ""
        out.append(f'<p class="{style}">{escape(line)}</p>')
    return f'<div class="letter">{"".join(out)}</div>'


def banner() -> None:
    """The top of the cover: the logo and the database's name."""
    st.html(f'<div class="cover"><img src="{_uri("webp", LOGO.read_bytes())}" '
            'alt="Harborline Taxi Co. logo">'
            f'<div><div class="name">{DATABASE}</div>'
            '<div class="sub">New York cab trips, and where to send the next cab</div></div></div>')


def brief() -> None:
    """The rest of the cover: the stakeholder brief, word for word."""
    st.html(letter(BRIEF.read_text(encoding="utf-8")))
