"""Plot final-error paths from official_residual_partition_v1.json."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


PATHS = (
    ("no_correct_candidate_unrouted", "No correct candidate\nNo teacher call"),
    ("no_correct_candidate_teacher_attempted", "No correct candidate\nTeacher called"),
    ("local_selection_miss", "Correct candidate missed\nNo teacher override"),
    ("teacher_wrong_local_candidate_available", "Wrong teacher override\nCorrect local alternative"),
    ("teacher_replaced_correct_local", "Teacher overwrote a\ncorrect local answer"),
)
DATASETS = {
    "finqa": ("FinQA", "#0072b2", -0.17),
    "tatqa": ("TAT-QA", "#00785a", 0.17),
}
PANELS = (
    ("final_error_partition", "All final errors"),
    ("baseline_only_split_by_our_error", "Errors solved by the best baseline"),
)
INK = "#17283b"
MUTED = "#536478"


def plot_panel(ax, data, field, title):
    for index in range(len(PATHS)):
        if index % 2 == 0:
            ax.axhspan(index - 0.5, index + 0.5, color="#f3f6f8", zorder=0)
    denominators = []
    for dataset, (name, color, position) in DATASETS.items():
        row = data[dataset]
        errors = row[field]
        by_path = [errors.get(path, 0) for path, _ in PATHS]
        total = sum(by_path)
        if total != sum(errors.values()) or total <= 0:
            raise ValueError(f"Unrecognized or empty path partition for {dataset}")
        if field == "final_error_partition" and total != row["n"] - row["counts"]["correct_final"]:
            raise ValueError(f"Incorrect final-error denominator for {dataset}")
        denominators.append(f"{name} {total}")
        for index, count in enumerate(by_path):
            share = 100 * count / total
            ax.barh(index + position, share, height=0.26, color=color, zorder=2)
            ax.text(share + 1.6, index + position, str(count),
                    fontsize=7, color=INK, va="center", zorder=3)
    ax.set_title(f"{title}\n{'   ·   '.join(denominators)}",
                 loc="left", pad=11, color=INK, fontsize=9.25, linespacing=1.45)
    ax.set_xlim(0, 100)
    ax.set_ylim(len(PATHS) - 0.47, -0.53)
    ax.set_xticks((0, 25, 50, 75, 100))
    ax.set_yticks(range(len(PATHS)), [label for _, label in PATHS])
    ax.tick_params(axis="both", length=0, pad=5, colors=MUTED)
    ax.grid(axis="x", color="#dce5ec", linewidth=0.65)


def draw(data):
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 7.7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "text.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#bcc8d4",
    })
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4))
    fig.subplots_adjust(left=0.245, right=0.978, top=0.80, bottom=0.22, wspace=0.16)
    for ax, (field, title) in zip(axes, PANELS):
        plot_panel(ax, data["datasets"], field, title)
    axes[1].tick_params(labelleft=False)
    fig.supxlabel("Share of errors in each panel (%)", x=0.614, y=0.096, fontsize=8.7, color=MUTED)
    handles = [Patch(facecolor=color, label=name) for name, color, _ in DATASETS.values()]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.614, 0.007),
               frameon=False, ncol=2, fontsize=7.6)
    output = Path(__file__).resolve().with_suffix("")
    fig.savefig(output.with_suffix(".pdf"), metadata={"Title": "Residual error paths after compact routing"})
    fig.savefig(output.with_suffix(".png"), dpi=600)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=argparse.FileType("r", encoding="utf-8"),
                        help="official_residual_partition_v1.json, or - to read it from standard input")
    draw(json.load(parser.parse_args().report))


if __name__ == "__main__":
    main()
