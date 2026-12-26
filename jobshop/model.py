"""Job-shop instances, schedules and their evaluation.

A job is a fixed sequence of operations, each needing one machine for a given
time. A machine does one operation at a time and an operation is never
interrupted. A schedule is the order in which each machine works through its
operations; the start times follow from it (each operation starts as soon as
its job's previous operation and its machine's previous operation are done).

Everything is plain Python so that the browser version (assets/js/calc-schedule.js
on tunasahin.com) can be a line-by-line port.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


MAX_MACHINES, MAX_TIME = 10_000, 10 ** 9          # more than any shop has; beyond that the file is damaged


@dataclass
class Instance:
    jobs: list[list[tuple[int, int]]]          # job -> [(machine, time), ...]
    due: list[float] | None = None              # due date per job (optional)
    names: list[str] | None = None              # job names (optional)
    machine_names: list[str] | None = None

    def __post_init__(self):
        if not self.jobs or any(not ops for ops in self.jobs):
            raise ValueError("every job needs at least one operation")
        for j, ops in enumerate(self.jobs):
            for m, p in ops:
                if m < 0 or p < 0:
                    raise ValueError(f"job {j}: machines and times must be non-negative")
                if m >= MAX_MACHINES or p > MAX_TIME:
                    raise ValueError(f"job {j}: machine {m} or time {p} is too large to be real")
        if self.due is not None and len(self.due) != len(self.jobs):
            raise ValueError("one due date per job")
        if self.due is not None and not all(isinstance(d, (int, float)) and abs(d) <= MAX_TIME for d in self.due):
            raise ValueError("a due date is not a usable number")

    @property
    def n_jobs(self) -> int:
        return len(self.jobs)

    @property
    def n_machines(self) -> int:
        return 1 + max(m for ops in self.jobs for m, _ in ops)

    def ops(self):
        """(job, index in job) for every operation."""
        return [(j, k) for j, o in enumerate(self.jobs) for k in range(len(o))]

    def lower_bound(self) -> int:
        """max(longest job, busiest machine): no schedule can be shorter."""
        load = [0] * self.n_machines
        for o in self.jobs:
            for m, p in o:
                load[m] += p
        return max(max(sum(p for _, p in o) for o in self.jobs), max(load))


def parse_standard(text: str) -> Instance:
    """The OR-Library / Taillard 'standard' format: a line 'n_jobs n_machines', then
    one line per job of machine-time pairs (machines numbered from 0). Lines that
    start with '#' are comments."""
    rows = [ln.split("#", 1)[0].split() for ln in text.splitlines()]
    rows = [r for r in rows if r]
    if not rows:
        raise ValueError("empty instance")
    if len(rows[0]) < 2:
        raise ValueError("the first line must be 'n_jobs n_machines'")
    n, m = int(rows[0][0]), int(rows[0][1])
    if len(rows) < n + 1:
        raise ValueError(f"expected {n} job lines, found {len(rows) - 1}")
    jobs = []
    for j in range(n):
        vals = [int(v) for v in rows[1 + j]]
        if len(vals) % 2:
            raise ValueError(f"job {j}: machine and time must come in pairs")
        ops = [(vals[2 * k], vals[2 * k + 1]) for k in range(len(vals) // 2)]
        if any(mm >= m for mm, _ in ops):
            raise ValueError(f"job {j}: machine number out of range")
        jobs.append(ops)
    return Instance(jobs)


@dataclass
class Schedule:
    instance: Instance
    sequences: list[list[tuple[int, int]]]      # machine -> [(job, op index), ...]
    start: dict[tuple[int, int], int] = field(default_factory=dict)

    @property
    def end(self) -> dict[tuple[int, int], int]:
        return {o: s + self.instance.jobs[o[0]][o[1]][1] for o, s in self.start.items()}

    @property
    def makespan(self) -> int:
        e = self.end
        return max(e.values()) if e else 0

    def completion(self) -> list[int]:
        e = self.end
        return [e[(j, len(o) - 1)] for j, o in enumerate(self.instance.jobs)]

    def metrics(self) -> dict:
        c = self.completion()
        inst = self.instance
        busy = [0] * inst.n_machines
        for o in inst.jobs:
            for m, p in o:
                busy[m] += p
        cmax = self.makespan
        out = {"makespan": cmax, "mean_flow": sum(c) / len(c),
               "utilisation": sum(busy) / (inst.n_machines * cmax) if cmax else 0.0}
        if inst.due is not None:
            late = [max(0.0, ci - d) for ci, d in zip(c, inst.due)]
            out |= {"total_tardiness": sum(late), "tardy_jobs": sum(1 for x in late if x > 0),
                    "max_lateness": max(ci - d for ci, d in zip(c, inst.due))}
        return out


def evaluate(inst: Instance, sequences: list[list[tuple[int, int]]]) -> Schedule | None:
    """Start times of a semi-active schedule from the machine sequences, or None if
    the sequences contradict the job routes (a cycle in the disjunctive graph)."""
    n_ops = sum(len(o) for o in inst.jobs)
    if sum(len(s) for s in sequences) != n_ops:
        raise ValueError("the sequences must contain every operation once")
    mpos = {}
    for m, seq in enumerate(sequences):
        for i, op in enumerate(seq):
            mpos[op] = (m, i)
    # Kahn's algorithm on job and machine arcs
    indeg = {}
    for j, o in enumerate(inst.jobs):
        for k in range(len(o)):
            m, i = mpos[(j, k)]
            indeg[(j, k)] = (k > 0) + (i > 0)
    ready = [op for op in inst.ops() if indeg[op] == 0]
    start: dict[tuple[int, int], int] = {}
    done = 0
    while ready:
        op = ready.pop()
        j, k = op
        m, i = mpos[op]
        s = 0
        if k > 0:
            s = start[(j, k - 1)] + inst.jobs[j][k - 1][1]
        if i > 0:
            pj, pk = sequences[m][i - 1]
            s = max(s, start[(pj, pk)] + inst.jobs[pj][pk][1])
        start[op] = s
        done += 1
        for nxt in ([(j, k + 1)] if k + 1 < len(inst.jobs[j]) else []) + \
                   ([sequences[m][i + 1]] if i + 1 < len(sequences[m]) else []):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                ready.append(nxt)
    if done < n_ops:
        return None
    return Schedule(inst, [list(s) for s in sequences], start)


def is_feasible(sched: Schedule) -> bool:
    """Independent check: job order, no overlap on any machine, every op once."""
    inst, st = sched.instance, sched.start
    if set(st) != set(inst.ops()):
        return False
    for j, o in enumerate(inst.jobs):
        for k in range(1, len(o)):
            if st[(j, k)] < st[(j, k - 1)] + o[k - 1][1]:
                return False
    by_machine: dict[int, list[tuple[int, int]]] = {}
    for (j, k), s in st.items():
        m, p = inst.jobs[j][k]
        by_machine.setdefault(m, []).append((s, s + p))
    for iv in by_machine.values():
        iv.sort()
        for (s0, e0), (s1, e1) in zip(iv, iv[1:]):
            if s1 < e0 and e0 > s0 and e1 > s1:          # zero-length ops never clash
                return False
    return min(st.values()) >= 0


def from_routes(spec: dict) -> Instance:
    """An instance from named machines and routes, as in examples/workshop.json.
    Times are rounded to whole units: the schedule works in integers."""
    try:
        return _from_routes(spec)
    except (TypeError, AttributeError, OverflowError, KeyError):
        raise ValueError("the file needs 'machines' (names) and 'jobs', each with a 'route' of [machine, time] pairs") from None


def _from_routes(spec: dict) -> Instance:
    machines = list(spec["machines"])
    idx = {m: i for i, m in enumerate(machines)}
    jobs, due, names = [], [], []
    for job in spec["jobs"]:
        try:
            jobs.append([(idx[m], math.floor(float(p) + 0.5)) for m, p in job["route"]])
        except KeyError as e:
            raise ValueError(f"{job.get('name', '?')}: unknown machine {e}") from None
        names.append(job.get("name", f"job {len(names)}"))
        if job.get("due") is not None:
            due.append(job["due"])
    if due and len(due) < len(jobs):
        raise ValueError("some jobs have a due date and some do not: give one to every job or to none")
    return Instance(jobs, due or None, names, machines)
