"""Render the compact-program training and inference diagram."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


INK = "#17283b"
MUTED = "#3c526a"
BORDER = "#617487"
BLUE = ("#e6f2fc", "#0072b2")
GREEN = ("#eaf5ef", "#00785a")
AMBER = ("#fff3df", "#a44700")
WHITE = ("#f8fafc", BORDER)


def box(ax, x, y, width, height, title, detail, colors=WHITE):
    fill, edge = colors
    ax.add_patch(FancyBboxPatch(
        (x, y), width, height, boxstyle="round,pad=0.025,rounding_size=0.12",
        facecolor=fill, edgecolor=edge, linewidth=0.9, zorder=2,
    ))
    cx = x + width / 2
    ax.text(cx, y + height * 0.68, title, ha="center", va="center",
            fontsize=8.8, fontweight="semibold", color=INK, zorder=3)
    ax.text(cx, y + height * 0.30, detail, ha="center", va="center",
            fontsize=7.4, linespacing=1.12, color=MUTED, zorder=3)


def path_arrow(ax, *points):
    """Draw a polyline with a measured arrowhead on its final segment."""
    if len(points) > 2:
        xs, ys = zip(*points[:-1])
        ax.plot(xs, ys, color=BORDER, linewidth=1.05, solid_capstyle="round", zorder=1)
    ax.add_patch(FancyArrowPatch(
        points[-2], points[-1], arrowstyle="-|>", mutation_scale=8,
        linewidth=1.05, color=BORDER, shrinkA=0, shrinkB=1.3, zorder=1,
    ))


def panel_title(ax, y, label, text):
    ax.text(0.25, y, label, fontweight="bold", fontsize=9.7, va="center", color="#0072b2")
    ax.text(0.60, y, text, fontweight="bold", fontsize=11, va="center", color=INK)


def draw():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.facecolor": "white",
    })
    fig = plt.figure(figsize=(7.2, 3.65))
    ax = fig.add_axes((0.008, 0.012, 0.984, 0.976))
    ax.set(xlim=(0, 12.4), ylim=(0, 6.4))
    ax.set_axis_off()

    panel_title(ax, 6.10, "a", "Execution-aligned training")
    ax.text(12.15, 6.10, "3,000 TRAIN questions", ha="right", va="center", fontsize=7.6, color=MUTED)

    top_y, top_h = 4.74, 0.97
    top = (
        (0.27, 2.48, "Reference data", "FinQA and TAT-QA\nreference programs", WHITE),
        (3.10, 2.43, "Execute and score", "Check against the answer", WHITE),
        (5.88, 2.78, "Assign the scale", "Keep valid labels or use\nthe unique passing scale", GREEN),
        (9.01, 3.07, "Train one shared LoRA", "Short program and scale", BLUE),
    )
    for x, width, title, detail, palette in top:
        box(ax, x, top_y, width, top_h, title, detail, palette)
    for (x, width, *_), (next_x, *_) in zip(top, top[1:]):
        path_arrow(ax, (x + width, top_y + top_h / 2), (next_x, top_y + top_h / 2))

    ax.plot((0.25, 12.15), (4.28, 4.28), color="#c8d2dd", linewidth=0.7)
    panel_title(ax, 3.84, "b", "Inference and selective escalation")
    ax.text(12.15, 3.84, "Same routing rules on both benchmarks", ha="right", va="center",
            fontsize=7.6, color=MUTED)

    center, height = 2.02, 0.98
    y = center - height / 2
    box(ax, 0.27, y, 2.08, height, "Compact 8B", "Question and report", BLUE)
    ax.text(6.94, 3.34, "Thresholds calibrated on TRAIN", ha="center", va="center",
            fontsize=7.1, color=MUTED)
    lanes = (
        (2.72, "One greedy draw", "Execute one program", "Confidence gate",
         "Executability and\ntoken confidence"),
        (1.32, "Four sampled draws", "One shared prefill\nCompare value and scale", "Agreement gate",
         "Executability, agreement\nand token confidence"),
    )
    for lane_center, decode_title, decode_detail, gate_title, gate_detail in lanes:
        lane_y = lane_center - height / 2
        box(ax, 2.90, lane_y, 2.55, height, decode_title, decode_detail, BLUE)
        box(ax, 5.75, lane_y, 2.38, height, gate_title, gate_detail, WHITE)
        path_arrow(ax, (2.35, center), (2.62, center), (2.62, lane_center), (2.90, lane_center))
        path_arrow(ax, (5.45, lane_center), (5.75, lane_center))
        ax.plot((8.13, 8.50), (lane_center, lane_center), color=BORDER, linewidth=1.05, zorder=1)
    ax.plot((8.50, 8.50), (1.32, 2.72), color=BORDER, linewidth=1.05, zorder=1)
    ax.plot(8.50, center, "o", color=BORDER, markersize=2.5, zorder=1)

    branch_x, branch_width = 8.88, 1.74
    local_center, teacher_center = 2.72, 1.32
    box(ax, branch_x, local_center - height / 2, branch_width, height, "Keep local",
        "Greedy or selected\nsample", GREEN)
    box(ax, branch_x, teacher_center - height / 2, branch_width, height,
        "DeepSeek", "Same public input", AMBER)
    for branch_center in (local_center, teacher_center):
        path_arrow(ax, (8.50, branch_center), (branch_x, branch_center))

    output_x = 11.02
    box(ax, output_x, y, 1.08, height, "Submit", "Program\nand scale", WHITE)
    for branch_center in (local_center, teacher_center):
        path_arrow(ax, (branch_x + branch_width, branch_center), (10.81, branch_center),
                   (10.81, center), (output_x, center))
    ax.text(branch_x + branch_width/2, 0.38, "Fall back to local on teacher failure",
            ha="center", va="center", fontsize=7.1, color=MUTED)

    output = Path(__file__).resolve().parent / "method_overview"
    fig.savefig(output.with_suffix(".pdf"), metadata={"Title": "Execution-aligned compact programs"})
    fig.savefig(output.with_suffix(".png"), dpi=600)
    plt.close(fig)


if __name__ == "__main__":
    draw()
