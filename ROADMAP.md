# Roadmap

Phases in critical-path order: each one needs the one before it. Every task
is a GitHub Issue small enough to finish in one fresh session, with its
acceptance criteria and the tests that prove it.

| Phase | Goal | Issues |
|---|---|---|
| 1. Data connection | The app reads the team's database, locally and on Community Cloud | #4 |
| 2. Data layer | Every metric in the spec has a tested function in `dashboard/metrics.py` | #5, #6, #7, #8, #9, #10, #11, #12, #13, #14, #15, #29 |
| 3. Views | Each stakeholder question has a screen section that answers it, built as `design.md` draws it | #16, #17, #18, #19 |
| 4. Filters | The interactions the spec lists work, and the numbers still reconcile | #20, #21, #22, #23 |
| 5. Polish and deploy | The app follows every rule in `design.md`; `mockup.py` is gone; the live app link is in the README | #24, #25 |
| 6. Make it yours | The team makes the dashboard its own, starting from a cover page; every test still passes. | #26 |

## Critical path

Longest chain (any delay here delays the whole dashboard):
#4 → #5 → #8 → #9 / #10 / #11 → #17 → #20 → #21 → #24 → #25 → #26.

| Issue | Blocks |
|---|---|
| #4 Cloud connection | #5 |
| #5 Metrics 1-2 and shared trip rules | #6, #7, #8, #12, #14, #16 |
| #6 Metric 3, #7 Metric 14 | #16 |
| #8 Metric 4 | #9, #10, #11, #17 |
| #9 Metric 5, #10 Metric 6, #11 Metric 13 | #17 |
| #12 Metric 7 | #13, #18 |
| #13 Metric 8 | #18 |
| #14 Metrics 9-10 | #15, #19 |
| #15 Metric 11 | #19 |
| #29 Stronger metric 1 checks | nothing (off the critical path) |
| #16, #18, #19 Screens 1, 3, 4 | #20 |
| #17 Screen 2 | #20, #22, #23 |
| #20 Date range filter | #21, #24 |
| #21, #22, #23 Other filters | #24 |
| #24 Polish | #25, #26 |
| #25 Final deploy | #26 |

---

## Dashboard review

When the dashboard is finished, a Pitch Lead (or the Pitch Lead side-quest holder) runs the final review. Each fix
becomes a GitHub Issue labeled `phase-1` through `phase-6`, for the phase it
belongs to, and each review adds one line below.

<Filled in by /dashkit:review-dashboard: one line per review, "- YYYY-MM-DD: fixes in #n, #n".>
