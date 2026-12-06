"""Plot published accuracy–token comparisons and within-model budget replays."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


TITLE = {"finqa": "FinQA", "tatqa": "TAT-QA"}
ACCURACY_RANGE = {"finqa": (51, 79.6), "tatqa": (66.3, 90.5)}
ACCURACY_TICKS = {"finqa": (55, 60, 65, 70, 75), "tatqa": (70, 75, 80, 85, 90)}
LABEL = {
    "compact": "Compact cascade",
    "deepseek-direct": "DeepSeek",
    "ds-first": "DeepSeek → Qwen",
    "qwen-first": "Qwen → DeepSeek",
    "author-cascade": "Cascade Routing",
    "budgetverify-gbm-compiled": "BudgetVerify GBM",
    "budgetverify-tabfm-compiled": "BudgetVerify TabFM",
    "car-compiled": "CAR",
}
LABEL_PLACEMENT = {
    "finqa": {
        "compact": (5, 4, "left", "bottom"),
        "deepseek-direct": (-6, -3, "right", "top"),
        "ds-first": (-6, 5, "right", "bottom"),
        "qwen-first": (0, -7, "center", "top"),
        "author-cascade": (0, 5, "center", "bottom"),
        "budgetverify-gbm-compiled": (0, 5, "center", "bottom"),
        "car-compiled": (0, -7, "center", "top"),
    },
    "tatqa": {
        "compact": (0, 11, "left", "bottom"),
        "deepseek-direct": (5, -7, "left", "top"),
        "ds-first": (5, 0, "left", "center"),
        "qwen-first": (7, 6, "left", "bottom"),
        "author-cascade": (6, 0, "left", "center"),
        "budgetverify-gbm-compiled": (-5, -4, "right", "top"),
        "budgetverify-tabfm-compiled": (5, 4, "left", "bottom"),
        "car-compiled": (4, -4, "left", "top"),
    },
}
INK = "#17283b"
SLATE = "#536478"
TEAL = "#00785a"
BLUE = "#0072b2"
ORANGE = "#aa4400"


def nondominated(points, target):
    cost, accuracy = target
    return not any(
        rival_cost <= cost and rival_accuracy >= accuracy
        and (rival_cost, rival_accuracy) != target
        for rival_cost, rival_accuracy in points
    )


def plot_panel(ax, dataset, panel, panel_letter):
    records = {"compact": panel["fresh"], **panel["comparison"]}
    if set(records) != set(LABEL):
        raise ValueError(f"Unexpected comparison family for {dataset}")
    count = panel["common_n"]
    points = {}
    for variant, row in records.items():
        point = row["common_known_tokens"] / 1_000_000, 100 * row["common_strict_executable"] / count
        points.setdefault(point, []).append(variant)

    for point, variants in points.items():
        variant = variants[0]
        frontier = nondominated(points, point)
        color = TEAL if variant == "compact" else BLUE if frontier else SLATE
        ax.plot(*point, marker="D" if frontier else "o",
                markerfacecolor=color if frontier else "white", markeredgecolor=color,
                markersize=5.8 if frontier else 4.4, linestyle="none", zorder=3)
        label = "BudgetVerify GBM / TabFM" if len(variants) == 2 and set(variants) == {
            "budgetverify-gbm-compiled", "budgetverify-tabfm-compiled"
        } else " / ".join(LABEL[key] for key in variants)
        dx, dy, ha, va = LABEL_PLACEMENT[dataset][variant]
        ax.annotate(label, point, xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va=va, color=color, fontsize=7.1,
                    fontweight="semibold" if frontier else "normal", zorder=4)
    ax.set_title(f"{panel_letter}  {TITLE[dataset]}  ·  {count:,} matched questions",
                 loc="left", fontsize=10.4, fontweight="semibold", pad=9)
    ax.set_xscale("log", base=2)
    ax.set_xlim(0.72, 11.5)
    ax.set_xticks((1, 2, 4, 8), ("1", "2", "4", "8"))
    ax.set_ylim(*ACCURACY_RANGE[dataset])
    ax.set_yticks(ACCURACY_TICKS[dataset])
    ax.grid(axis="both", color="#e3e9ee", linewidth=0.65)
    ax.tick_params(length=0, colors=SLATE)


def plot_budget_replay(ax, dataset, panel, label):
    points = panel["points"]
    count = panel["n"]
    caps, greedy, sampled = zip(*points)
    if (list(caps) != sorted(set(caps))
            or any(value < 0 or value > count for value in (*greedy, *sampled))):
        raise ValueError(f"Invalid budget replay for {dataset}")
    caps_millions = [cap / 1_000_000 for cap in caps]
    ax.step(caps_millions, [100 * value / count for value in greedy],
            where="post", color=ORANGE, linewidth=1.35, label="One greedy draw + confidence")
    ax.step(caps_millions, [100 * value / count for value in sampled],
            where="post", color=BLUE, linestyle="--", linewidth=1.35, label="Four sampled draws + agreement")
    ax.set_title(f"{label}  {TITLE[dataset]}  ·  {count:,} official questions",
                 loc="left", fontsize=10.4, fontweight="semibold", pad=9)
    ax.margins(x=0.035, y=0.12)
    ax.grid(axis="both", color="#e3e9ee", linewidth=0.65)
    ax.tick_params(length=0, colors=SLATE)
    ax.yaxis.set_major_formatter("{x:.1f}")


def draw(data, replay):
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8.4,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "text.color": INK,
        "axes.labelcolor": SLATE,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#bcc8d4",
    })
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 6.25))
    fig.subplots_adjust(left=0.095, right=0.98, top=0.94, bottom=0.13, wspace=0.22, hspace=0.54)
    for column, dataset in enumerate(TITLE):
        plot_panel(axes[0, column], dataset, data["datasets"][dataset], "ab"[column])
        plot_budget_replay(axes[1, column], dataset, replay[dataset], "cd"[column])
    for axis in axes[:, 0]:
        axis.set_ylabel("Strict executable accuracy (%)", labelpad=7)
    fig.text(0.535, 0.563, "Total inference tokens (millions, log scale)", ha="center", fontsize=8.5)
    fig.text(0.535, 0.073, "Shared total-token cap (millions, retrospective replay)",
             ha="center", fontsize=8.5)
    markers = (
        Line2D([], [], marker="D", linestyle="none", markersize=5, color=BLUE,
               label="Point-estimate frontier"),
        Line2D([], [], marker="o", linestyle="none", markersize=4.4, color=SLATE,
               markerfacecolor="white", label="Other policies"),
    )
    fig.legend(handles=markers, loc="center", ncols=2, frameon=False,
               bbox_to_anchor=(0.535, 0.533), fontsize=7.6)
    handles, labels = axes[1, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="center", ncols=2, frameon=False,
               bbox_to_anchor=(0.535, 0.039), fontsize=7.6)
    output = Path(__file__).resolve().with_suffix("")
    fig.savefig(output.with_suffix(".pdf"), metadata={"Title": "Matched accuracy and inference token use"})
    fig.savefig(output.with_suffix(".png"), dpi=600)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", type=argparse.FileType("r", encoding="utf-8"),
                        help="Optional all_matched_cost.json override for the top row")
    args = parser.parse_args()
    receipt = json.loads(Path(__file__).with_name("accuracy_cost_receipt.json").read_text(encoding="utf-8"))
    draw(json.load(args.report) if args.report else receipt, receipt["replay"])


if __name__ == "__main__":
    main()
