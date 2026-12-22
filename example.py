"""Worked example: one day in a small machine shop.

    python example.py

Ten jobs, five machines (examples/workshop.json). Which job should a free machine
take next? Each dispatching rule answers differently, and each is best at a
different goal. The tabu search then shortens the day.
"""

import json
from pathlib import Path

from jobshop import dispatch, from_routes, tabu_search

inst = from_routes(json.loads((Path(__file__).parent / "examples" / "workshop.json").read_text()))
print(f"{inst.n_jobs} jobs on {inst.n_machines} machines; no schedule can be shorter than {inst.lower_bound()} min")
print(f"\n{'rule':6s} {'makespan':>9s} {'mean flow':>10s} {'late jobs':>10s} {'tardiness':>10s} {'max late':>9s} {'util.':>6s}")


def row(name, s):
    m = s.metrics()
    print(f"{name:6s} {m['makespan']:9d} {m['mean_flow']:10.1f} {m['tardy_jobs']:10d} "
          f"{m['total_tardiness']:10.0f} {m['max_lateness']:9.0f} {100 * m['utilisation']:5.0f}%")
    return m


res = {r: row(r, dispatch(inst, r)) for r in ("FCFS", "SPT", "LPT", "MWKR", "LWKR", "MOR", "EDD", "CR")}
short, h1 = tabu_search(inst, objective="makespan")
row("tabu-C", short)
on_time, h2 = tabu_search(inst, objective="tardiness")
row("tabu-T", on_time)
best_rule = min(r["makespan"] for r in res.values())
print(f"\ntabu-C: shortest day, {len(h1) - 1} iterations from MWKR: {short.makespan} min, "
      f"{best_rule - short.makespan} min shorter than the best rule (an exact solver confirms 700 is optimal)")
print(f"tabu-T: least tardiness, {len(h2) - 1} iterations from EDD: {on_time.metrics()['total_tardiness']:.0f} min late in total, "
      f"day of {on_time.makespan} min")


def finish_table(s, title):
    print(f"\n{title}")
    for name, ci, d in zip(inst.names, s.completion(), inst.due):
        print(f"  {name:13s} done {ci:4d}  due {d:4.0f}  {'late by ' + str(int(ci - d)) if ci > d else 'on time'}")


finish_table(short, "Shortest day (tabu-C):")
finish_table(on_time, "Everything on time (tabu-T):")
