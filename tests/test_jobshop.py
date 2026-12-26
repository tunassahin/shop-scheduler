import itertools
import json
from pathlib import Path

import pytest

from jobshop import (FT06, RULES, Instance, critical_path, dispatch, evaluate, is_feasible,
                     parse_standard, tabu_search)
from jobshop.solve import Mulberry32

FIXTURES = json.loads((Path(__file__).parent / "fixtures.json").read_text())


def inst_of(f):
    return Instance([[tuple(o) for o in j] for j in f["jobs"]])


def test_ft06_parses_and_has_the_known_bounds():
    i = parse_standard(FT06)
    assert (i.n_jobs, i.n_machines) == (6, 6)
    assert i.lower_bound() == 47
    assert FIXTURES[0]["name"] == "ft06" and FIXTURES[0]["optimum"] == 55


def test_parser_errors():
    with pytest.raises(ValueError):
        parse_standard("2 2\n0 5 1 3\n")
    with pytest.raises(ValueError):
        parse_standard("1 2\n0 5 1\n")
    with pytest.raises(ValueError):
        parse_standard("1 2\n0 5 2 3\n")
    i = parse_standard("# comment\n1 2\n0 5 1 3  # tail\n")
    assert i.jobs == [[(0, 5), (1, 3)]]


@pytest.mark.parametrize("f", FIXTURES, ids=lambda f: f["name"])
@pytest.mark.parametrize("rule", ["SPT", "LPT", "MWKR", "LWKR", "MOR", "FCFS"])
def test_dispatching_rules_give_feasible_schedules_above_the_optimum(f, rule):
    i = inst_of(f)
    s = dispatch(i, rule)
    assert is_feasible(s)
    assert s.makespan >= f["optimum"] >= i.lower_bound()


def active(s):
    """No operation could start earlier in an idle gap on its machine without
    moving another one (the definition of an active schedule)."""
    inst, st, en = s.instance, s.start, s.end
    for m, seq in enumerate(s.sequences):
        free, t = [], 0
        for op in seq:
            if st[op] > t:
                free.append((t, st[op]))
            t = max(t, en[op])
        for op in seq:
            j, k = op
            p = inst.jobs[j][k][1]
            ready = en[(j, k - 1)] if k else 0
            for a, b in free:
                if b <= st[op] and max(a, ready) + p <= b:
                    return False
    return True


@pytest.mark.parametrize("f", FIXTURES[:9], ids=lambda f: f["name"])
@pytest.mark.parametrize("rule", ["SPT", "MWKR", "LWKR", "FCFS"])
def test_giffler_thompson_schedules_are_active(f, rule):
    assert active(dispatch(inst_of(f), rule))


def test_ft06_tabu_reaches_the_optimum():
    best, hist = tabu_search(parse_standard(FT06))
    assert is_feasible(best) and best.makespan == 55
    assert hist == sorted(hist, reverse=True)


@pytest.mark.parametrize("f", FIXTURES, ids=lambda f: f["name"])
def test_tabu_is_within_three_percent_of_the_proven_optimum(f):
    assert f["proven"]
    i = inst_of(f)
    best, _ = tabu_search(i)
    assert is_feasible(best)
    assert f["optimum"] <= best.makespan <= 1.03 * f["optimum"]
    assert best.makespan <= min(dispatch(i, r).makespan for r in ("SPT", "MWKR", "MOR", "FCFS"))


def test_critical_path_is_a_chain_as_long_as_the_makespan():
    s = dispatch(parse_standard(FT06), "SPT")
    path = critical_path(s)
    st, en = s.start, s.end
    assert st[path[0]] == 0 and en[path[-1]] == s.makespan
    for a, b in zip(path, path[1:]):
        assert en[a] == st[b]
        same_job = a[0] == b[0] and b[1] == a[1] + 1
        same_machine = s.instance.jobs[a[0]][a[1]][0] == s.instance.jobs[b[0]][b[1]][0]
        assert same_job or same_machine


def test_evaluate_detects_a_cycle():
    i = Instance([[(0, 2), (1, 3)], [(1, 4), (0, 1)]])
    # machine 0 does job 1 first, machine 1 does job 0 first: job 0 waits on job 1 and back
    assert evaluate(i, [[(1, 1), (0, 0)], [(0, 1), (1, 0)]]) is None
    ok = evaluate(i, [[(0, 0), (1, 1)], [(1, 0), (0, 1)]])
    assert ok is not None and ok.makespan == 7 and is_feasible(ok)   # job 0 waits for M1 until 4


def test_is_feasible_rejects_overlap_and_order():
    i = Instance([[(0, 2)], [(0, 3)]])
    s = evaluate(i, [[(0, 0), (1, 0)]])
    s.start[(1, 0)] = 1
    assert not is_feasible(s)


def single_machine(times, due):
    return Instance([[(0, p)] for p in times], due=due)


