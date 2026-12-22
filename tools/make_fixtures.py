"""Write tests/fixtures.json: random instances with optimal makespans from an exact solver.

    pip install ortools
    python tools/make_fixtures.py

Only the tests' reference data needs OR-Tools; the library itself does not. Each
instance is 'Taillard-like': every job visits every machine once in a random
order, times uniform in 1..99.
"""

import json
import random
import sys
from pathlib import Path

from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from jobshop import FT06, parse_standard  # noqa: E402


def random_instance(rng, n, m):
    jobs = []
    for _ in range(n):
        order = list(range(m))
        rng.shuffle(order)
        jobs.append([(mm, rng.randint(1, 99)) for mm in order])
    return jobs


def optimum(jobs, seconds=60, due=None):
    """Optimal makespan, or with due dates the least total tardiness (makespan as tie-break)."""
    model = cp_model.CpModel()
    horizon = sum(p for o in jobs for _, p in o)
    per_machine, ends = {}, []
    for o in jobs:
        prev = None
        for mm, p in o:
            s = model.NewIntVar(0, horizon, "")
            e = model.NewIntVar(0, horizon, "")
            per_machine.setdefault(mm, []).append(model.NewIntervalVar(s, p, e, ""))
            if prev is not None:
                model.Add(s >= prev)
            prev = e
        ends.append(prev)
    for ivs in per_machine.values():
        model.AddNoOverlap(ivs)
    cmax = model.NewIntVar(0, horizon, "")
    model.AddMaxEquality(cmax, ends)
    if due is None:
        model.Minimize(cmax)
    else:
        late = []
        for e, d in zip(ends, due):
            t = model.NewIntVar(0, horizon, "")
            model.Add(t >= e - int(d))
            late.append(t)
        model.Minimize(sum(late) * (horizon + 1) + cmax)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = 2
    status = solver.Solve(model)
    assert status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    if due is not None:
        tard = sum(max(0, solver.Value(e) - int(d)) for e, d in zip(ends, due))
        return (tard, int(solver.Value(cmax))), status == cp_model.OPTIMAL
    return int(solver.Value(cmax)), status == cp_model.OPTIMAL


def main():
    rng = random.Random(2026)
    out = []
    ft = parse_standard(FT06).jobs
    out.append({"name": "ft06", "jobs": ft, "optimum": optimum(ft)[0], "proven": True})
    for n, m, k in ((6, 6, 4), (10, 5, 4), (8, 8, 4), (10, 10, 4)):
        for i in range(k):
            jobs = random_instance(rng, n, m)
            best, proven = optimum(jobs)
            out.append({"name": f"r{n}x{m}-{i}", "jobs": jobs, "optimum": best, "proven": proven})
            print(out[-1]["name"], best, "optimal" if proven else "best found")
    (ROOT / "tests" / "fixtures.json").write_text(json.dumps(out))
    from jobshop import from_routes
    ws = from_routes(json.loads((ROOT / "examples" / "workshop.json").read_text()))
    print("workshop: optimal makespan", optimum(ws.jobs)[0],
          "; least total tardiness, makespan", optimum(ws.jobs, due=ws.due)[0])


if __name__ == "__main__":
    main()
