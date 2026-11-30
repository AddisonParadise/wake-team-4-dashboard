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

## Metric definitions

### Shared rules (apply to every metric unless it says otherwise)

| Term | Definition |
|---|---|
| Valid trip | A row of `trip` with `total_amount > 0`, `dropoff_at > pickup_at`, and `dropoff_at - pickup_at <= 3 hours`. Removes voids, refunds, disputes, and impossible times. |
| Period | Trips whose `pickup_at` falls between a start and an end date, inclusive. Default: the latest 12 months in the data, 1 Oct 2025 to 30 Sep 2026. |
| Day of week, hour | From `pickup_at` (local New York time as stored). Weekday = Monday to Friday; weekend = Saturday and Sunday. |
| Time band | By pickup hour: 6-10am = hours 6-9; 10am-4pm = 10-15; 4-8pm = 16-19; 8pm-6am = 20-23 and 0-5. |
| Known zone | Any zone except 264 (Unknown) and 265 (Outside of NYC). Unknown-zone trips count toward demand (metrics 1-3, 7-8) but are left out of zone, route and trip-type metrics (4-6, 9-11). Zones are always grouped by `zone_id`, never by `zone_name`. |
| Trip type | **Airport** if pickup or drop-off zone is 1 (Newark), 132 (JFK) or 138 (LaGuardia); otherwise **Within Manhattan** if both zones are in borough Manhattan; otherwise **Outer boroughs**. Both zones must be known. **Trip type filter** (metrics 1-6): default *All trips* applies no trip-type rule; choosing a type keeps only valid trips of that type. |
| Revenue | `total_amount - tip_amount`: everything the rider paid except tips, because cash tips are never recorded. |
| Trip hours | `(dropoff_at - pickup_at)` in hours. |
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

## Data sources

Database `streetfare` on the course server (schema `public`). Every source below was confirmed with a read-only query on 2026-11-30.

| Table | One row per | Columns used |
|---|---|---|
| `trip` | One cab trip, meter on to meter off (2,421,766 rows, 1 Jan 2023 to 30 Sep 2026) | `trip_id`, `pickup_at`, `dropoff_at`, `pickup_zone_id`, `dropoff_zone_id`, `total_amount`, `tip_amount` |
| `zone` | One taxi zone (265 rows) | `zone_id`, `zone_name`, `borough` |

## Screens and interactions

| Screen | Answers | Filters (default) |
|---|---|---|
| 1. When: demand by day and hour | Questions 1, 2, 3 | Date range (1 Oct 2025 - 30 Sep 2026); Trip type (All trips) |
| 2. Where: zones and routes | Questions 4, 5, 6 | Date range (1 Oct 2025 - 30 Sep 2026); Trip type (All trips); Day type (Weekday) and Time band (4-8pm), which apply to question 5 only |
| 3. Seasons and holidays | Questions 7, 8 | None: always the full data range, 1 Jan 2023 - 30 Sep 2026 |
| 4. Money by trip type | Questions 9, 10, 11 | Date range (1 Oct 2025 - 30 Sep 2026) |

- Filters are dropdowns and date pickers only; the reader never types SQL. The date range cannot go outside 1 Jan 2023 - 30 Sep 2026.
- Changing a filter changes only the screen it sits on.

## Acceptance criteria

## Out of scope

- **Major events** (brief question 3): the trip records carry no event dates, so any event analysis would rest on dates the team picks by hand. Seasons and holidays are covered instead.
