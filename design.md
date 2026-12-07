# Design

How the dashboard looks: each screen as drawn, and the style rules every
chart follows. `/dashkit:design` draws the screens from `spec.md` and builds
`mockup.py`; `/dashkit:review-dashboard` checks the finished app against this
file. The rules live in code in `dashboard/charts.py` and
`.streamlit/config.toml`; change a rule here and there together. Once the
dashboard is finished, the team makes the look its own in Make it yours
(`/dashkit:make-it-yours`).

---

## Screens

### Chart plan

Agreed with the Design Lead on 2026-12-07. Question numbers are those in
`spec.md` (12 was removed); rows are in the order the screen shows them.

| Screen | Question | Chart | Why | Tiles (compared with) |
|---|---|---|---|---|
| 1. When | 1. Trips by day and hour | Heat map | All 168 slots at a glance | Busiest slot (average slot); Quietest slot (average slot); Weekday peak (weekend peak); Slowest slot (average speed) |
| 1. When | 2. Busiest and quietest slots | Two 10-row tables, side by side | Exact slots to add or cut | |
| 1. When | 3. Weekday vs. weekend | Two lines by hour | Both peaks easy to spot | |
| 1. When | 14. Speed by day and hour | Heat map in gray shades | Lines up with the demand grid, and cannot be mistaken for it | |
| 2. Where | 13. Trips by zone | Shaded zone map | Where to wait between fares | Top pickup zone; Top drop-off zone; Top route (each: same dates a year earlier, where the data has them) |
| 2. Where | 4. Top pickup and drop-off zones | Two sets of ranked bars, side by side | Zones compared by size | |
| 2. Where | 5. Top pickup zones by day type and time band | Table | A short list for each shift | |
| 2. Where | 6. Top routes | Table with trips and share | Each route needs both numbers | |
| 3. Seasons | 7. Trips per day by month | One line per year, 2026 highlighted | Same month compared across years | 2026 trips per day (same months of 2025); Busiest month of 2025 (2025 average); Biggest holiday drop (normal same weekday) |
| 3. Seasons | 8. Holiday effect | Table, holidays by year | All 22 holiday dates easy to look up | |
| 4. Money | 10. Revenue per trip and per trip hour | Two sets of ranked bars, side by side | Which trips pay best for the time | Total revenue (year earlier); Best revenue per trip hour (average of all trips); Largest revenue share (year earlier) |
| 4. Money | 9. Revenue by trip type | Ranked percentage bars, plus a 3-row table | Shares, with trip counts and dollars | |
| 4. Money | 11. Revenue per trip hour by time band | 12-row table | Exact values, as the spec requires | |

---

## Make it yours

<What your team made its own, and why, in a few sentences, in your own words. Written at the end of /dashkit:make-it-yours.>

---

## Style rules

These are the house style. Until Make it yours, change a rule only for a
reason the stakeholder gives; in Make it yours the look is the team's to
change, with this file updated in the same commit.

### Page

- Each screen opens with one sentence stating the main takeaway, then a row
  of three or four headline numbers (`charts.kpi_row`), each shown against a
  comparison: last year, a target, or the average.
- Then one section per framed question, in the order the stakeholder's
  decision needs them.
- Filters sit in the sidebar and apply to the whole screen. Their defaults
  show the most recent complete period.
- A filter that `spec.md` limits to one section sits at the top of that
  section instead: on the Where screen, Map shows (question 13), and Day type
  and Time band (question 5).
- The cover page, where the app opens, is the exception to the rules above:
  it shows the database's name and the stakeholder brief, word for word, and
  needs no takeaway, headline numbers, or filters. How it looks is the
  team's, from Make it yours.

### Choosing a chart

| The question compares | Chart | Helper |
|---|---|---|
| Items ranked by size | Horizontal bars, largest at the top | `charts.ranked_bar` |
| Change over time | A line | `charts.trend_line` |
| Shares of a whole (up to five parts) | Horizontal bars of percentages, not a pie | `charts.ranked_bar(kind="percent")` |
| Exact values someone will look up | A table | `st.dataframe` |
| Every day of the week by every hour | A heat map, darker for more | `charts.heat_map` |
| A few groups over time | One line per group, the one the headline is about in the accent | `charts.compare_lines` |
| Places | A zone map, darker for more | `charts.zone_map` |

Anything else (a distribution, two measures against each other): agree on
the chart with the team before building it, and add a row here.

### Words

- Every section's headline states its takeaway with the number, computed
  from the data: "The South earns 35% of sales", not "Sales by region"
  (`charts.headline`).
- Under the headline, one caption: the metric, its period, and its filters,
  as `spec.md` defines them.
- Labels in plain words, never column names: "Revenue", not
  `total_revenue`. Sentence case.

### Numbers

- Money in whole dollars ($1,234), with cents under $10 ($5.65); counts
  with separators (1,234); percentages to one decimal (12.3%).
- Two exceptions, because `spec.md` requires them: revenue per trip and per
  trip hour always show cents ($42.64), and average trips per hour slot,
  average trips by zone, and speeds show one decimal (132.9).
- Bars start at zero.

### Color

- One accent color for what the headline is about; neutral gray for
  everything else; red only for a loss or a miss.
- A category keeps the same color on every chart.
- Color never carries a meaning alone: the headline or a label says it too.
- Nothing decorative: no 3-D, no background images, gridlines only where
  reading a value needs them.

### When there is nothing to show

- A filter that leaves no rows shows a short note (`charts.nothing_to_show`)
  in place of an error or an empty chart.
