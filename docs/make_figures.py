"""Regenerate docs/schedules.png:  python docs/make_figures.py"""

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from jobshop import from_routes, tabu_search  # noqa: E402

inst = from_routes(json.loads((ROOT / "examples" / "workshop.json").read_text()))
short, _ = tabu_search(inst, objective="makespan")
on_time, _ = tabu_search(inst, objective="tardiness")
colors = plt.get_cmap("tab10").colors

fig, axes = plt.subplots(2, 1, figsize=(12, 6.6), sharex=True)
for ax, s, title in ((axes[0], short, "Shortest day"), (axes[1], on_time, "Every job on time")):
    m = s.metrics()
    for mi, seq in enumerate(s.sequences):
        for j, k in seq:
            p = inst.jobs[j][k][1]
            st = s.start[(j, k)]
            ax.barh(mi, p, left=st, height=0.72, color=colors[j], edgecolor="white", lw=0.8)
            if p >= 40:
                ax.text(st + p / 2, mi, inst.names[j].split(" ")[0], ha="center", va="center",
                        fontsize=7.5, color="white")
    late = [n for n, c, d in zip(inst.names, s.completion(), inst.due) if c > d]
    ax.axvline(m["makespan"], color="#2c3e50", lw=1.2, ls="--")
    ax.set_yticks(range(inst.n_machines), inst.machine_names)
    ax.invert_yaxis()
    ax.set_title(f"{title}: makespan {m['makespan']} min, {len(late)} late jobs, "
                 f"total tardiness {m['total_tardiness']:.0f} min", fontsize=10.5, loc="left")
    ax.grid(alpha=0.25, axis="x")
axes[1].set_xlabel("Minutes from the start of the first shift")
handles = [plt.Rectangle((0, 0), 1, 1, color=colors[j]) for j in range(inst.n_jobs)]
fig.legend(handles, inst.names, loc="lower center", ncol=10, frameon=False, fontsize=8.5,
           bbox_to_anchor=(0.5, -0.005))
fig.tight_layout(rect=(0, 0.04, 1, 1))
out = Path(__file__).with_name("schedules.png")
fig.savefig(out, dpi=110)
print("wrote", out)
