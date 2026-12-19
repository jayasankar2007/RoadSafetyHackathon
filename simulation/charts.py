"""Draw the simulation charts (static PNG). Every chart says SIMULATED."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

TODAY = "#f47230"      # categorical slot 2 (orange)
ROR = "#257de0"        # categorical slot 1 (blue)
RULES = "#00b894"      # categorical slot 3 (aqua)
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"


def _panel(ax, title, labels, today, rules, ror, unit):
    y = range(len(labels))
    h = 0.26
    for offset, values, color, name in (
            (-h - 0.02, today, TODAY, "Today"),
            (0, rules, RULES, "Rules + specialist, no safety net"),
            (h + 0.02, ror, ROR, "Refer-or-Retain with safety net")):
        bars = ax.barh([i + offset for i in y], [v["mean"] for v in values],
                       height=h, color=color, label=name, edgecolor="white",
                       linewidth=2)
        ax.errorbar([v["mean"] for v in values], [i + offset for i in y],
                    xerr=[[v["mean"] - v["p5"] for v in values],
                          [v["p95"] - v["mean"] for v in values]],
                    fmt="none", ecolor=MUTED, elinewidth=1, capsize=3)
        for bar, v in zip(bars, values):
            ax.text(v["p95"] + ax_pad(values), bar.get_y() + bar.get_height() / 2,
                    f"{v['mean']:.0f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(list(y), labels, fontsize=10, color=INK)
    ax.invert_yaxis()
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=10)
    ax.set_xlabel(unit, fontsize=9, color=MUTED)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="x", colors=MUTED, labelsize=9)
    ax.tick_params(axis="y", length=0)


def ax_pad(values):
    return max(v["p95"] for v in values) * 0.02 + 1


def draw(payload: dict, out_dir: Path) -> None:
    out_dir.mkdir(exist_ok=True)
    t, r = payload["result"]["today"], payload["result"]["refer_or_retain"]
    n = payload["result"]["rules_only"]

    fig, axes = plt.subplots(2, 1, figsize=(9.5, 7.4), dpi=150,
                             gridspec_kw={"hspace": 0.75})
    _panel(axes[0], "Minutes to definitive care, patients who need neurosurgery",
           ["Median", "90th\npercentile"],
           [t["median_minutes_to_care"], t["p90_minutes_to_care"]],
           [n["median_minutes_to_care"], n["p90_minutes_to_care"]],
           [r["median_minutes_to_care"], r["p90_minutes_to_care"]], "minutes")
    _panel(axes[1], "Per 1,000 head-injury patients",
           ["Unnecessary\ntransfers", "Bounced\n(extra hop)"],
           [t["unnecessary_transfers_per_1000"], t["bounced_per_1000"]],
           [n["unnecessary_transfers_per_1000"], n["bounced_per_1000"]],
           [r["unnecessary_transfers_per_1000"], r["bounced_per_1000"]],
           "patients per 1,000")
    axes[0].legend(loc="lower left", bbox_to_anchor=(0.0, 1.1), ncol=3,
                   frameon=False, fontsize=8.5)
    fig.suptitle("SIMULATED: today's referral practice vs Refer-or-Retain",
                 x=0.02, ha="left", fontsize=13, fontweight="bold", color=INK)
    fig.text(0.02, 0.01,
             "Model with stated assumptions (simulation/simulate.py), not field data. "
             "Bars: mean of 30 runs; whiskers: 5th–95th percentile.",
             fontsize=8, color=MUTED)
    fig.subplots_adjust(left=0.16, right=0.95, top=0.82, bottom=0.1)
    fig.savefig(out_dir / "impact_simulated.png")
    plt.close(fig)
