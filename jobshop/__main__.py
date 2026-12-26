"""Command line:  python -m jobshop instance.txt [--rule MWKR] [--tabu] [--objective makespan]

instance.txt is in the OR-Library format ('n m', then machine-time pairs per job),
or a .json file with named machines and routes like examples/workshop.json.
"""

from __future__ import annotations

import argparse
import json
import sys

from .model import from_routes, parse_standard
from .solve import RULES, dispatch, tabu_search


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m jobshop", description="Schedule a job shop.")
    p.add_argument("file")
    p.add_argument("--rule", default="MWKR", choices=list(RULES))
    p.add_argument("--tabu", action="store_true", help="improve the schedule with tabu search")
    p.add_argument("--objective", default="makespan", choices=["makespan", "tardiness"])
    p.add_argument("--iterations", type=int, default=3000)
    a = p.parse_args(argv)
    try:
        text = open(a.file).read()
        inst = from_routes(json.loads(text)) if a.file.endswith(".json") else parse_standard(text)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    s = dispatch(inst, a.rule)
    if a.tabu:
        s, hist = tabu_search(inst, s, a.iterations, objective=a.objective)
    m = s.metrics()
    print(f"{inst.n_jobs} jobs x {inst.n_machines} machines, lower bound {inst.lower_bound()}")
    print("  ".join(f"{k} {v:.4g}" for k, v in m.items()))
    names = inst.machine_names or [f"M{i}" for i in range(inst.n_machines)]
    jobs = inst.names or [f"J{j}" for j in range(inst.n_jobs)]
    for mi, seq in enumerate(s.sequences):
        print(f"{names[mi]:>12s}: " + "  ".join(f"{jobs[j]}@{s.start[(j, k)]}" for j, k in seq))
    return 0


if __name__ == "__main__":
    sys.exit(main())
