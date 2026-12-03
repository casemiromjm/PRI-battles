from pathlib import Path
import math
import textwrap
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pri_battles.config import FIGURES_DIR

PALETTE = ["#2a78d6", "#eb6834", "#2ca02c", "#9467bd", "#d62728", "#17becf", "#8c564b", "#e377c2"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
LINESTYLES = ["--", "-", "-.", ":", "-", "--", "-.", ":"]

def _style_axes(ax) -> None:
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.05)
    ax.grid(True, color="#e4e3df", linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#8a8984")
    ax.tick_params(colors="#55544f", labelsize=8)

def plot_curves(
    curves: dict[str, dict[str, list[float] | None]],
    levels: list[float],
    queries: list[dict[str, Any]],
    run_names: list[str],
    figures_dir: Path = FIGURES_DIR
) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)

    def draw(ax, idx: int, name: str, values: list[float], marker_size: int) -> None:
        ax.plot(
            levels,
            values,
            color=PALETTE[idx % len(PALETTE)],
            linestyle=LINESTYLES[idx % len(LINESTYLES)],
            linewidth=2,
            marker=MARKERS[idx % len(MARKERS)],
            markersize=marker_size,
            markeredgecolor="white",
            markeredgewidth=1,
            label=name,
        )

    # Mean curve over the needs that have judgments
    fig, ax = plt.subplots(figsize=(4.6, 3.4))
    drawn = False
    for idx, name in enumerate(run_names):
        judged = [c for c in curves[name].values() if c is not None]
        if judged:
            avg = [sum(c[i] for c in judged) / len(judged) for i in range(len(levels))]
            draw(ax, idx, name, avg, 6)
            drawn = True
    _style_axes(ax)
    ax.set_xlabel("Recall", fontsize=9)
    ax.set_ylabel("Interpolated precision", fontsize=9)
    ax.set_title("Precision-recall, mean over needs", fontsize=10, loc="left")
    if drawn:
        ax.legend(frameon=False, fontsize=8)
    else:
        ax.text(0.5, 0.5, "no judgments yet", ha="center", va="center", color="#8a8984", transform=ax.transAxes)
    fig.tight_layout()
    fig.savefig(figures_dir / "pr_mean.pdf")
    plt.close(fig)

    # Small multiples: one panel per need, same scales
    cols = min(5, max(1, len(queries)))
    rows = math.ceil(len(queries) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(2.1 * cols, 2.5 * rows), sharex=True, sharey=True)
    axes_list = [axes] if rows * cols == 1 else list(axes.flat)
    for ax, q in zip(axes_list, queries):
        need = str(q["id"])
        for idx, name in enumerate(run_names):
            if curves[name].get(need) is not None:
                draw(ax, idx, name, curves[name][need], 4)
        _style_axes(ax)
        ax.set_title(textwrap.fill(f"{need}. {q['title']}", 28), fontsize=7.5, loc="left")
    for ax in axes_list[len(queries):]:
        ax.set_visible(False)
    handles, labels = axes_list[0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="upper center", frameon=False, fontsize=8, ncol=min(4, len(run_names)))
    fig.supxlabel("Recall", fontsize=9)
    fig.supylabel("Interpolated precision", fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(figures_dir / "pr_per_need.pdf")
    plt.close(fig)
