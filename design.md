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
| 1. When | 14. Speed by day and hour | Heat map in gray shades, darker for slower | Lines up with the demand grid, and cannot be mistaken for it | |
| 2. Where | 13. Trips by zone | Shaded zone map, busiest zone labeled | Where to wait between fares | Top pickup zone; Top drop-off zone; Top route (each: same dates a year earlier, where the data has them) |
| 2. Where | 4. Top pickup and drop-off zones | Two sets of ranked bars, side by side | Zones compared by size | |
| 2. Where | 5. Top pickup zones by day type and time band | Table | A short list for each shift | |
| 2. Where | 6. Top routes | Table with trips and share | Each route needs both numbers | |
| 3. Seasons | 7. Trips per day by month | One line per year; 2025, the latest full year, highlighted with its peak labeled | Same month compared across years | 2026 trips per day (same months of 2025); Busiest month of 2025 (2025 average); Biggest holiday drop of 2025 (normal same weekday) |
| 3. Seasons | 8. Holiday effect | Table, holidays by year | All 22 holiday dates easy to look up | |
| 4. Revenue | 10. Revenue per trip and per trip hour | Two sets of ranked bars, side by side | Which trips pay best for the time | Total revenue (year earlier); Best revenue per trip hour (average of all trips); Largest revenue share (year earlier) |
| 4. Revenue | 9. Revenue by trip type | Ranked percentage bars, plus a 3-row table | Shares, with trip counts and dollars | |
| 4. Revenue | 11. Revenue per trip hour by time band | 12-row table, highest pay first | Exact values, as the spec requires | |
| Recommendations (last) | 2, 3, 14, 4, 5, 6, 7, 8, 10, 11: the move each one recommends | Four boxes of headlines (When, Where, Seasons, Money), each with a button to its screen; no charts, tiles or filters | What to do, in one place, before the evidence | |

Recommendations was added in Make it yours (2026-12-08). It always shows the
screens' opening view (1 Oct 2025 - 30 Sep 2026, All trips; Seasons over all
the data), so each move matches the screen it comes from as that screen opens.

### Drawings

Numbers come from `spec.md` (12-month range, all trips); `#` marks one the
app will compute. Every headline is computed from the data, so its wording
changes with the filters.

