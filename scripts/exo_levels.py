"""Ankle push-off and moment at every ExoBoot assistance level (2026-11-19).

The session has five treadmill trials (1.0 m/s): regular shoes (exo_n0) and the
boots at assistance levels 0, 50, 100 and 150, as set with the recorder's
"EXO Level" button. Comparing the levels shows a dose-response. Comparing
level 0 with level 150 isolates the assistance from the boots' mass and fit.

Strides, filtering and the per-stride peaks are those of exo_vs_noexo.py.

Trend: linear regression of the per-stride peak on assistance level, boot
trials only (0-150). The trials ran in order 150, 100, 50, 0, then shoes, so a
trend over level is also a trend over time in the session (fatigue or
adaptation). One subject, one order: that can't be separated here.

Usage:
  python scripts/exo_levels.py "<...>/Documents/OpenSim/4.6/Models/2026-11-19"
      [--side right|left] [--out DIR]
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exo_vs_noexo as ev  # noqa: E402
import figstyle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
LEVELS = {"exo_00": 0, "exo_50": 50, "exo_100": 100, "exo_150": 150}
TRIALS = ["exo_n0", *LEVELS]
# Ordinal violet ramp, light to dark, ending on the exo violet used on every
# other slide (checked with the dataviz validator: --ordinal, all pass).
RAMP = {"exo_00": "#ada8fe", "exo_50": "#9488fe", "exo_100": "#7e64fb", "exo_150": figstyle.EXO}
COLORS = {"exo_n0": figstyle.NO_EXO, **RAMP}
XPOS = {"exo_n0": 0.0, "exo_00": 1.5, "exo_50": 2.5, "exo_100": 3.5, "exo_150": 4.5}
TICKS = {"exo_n0": "No exo\n(shoes)", "exo_00": "0", "exo_50": "50", "exo_100": "100",
         "exo_150": "150"}
PANELS = [  # outcome key, panel heading, y label, value format
    ("peak_pf_angle", "Push-off plantarflexion", "Plantarflexion (degrees)", "{:.1f}°"),
    ("peak_pf_moment", "Peak plantarflexion moment (person + boot)",
     "Moment (N·m/kg)", "{:.2f}"),
]


def peaks(data, key):
    _, _, var, peak = ev.OUTCOMES[key]
    return np.array([peak(c) for c in data["curves"][var]])


def mean_ci(y):
    h = stats.t.ppf(0.975, len(y) - 1) * y.std(ddof=1) / np.sqrt(len(y))
    return y.mean(), h


def peaks_figure(side, data, path):
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.6), dpi=200, gridspec_kw={"wspace": 0.24})
    rng = np.random.default_rng(0)
    for ax, (key, heading, ylabel, fmt) in zip(axes, PANELS):
        means = {}
        for tr in TRIALS:
            y = peaks(data[tr], key)
            x = XPOS[tr] + rng.uniform(-0.13, 0.13, len(y))
            ax.scatter(x, y, s=34, color=COLORS[tr], alpha=0.85, lw=0, zorder=3)
            m, h = mean_ci(y)
            means[tr] = m
            ax.errorbar(XPOS[tr], m, yerr=h, color=figstyle.TEXT, lw=2.2, capsize=0, zorder=5)
            ax.plot([XPOS[tr] - 0.27, XPOS[tr] + 0.27], [m, m], color=figstyle.TEXT, lw=3.2,
                    solid_capstyle="round", zorder=5)
            # Exo 0's label goes above its CI: to its right it can hit Exo 50's bar.
            if tr in ("exo_n0", "exo_00", "exo_150"):
                above = tr == "exo_00"
                ax.annotate(fmt.format(m), (XPOS[tr], m + h) if above else (XPOS[tr] + 0.3, m),
                            xytext=(0, 6) if above else (4, 0), textcoords="offset points",
                            ha="center" if above else "left", va="bottom" if above else "center",
                            fontsize=15, fontweight="bold", color=figstyle.TEXT, zorder=6,
                            path_effects=[pe.withStroke(linewidth=4, foreground="white")])
        ax.plot([XPOS[t] for t in LEVELS], [means[t] for t in LEVELS], color=figstyle.EXO,
                lw=1.6, zorder=4)
        figstyle.style_axes(ax, "ExoBoot assistance level", ylabel)
        ax.set_xticks([XPOS[t] for t in TRIALS], [TICKS[t] for t in TRIALS])
        ax.tick_params(axis="x", length=0)
        ax.grid(False, axis="x")
        ax.axvline(0.75, color=figstyle.GRID, lw=1.6)
        ax.set_xlim(-0.55, 5.25)
        lo, hi = ax.get_ylim()
        ax.set_ylim(min(0, lo) if key == "peak_pf_angle" else lo, hi + 0.04 * (hi - lo))
        ax.text(0, 1.035, heading, transform=ax.transAxes, fontsize=17, fontweight="bold",
                color=figstyle.TEXT)
    axes[0].text(0, 1.25, "More assistance: more push-off, less total ankle moment",
                 transform=axes[0].transAxes, fontsize=figstyle.TITLE_PT, fontweight="bold",
                 color=figstyle.TEXT)
    axes[0].text(0, 1.15, f"{side.capitalize()} ankle, treadmill 1.0 m/s  ·  dot = one stride  "
                 "·  black bar = mean with 95% CI", transform=axes[0].transAxes,
                 fontsize=figstyle.SUBTITLE_PT, color=figstyle.TEXT_2)
    figstyle.save(fig, path)


def curves_figure(side, data, path):
    x = np.linspace(0, 100, ev.N_PTS)
    fig, ax = plt.subplots(figsize=(13, 6.8), dpi=200)
    for tr in TRIALS:
        c = data[tr]["curves"]["angle"]
        name = "No exo (shoes)" if tr == "exo_n0" else f"Exo {LEVELS[tr]}"
        ax.plot(x, c.mean(0), color=COLORS[tr], lw=figstyle.LINE_W,
                zorder=4 if tr == "exo_150" else 3, label=name)
    ax.axhline(0, color=figstyle.TEXT_2, lw=1.0)
    figstyle.style_axes(ax, "Gait cycle (% of stride, heel strike to heel strike)",
                        "Ankle angle (degrees)", xstep=10, ystep=5)
    ax.set_xlim(0, 100)
    figstyle.direction_labels(ax, "Dorsiflexion", "Plantarflexion")
    to = np.mean([data[t]["toe_off_pct"] for t in TRIALS])
    ax.axvline(to, color=figstyle.TEXT_2, lw=1.2, ls=(0, (4, 3)))
    ax.text(to, 1.0, "toe-off", transform=ax.get_xaxis_transform(), ha="center",
            va="bottom", fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)
    po = {t: ev.OUTCOMES["peak_pf_angle"][3](data[t]["curves"]["angle"].mean(0)) for t in LEVELS}
    figstyle.header(ax, f"{side.capitalize()} ankle angle at each assistance level",
                    f"Mean of {min(len(data[t]['strides']) for t in TRIALS)}–"
                    f"{max(len(data[t]['strides']) for t in TRIALS)} strides per trial  ·  "
                    f"push-off dip deepens from {po['exo_00']:.0f}° (Exo 0) to "
                    f"{po['exo_150']:.0f}° (Exo 150)",
                    base=1.03, row=0.075, ncol=5)
    figstyle.save(fig, path)


def welch(a, b):
    return b.mean() - a.mean(), stats.ttest_ind(b, a, equal_var=False).pvalue


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session", type=Path)
    ap.add_argument("--side", default="right", choices=list(ev.SIDES))
    ap.add_argument("--out", type=Path, default=REPO / "data/processed/exo_levels")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    summary = json.loads((args.session / "ik_id_summary.json").read_text())
    mass = next(v["total_mass_kg"] for k, v in summary["models"].items()
                if k.endswith("noexo.osim"))

    lines = [f"Ankle at each ExoBoot assistance level, session {args.session.name}",
             f"Body mass for normalizing (no boots): {mass:.1f} kg. Moments are TOTAL "
             "(biological + exo).",
             "Trial order in the session: 150, 100, 50, 0, then shoes (not randomized).", ""]
    rows = []
    for side in ev.SIDES:
        data = {tr: ev.load(args.session, tr, side, mass) for tr in TRIALS}
        if side == args.side:
            peaks_figure(side, data, args.out / f"exo_levels_peaks_{side}.png")
            curves_figure(side, data, args.out / f"exo_levels_angle_{side}.png")
        lines.append(f"{side.upper()} ankle (strides: " + ", ".join(
            f"{t} {len(data[t]['strides'])}" for t in TRIALS) + ")")
        for key, (label, unit, _, _) in ev.OUTCOMES.items():
            p = {t: peaks(data[t], key) for t in TRIALS}
            for t in TRIALS:
                rows.append({"side": side, "outcome": key, "unit": unit, "trial": t,
                             "level": LEVELS.get(t), "mean": p[t].mean(),
                             "sd": p[t].std(ddof=1), "n_strides": len(p[t])})
            lv = np.concatenate([[LEVELS[t]] * len(p[t]) for t in LEVELS])
            yv = np.concatenate([p[t] for t in LEVELS])
            fit = stats.linregress(lv, yv)
            boot, boot_p = welch(p["exo_n0"], p["exo_00"])
            assist, assist_p = welch(p["exo_00"], p["exo_150"])
            lines.append(f"  {label} ({unit}): " + "  ".join(
                f"{'shoes' if t == 'exo_n0' else LEVELS[t]} {p[t].mean():.2f}" for t in TRIALS))
            lines.append(f"    trend over levels 0-150: {fit.slope * 50:+.2f} {unit} per 50 "
                         f"(r = {fit.rvalue:+.2f}, p = {fit.pvalue:.2g})")
            lines.append(f"    boots alone (shoes -> Exo 0): {boot:+.2f} (p = {boot_p:.2g});  "
                         f"assistance alone (Exo 0 -> Exo 150): {assist:+.2f} "
                         f"({100 * assist / p['exo_00'].mean():+.0f}%, p = {assist_p:.2g})")
        lines.append("")
    pd.DataFrame(rows).round(4).to_csv(args.out / "exo_levels_peaks.csv", index=False)
    text = "\n".join(lines) + "\n"
    (args.out / "exo_levels_numbers.txt").write_text(text, encoding="utf-8")
    sys.stdout.buffer.write(text.encode("ascii", "replace"))


if __name__ == "__main__":
    main()
