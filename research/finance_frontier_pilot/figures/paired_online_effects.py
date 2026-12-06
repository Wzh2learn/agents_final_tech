"""Plot the common-metered three-axis intervals from the accepted online report."""

import argparse
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator


PANELS = {"finqa": "FinQA", "tatqa": "TAT-QA"}
ARMS = {
    "deepseek-direct": "DeepSeek",
    "qwen-first": "Qwen → DeepSeek",
    "ds-first": "DeepSeek → Qwen",
    "car-compiled": "CAR",
    "author-cascade": "Cascade Routing",
    "budgetverify-gbm-compiled": "BudgetVerify GBM",
    "budgetverify-tabfm-compiled": "BudgetVerify TabFM",
}
METRICS = {
    "strict_executable_gain_pp": "Accuracy gain (pp)",
    "tokens_saved_per_question": "Tokens saved / question",
    "wall_seconds_saved_per_question": "Seconds saved / question",
}
INK, SLATE, BENEFIT, LOSS = "#17283b", "#536478", "#00785a", "#a84c14"


def draw(report, output):
    datasets = report["results"]
    if set(datasets) != set(PANELS) or report["simultaneous_target"] != 0.95:
        raise ValueError("Expected the paired FinQA and TAT-QA simultaneous report")
    config = {"font.family": "DejaVu Sans", "font.size": 7.7, "pdf.fonttype": 42,
              "ps.fonttype": 42, "text.color": INK, "axes.spines.top": False,
              "axes.spines.left": False, "axes.spines.right": False, "axes.edgecolor": "#bcc8d4"}
    with plt.rc_context(config):
        figure, axes = plt.subplots(2, 3, figsize=(7.2, 4.06), sharex="col")
        figure.subplots_adjust(left=0.253, right=0.968, bottom=0.16, top=0.89, wspace=0.30, hspace=0.54)
        for row, (dataset, title) in enumerate(PANELS.items()):
            data = datasets[dataset]
            if set(data["comparisons"]) != set(ARMS) or data["matched_n"] > data["timed_n"]:
                raise ValueError(f"Unexpected comparator roster or denominator for {dataset}")
            for col, (metric, label) in enumerate(METRICS.items()):
                axis = axes[row, col]
                endpoints = [0.0]
                for i, baseline in enumerate(ARMS):
                    entry = data["comparisons"][baseline]["metrics"][metric]
                    point, (low, high) = entry["point"], entry["bounds"]
                    if not all(math.isfinite(v) for v in (point, low, high)) or not low <= point <= high:
                        raise ValueError(f"Invalid interval for {dataset}, {baseline}, {metric}")
                    endpoints.extend((low, high))
                    color = BENEFIT if low > 0 else LOSS if high < 0 else SLATE
                    axis.errorbar(point, i, xerr=[[point - low], [high - point]], fmt="o", markersize=3.65,
                                  color=color, markerfacecolor=color if low > 0 or high < 0 else "white",
                                  elinewidth=1.0, capsize=2.15, zorder=3)
                for endpoint in endpoints:
                    axis.update_datalim(((endpoint, 0),))
                axis.margins(x=0.09)
                axis.autoscale_view(scaley=False)
                axis.axvline(0, color="#526071", linewidth=0.85, linestyle=(0, (3, 2)), zorder=2)
                axis.grid(axis="x", linewidth=0.55, color="#e4e9ee")
                axis.set_ylim(len(ARMS) - 0.45, -0.55)
                axis.set_yticks(range(len(ARMS)), tuple(ARMS.values()) if col == 0 else [""] * len(ARMS))
                axis.xaxis.set_major_locator(MaxNLocator(4, steps=[1, 2, 2.5, 5, 10]))
                axis.tick_params(axis="both", length=0, colors=SLATE, labelbottom=True)
                if row == 0:
                    axis.set_title(label, color=INK, fontsize=8.25, weight="semibold", pad=22)
            axes[row, 0].text(-0.64, 1.065, f"{title} · {data['matched_n']}/{data['timed_n']} timed questions",
                              transform=axes[row, 0].transAxes, fontsize=8.35, weight="semibold")
            axes[row, 0].set_clip_on(False)
        figure.legend(handles=(
            Line2D([], [], color=BENEFIT, marker="o", label="Interval entirely above zero", markersize=4),
            Line2D([], [], color=SLATE, marker="o", markerfacecolor="white", label="Interval overlaps zero", markersize=4),
        ), loc="lower center", ncol=2, frameon=False, fontsize=7.2, bbox_to_anchor=(0.55, 0.063))
        blocks = ", ".join(f"{title} {datasets[dataset]['metered_full_timing_clusters']}"
                           for dataset, title in PANELS.items())
        figure.text(0.55, 0.041, f"Positive values favor the compact cascade. Timing blocks: {blocks}.",
                    ha="center", color=SLATE, fontsize=7.25)
        figure.savefig(output.with_suffix(".pdf"), metadata={"Title": "Paired results on the accepted online subset"})
        figure.savefig(output.with_suffix(".png"), dpi=450)
        plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=argparse.FileType("r", encoding="utf-8"), help="Paired JSON report, or -")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_suffix(""))
    args = parser.parse_args()
    draw(json.load(args.report), args.output)


if __name__ == "__main__":
    main()
