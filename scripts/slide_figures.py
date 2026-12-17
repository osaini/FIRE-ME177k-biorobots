"""Simplified slide figures for the final presentation.

One message per figure, for a 5-minute talk. Each figure is drawn at the exact
size of the box it fills on its slide (BOXES, in points), so its text shows at
its real point size. Arial and the deck's dark text color, like the slides.

  q1_hip                    left hip flexion, stairs: same shape, a steady gap
  q1_error_by_joint         OpenCap error per joint against the 5 deg line
  q2_ankle_angle            right ankle over one stride, no exo vs. Exo 150
  q2_assistance_levels      push-off angle and peak moment at each level, as bars
  backup_ankle_moment       right ankle moment over one stride, no exo vs. Exo 150
  backup_published_errors   our error next to published validation errors

Numbers come from the same code as the detailed figures (exo_vs_noexo.py,
exo_levels.py, opencap_vs_theia_joints.py), so they match key_numbers.md.

Usage:
  python scripts/slide_figures.py "<...>/Documents/OpenSim/4.6/Models/2026-11-19" [--out DIR]
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exo_levels as el  # noqa: E402
import exo_vs_noexo as ev  # noqa: E402
import figstyle  # noqa: E402
import opencap_vs_theia_joints as oj  # noqa: E402
from compare_theia_opencap import find_shift, read_mot  # noqa: E402

REPO = Path(__file__).resolve().parents[1]

# Box each figure fills on its slide, in points (width, height).
BOXES = {
    "q1_hip": (580, 341),
    "q1_error_by_joint": (585, 312),
    "q2_ankle_angle": (503, 390),
    "q2_assistance_levels": (590, 342),
    "backup_ankle_moment": (505, 385),
    "backup_published_errors": (660, 376),
}

INK = "#333f48"      # the deck's body text color
INK_2 = "#66707a"    # secondary text
GRID = "#e5e5e5"
GOOD = "#0aac23"     # status good, for the "acceptable" band (always labeled)
GOOD_TEXT = "#006c10"
TITLE, LABEL, TICK, NOTE = 16, 14, 13, 13
LW = 2.6

plt.rcParams.update({"font.family": "Arial", "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK_2})


def new_fig(name):
    w, h = BOXES[name]
    return plt.figure(figsize=(w / 72, h / 72), dpi=300)


def tidy(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=TICK, length=4)
    if grid_axis:
        ax.grid(True, axis=grid_axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def title(fig, text, y=0.95):
    fig.text(0.012, y, text, fontsize=TITLE, fontweight="bold", color=INK, va="top")


def legend_row(fig, items, y=0.855):
    handles = [Line2D([], [], color=c, lw=LW) for _, c in items]
    fig.legend(handles, [n for n, _ in items], loc="center left", bbox_to_anchor=(0.005, y),
               ncol=len(items), frameon=False, fontsize=LABEL, handlelength=1.8,
               columnspacing=1.6, handletextpad=0.5)


def save(fig, out, name):
    fig.savefig(out / f"{name}.png", dpi=300, facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- Q1: OpenCap vs. Theia3D

def q1_hip(out):
    th_path, oc_path = oj.TRIALS["stairs"]
    theia, opencap = pd.read_csv(th_path), read_mot(oc_path)
    shift, _ = find_shift(theia, opencap)
    t, th, oc, m = oj.compare(theia, opencap, shift, "hip_L_flexion", "hip_flexion_l", 1)
    t = t - t[0]

    fig = new_fig("q1_hip")
    ax = fig.add_axes([0.105, 0.15, 0.775, 0.64])
    ax.fill_between(t, oc, th, where=oc < th, color=figstyle.OPENCAP, alpha=0.16, lw=0,
                    interpolate=True)
    ax.plot(t, th, color=figstyle.THEIA, lw=LW, zorder=3)
    ax.plot(t, oc, color=figstyle.OPENCAP, lw=LW, zorder=4)
    tidy(ax)
    ax.set_xlim(0, t[-1])
    ax.set_ylim(-15, 75)
    ax.set_yticks([0, 20, 40, 60])
    ax.set_xlabel("Time (s)", fontsize=LABEL)
    ax.set_ylabel("Hip flexion (°)", fontsize=LABEL)
    ax.text(0.985, 0.95, f"Shaded gap: OpenCap reads\nabout {abs(m['offset_deg']):.0f}° lower on average",
            transform=ax.transAxes, ha="right", va="top", fontsize=NOTE + 1, color=INK,
            linespacing=1.25)
    figstyle.end_labels(ax, t[-1], [th[-1], oc[-1]], ["Theia3D", "OpenCap"], frac=0.12)
    for txt in ax.texts[-2:]:
        txt.set_fontsize(LABEL)
        txt.set_color(INK)
    title(fig, "Left hip, stairs trial")
    legend_row(fig, [("Theia3D (lab system)", figstyle.THEIA), ("OpenCap (2 phones)", figstyle.OPENCAP)])
    save(fig, out, "q1_hip")


def lower_limb_errors():
    df = pd.read_csv(REPO / "data/processed/opencap_vs_theia/joint_errors.csv")
    return df[df.group == "lower_limb"]


def q1_error_by_joint(out):
    lower = lower_limb_errors()
    per = lower.groupby("joint")["rmse_deg"].mean().sort_values()
    names = {"Hip flexion": "Hip flexion", "Ankle dorsiflexion": "Ankle flexion",
             "Hip rotation": "Hip rotation", "Hip adduction": "Hip adduction",
             "Knee flexion": "Knee flexion"}
    labels = [names[j] for j in per.index] + ["Average"]
    vals = list(per.values) + [lower.rmse_deg.mean()]
    y = list(range(len(per))) + [len(per) + 0.35]
    colors = [figstyle.OPENCAP] * len(per) + [INK]

    fig = new_fig("q1_error_by_joint")
    ax = fig.add_axes([0.2, 0.15, 0.77, 0.66])
    ax.axvspan(0, oj.CONCERN_DEG, color=GOOD, alpha=0.10, lw=0, zorder=0)
    ax.axvline(oj.CONCERN_DEG, color=GOOD_TEXT, lw=1.6, ls=(0, (4, 3)), zorder=1)
    bars = ax.barh(y, vals, height=0.62, color=colors, zorder=2)
    for b, v, lab in zip(bars, vals, labels):
        bold = lab == "Average"
        ax.text(v + 0.2, b.get_y() + b.get_height() / 2, f"{v:.1f}°", va="center",
                fontsize=LABEL, fontweight="bold" if bold else "normal", color=INK)

    ax.set_yticks(y, labels, fontsize=LABEL)
    ax.get_yticklabels()[-1].set_fontweight("bold")
    tidy(ax, grid_axis=None)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 13.2)
    ax.set_xticks([0, 5, 10])
    ax.set_xlabel("Error vs. Theia3D (RMSE, degrees)", fontsize=LABEL)
    ax.text(oj.CONCERN_DEG / 2, 1.01, "Acceptable\n(under 5°)", transform=ax.get_xaxis_transform(),
            ha="center", va="bottom", fontsize=NOTE, color=GOOD_TEXT, fontweight="bold",
            linespacing=1.1)
    title(fig, "OpenCap error by joint", y=0.97)
    save(fig, out, "q1_error_by_joint")


def backup_published_errors(out):
    lower = lower_limb_errors()
    per = lower.groupby("joint")["rmse_deg"].mean()
    joints = list(oj.SAGITTAL)
    shown = {"Hip flexion": "Hip flexion", "Knee flexion": "Knee flexion",
             "Ankle dorsiflexion": "Ankle flexion"}
    series = [("Ours: OpenCap vs. Theia3D", [per[j] for j in joints],
               dict(color=figstyle.OPENCAP))]
    for label, vals in oj.PUBLISHED.items():
        col = figstyle.OPENCAP if "OpenCap" in label else figstyle.THEIA
        series.append((label, [vals[j] for j in joints],
                       dict(facecolor="white", edgecolor=col, hatch="///", lw=1.6)))
    x = np.arange(len(joints))
    w = 0.26
    fig = new_fig("backup_published_errors")
    ax = fig.add_axes([0.09, 0.1, 0.79, 0.64])
    ax.axhspan(0, oj.CONCERN_DEG, color=GOOD, alpha=0.10, lw=0, zorder=0)
    ax.axhline(oj.CONCERN_DEG, color=GOOD_TEXT, lw=1.6, ls=(0, (4, 3)), zorder=1)
    ax.text(1.0, oj.CONCERN_DEG / 2, " under 5°:\n acceptable", transform=ax.get_yaxis_transform(),
            va="center", fontsize=NOTE - 1, color=GOOD_TEXT, fontweight="bold")
    for k, (label, vals, style) in enumerate(series):
        bars = ax.bar(x + (k - 1) * w, vals, width=w - 0.04, label=label, zorder=2, **style)
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.2, f"{b.get_height():.1f}°",
                    ha="center", va="bottom", fontsize=NOTE, color=INK)
    ax.set_xticks(x, [shown[j] for j in joints], fontsize=LABEL)
    tidy(ax, grid_axis=None)
    ax.tick_params(axis="x", length=0)
    ax.set_yticks([0, 5, 10])
    ax.set_ylabel("Error (RMSE, degrees)", fontsize=LABEL)
    ax.set_ylim(0, 12.8)
    title(fig, "Our OpenCap error next to published validation studies", y=0.97)
    fig.legend(loc="center left", bbox_to_anchor=(0.005, 0.85), ncol=3, frameon=False,
               fontsize=NOTE - 1, handlelength=1.2, columnspacing=0.9, handletextpad=0.4,
               borderaxespad=0)
    save(fig, out, "backup_published_errors")


# ---------------------------------------------------------------- Q2: ExoBoot

def stride_figure(name, curves, toe_off, ylabel, ylim, yticks, up, down, heading,
                  callouts, out):
    """Mean of each condition over one stride (0-100 %), no exo vs. Exo 150."""
    x = np.linspace(0, 100, ev.N_PTS)
    fig = new_fig(name)
    ax = fig.add_axes([0.135, 0.135, 0.835, 0.64])
    ax.axhline(0, color=INK_2, lw=1.0)
    for c, col in ((curves[0], figstyle.NO_EXO), (curves[1], figstyle.EXO)):
        ax.plot(x, c.mean(0), color=col, lw=LW, zorder=3)
    tidy(ax)
    ax.set_xlim(0, 100)
    ax.set_ylim(*ylim)
    ax.set_yticks(yticks)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("% of stride (heel strike to next heel strike)", fontsize=LABEL)
    ax.set_ylabel(ylabel, fontsize=LABEL)
    ax.axvline(toe_off, color=INK_2, lw=1.3, ls=(0, (4, 3)), zorder=1)
    for xx, txt, ha in ((toe_off / 2, "foot on ground", "center"),
                        (toe_off, "toe-off", "center"),
                        ((toe_off + 100) / 2 + 2, "foot in air", "center")):
        ax.text(xx, 1.01, txt, transform=ax.get_xaxis_transform(), ha=ha, va="bottom",
                fontsize=NOTE, color=INK_2)
    ax.text(0.012, 0.975, f"▲ {up}", transform=ax.transAxes, va="top", fontsize=NOTE, color=INK_2)
    ax.text(0.012, 0.025, f"▼ {down}", transform=ax.transAxes, va="bottom", fontsize=NOTE,
            color=INK_2)
    for text, xy, xytext in callouts:
        ax.annotate(text, xy=xy, xytext=xytext, textcoords="data", fontsize=NOTE + 1,
                    color=INK, ha="center", va="center", linespacing=1.2,
                    arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.3, mutation_scale=14,
                                    shrinkA=4, shrinkB=3))
    title(fig, heading, y=0.975)
    legend_row(fig, [(f"No exo ({len(curves[0])} strides)", figstyle.NO_EXO),
                     (f"Exo 150 ({len(curves[1])} strides)", figstyle.EXO)], y=0.9)
    save(fig, out, name)


def q2_figures(session, out):
    summary = json.loads((session / "ik_id_summary.json").read_text())
    mass = next(v["total_mass_kg"] for k, v in summary["models"].items() if k.endswith("noexo.osim"))
    data = {tr: ev.load(session, tr, "right", mass) for tr in el.TRIALS}
    A, B = data["exo_n0"], data["exo_150"]
    toe_off = (A["toe_off_pct"] + B["toe_off_pct"]) / 2

    # Push-off: per-stride lowest point between 50 and 90 % (as in key_numbers.md).
    po = {t: el.peaks(data[t], "peak_pf_angle").mean() for t in el.TRIALS}
    exo_mean = B["curves"]["angle"].mean(0)
    i = 50 + int(np.argmin(exo_mean[ev.PUSH_OFF]))
    stride_figure(
        "q2_ankle_angle", (A["curves"]["angle"], B["curves"]["angle"]), toe_off,
        "Ankle angle (°)", (-22, 24), [-20, -10, 0, 10, 20], "Toes up", "Toes down",
        "Right ankle during one stride",
        [(f"Exo 150 pushes the toes\n~{po['exo_150'] - po['exo_n0']:.0f}° further down",
          (i, exo_mean[i]), (33, -15))], out)

    mom_a, mom_b = A["curves"]["moment"].mean(0), B["curves"]["moment"].mean(0)
    j_early = int(np.argmax(mom_b - mom_a))
    j_peak = 40 + int(np.argmax(mom_b[40:70]))
    stride_figure(
        "backup_ankle_moment", (A["curves"]["moment"], B["curves"]["moment"]), toe_off,
        "Ankle moment (N·m/kg)", (-0.85, 1.35), [-0.5, 0, 0.5, 1.0],
        "Pushing toes down", "Pulling toes up", "Right ankle moment (person + boot)",
        [("Rises earlier", (j_early, mom_b[j_early]), (17, 0.95)),
         ("Lower peak", (j_peak, mom_b[j_peak]), (80, 0.62))], out)

    # Bars: mean per-stride peak at each level, 95 % CI whiskers.
    panels = [("peak_pf_angle", "Push-off angle (°)", "{:.1f}°", 18),
              ("peak_pf_moment", "Peak ankle moment (N·m/kg)", "{:.2f}", 1.3)]
    xpos = {"exo_n0": 0.0, "exo_00": 1.35, "exo_50": 2.35, "exo_100": 3.35, "exo_150": 4.35}
    ticks = {"exo_n0": "Shoes", "exo_00": "0", "exo_50": "50", "exo_100": "100", "exo_150": "150"}
    fig = new_fig("q2_assistance_levels")
    axes = [fig.add_axes([0.02, 0.19, 0.44, 0.62]), fig.add_axes([0.54, 0.19, 0.44, 0.62])]
    for ax, (key, heading, fmt, top) in zip(axes, panels):
        for tr in el.TRIALS:
            m, h = el.mean_ci(el.peaks(data[tr], key))
            ax.bar(xpos[tr], m, width=0.78, color=el.COLORS[tr], zorder=2)
            ax.errorbar(xpos[tr], m, yerr=h, color=INK, lw=1.3, capsize=0, zorder=3)
            ax.text(xpos[tr], m + h + 0.02 * top, fmt.format(m), ha="center", va="bottom",
                    fontsize=NOTE, fontweight="bold" if tr in ("exo_n0", "exo_150") else "normal",
                    color=INK)
        ax.set_ylim(0, top)
        ax.set_xlim(-0.6, 4.95)
        ax.set_xticks([xpos[t] for t in el.TRIALS], [ticks[t] for t in el.TRIALS], fontsize=TICK)
        ax.tick_params(axis="x", length=0)
        ax.set_yticks([])
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.text(0.0, 1.03, heading, transform=ax.transAxes, fontsize=LABEL, fontweight="bold",
                color=INK)
        ax.text(np.mean([xpos[t] for t in el.LEVELS]), -0.17, "ExoBoot assistance level",
                transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=NOTE,
                color=INK_2)
    title(fig, "More assistance → more push-off, lower ankle moment", y=0.975)
    save(fig, out, "q2_assistance_levels")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session", type=Path, help="2026-11-19 OpenSim session folder")
    ap.add_argument("--out", type=Path, default=REPO / "presentation/figures/slides")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    q1_hip(args.out)
    q1_error_by_joint(args.out)
    backup_published_errors(args.out)
    q2_figures(args.session, args.out)
    print("wrote", ", ".join(sorted(p.name for p in args.out.glob("*.png"))))


if __name__ == "__main__":
    main()
