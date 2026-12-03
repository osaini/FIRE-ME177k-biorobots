"""No exo vs. exo 150: stride-averaged ankle angle, moment and power, plus a power analysis.

Input is a session folder written by run_ik_id.py (2026-11-19): per trial the
IK .mot, id_results/<trial>_id.sto and the <trial>_grf.mot.

Strides run heel strike to heel strike on one foot. A heel strike is that
plate's vertical force rising through 50 N, and strides outside 0.8-1.6 s are
dropped (a missed or doubled strike). This is the same rule run_ik_id.py uses.
Each stride is resampled to 0-100 % (101 points), then averaged.

  angle   IK ankle angle, + dorsiflexion, low-passed at 6 Hz like ID's input
  moment  ID net ankle moment, shown + plantarflexion, divided by body mass.
          This is the TOTAL moment about the ankle (biological + exo torque):
          ID can't separate them without the boot's torque log.
  power   net moment x ankle angular velocity, W/kg (+ = generating)

Push-off plantarflexion is the most plantarflexed point between 50 % and 90 %
of the stride (toe-off is at ~64 %). Taking the minimum over the whole stride
would mix in the small plantarflexion just after heel strike, which is the
larger of the two in most no-exo strides.

Both conditions are divided by the subject's body mass without boots
(the no-exo model, 74.2 kg), so a difference isn't just normalization.

Power analysis, per outcome (per-stride peaks):
  strides   two-sample t-test, strides treated as independent samples
  subjects  paired t-test across people. One subject can't give the
            between-person SD of the change, so it's taken from literature
            (BETWEEN_SUBJECT_SD, with correlation 0.5 between conditions, so
            SD of the change = between-subject SD). Change it there if better
            numbers turn up.

Usage:
  python scripts/exo_vs_noexo.py "<...>/Documents/OpenSim/4.6/Models/2026-11-19"
      [--a exo_n0] [--b exo_150] [--side right] [--out DIR]
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import butter, filtfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
CONTACT_N = 50.0
STRIDE_S = (0.8, 1.6)
CUTOFF_HZ = 6.0
N_PTS = 101
SIDES = {"right": ("r", ""), "left": ("l", "1_")}
NAMES = {"exo_n0": "No exo", "exo_150": "Exo 150", "exo_100": "Exo 100",
         "exo_50": "Exo 50", "exo_00": "Exo 0"}
ALPHA, POWER = 0.05, 0.80
PUSH_OFF = slice(50, 91)  # 50-90 % of stride, as indices into the 101 points

# Between-subject SD of each peak in healthy adults (literature), used as the
# SD of the change for the subjects power analysis. Conservative picks:
#  angle   6.4 deg: peak plantarflexion 17.8 +/- 6.4 deg, Lewis & Ferris 2008,
#          J Biomech 41:2082 (Theia3D gives a smaller 4.0 deg, Shimotori 2025,
#          JMIR Rehabil Assist Technol 12:e66886, which would need fewer people).
#  moment  0.22 N·m/kg: peak moment CV ~22 % (116.5 +/- 26.1 N·m, Kao 2010,
#          J Biomech 43:203; 97.2 +/- 21.3 N·m, Lewis & Ferris 2008) applied to
#          our 1.0 N·m/kg. CVs in N·m include body-mass spread, so this errs high.
#  power   0.42 W/kg: peak power CV ~24 % (Kao 2010; Lewis & Ferris 2008)
#          applied to our 1.76 W/kg, same caveat.
BETWEEN_SUBJECT_SD = {
    "peak_pf_moment": 0.22,  # N·m/kg
    "peak_pf_angle": 6.4,    # deg
    "peak_power": 0.42,      # W/kg
}

OUTCOMES = {  # key: (label, unit, curve, how to take the per-stride peak)
    "peak_pf_moment": ("Peak plantarflexion moment", "N·m/kg", "moment", np.max),
    "peak_pf_angle": ("Push-off plantarflexion angle", "deg", "angle",
                      lambda y: -np.min(y[PUSH_OFF])),
    "peak_power": ("Peak ankle power", "W/kg", "power", np.max),
}

VARIABLES = {  # curve: (title, y label, up, down, y step)
    "angle": ("ankle angle", "Ankle angle (degrees)", "Dorsiflexion", "Plantarflexion", 10),
    "moment": ("ankle moment", "Ankle moment (N·m/kg)", "Plantarflexion", "Dorsiflexion", 0.5),
    "power": ("ankle power", "Ankle power (W/kg)", "Generating", "Absorbing", 1),
}


def read_table(path):
    lines = Path(path).read_text().splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.strip().lower() == "endheader") + 1
    return pd.read_csv(path, sep=r"\s+", skiprows=start)


def lowpass(y, fs):
    b, a = butter(4, CUTOFF_HZ / (fs / 2))
    return filtfilt(b, a, y)


def heel_strikes(vy, t):
    on = np.flatnonzero((vy[1:] >= CONTACT_N) & (vy[:-1] < CONTACT_N)) + 1
    off = np.flatnonzero((vy[1:] < CONTACT_N) & (vy[:-1] >= CONTACT_N)) + 1
    return t[on], t[off]


def load(session, trial, side, mass):
    """Per-stride curves (strides x 101) for angle, moment, power, plus toe-off %."""
    s, prefix = SIDES[side]
    ik = read_table(session / f"{trial}_ik.mot")
    idt = read_table(session / "id_results" / f"{trial}_id.sto")
    grf = read_table(session / f"{trial}_grf.mot")

    t = idt["time"].to_numpy()
    t_ik = ik["time"].to_numpy()
    fs = 1 / np.median(np.diff(t_ik))
    ang = lowpass(ik[f"ankle_angle_{s}"].to_numpy(), fs)          # deg, + dorsiflexion
    omega = np.gradient(np.radians(ang), t_ik)                     # rad/s
    m_dorsi = idt[f"ankle_angle_{s}_moment"].to_numpy()            # N·m, + dorsiflexion
    series = {
        "angle": (t_ik, ang),
        "moment": (t, -m_dorsi / mass),                            # + plantarflexion
        "power": (t, m_dorsi * np.interp(t, t_ik, omega) / mass),  # W/kg
    }

    on, off = heel_strikes(grf[f"{prefix}ground_force_vy"].to_numpy(), grf["time"].to_numpy())
    lo, hi = max(t[0], t_ik[0]), min(t[-1], t_ik[-1])
    pairs = [(a, b) for a, b in zip(on[:-1], on[1:])
             if a >= lo and b <= hi and STRIDE_S[0] < b - a < STRIDE_S[1]]
    curves = {k: np.array([np.interp(np.linspace(a, b, N_PTS), tt, y) for a, b in pairs])
              for k, (tt, y) in series.items()}
    toe_off = [100 * (off[(off > a) & (off < b)][0] - a) / (b - a)
               for a, b in pairs if np.any((off > a) & (off < b))]
    return {"curves": curves, "strides": pairs, "toe_off_pct": float(np.mean(toe_off)),
            "raw": series, "on": on}


def welch_ci(a, b):
    """Pointwise mean difference b - a with a 95 % CI (Welch)."""
    ma, mb = a.mean(0), b.mean(0)
    va, vb = a.var(0, ddof=1) / len(a), b.var(0, ddof=1) / len(b)
    se = np.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    h = stats.t.ppf(0.975, df) * se
    return mb - ma, mb - ma - h, mb - ma + h


def n_two_sample(d):
    """Strides per condition for a two-sided two-sample t-test (None past 1000)."""
    d = abs(d)
    for n in range(2, 1001):
        df = 2 * n - 2
        nc = d * np.sqrt(n / 2)
        crit = stats.t.ppf(1 - ALPHA / 2, df)
        if 1 - stats.nct.cdf(crit, df, nc) + stats.nct.cdf(-crit, df, nc) >= POWER:
            return n
    return None


def n_paired(dz):
    """Subjects for a two-sided paired t-test (None past 1000)."""
    dz = abs(dz)
    for n in range(2, 1001):
        df = n - 1
        nc = dz * np.sqrt(n)
        crit = stats.t.ppf(1 - ALPHA / 2, df)
        if 1 - stats.nct.cdf(crit, df, nc) + stats.nct.cdf(-crit, df, nc) >= POWER:
            return n
    return None


def few(n):
    return n if n is not None else ">1000 (no real difference)"


def condition_figure(var, side, A, B, names, path):
    title, ylabel, up, down, ystep = VARIABLES[var]
    a, b = A["curves"][var], B["curves"][var]
    x = np.linspace(0, 100, N_PTS)
    diff, lo, hi = welch_ci(a, b)

    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(13, 9), dpi=200, sharex=True,
                                  gridspec_kw={"height_ratios": [2.3, 1], "hspace": 0.12})
    for c, col, nm in ((a, figstyle.NO_EXO, names[0]), (b, figstyle.EXO, names[1])):
        m, sd = c.mean(0), c.std(0, ddof=1)
        ax.fill_between(x, m - sd, m + sd, color=col, alpha=0.16, lw=0)
        ax.plot(x, m, color=col, lw=figstyle.LINE_W, label=f"{nm} (n = {len(c)} strides)")
    ax.axhline(0, color=figstyle.TEXT_2, lw=1.0)
    figstyle.style_axes(ax, "", ylabel, xstep=10, ystep=ystep)
    ax.set_xlim(0, 100)
    figstyle.direction_labels(ax, up, down)
    for to, col in ((A["toe_off_pct"], figstyle.NO_EXO), (B["toe_off_pct"], figstyle.EXO)):
        for axx in (ax, ax2):
            axx.axvline(to, color=col, lw=1.2, ls=(0, (4, 3)))
    ax.text((A["toe_off_pct"] + B["toe_off_pct"]) / 2, 1.0, "toe-off", transform=ax.get_xaxis_transform(),
            ha="center", va="bottom", fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)
    ax.text(0.30 * (A["toe_off_pct"] + B["toe_off_pct"]) / 2, 1.0, "stance",
            transform=ax.get_xaxis_transform(), ha="center", va="bottom",
            fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)
    ax.text((A["toe_off_pct"] + B["toe_off_pct"]) / 2 + 18, 1.0, "swing",
            transform=ax.get_xaxis_transform(), ha="center", va="bottom",
            fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)

    ax2.fill_between(x, lo, hi, color=figstyle.EXO, alpha=0.18, lw=0, label="95% CI")
    ax2.plot(x, diff, color=figstyle.EXO, lw=figstyle.LINE_W)
    ax2.axhline(0, color=figstyle.TEXT_2, lw=1.0)
    unit = ylabel[ylabel.index("(") + 1:-1]
    figstyle.style_axes(ax2, "Gait cycle (% of stride, heel strike to heel strike)",
                        f"Difference\n({unit})", xstep=10)
    ax2.yaxis.set_major_locator(plt.MaxNLocator(4))
    ax2.text(0.008, 0.95, f"{names[1]} − {names[0]}  (shaded: 95% CI)",
             transform=ax2.transAxes, va="top", fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)
    i = int(np.argmax(np.abs(diff)))
    shown = "°" if unit == "degrees" else f" {unit}"
    figstyle.header(ax, f"{side.capitalize()} {title}: {names[1]} vs. {names[0]}",
                    f"Mean ± SD across strides  ·  largest difference "
                    f"{figstyle.signed(diff[i], '.1f' if unit == 'degrees' else '.2f')}{shown} "
                    f"at {x[i]:.0f}% of stride", base=1.065, row=0.068)
    figstyle.save(fig, path)


def method_figure(side, A, name, path):
    """How strides are built: raw signal with heel strikes, then strides overlaid."""
    tt, y = A["raw"]["angle"]
    t0 = A["strides"][0][0] - 0.3
    win = (tt >= t0) & (tt <= t0 + 5)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(15, 6), dpi=200,
                                  gridspec_kw={"width_ratios": [1.5, 1], "wspace": 0.28})
    ax.plot(tt[win] - t0, y[win], color=figstyle.NO_EXO, lw=figstyle.LINE_W)
    for hs in A["on"][(A["on"] >= t0) & (A["on"] <= t0 + 5)]:
        ax.axvline(hs - t0, color=figstyle.EXO, lw=1.6, ls=(0, (4, 3)))
    ax.text(0.99, 1.01, "dashed = heel strike", transform=ax.transAxes, ha="right",
            va="bottom", fontsize=figstyle.NOTE_PT, color=figstyle.EXO)
    figstyle.style_axes(ax, "Time (s)", "Ankle angle (degrees)", xstep=1, ystep=5)
    ax.set_xlim(0, 5)
    ax.text(0, 1.10, "1. Cut the recording at each heel strike", transform=ax.transAxes,
            fontsize=18, fontweight="bold", color=figstyle.TEXT)

    c = A["curves"]["angle"]
    x = np.linspace(0, 100, N_PTS)
    for row in c:
        ax2.plot(x, row, color="#b8b8b8", lw=1.0)
    ax2.plot(x, c.mean(0), color=figstyle.NO_EXO, lw=3.4)
    ax2.text(0.99, 1.01, f"grey = {len(c)} strides, dark = mean", transform=ax2.transAxes,
             ha="right", va="bottom", fontsize=figstyle.NOTE_PT, color=figstyle.TEXT_2)
    figstyle.style_axes(ax2, "Gait cycle (%)", "", xstep=25, ystep=5)
    ax2.set_xlim(0, 100)
    lo = min(ax.get_ylim()[0], c.min() - 1)
    hi = max(ax.get_ylim()[1], c.max() + 1)
    ax.set_ylim(lo, hi)
    ax2.set_ylim(lo, hi)
    ax2.text(0, 1.10, "2. Stretch each stride to 0–100%, average",
             transform=ax2.transAxes, fontsize=18, fontweight="bold", color=figstyle.TEXT)
    fig.suptitle(f"Stride averaging ({side} ankle, {name})", x=0.125, y=1.06, ha="left",
                 fontsize=figstyle.TITLE_PT, fontweight="bold", color=figstyle.TEXT)
    figstyle.save(fig, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session", type=Path)
    ap.add_argument("--a", default="exo_n0", help="reference trial")
    ap.add_argument("--b", default="exo_150", help="compared trial")
    ap.add_argument("--side", default="right", choices=list(SIDES))
    ap.add_argument("--out", type=Path, default=REPO / "data/processed/exo_vs_noexo")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    summary = json.loads((args.session / "ik_id_summary.json").read_text())
    mass = next(v["total_mass_kg"] for k, v in summary["models"].items()
                if k.endswith("noexo.osim"))
    names = (NAMES.get(args.a, args.a), NAMES.get(args.b, args.b))

    lines = [f"{names[1]} vs. {names[0]}: ankle, session {args.session.name}",
             f"Body mass for normalizing (no boots): {mass:.1f} kg. "
             "Moments are TOTAL (biological + exo).", ""]
    rows = []
    for side in SIDES:
        A = load(args.session, args.a, side, mass)
        B = load(args.session, args.b, side, mass)
        if side == args.side:
            for var in VARIABLES:
                condition_figure(var, side, A, B, names, args.out / f"ankle_{var}_{side}.png")
            method_figure(side, A, names[0], args.out / f"stride_averaging_{side}.png")
        lines.append(f"{side.upper()} ankle: {len(A['strides'])} strides ({names[0]}), "
                     f"{len(B['strides'])} strides ({names[1]}); toe-off at "
                     f"{A['toe_off_pct']:.0f}% / {B['toe_off_pct']:.0f}% of stride")
        for key, (label, unit, var, peak) in OUTCOMES.items():
            pa = np.array([peak(c) for c in A["curves"][var]])
            pb = np.array([peak(c) for c in B["curves"][var]])
            sp = np.sqrt(((len(pa) - 1) * pa.var(ddof=1) + (len(pb) - 1) * pb.var(ddof=1))
                         / (len(pa) + len(pb) - 2))
            d = (pb.mean() - pa.mean()) / sp
            p = stats.ttest_ind(pb, pa, equal_var=False).pvalue
            sd_b = BETWEEN_SUBJECT_SD.get(key)
            dz = (pb.mean() - pa.mean()) / sd_b if sd_b else None
            rows.append({"side": side, "outcome": key, "unit": unit,
                         f"{args.a}_mean": pa.mean(), f"{args.a}_sd": pa.std(ddof=1),
                         f"{args.b}_mean": pb.mean(), f"{args.b}_sd": pb.std(ddof=1),
                         "difference": pb.mean() - pa.mean(), "cohens_d": d, "welch_p": p,
                         "strides_needed_per_condition": n_two_sample(d),
                         "between_subject_sd_lit": sd_b,
                         "subjects_needed_paired": n_paired(dz) if dz else None})
            r = rows[-1]
            lines.append(
                f"  {label:<28} {names[0]} {pa.mean():6.2f} ± {pa.std(ddof=1):.2f}   "
                f"{names[1]} {pb.mean():6.2f} ± {pb.std(ddof=1):.2f} {unit:<7}"
                f"  diff {r['difference']:+.2f}  d = {d:+.2f}  p = {p:.2g}"
                f"  -> strides/condition for 80% power: {few(r['strides_needed_per_condition'])}"
                + (f"; subjects (paired): {few(r['subjects_needed_paired'])}" if dz else ""))
        lines.append("")

    lines += ["Power analysis assumptions: two-sided, alpha 0.05, 80% power.",
              "  strides: two-sample t-test on this subject's strides (treats strides as independent).",
              "  subjects: paired t-test; SD of the change across people taken as the literature",
              "  between-subject SD (angle 6.4 deg, moment 0.22 N·m/kg, power 0.42 W/kg; sources in",
              "  BETWEEN_SUBJECT_SD in the script), i.e. a 0.5 correlation between conditions.",
              "",
              "Subjects needed for a paired t-test, by effect size",
              "dz = mean change / SD of the change across people:"]
    lines += [f"  dz = {dz:.1f}: {n_paired(dz)} subjects" for dz in (0.5, 0.8, 1.0, 1.5, 2.0)]
    pd.DataFrame(rows).round(4).to_csv(args.out / "per_stride_peaks.csv", index=False)
    text = "\n".join(lines) + "\n"
    (args.out / "exo_numbers.txt").write_text(text, encoding="utf-8")
    sys.stdout.buffer.write(text.encode("ascii", "replace"))


if __name__ == "__main__":
    main()