def test_spt_minimises_mean_flow_time_on_one_machine():
    """Smith's rule, checked against every order of six jobs."""
    times, due = [7, 3, 9, 2, 5, 4], [10, 6, 30, 8, 12, 20]
    best = min(sum(itertools.accumulate(times[j] for j in perm)) for perm in itertools.permutations(range(6)))
    s = dispatch(single_machine(times, due), "SPT")
    assert s.metrics()["mean_flow"] * 6 == best


def test_edd_minimises_maximum_lateness_on_one_machine():
    """Jackson's rule, checked against every order of six jobs."""
    times, due = [7, 3, 9, 2, 5, 4], [10, 6, 30, 8, 12, 20]
    best = min(max(c - due[j] for c, j in zip(itertools.accumulate(times[j] for j in perm), perm))
               for perm in itertools.permutations(range(6)))
    s = dispatch(single_machine(times, due), "EDD")
    assert s.metrics()["max_lateness"] == best


def test_metrics_by_hand():
    i = Instance([[(0, 4), (1, 2)], [(1, 3), (0, 5)]], due=[5, 10])
    s = evaluate(i, [[(0, 0), (1, 1)], [(1, 0), (0, 1)]])
    # job 0: M0 0-4, M1 4-6; job 1: M1 0-3, M0 4-9
    assert s.completion() == [6, 9]
    m = s.metrics()
    assert m["makespan"] == 9 and m["mean_flow"] == 7.5
    assert m["total_tardiness"] == 1 and m["tardy_jobs"] == 1 and m["max_lateness"] == 1
    assert m["utilisation"] == pytest.approx(14 / 18)


def test_rules_need_due_dates_where_they_use_them():
    with pytest.raises(ValueError):
        dispatch(parse_standard(FT06), "EDD")
    with pytest.raises(ValueError):
        dispatch(parse_standard(FT06), "XYZ")
    assert set(RULES) >= {"SPT", "EDD", "CR"}


def test_mulberry32_matches_javascript():
    r = Mulberry32(1)
    assert [r.u32() for _ in range(3)] == [2693262067, 11749833, 2265367787]


def workshop():
    from jobshop import from_routes
    return from_routes(json.loads((Path(__file__).parent.parent / "examples" / "workshop.json").read_text()))


def test_workshop_reaches_the_exact_optima():
    """Both optima were found with OR-Tools CP-SAT (tools/make_fixtures.py has the model):
    makespan 700 min, and a schedule with no late job at all."""
    inst = workshop()
    short, _ = tabu_search(inst, objective="makespan")
    on_time, _ = tabu_search(inst, objective="tardiness")
    assert is_feasible(short) and short.makespan == 700
    assert is_feasible(on_time) and on_time.metrics()["total_tardiness"] == 0


def test_from_routes_errors():
    from jobshop import from_routes
    with pytest.raises(ValueError):
        from_routes({"machines": ["saw"], "jobs": [{"name": "x", "route": [["lathe", 5]]}]})
    i = from_routes({"machines": ["saw", "lathe"], "jobs": [{"name": "x", "route": [["lathe", 5], ["saw", 2]]}]})
    assert i.jobs == [[(1, 5), (0, 2)]] and i.due is None and i.names == ["x"]


def test_from_routes_rounds_times_and_refuses_half_given_due_dates():
    from jobshop import from_routes
    i = from_routes({"machines": ["saw"], "jobs": [{"route": [["saw", 2.7]]}, {"route": [["saw", 2.5]]}, {"route": [["saw", 2.2]]}]})
    assert [ops[0][1] for ops in i.jobs] == [3, 3, 2]                 # 2.7 used to become 2
    with pytest.raises(ValueError, match="due date"):
        from_routes({"machines": ["saw"], "jobs": [{"due": 5, "route": [["saw", 1]]}, {"route": [["saw", 1]]}]})


@pytest.mark.parametrize("route", [[["saw", float("inf")]], [["saw", float("nan")]], [["saw", 1e300]], [["saw", None]], [["saw"]], 5, None, "saw", [5]])
def test_a_damaged_route_is_refused(route):
    from jobshop import from_routes
    with pytest.raises(ValueError):
        from_routes({"machines": ["saw"], "jobs": [{"route": route}]})


def test_a_damaged_file_is_refused(capsys, tmp_path):
    from jobshop import from_routes, parse_standard
    from jobshop.__main__ import main
    for spec in ({}, [], None, {"machines": 3, "jobs": []}, {"machines": ["saw"], "jobs": [{"due": "soon", "route": [["saw", 1]]}]}):
        with pytest.raises(ValueError):
            from_routes(spec)
    for text in ("1", "1 2000000000\n1999999999 5"):                  # the second would need a list of 2 billion machines
        with pytest.raises(ValueError):
            parse_standard(text)
    (tmp_path / "x.json").write_text("{")
    assert main([str(tmp_path / "x.json")]) == 2 and main(["nothing.txt"]) == 2
