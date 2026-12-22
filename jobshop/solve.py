"""Building schedules: dispatching rules (Giffler-Thompson) and tabu search.

Giffler-Thompson builds an *active* schedule (no operation could start earlier
without delaying another): at each step it finds the operation that would finish
first, takes every operation competing for the same machine that could start
before that, and lets a dispatching rule pick one.

The tabu search improves the makespan. Its neighbourhood swaps two adjacent
operations on a critical path that share a machine (van Laarhoven, Aarts and
Lenstra, 1992); such a swap can never create a cycle, so every neighbour is a
valid schedule. The reverse swap is tabu for a random tenure, a move that beats
the best schedule so far is allowed anyway.
"""

from __future__ import annotations

import math

from .model import Instance, Schedule, evaluate

RULES = {
    "SPT": "shortest processing time",
    "LPT": "longest processing time",
    "MWKR": "most work remaining",
    "LWKR": "least work remaining",
    "MOR": "most operations remaining",
    "FCFS": "first come, first served",
    "EDD": "earliest due date",
    "CR": "smallest critical ratio (time to due date / work remaining)",
}


class Mulberry32:
    """Same generator, bit for bit, as the JavaScript version."""

    def __init__(self, seed: int):
        self.a = seed & 0xFFFFFFFF

    def u32(self) -> int:
        M = 0xFFFFFFFF
        self.a = (self.a + 0x6D2B79F5) & M
        a = self.a
        t = ((a ^ (a >> 15)) * (1 | a)) & M
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & M)) & M) ^ t
        return (t ^ (t >> 14)) & M


def dispatch(inst: Instance, rule: str = "MWKR") -> Schedule:
    if rule not in RULES:
        raise ValueError(f"unknown rule {rule!r}; choose from {', '.join(RULES)}")
    if rule in ("EDD", "CR") and inst.due is None:
        raise ValueError(f"{rule} needs due dates")
    n = inst.n_jobs
    nxt = [0] * n
    job_ready = [0] * n
    mach_ready = [0] * inst.n_machines
    rem = [sum(p for _, p in o) for o in inst.jobs]
    seqs: list[list[tuple[int, int]]] = [[] for _ in range(inst.n_machines)]
    left = sum(len(o) for o in inst.jobs)
    while left:
        cand = [j for j in range(n) if nxt[j] < len(inst.jobs[j])]
        est = {}
        best_j, best_c = -1, math.inf
        for j in cand:
            m, p = inst.jobs[j][nxt[j]]
            est[j] = max(job_ready[j], mach_ready[m])
            if est[j] + p < best_c:
                best_j, best_c = j, est[j] + p
        m_star = inst.jobs[best_j][nxt[best_j]][0]
        conflict = [j for j in cand if inst.jobs[j][nxt[j]][0] == m_star and (est[j] < best_c or j == best_j)]

        def key(j):
            m, p = inst.jobs[j][nxt[j]]
            if rule == "SPT":
                return p
            if rule == "LPT":
                return -p
            if rule == "MWKR":
                return -rem[j]
            if rule == "LWKR":
                return rem[j]
            if rule == "MOR":
                return -(len(inst.jobs[j]) - nxt[j])
            if rule == "FCFS":
                return job_ready[j]
            if rule == "EDD":
                return inst.due[j]
            return (inst.due[j] - est[j]) / rem[j] if rem[j] > 0 else -math.inf   # CR

        j = min(conflict, key=lambda c: (key(c), c))
        m, p = inst.jobs[j][nxt[j]]
        s = est[j]
        seqs[m].append((j, nxt[j]))
        job_ready[j] = mach_ready[m] = s + p
        rem[j] -= p
        nxt[j] += 1
        left -= 1
    sched = evaluate(inst, seqs)
    assert sched is not None
    return sched


