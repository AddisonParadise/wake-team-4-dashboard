To: Analytics Team (Addison Paradise, Alex Thompson, Dane Stewart, Leah Fisher)
From: Dana Reyes, Director of Fleet Operations, Harborline Taxi Co.

Subject: Dispatch Efficiency Meeting

Hello Team!

I hope you all had a great thanksgiving. I’m asking for your help collecting data and creating a dashboard for our client, NYC Taxi Company. 

They want a dashboard that regularly updates and that they can use to effectively make business decisions..
The decision is how to spread our drivers across the week and across the city: which shifts we add or cut, and where drivers should wait between fares. Right now the plan rests mostly on dispatcher instinct. I'd like it to rest on what our trip records actually show.

Here are some questions we need answered:
How does demand change by hour across each day of the week (weekday vs. weekend)?
Which pickup and drop-off areas are most common, and which routes (area-to-area pairs) are most frequent?
How do holidays, seasons, and major events affect demand?
Which kinds of trips bring in the most money: airport runs, trips within Manhattan, or trips in the outer boroughs?

A few issues that we are already aware of within the data that you should keep in mind are:

Tips are card tips only
The meter never sees a cash tip, so all but 8 of the 621,336 cash trips show a tip_amount of 0, and total_amount leaves cash tips out. Any tip figure compared across payment types sets card tips against tips that were never recorded.

About 7.7% of trips lack payment details
187,432 trips (about 7.7%) have no payment_type_id, rate_code_id, passenger_count, stored_and_forwarded or congestion_surcharge, and 179 more have no trip_type_id. They carry about $5.8 million of the $59.6 million in total_amount, so a breakdown by payment type, rate code or trip type, or an inner join to those code tables, leaves that money out.

Negative and zero totals are in the data
7,354 trips have a negative total_amount and 2,791 a total of exactly 0: voids, refunds and disputes. The negative totals add up to about -$97,500, and every fare component has negative values too, so sums and averages of money include them.

Some distances and times are implausible
About 4.7% of trips (112,834) record a distance_miles of 0, 1,098 record more than 100 miles, and the longest claims 278,990 miles. 1,351 trips drop off before they pick up and 7 last more than a day, so averages of distance, duration or speed include these rows.

Unknown zones and repeated zone names
Zone 264 (borough Unknown) and zone 265 (Outside of NYC) have no place on a map, and 34,270 trips start or end in one of them; zone 1 is Newark Airport, in New Jersey, under the borough EWR. Zone names also repeat: zones 103 to 105 share one name and zones 56 and 57 are both Corona, so counts grouped by zone_name merge different zones.

The congestion fee starts in 2025
cbd_congestion_fee is empty for every trip before 2025, about 60% of all trips; Manhattan's congestion pricing began on January 5, 2025. Since 2025 it is 0.75 on about 9% of trips and 0 on most of the rest, so a fee total or average by year compares empty years with charged ones.

2026 covers nine months only
The data ends on September 30, 2026, so 2026 holds 383,666 trips from nine months against twelve months in each earlier year. Volume also falls every year, from 786,919 trips in 2023 to 591,127 in 2025, so a chart of yearly totals mixes the decline with the short year.

Let us know if you need anything!

Best,
Dana Reyes