Since Make it yours, the sidebar lists The brief first, then the four screens,
with Recommendations as a button at the foot of the sidebar, and the Money screen is called Revenue. In the final pass the
section headlines became plain descriptions of each chart ("Average trips per
hour, by day and hour"), not the takeaway sentences drawn below; only
Recommendations states takeaways. The app is the reference for exact wording.

#### Recommendations: what to do, in one place

```text
+----------------------+------------------------------------------------------------------------------------+
| SCREENS              | RECOMMENDATIONS                                                                    |
|   The brief          | Ten moves for the dispatch meeting, gathered from every screen.                    |
| > Recommendations    |                                                                                    |
|   When               | +---------------------------------------+ +-------------------------------------+  |
|   Where              | | WHEN TO ROLL                          | | WHERE TO WAIT                       |  |
|   Seasons            | | ## Add cabs Thursday 5pm (132.9 trips | | ## Wait in East Harlem North first: |  |
|   Money              | | an hour). Cut them Tuesday 3am (2.7). | | 26.6% of trips start there.         |  |
|                      | | caption: what it measures | period    | | ## Weekday evenings, 4-8pm: wait in |  |
| Filters: none.       | | ## Build shifts around the peaks:     | | East Harlem North, 84.8 trips a day.|  |
| Always 1 Oct 2025 -  | | weekdays 5pm (122.1), weekends 4pm    | | ## Busiest route: East Harlem North |  |
| 30 Sep 2026 | All    | | ## Allow extra time Wednesday 4pm:    | | to East Harlem South, 21,312 trips. |  |
| trips.               | | traffic crawls at 9.6 miles per hour  | |                                     |  |
|                      | | [See When ->]                         | | [See Where ->]                      |  |
|                      | +---------------------------------------+ +-------------------------------------+  |
|                      | +---------------------------------------+ +-------------------------------------+  |
|                      | | BUSY MONTHS, DEAD DAYS                | | WHAT PAYS                           |  |
|                      | | ## Staff up for May: 2025's busiest   | | ## Chase airport trips: $119.88 per |  |
|                      | | month, 1,701 trips a day.             | | trip hour, more than any other type.|  |
|                      | | ## Run fewer cabs on Christmas: trips | | ## Best paying window: airport      |  |
|                      | | fell 61.6% in 2025.                   | | trips, 6-10am, at $134.20.          |  |
|                      | | [See Seasons ->]                      | | [See Money ->]                      |  |
|                      | +---------------------------------------+ +-------------------------------------+  |
+----------------------+------------------------------------------------------------------------------------+
```

#### Screen 1. When: demand and speed by day and hour

```text
+----------------------+------------------------------------------------------------------------------------+
| SCREENS              | Demand peaks Thursday at 5pm, at 132.9 trips per hour; the quietest                |
| > When               | slot is Tuesday at 3am, at 2.7.                                                    |
|   Where              |                                                                                    |
|   Seasons            | +-----------------+ +-----------------+ +-----------------+ +-----------------+    |
|   Money              | | Busiest slot    | | Quietest slot   | | Weekday peak    | | Slowest slot    |    |
|                      | | Thu 5pm  132.9  | | Tue 3am  2.7    | | 5pm  122.1      | | Wed 4pm  9.6mph |    |
| FILTERS              | | vs avg slot     | | vs avg slot     | | vs weekend      | | vs avg speed    |    |
| Date range           | +-----------------+ +-----------------+ +-----------------+ +-----------------+    |
| [1 Oct 2025 -        | ---------------------------------------------------------------------------------- |
|  30 Sep 2026 ]       | ## Thursday 5pm is the busiest hour, at 132.9 trips                                |
|                      | Average trips started per hour | 1 Oct 2025 - 30 Sep 2026 | All trips              |
| Trip type            |                                                                                    |
| [All trips        v] |       12am . . . 6am . . . 12pm . . . 5pm . . . 11pm                               |
|                      | Mon   . . . . : : + + + + + + + + # # # # + + : : . .                              |
|                      | Tue   . . . . : : + + + + + + + + # # # # + + : : . .                              |
|                      |  ...  (Mon to Sun down, 24 hours across, darker = more trips)                      |
|                      | Sun   . . . . . . : : : + + + + + + + + + + : : : . .                              |
|                      |                                                                                    |
|                      |    [Question 1: heat map]                                                          |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Add drivers Thursday 5pm (132.9); cut first Tuesday 3am (2.7)                   |
|                      | Average trips per hour, 10 busiest and 10 quietest slots                           |
|                      |                                                                                    |
|                      | Busiest slots      Trips per hour         Quietest slots     Trips per hour        |
|                      |  Thursday 5pm              132.9           Tuesday 3am                 2.7         |
|                      |  ... (10 rows)                             ... (10 rows)                           |
|                      |                                                                                    |
|                      |    [Question 2: two 10-row tables]                                                 |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Weekdays peak at 5pm (122.1 trips); weekends at 4pm (81.2)                      |
|                      | Average trips per hour on a weekday and on a weekend day                           |
|                      |                                                                                    |
|                      |                               __/\__ Weekday 122.1                                 |
|                      |               ___/\__________/      \____                                          |
|                      |    __________/    ........../\......     \___                                      |
|                      |    .............../         Weekend 81.2  .....                                    |
|                      |    12am       6am       12pm       6pm       11pm                                  |
|                      |                                                                                    |
|                      |    [Question 3: two lines by hour]                                                 |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Traffic is slowest Wednesday at 4pm, at 9.6 miles per hour                      |
|                      | Average trip speed (miles / hours) | blank = no trips in that slot                 |
|                      |                                                                                    |
|                      |       12am . . . 6am . . . 12pm . . . 5pm . . . 11pm                               |
|                      | Mon   . . . . : : + + + + + + + + # # # # + + : : . .                              |
|                      | Tue   . . . . : : + + + + + + + + # # # # + + : : . .                              |
|                      |  ...  (Mon to Sun down, 24 hours across, darker = slower)                          |
|                      | Sun   . . . . . . : : : + + + + + + + + + + : : : . .                              |
|                      |                                                                                    |
|                      |    [Question 14: heat map in gray shades]                                          |
+----------------------+------------------------------------------------------------------------------------+
```

#### Screen 2. Where: zones and routes

```text
+----------------------+------------------------------------------------------------------------------------+
| SCREENS              | East Harlem North starts 26.6% of trips, so it is the first place                  |
|   When               | for drivers to wait.                                                               |
| > Where              |                                                                                    |
|   Seasons            | +------------------------+ +------------------------+ +------------------------+   |
|   Money              | | Top pickup zone        | | Top drop-off zone      | | Top route              |   |
|                      | | E Harlem North 134,715 | | E Harlem South 30,067  | | 74 to 75  21,312       |   |
| FILTERS              | | vs a year earlier      | | vs a year earlier      | | vs a year earlier      |   |
| Date range           | +------------------------+ +------------------------+ +------------------------+   |
| [1 Oct 2025 -        | ---------------------------------------------------------------------------------- |
|  30 Sep 2026 ]       | ## East Harlem North has the most pickups, at 134,715                              |
|                      | Trips by taxi zone | 1 Oct 2025 - 30 Sep 2026 | All trips                          |
| Trip type            |                                                                                    |
| [All trips        v] | Map shows: (o) Pickups  ( ) Drop-offs        <- changes the map only               |
|                      |                                                                                    |
|                      |         +-----------------------------------------+                                |
|                      |         |  New York City, 260 zone areas          |                                |
|                      |         |  darker = more trips                    |                                |
|                      |         |  label: busiest zone and its trips      |                                |
|                      |         |  hover: zone name and trips             |                                |
|                      |         +-----------------------------------------+                                |
|                      |                                                                                    |
|                      |    [Question 13: shaded zone map]                                                  |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## East Harlem North leads pickups (134,715), South drop-offs (30,067)             |
|                      | Trips, top 10 zones at each end                                                    |
|                      |                                                                                    |
|                      | Pickups                                   Drop-offs                                |
|                      |  East Harlem North ######## 134,715        East Harlem South ######## 30,067       |
|                      |  ... (10 bars)                             ... (10 bars)                           |
|                      |                                                                                    |
|                      |    [Question 4: two sets of ranked bars]                                           |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Weekdays 4-8pm, wait in East Harlem North (84.8 trips a day)                    |
|                      | Average trips per day, top 10 pickup zones                                         |
|                      |                                                                                    |
|                      | Day type [Weekday v]   Time band [4-8pm v]   <- change this table only             |
|                      |                                                                                    |
|                      | Zone                       Borough        Trips per day                            |
|                      |  East Harlem North (74)     Manhattan               84.8                           |
|                      |  East Harlem South (75)     Manhattan               83.7                           |
|                      |  ... (10 rows)                                                                     |
|                      |                                                                                    |
|                      |    [Question 5: table]                                                             |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## The top route carries 21,312 trips, 4.2% of all trips with both zones known     |
|                      | Trips and share of [trip type] trips with both zones known, top 10 routes          |
|                      |                                                                                    |
|                      | From                  To                     Trips    Share                        |
|                      |  East Harlem North     East Harlem South     21,312     4.2%                       |
|                      |  ... (10 rows)                                                                     |
|                      |                                                                                    |
|                      |    [Question 6: table]                                                             |
+----------------------+------------------------------------------------------------------------------------+
```

Route share base: the share is out of trips of the chosen Trip type with
both zones known, so the headline and caption name it: "all trips" for
All trips, "Airport trips" when Airport is chosen, and so on. (Dane's
review of #32.)

#### Screen 3. Seasons and holidays

```text
+----------------------+------------------------------------------------------------------------------------+
| SCREENS              | 2026 is running at # trips a day, #% against the same months of                    |
|   When               | 2025; the biggest holiday drop of 2025 was #, at #%.                               |
|   Where              |                                                                                    |
| > Seasons            | +------------------------+ +------------------------+ +------------------------+   |
|   Money              | | 2026 trips per day     | | Busiest month of 2025  | | Biggest holiday drop   |   |
|                      | | #                      | | Month  #               | | of 2025: Holiday -#%   |   |
| FILTERS              | | vs same months 2025    | | vs 2025 average        | | vs same weekday        |   |
| None: always         | +------------------------+ +------------------------+ +------------------------+   |
| 1 Jan 2023 -         | ---------------------------------------------------------------------------------- |
| 30 Sep 2026          | ## # is the busiest month of 2025, at # trips a day                                |
|                      | Average trips per day by month | Jan 2023 - Sep 2026 (45 months)                   |
|                      |                                                                                    |
|                      |    ________________________________________  2023 (gray)                           |
|                      |    ----------------------------------------  2024 (gray)                           |
|                      |    ........................................  2025 (accent, busiest month labeled)  |
|                      |    ==============================            2026 (gray, to Sep)                   |
|                      |    Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec                                 |
|                      |                                                                                    |
|                      |    [Question 7: one line per year]                                                 |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Christmas 2025 cut trips by 61.6%                                               |
|                      | Trips against the same weekday that month | blank = not yet in the data            |
|                      |                                                                                    |
|                      | Holiday                   2023     2024     2025     2026                          |
|                      |  New Year's Day              #%       #%       #%       #%                         |
|                      |  Memorial Day                #%       #%       #%       #%                         |
|                      |  Independence Day            #%       #%   -39.7%       #%                         |
|                      |  Labor Day                   #%       #%       #%       #%                         |
|                      |  Thanksgiving                #%       #%       #%                                  |
|                      |  Christmas                   #%       #%   -61.6%                                  |
|                      |                                                                                    |
|                      |    [Question 8: table, holidays by year]                                           |
+----------------------+------------------------------------------------------------------------------------+
```

#### Screen 4. Money by trip type

```text
+----------------------+------------------------------------------------------------------------------------+
| SCREENS              | Airport trips pay best for the time, at $119.88 per trip hour, but                 |
|   When               | bring in only 6.7% of revenue.                                                     |
|   Where              |                                                                                    |
|   Seasons            | +------------------------+ +------------------------+ +------------------------+   |
| > Money              | | Total revenue          | | Best per trip hour     | | Largest share          |   |
|                      | | $11,383,476            | | Airport $119.88        | | Outer boroughs 49.1%   |   |
| FILTERS              | | vs a year earlier      | | vs all trips           | | vs a year earlier      |   |
| Date range           | +------------------------+ +------------------------+ +------------------------+   |
| [1 Oct 2025 -        | ---------------------------------------------------------------------------------- |
|  30 Sep 2026 ]       | ## Airport trips earn $119.88 per trip hour, the most of any type                  |
|                      | Revenue excludes tips | 1 Oct 2025 - 30 Sep 2026                                   |
|                      |                                                                                    |
|                      | NOTE: counts only time with a rider aboard. It leaves out waiting for              |
|                      | fares and empty drives back, so it is not earnings per shift hour.                 |
|                      |                                                                                    |
|                      | Revenue per trip hour                     Revenue per trip                         |
|                      |  Airport          ######## $119.88         Airport          ######## $42.64        |
|                      |  Within Manhattan #####    $81.44          Outer boroughs   #####    $26.78        |
|                      |  Outer boroughs   ####     $74.11          Within Manhattan ###      $18.25        |
|                      |                                                                                    |
|                      |    [Question 10: two sets of ranked bars]                                          |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Outer-borough trips bring in 49.1% of revenue                                   |
|                      | Share of revenue by trip type, excluding tips                                      |
|                      |                                                                                    |
|                      | Outer boroughs    ################ 49.1%                                           |
|                      | Within Manhattan  ##############   44.2%                                           |
|                      | Airport           ##                6.7%                                           |
|                      |                                                                                    |
|                      | Trip type            Trips       Revenue    Share                                  |
|                      |  Outer boroughs     208,921    $5,594,540    49.1%                                 |
|                      |  Within Manhattan   275,352    $5,026,516    44.2%                                 |
|                      |  Airport             17,882      $762,420     6.7%                                 |
|                      |                                                                                    |
|                      |    [Question 9: ranked percentage bars and a 3-row table]                          |
|                      | ---------------------------------------------------------------------------------- |
|                      | ## Airport trips pay most at 6-10am, at $134.20 per trip hour                      |
|                      | Revenue per trip hour by trip type and time band, excluding tips                   |
|                      |                                                                                    |
|                      | Trip type          Time band     Revenue per trip hour                             |
|                      |  Airport            6-10am                     $134.20                             |
|                      |  ... (12 rows: 3 trip types x 4 bands, highest pay first)                          |
|                      |                                                                                    |
|                      |    [Question 11: 12-row table]                                                     |
+----------------------+------------------------------------------------------------------------------------+
```

---

## Make it yours

*Draft for the team to reword (Alex, 2026-12-08).*

We made the dashboard look like what it is about: a New York yellow cab.
The sidebar is cab yellow, a checker stripe runs across the top, the
number tiles read like a fare meter, and the ranked bars are roads with a
cab driving to each value. The fonts come from road signs and painted cab
lettering, and our banana logo rides on the cover, every screen and the
browser tab. We kept the numbers honest: a road is exactly as long as its
value, and yellow never tells two items apart on its own.

We rewrote the headlines the way a dispatcher would say them, not the way a
report would, and the app now opens on Dana's brief, word for word, so
every viewer starts from the question we were asked.

Last, we added a Recommendations screen (a button at the foot of the sidebar): the ten
moves the other screens recommend, in one place, each with a button to the
evidence. Dana brings this to a dispatch meeting; it is the page we would
want open in that room.

In the final pass we drew a line between the evidence and our advice. Every
other screen now states plainly what each chart shows and leaves the reading
to Dana's team, who know their own drivers and staffing better than our data
can. Our insights from working with the data stay together on
Recommendations. We also renamed Money to Revenue, gave the time bands names
(Morning Rush, Midday, Evening Rush, Nighttime), widened the gray range on the
speed map so neighboring hours are easy to tell apart, split weekdays from
the weekend on both heat maps, and let the zone map be dragged and zoomed.

---

## Style rules

These are the house style. Until Make it yours, change a rule only for a
reason the stakeholder gives; in Make it yours the look is the team's to
change, with this file updated in the same commit.

### Page

- Each screen opens with its name (When, Where, Seasons, Revenue) and one
  plain sentence saying what the screen covers, then a row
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
  team's, from Make it yours. It has two buttons: See when to roll
  (the main one) and See the recommendations.
- Recommendations is the second exception: one opening sentence, then the
  moves the other screens recommend, as headlines with captions, in four
  boxes. No headline numbers, charts or filters; each move is reconciled
  like any other number on screen.

### Choosing a chart

| The question compares | Chart | Helper |
|---|---|---|
| Items ranked by size | Horizontal bars drawn as roads, largest at the top; a cab at the end of the largest road only, the others plain | `charts.ranked_bar` |
| Change over time | A line | `charts.trend_line` |
| Shares of a whole (up to five parts) | Horizontal bars of percentages, not a pie | `charts.ranked_bar(kind="percent")` |
| Exact values someone will look up | A table | `st.dataframe` |
| Every day of the week by every hour | A heat map, darker for more, pale through cab yellow to asphalt (for speed, gray from near-white to near-black in even steps, darker for slower); a gap between Friday and Saturday separates weekdays from the weekend | `charts.heat_map` |
| A few groups over time | One line per group, the one the headline is about in the accent | `charts.compare_lines` |
| Places | A zone map, darker for more, the busiest zone marked with a yellow dot that stays on its zone; hovering any zone shows its name and count, and hovering the dot reads "Yellow dot = Most pickups (or drop-offs): zone, count"; the reader can drag it, scroll or pinch to zoom, and double-click to reset | `charts.zone_map` |

Anything else (a distribution, two measures against each other): agree on
the chart with the team before building it, and add a row here.

### Words

- Every section's headline says plainly what the chart shows: "Average
  trips per hour, by day and hour", not a takeaway such as "Thursday 5pm is
  as busy as it gets" (`charts.headline`). The stakeholders read the data and
  make their own decisions; we have no staffing data, so the screens do not
  tell them what to do. Our takeaways live on Recommendations only.
- Time bands go by name with their hours: Morning Rush (6am-10am), Midday
  (10am-4pm), Evening Rush (4pm-8pm), Nighttime (8pm-6am).
- Units read "per": trips per day, trips per hour.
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

- One accent color, asphalt black (#23221F), for what the headline is
  about; worn-asphalt gray (#8E8B84) for everything else; red (#B23B3B)
  only for a loss or a miss.
- Cab yellow (#FFC520) is paint on top: the centre line on the accent road,
  the sidebar, the fare-meter digits. It is never the only thing telling two
  items apart, since it is too pale on white.
- A category keeps the same color on every chart.
- Color never carries a meaning alone: the headline or a label says it too.
- Decoration belongs to the cab look (below), never to the data: no 3-D, no
  background images, gridlines only where reading a value needs them.

### The cab look

From Make it yours: the dashboard looks like a New York yellow cab.

- Page: cream paper (#FFFDF7) and ink text, with a checker-cab door stripe
  across the top.
- Sidebar: cab yellow with an ink edge; a small banana logo at the top of
  every screen, the cover included (the cover also has its own, larger).
  Screens are listed as full-width buttons with centered names and no radio
  dot, the open one in ink with yellow letters: The brief, When, Where,
  Seasons, Revenue. Recommendations is its own "Our recommendations" button
  at the foot of the sidebar, below the filters, after the evidence. The logo is also the
  browser tab's icon.
- Type: Overpass, drawn from American road signs, for text and numbers;
  Alfa Slab One, like the logo's painted lettering, for titles.
- Number tiles: a fare meter's black window with yellow digits.
- Notes (`st.info`) in cab cream, not blue.
- Cover: a yellow banner with the logo and the database's name over a
  checker edge, then the brief as a letter on white paper, word for word.
- Where it lives: colors and fonts in `.streamlit/config.toml`; artwork and
  page styling in `dashboard/brand.py`; chart rules in `dashboard/charts.py`.
  Change them together, and this file in the same commit.

### When there is nothing to show

- A filter that leaves no rows shows a short note (`charts.nothing_to_show`)
  in place of an error or an empty chart.
