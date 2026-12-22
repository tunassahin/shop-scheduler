"""Job-shop scheduling: dispatching rules, tabu search and schedule checks."""

from .model import Instance, Schedule, evaluate, from_routes, is_feasible, parse_standard
from .solve import RULES, critical_path, dispatch, tabu_search

FT06 = """6 6
2 1 0 3 1 6 3 7 5 3 4 6
1 8 2 5 4 10 5 10 0 10 3 4
2 5 3 4 5 8 0 9 1 1 4 7
1 5 0 5 2 5 3 3 4 8 5 9
2 9 1 3 4 5 5 4 0 3 3 1
1 3 3 3 5 9 0 10 4 4 2 1
"""
"""Fisher and Thompson's 6 x 6 instance (1963); the optimal makespan is 55."""

__all__ = ["Instance", "Schedule", "evaluate", "from_routes", "is_feasible", "parse_standard", "RULES", "dispatch",
           "critical_path", "tabu_search", "FT06"]
