# Dashboard spec

Source brief: `briefs/stakeholder-email.md`

## Stakeholder and decision

- **Reader:** Operations lead, NYC Taxi Company (the client; name to be confirmed with Dana Reyes).
- **Brief sent by:** Dana Reyes, Director of Fleet Operations, Harborline Taxi Co., on the client's behalf.
- **Decision:** How to spread drivers across the week and across the city: which shifts (day of week and hour) to add or cut, and which areas drivers should wait in between fares. Today this rests mostly on dispatcher instinct; the dashboard should ground it in the trip records.

## Framed questions

**Brief question 1: How does demand change by hour across each day of the week (weekday vs. weekend)?**

1. For each day of the week and hour of the day (7 x 24 slots), what is the average number of trips started per hour?
2. Which 10 day-and-hour slots have the highest, and which 10 the lowest, average trips per hour?
3. How does the average trips-per-hour curve for a weekday (Mon-Fri) compare with a weekend day (Sat-Sun), and at which hour does each peak?

**Brief question 2: Which pickup and drop-off areas are most common, and which routes (area-to-area pairs) are most frequent?**

4. Which 10 pickup zones and which 10 drop-off zones have the most trips (counted by zone ID, shown with zone name and borough)?
5. For a chosen day type (weekday or weekend) and time band (6-10am, 10am-4pm, 4-8pm, 8pm-6am), which 10 pickup zones have the most trips?
6. Which 10 routes (pickup zone to drop-off zone pairs) are most frequent, and what share of all trips do they make up?

**Brief question 3: How do holidays, seasons, and major events affect demand?**

