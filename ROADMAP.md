# Roadmap

Phases in critical-path order: each one needs the one before it. Every task
is a GitHub Issue small enough to finish in one fresh session, with its
acceptance criteria and the tests that prove it.

| Phase | Goal | Issues |
|---|---|---|
| 1. Data connection | The app reads the team's database, locally and on Community Cloud | |
| 2. Data layer | Every metric in the spec has a tested function in `dashboard/metrics.py` | |
| 3. Views | Each stakeholder question has a screen section that answers it, built as `design.md` draws it | |
| 4. Filters | The interactions the spec lists work, and the numbers still reconcile | |
| 5. Polish and deploy | The app follows every rule in `design.md`; `mockup.py` is gone; the live app link is in the README | |
| 6. Make it yours | The team makes the dashboard its own, starting from a cover page; every test still passes. | |

## Critical path

<Which Issues block which; filled in from the spec.>

---

## Dashboard review

When the dashboard is finished, a Pitch Lead (or the Pitch Lead side-quest holder) runs the final review. Each fix
becomes a GitHub Issue labeled `phase-1` through `phase-6`, for the phase it
belongs to, and each review adds one line below.

<Filled in by /dashkit:review-dashboard: one line per review, "- YYYY-MM-DD: fixes in #n, #n".>

## Task draft

| # | Phase | Task | AC IDs / task criteria | Tests to write first | Depends on | Assignee |
|---|---|---|---|---|---|---|
| T1 (#4) | 1 | Connect on Community Cloud; deploy the starter page; live link in README | Task criteria: the app opens online and shows "Connected to streetfare"; secrets only in Cloud's Secrets box; the README's live link opens the app | Tests: none new; the full suite stays green | — | dane-stewart |
| T2 (#5) | 2 | Shared trip rules; average trips per hour slot; busiest and quietest slots (metrics 1, 2) | AC-1, AC-2, AC-4 | test_metric1_reconciles, test_metric2_reconciles, test_ac1, test_ac2, test_ac4 | T1 | dane-stewart |
| T3 (#6) | 2 | Weekday vs weekend hourly curve (metric 3) | AC-5 | test_metric3_reconciles, test_ac5 | T2 | alexthompson-byte |
| T4 (#7) | 2 | Average trip speed by hour slot (metric 14) | AC-21, AC-22 | test_metric14_reconciles, test_ac21, test_ac22 | T2 | dane-stewart |
| T5 (#8) | 2 | Top pickup and drop-off zones (metric 4) | AC-6, AC-7 | test_metric4_reconciles, test_ac6, test_ac7 | T2 | alexthompson-byte |
| T6 (#9) | 2 | Top pickup zones by day type and time band (metric 5) | AC-8 | test_metric5_reconciles, test_ac8 | T5 | dane-stewart |
| T7 (#10) | 2 | Top routes (metric 6) | AC-10 | test_metric6_reconciles, test_ac10 | T5 | alexthompson-byte |
| T8 (#11) | 2 | Trips by zone for the map (metric 13) | AC-19, AC-20 | test_metric13_reconciles, test_ac19, test_ac20 | T5 | dane-stewart |
| T9 (#12) | 2 | Average trips per day by month (metric 7) | AC-11 | test_metric7_reconciles, test_ac11 | T2 | alexthompson-byte |
| T10 (#13) | 2 | Holiday effect (metric 8) | AC-13 | test_metric8_reconciles, test_ac13 | T9 | dane-stewart |
| T11 (#14) | 2 | Revenue by trip type; revenue per trip and per trip hour (metrics 9, 10) | AC-14, AC-15, AC-16 | test_metric9_reconciles, test_metric10_reconciles, test_ac14, test_ac15, test_ac16 | T2 | alexthompson-byte |
| T12 (#15) | 2 | Revenue per trip hour by time band (metric 11) | AC-17 | test_metric11_reconciles, test_ac17 | T11 | leahfish |
| T13 (#16) | 3 | Screen 1 When (design.md, Screen 1) | AC-1, AC-4, AC-5, AC-21 | on-screen acceptance test for each AC | T2, T3, T4 | leahfish |
| T14 (#17) | 3 | Screen 2 Where, with the zone map (design.md, Screen 2) | AC-6, AC-8, AC-10, AC-19 | on-screen acceptance test for each AC | T5, T6, T7, T8 | leahfish |
| T15 (#18) | 3 | Screen 3 Seasons and holidays (design.md, Screen 3) | AC-11, AC-13 | on-screen acceptance test for each AC | T9, T10 | leahfish |
| T16 (#19) | 3 | Screen 4 Money, with the trip-hours note (design.md, Screen 4) | AC-14, AC-16, AC-17 | on-screen acceptance test for each AC | T11, T12 | AddisonParadise |
| T17 (#20) | 4 | Date range filter on screens 1, 2, 4 | AC-3, AC-12, AC-15 | test_ac3, test_ac12, test_ac15 | T13, T14, T15, T16 | alexthompson-byte |
| T18 (#21) | 4 | Trip type filter on screens 1, 2 | AC-2, AC-7, AC-22 | test_ac2, test_ac7, test_ac22 | T17 | AddisonParadise |
| T19 (#22) | 4 | Day type and time band filter (screen 2, question 5 table only) | AC-9 | test_ac9 | T14 | AddisonParadise |
| T20 (#23) | 4 | Pickups / drop-offs map switch | AC-20 | test_ac20 | T14 | AddisonParadise |
| T21 (#24) | 5 | Polish to every design.md style rule | Task criteria: each rule under Style rules in design.md holds on every screen | Tests: none new; the full suite stays green | T17, T18, T19, T20 | AddisonParadise |
| T22 (#25) | 5 | Delete mockup.py; final deploy; live link in README | Task criteria: mockup.py is gone; the README's live link opens the finished app | Tests: none new; the full suite stays green | T21 | leahfish |
| T23 (#26) | 6 | Make it yours: run /dashkit:make-it-yours once Phase 5 is done; the whole team is welcome | Task criteria: "## Make it yours" in design.md on main says what the team made its own; the app opens on a cover page with the database's name and the stakeholder brief, word for word; the full suite passes | Any new number on screen gets a reconciliation test; the full suite stays green | T21, T22 | leahfish |