def critical_path(sched: Schedule) -> list[tuple[int, int]]:
    """One longest path, first operation to last. Where a job and a machine
    predecessor both end exactly at an operation's start, the machine one is taken."""
    inst, st, en = sched.instance, sched.start, sched.end
    cmax = sched.makespan
    mpos = {op: (m, i) for m, seq in enumerate(sched.sequences) for i, op in enumerate(seq)}
    op = next(o for o in inst.ops() if en[o] == cmax)
    path = [op]
    while True:
        j, k = op
        m, i = mpos[op]
        if i > 0 and en[sched.sequences[m][i - 1]] == st[op]:
            op = sched.sequences[m][i - 1]
        elif k > 0 and en[(j, k - 1)] == st[op]:
            op = (j, k - 1)
        else:
            break
        path.append(op)
    path.reverse()
    return path


def score(sched: Schedule, objective: str) -> tuple[float, int]:
    if objective == "makespan":
        return (sched.makespan, 0)
    c = sched.completion()
    return (sum(max(0.0, ci - d) for ci, d in zip(c, sched.instance.due)), sched.makespan)


def neighbours(cur: Schedule, objective: str) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Pairs (a, b), a directly before b on the same machine, to swap.
    Makespan: only pairs on the critical path (always valid). Tardiness: every
    adjacent pair on every machine (a swap may close a cycle; those are skipped)."""
    inst = cur.instance
    if objective == "makespan":
        path = critical_path(cur)
        return [(a, b) for a, b in zip(path, path[1:])
                if inst.jobs[a[0]][a[1]][0] == inst.jobs[b[0]][b[1]][0]]
    return [(seq[i], seq[i + 1]) for seq in cur.sequences for i in range(len(seq) - 1)]


def tabu_search(inst: Instance, initial: Schedule | None = None, iterations: int = 3000,
                tenure: tuple[int, int] | None = None, seed: int = 1, stall: int = 1500,
                objective: str = "makespan") -> tuple[Schedule, list[float]]:
    """Returns the best schedule and the best objective value after every iteration.
    objective: "makespan" or "tardiness" (total tardiness, then makespan as tie-break;
    needs due dates). tenure: how many iterations a reversed swap stays tabu, drawn
    at random in this range; by default (5, 12) for the makespan and (10, 20) for the
    tardiness, whose neighbourhood is larger."""
    if tenure is None:
        tenure = (5, 12) if objective == "makespan" else (10, 20)
    if objective not in ("makespan", "tardiness"):
        raise ValueError("objective is 'makespan' or 'tardiness'")
    if objective == "tardiness" and inst.due is None:
        raise ValueError("tardiness needs due dates")
    cur = initial or dispatch(inst, "MWKR" if objective == "makespan" else "EDD")
    best, best_score = cur, score(cur, objective)
    rng = Mulberry32(seed)
    tabu: dict[tuple[tuple[int, int], tuple[int, int]], int] = {}
    history = [best_score[0]]
    lb = inst.lower_bound()
    since = 0
    for it in range(iterations):
        if (objective == "makespan" and best.makespan == lb) or (objective == "tardiness" and best_score[0] == 0) \
                or since >= stall:
            break
        moves = neighbours(cur, objective)
        if not moves:                       # makespan: the critical path is one job, so optimal
            break
        chosen = fallback = None
        for a, b in moves:
            m = inst.jobs[a[0]][a[1]][0]
            seqs = [list(q) for q in cur.sequences]
            i = seqs[m].index(a)
            seqs[m][i], seqs[m][i + 1] = b, a
            nb = evaluate(inst, seqs)
            if nb is None:                  # a cycle: not a schedule
                continue
            sc = score(nb, objective)
            if fallback is None or sc < fallback[1]:
                fallback = (nb, sc, (a, b))
            allowed = tabu.get((a, b), -1) < it or sc < best_score
            if allowed and (chosen is None or sc < chosen[1]):
                chosen = (nb, sc, (a, b))
        if chosen is None:
            chosen = fallback
        if chosen is None:
            break
        cur, sc, (a, b) = chosen
        tabu[(b, a)] = it + tenure[0] + rng.u32() % (tenure[1] - tenure[0] + 1)
        if sc < best_score:
            best, best_score, since = cur, sc, 0
        else:
            since += 1
        history.append(best_score[0])
    return best, history
