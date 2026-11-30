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

## Data sources

## Screens and interactions

## Acceptance criteria

## Out of scope

- **Major events** (brief question 3): the trip records carry no event dates, so any event analysis would rest on dates the team picks by hand. Seasons and holidays are covered instead.