7. How do average trips per day vary by month of the year, comparing each full year (2023-2025) and 2026 (January-September) separately?
8. On each major US holiday (New Year's Day, Memorial Day, July 4, Labor Day, Thanksgiving, Christmas), how do trips that day compare, as a % difference, with the average for the same weekday in that month?

**Brief question 4: Which kinds of trips bring in the most money: airport runs, trips within Manhattan, or trips in the outer boroughs?**

Trip types: **Airport** = picks up or drops off at JFK, LaGuardia or Newark; **Within Manhattan** = both ends in Manhattan (not an airport trip); **Outer boroughs** = every other trip.

9. For each trip type, what are the trip count, total revenue, and share of all revenue?
10. For each trip type, what is the average revenue per trip and per hour of trip time?
11. For each trip type and time band (6-10am, 10am-4pm, 4-8pm, 8pm-6am), what is the revenue per hour of trip time?

12. *Removed on 2026-12-02 by the Spec Lead: the demand projection was dropped so the dashboard shows recorded data only. The number is not reused.*

**Added by the team (approved by the Spec Lead), for brief question 2: a map of where trips start and end.**

13. On a map of New York City, how many trips start (or end) in each taxi zone?

**Added by the team (approved by the Spec Lead), for brief question 1: when traffic slows drivers down.**

14. For each day of the week and hour of the day, what is the average trip speed in miles per hour?

## Metric definitions

### Shared rules (apply to every metric unless it says otherwise)

| Term | Definition |
|---|---|
| Valid trip | A row of `trip` with `total_amount > 0`, a duration (`dropoff_at - pickup_at`) of at least 1 minute and at most 3 hours, and `distance_miles <= 300`. Removes voids, refunds, disputes, trips under 1 minute (most are meter starts and stops, not rides), impossible times, and impossible distances. Leaves 2,328,636 of 2,421,766 trips. |
| Period | Trips whose `pickup_at` falls between a start and an end date, inclusive. Default: the latest 12 months in the data, 1 Oct 2025 to 30 Sep 2026. |
| Day of week, hour | From `pickup_at` (local New York time as stored). Weekday = Monday to Friday; weekend = Saturday and Sunday. |
| Time band | By pickup hour: 6-10am = hours 6-9; 10am-4pm = 10-15; 4-8pm = 16-19; 8pm-6am = 20-23 and 0-5. |
| Known zone | Any zone except 264 (Unknown) and 265 (Outside of NYC). Unknown-zone trips count toward demand (metrics 1-3, 7-8) but are left out of zone, route and trip-type metrics (4-6, 9-11, 13). A zone count (metrics 4, 5, 13) leaves a trip out only when the zone it counts is unknown: a pickup count needs a known pickup zone, a drop-off count a known drop-off zone. Routes and trip types (metrics 6, 9-11) need both zones known, and so does any Trip type filter choice other than All trips. Zones are always grouped by `zone_id`, never by `zone_name`. |
| Trip type | **Airport** if pickup or drop-off zone is 1 (Newark), 132 (JFK) or 138 (LaGuardia); otherwise **Within Manhattan** if both zones are in borough Manhattan; otherwise **Outer boroughs**. Both zones must be known. **Trip type filter** (metrics 1-6): default *All trips* applies no trip-type rule; choosing a type keeps only valid trips of that type. |
| Revenue | `total_amount - tip_amount`: everything the rider paid except tips, because cash tips are never recorded. |
| Trip hours | `(dropoff_at - pickup_at)` in hours. |
| Speed trips | Valid trips with `distance_miles > 0`. Used only for metric 14; zero-distance trips (about 4.7%) would wrongly pull speeds down. Screen 1's Slowest slot tile also shows the average speed for the chosen period and trip type: total miles ÷ total trip hours over speed trips. Speed is total miles ÷ total hours, not an average of each trip's speed, so the few impossible speeds in the data barely move it. |
| Holidays | New Year's Day (1 Jan), Memorial Day (last Monday in May), Independence Day (4 Jul), Labor Day (first Monday in Sep), Thanksgiving (fourth Thursday in Nov), Christmas (25 Dec), on the actual date, for every year in the data. |

### Metrics

| # | Metric | Formula | Granularity (one row per) | Filters | Source |
|---|---|---|---|---|---|
| 1 | Average trips per hour slot | Valid trips started in the slot ÷ number of calendar dates in the period with that day of week | Day of week × hour (168 rows) | Valid trip; period; trip type | `trip.pickup_at`, `dropoff_at`, `total_amount` (plus `pickup_zone_id`, `dropoff_zone_id`, `zone.borough` when a trip type is chosen) |
| 2 | Busiest and quietest slots | Metric 1 ranked; top 10 and bottom 10 | Slot (20 rows: 10 busiest, 10 quietest) | As metric 1 | As metric 1 |
| 3 | Weekday vs weekend hourly curve | Valid trips started in the hour on weekdays (or weekends) ÷ number of weekday (or weekend) dates in the period; peak hour = hour with the highest value | Day type × hour (48 rows) | Valid trip; period; trip type | As metric 1 |
| 4 | Top pickup and drop-off zones | Count of valid trips by `pickup_zone_id` (and separately by `dropoff_zone_id`); top 10 each, with zone name and borough | Zone × end (pickup or drop-off) (20 rows) | Valid trip; period; known zone; trip type | `trip.pickup_zone_id`, `dropoff_zone_id`; `zone.zone_id`, `zone_name`, `borough` |
| 5 | Top pickup zones by day type and time band | Valid trips by `pickup_zone_id` in the chosen day type and time band ÷ number of dates of that day type in the period (average trips per day); top 10 | Pickup zone (10 rows) | Valid trip; period; known zone; day type; time band; trip type | As metric 4, plus `trip.pickup_at` |
| 6 | Top routes | Count of valid trips by (`pickup_zone_id`, `dropoff_zone_id`); share = route trips ÷ all valid trips with both zones known in the period; top 10 | Route (pickup zone → drop-off zone) (10 rows) | Valid trip; period; both zones known; trip type | As metric 4 |
| 7 | Average trips per day by month | Valid trips started in the month ÷ calendar days in the month | Year × month (45 rows, Jan 2023 to Sep 2026) | Valid trip; whole data range (not the period filter) | `trip.pickup_at`, `dropoff_at`, `total_amount` |
| 8 | Holiday effect | (Valid trips on the holiday − average valid trips on the other dates with the same day of week in the same month and year) ÷ that average × 100 | Holiday date (one row per holiday in the data) | Valid trip; whole data range | As metric 7 |
| 9 | Revenue by trip type | Trip count; total revenue; share = trip-type revenue ÷ revenue of all three types | Trip type (3 rows) | Valid trip; period; both zones known | `trip.pickup_zone_id`, `dropoff_zone_id`, `total_amount`, `tip_amount`; `zone.borough` |
| 10 | Revenue per trip and per trip hour | Total revenue ÷ trip count; total revenue ÷ total trip hours | Trip type (3 rows) | As metric 9 | As metric 9, plus `trip.pickup_at`, `dropoff_at` |
| 11 | Revenue per trip hour by time band | Total revenue ÷ total trip hours, within each trip type and time band | Trip type × time band (12 rows) | As metric 9 | As metric 10 |
| 12 | *Removed (was: projected trips per day)* | n/a | n/a | n/a | n/a |
| 13 | Trips by zone for the map | Count of valid trips by `pickup_zone_id` (or by `dropoff_zone_id`, as the reader chooses), for every known zone; each zone is shaded by its count on the zone-boundary map. Zones 56 and 57 are drawn as one area (Corona) and zones 103, 104 and 105 as one area (Governor's, Ellis and Liberty Islands), with their trips added together, because the city's boundary file cannot tell them apart; all other metrics still count them separately | Map area (260 areas) | Valid trip; period; known zone; trip type; pickups or drop-offs | `trip.pickup_zone_id`, `dropoff_zone_id`; `zone.zone_id`, `zone_name`, `borough`; zone boundary file |
| 14 | Average trip speed by hour slot | Sum of `distance_miles` ÷ sum of trip hours, over speed trips started in the slot | Day of week × hour (168 rows; a slot with no trips shows blank, not 0) | Speed trip; period; trip type | `trip.distance_miles`, `pickup_at`, `dropoff_at`, `total_amount` (plus `pickup_zone_id`, `dropoff_zone_id`, `zone.borough` when a trip type is chosen) |

## Data sources

Database `streetfare` on the course server (schema `public`). Every source below was confirmed with a read-only query on 2026-11-30.

| Table | One row per | Columns used |
|---|---|---|
| `trip` | One cab trip, meter on to meter off (2,421,766 rows, 1 Jan 2023 to 30 Sep 2026) | `trip_id`, `pickup_at`, `dropoff_at`, `pickup_zone_id`, `dropoff_zone_id`, `distance_miles` (valid-trip rule; speed in metric 14), `total_amount`, `tip_amount` |
| `zone` | One taxi zone (265 rows) | `zone_id`, `zone_name`, `borough` |
| Zone boundary file (not in the database) | One taxi zone outline (263 shapes) | `locationid` (matches `zone.zone_id`), `zone`, `borough`, outline. Source: NYC Taxi & Limousine Commission, "NYC Taxi Zones", NYC Open Data dataset `8meu-9t5y`, downloaded as GeoJSON on 2026-12-02 and stored at `data/taxi_zones.geojson` (outlines simplified to about 5 m and rounded to 5 decimal places: 455 KB instead of 3.9 MB; all 263 shapes and 260 zone numbers kept). Zones 264 and 265 have no outline. The file labels zone 57's outline as 56 and zones 104 and 105's as 103, hence the merged map areas in metric 13. |

## Screens and interactions

| Screen | Answers | Filters (default) |
|---|---|---|
| 1. When: demand and speed by day and hour | Questions 1, 2, 3, 14 | Date range (1 Oct 2025 - 30 Sep 2026); Trip type (All trips) |
| 2. Where: zones and routes | Questions 4, 5, 6, 13 | Date range (1 Oct 2025 - 30 Sep 2026); Trip type (All trips); Day type (Weekday) and Time band (4-8pm), which apply to question 5 only; Map shows (Pickups or Drop-offs; default Pickups), which applies to the map only |
| 3. Seasons and holidays | Questions 7, 8 | None: always the full data range, 1 Jan 2023 - 30 Sep 2026 |
| 4. Money by trip type | Questions 9, 10, 11 | Date range (1 Oct 2025 - 30 Sep 2026) |

- Filters are dropdowns and date pickers only; the reader never types SQL. The date range cannot go outside 1 Jan 2023 - 30 Sep 2026.
- Changing a filter changes only the screen it sits on.
- Screen 4 carries a note that revenue per trip hour counts only time with a rider aboard; it excludes waiting for fares and empty drives back, so it is not earnings per shift hour.

## Acceptance criteria

Values were read from the database on 2026-11-30 and recomputed on 2026-12-02 with the 300-mile and 1-minute valid-trip rules, for a fixed, complete date range, so new data cannot change them. "12-month range" means a date range of 1 Oct 2025 to 30 Sep 2026. Averages show one decimal, counts whole numbers, money per trip or hour in cents, revenue totals in whole dollars, shares one decimal. Every figure also gets a reconciliation test against an independent SQL answer.

- **AC-1** (question 1): Given the 12-month range and Trip type All trips, when the reader opens screen 1, then the heat map has 168 slots (7 days x 24 hours) and Thursday 5pm shows 132.9 average trips per hour.
- **AC-2** (question 1): Given the 12-month range and Trip type Airport, when the reader opens screen 1, then Thursday 5pm shows 10.8 average trips per hour and is the busiest slot.
- **AC-3** (question 1): Given screen 1, when the reader opens the date range picker, then it allows no date before 1 Jan 2023 or after 30 Sep 2026.
- **AC-4** (question 2): Given the 12-month range and Trip type All trips, when the reader opens screen 1, then the busiest-slots list has 10 rows headed by Thursday 5pm (132.9), and the quietest-slots list has 10 rows headed by Tuesday 3am (2.7).
- **AC-5** (question 3): Given the 12-month range and Trip type All trips, when the reader opens screen 1, then the weekday curve peaks at 5pm with 122.1 average trips per hour and the weekend curve peaks at 4pm with 81.2.
- **AC-6** (question 4): Given the 12-month range and Trip type All trips, when the reader opens screen 2, then the top pickup zone is zone 74, East Harlem North (Manhattan), with 134,715 trips, the top drop-off zone is zone 75, East Harlem South, with 30,067 trips, and neither list contains zone 264 or 265.
- **AC-7** (question 4): Given the 12-month range and Trip type Airport, when the reader opens screen 2, then the top pickup zone is zone 82 with 5,052 trips.
- **AC-8** (question 5): Given the 12-month range, Trip type All trips, Day type Weekday and Time band 4-8pm, when the reader opens screen 2, then the top pickup zone is zone 74 with 84.8 average trips per day, followed by zone 75 with 83.7.
- **AC-9** (question 5): Given screen 2, when the reader changes Day type or Time band, then only the question 5 table changes; the question 4 and question 6 figures and the map stay the same.
- **AC-10** (question 6): Given the 12-month range and Trip type All trips, when the reader opens screen 2, then the top route is zone 74 to zone 75 with 21,312 trips, a 4.2% share of trips with both zones known.
- **AC-11** (question 7): Given screen 3, when the reader opens it, then the monthly view has 45 months (Jan 2023 to Sep 2026) and January 2025 shows 1,498 average trips per day.
- **AC-12** (question 7): Given any date range or trip type chosen on screens 1, 2 or 4, when the reader opens screen 3, then it has no filters and its figures are unchanged.
- **AC-13** (question 8): Given screen 3, when the reader opens it, then Independence Day 2025 (Friday 4 Jul) shows -39.7% against other Fridays in July 2025, and Christmas 2025 (Thursday 25 Dec) shows -61.6% against other Thursdays in December 2025.
- **AC-14** (question 9): Given the 12-month range, when the reader opens screen 4, then the three trip types total 502,155 trips; Outer boroughs shows 208,921 trips, $5,594,540 revenue and a 49.1% share; Within Manhattan 275,352 trips, $5,026,516 and 44.2%; Airport 17,882 trips, $762,420 and 6.7%.
- **AC-15** (question 9): Given a date range of 1 Jan to 31 Dec 2024, when the reader opens screen 4, then Airport shows 26,268 trips, Outer boroughs 249,299 and Within Manhattan 355,410.
- **AC-16** (question 10): Given the 12-month range, when the reader opens screen 4, then revenue per trip is $42.64 (Airport), $18.25 (Within Manhattan) and $26.78 (Outer boroughs), and revenue per trip hour is $119.88, $81.44 and $74.11 respectively.
- **AC-17** (question 11): Given the 12-month range, when the reader opens screen 4, then the revenue-per-hour table has 12 rows (3 trip types x 4 time bands) and Airport's highest band is 6-10am at $134.20 per trip hour.
- **AC-18**: *Removed on 2026-12-02 with question 12 (the demand projection). The ID is not reused.*
- **AC-19** (question 13): Given the 12-month range, Trip type All trips and Map shows Pickups, when the reader opens screen 2, then the map has 260 shaded zone areas totalling 506,609 trips, zone 74 (East Harlem North) is the darkest with 134,715, the merged Corona area (zones 56 and 57) shows 611, and zones 264 and 265 do not appear.
- **AC-20** (question 13): Given the 12-month range and Trip type All trips, when the reader switches Map shows to Drop-offs, then the map totals 502,568 trips, zone 75 (East Harlem South) is the darkest with 30,067, the merged Corona area shows 1,870, and no other figure on screen 2 changes.
- **AC-21** (question 14): Given the 12-month range and Trip type All trips, when the reader opens screen 1, then the speed view has 168 slots, the slowest is Wednesday 4pm at 9.6 mph, the fastest is Wednesday 4am at 20.6 mph, and Thursday 5pm shows 9.8 mph.
- **AC-22** (question 14): Given the 12-month range and Trip type Airport, when the reader opens screen 1, then Thursday 5pm shows 16.3 mph, and the one slot with no airport trips shows blank rather than 0.
- **AC-23** (question 5): Given the 12-month range, Trip type All trips, Day type Weekday and Time band Evening Rush, when the reader opens screen 2 or Recommendations, then every time band on screen reads by its name with its hours ("Evening Rush (4pm-8pm)", "Morning Rush (6am-10am)"), and no headline or caption shows a bare code such as "4-8pm" or "6-10am".
- **AC-24** (question 6): Given the 12-month range and Trip type All trips, when the reader opens screen 2, then the Top route tile reads "Top route: East Harlem North to East Harlem South" with 21,312 trips.

## Out of scope

- **Major events** (brief question 3): the trip records carry no event dates, so any event analysis would rest on dates the team picks by hand. Seasons and holidays are covered instead.
- **Tips and payment analysis:** no tip figures and no breakdowns by payment type, rate code or `trip_type_id`. Cash tips are never recorded, and 7.7% of trips (about $5.8 million) lack payment details.
- **Driver and vendor performance:** no per-driver or per-vendor figures. The data has no driver ID, and the decision is about when and where drivers work, not who.
- **Street-level maps and live data:** the only map is the zone-level map in question 13 (no street maps, no Google Maps, no routes drawn on a map), and the data is not live.
- **Other distance and speed figures (deferred, not dropped):** apart from speed by hour slot (question 14) and the average speed its Slowest slot tile is compared with, no figure in this build reports distance or speed (`trip.distance_miles` is otherwise used only to drop trips over 300 miles from every figure), because distances are unreliable (about 4.7% are zero, 1,098 are over 100 miles, the longest claims 278,990). The column stays in the database and may be used later, for example in Make it yours, provided the team first agrees a cleaning rule for implausible distances, writes it into this spec, and gives each new figure a reconciliation test.
- **Forecasting and projections:** the dashboard shows recorded trips only (1 Jan 2023 to 30 Sep 2026). No projections, trend extrapolations or forecasting models.
