# shop-scheduler — which job should the free machine take next?

![tests](https://github.com/tunassahin/shop-scheduler/actions/workflows/tests.yml/badge.svg)

A small, tested Python library for **job-shop scheduling**, the operations-management problem behind every machine shop: each job follows its own route through the machines, a machine does one thing at a time, and the order decides when everything is done. It has the classic **dispatching rules** (built with the Giffler–Thompson algorithm, so every schedule is active) and a **tabu search** that improves either the makespan or the total tardiness. Results are checked against **proven optima from an exact solver**.

No dependencies. Try it in the browser at [tunasahin.com/projects/shop-scheduler](https://tunasahin.com/projects/shop-scheduler/): edit the jobs, pick a rule or run the tabu search, and see the Gantt chart. The page runs a line-by-line JavaScript port that gives the same schedules.

![two Gantt charts of the same workshop](docs/schedules.png)

*The same ten jobs, scheduled for two different goals. Top: the shortest possible day (700 min, proven optimal), but eight jobs are late. Bottom: every job on time, at the price of a 90 min longer day.*

## The worked example

A small machine shop's day (`examples/workshop.json`): ten jobs (a shaft, brackets, a housing, a batch of pins…) on five machines (saw, lathe, mill, drill, inspection), each with a due date. The mill carries 675 min of work, so no schedule can be shorter than that. `python example.py`:

| Rule | Makespan | Mean flow time | Late jobs | Total tardiness |
|---|---|---|---|---|
| FCFS (first come, first served) | 735 | 413.5 | 5 | 590 |
| SPT (shortest operation first) | 820 | 357.0 | 2 | 240 |
| LWKR (least work remaining) | 845 | **336.5** | 3 | 155 |
| MWKR (most work remaining) | 715 | 513.5 | 8 | 1590 |
| EDD (earliest due date) | 870 | 355.5 | **1** | **30** |
| CR (critical ratio) | 880 | 409.0 | 4 | 245 |
| **tabu search, makespan** | **700** | 578.5 | 8 | 1880 |
| **tabu search, tardiness** | 790 | 361.5 | **0** | **0** |

**There is no best rule, only a best rule for a goal.** MWKR gives the shortest day of the rules, LWKR the shortest average wait and EDD the fewest late jobs. The tabu search beats every rule on its own objective, and both of its results are optimal: OR-Tools CP-SAT proves 700 min is the shortest possible day and that a schedule with no late job exists. The two goals pull in opposite directions; the shortest day makes eight of ten jobs late.

## Against proven optima

`tests/fixtures.json` holds Fisher and Thompson's classic 6×6 instance (optimum 55) and 16 random instances of 6×6 to 10×10 (times 1–99, every job visits every machine), all solved to proven optimality by CP-SAT (`tools/make_fixtures.py`). With its default settings, the tabu search:

- finds the optimum of **14 of the 17**, including ft06 (55) and three of the four 10×10 instances;
- is never more than **1.4 %** above the optimum (mean 0.18 %), in at most 2 s each;
- the best of the six dispatching rules is 14 % above on average.

## What's inside

| Module | Contents |
|---|---|
| [`jobshop/model.py`](jobshop/model.py) | `Instance` (routes, due dates, names), the OR-Library format and named JSON routes, `evaluate` (start times from machine sequences; detects cycles), an independent feasibility check, metrics (makespan, mean flow, tardiness, late jobs, max lateness, utilisation), the lower bound |
| [`jobshop/solve.py`](jobshop/solve.py) | Giffler–Thompson with eight rules (SPT, LPT, MWKR, LWKR, MOR, FCFS, EDD, CR), critical path, tabu search on the critical-swap neighbourhood (makespan) or all adjacent swaps (tardiness) |
| [`jobshop/__main__.py`](jobshop/__main__.py) | `python -m jobshop examples/workshop.json --tabu` |
| [`example.py`](example.py) | The worked example above |

## Verification (tests)

- Every rule on every fixture gives a feasible schedule, checked by a separate function (job order, no overlap, every operation once), and never beats the proven optimum or the lower bound.
- Giffler–Thompson schedules are **active**: no operation fits into an earlier idle gap on its machine.
- On one machine, SPT gives the least mean flow time and EDD the least maximum lateness, checked against all 720 orders of six jobs (Smith's and Jackson's rules).
- The critical path is a chain of job or machine arcs, with no slack, from 0 to the makespan.
- `evaluate` rejects machine orders that contradict the routes (a cycle).
- Tabu reaches 55 on ft06, stays within 3 % of every proven optimum, beats the rules, and reaches the workshop's two exact optima.
- The random number generator matches the JavaScript one bit for bit.

## Usage

```bash
pip install -r requirements.txt
python example.py
python -m jobshop examples/ft06.txt --tabu
python -m jobshop examples/workshop.json --rule EDD --tabu --objective tardiness
pytest                         # 168 tests, ~20 s
python docs/make_figures.py    # regenerate the figure
pip install ortools && python tools/make_fixtures.py   # re-derive the optima (only for the tests' data)
```

## Limits

- The classic job shop: one machine per operation, no set-up times, no alternative machines, no transport times, everything available at time 0, no breakdowns. Adding release dates or set-ups would change the algorithms, not just the data.
- The tabu search is a good heuristic, not a proof: it found the optimum of 14 of 17 test instances, not all. For large shops (hundreds of operations) the neighbourhood evaluation, which recomputes the whole schedule, becomes the bottleneck.

MIT licence.
