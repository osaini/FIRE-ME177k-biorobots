"""OpenCap vs. Theia3D (baseline) joint-angle error across joints and trials.

For each trial pair the two files are synced the same way as in
compare_theia_opencap.py (hip and knee flexion cross-correlation), then each
joint angle is compared over the overlap:

  RMSE              root mean square of (OpenCap - Theia3D)
  offset            mean of (OpenCap - Theia3D): a constant difference, mostly
                    from the two models defining segment axes differently
  RMSE, offset out  RMSE after removing that constant (= SD of the difference)
  r                 Pearson correlation (waveform shape agreement)

The headline average uses the lower-limb angles that both models define the
same way: hip flexion, adduction and rotation, knee flexion, and ankle
dorsiflexion, both sides. Other angles (trunk, pelvis, arms, ankle inversion)
are listed separately: their definitions differ between the two models, so
their error is partly a definition mismatch.

Writes to the output folder:
  joint_errors.csv              every trial x joint x side
  opencap_vs_theia_numbers.txt  headline averages and the per-joint table
  joint_rmse_bars.png           per-joint RMSE (raw and offset removed)
  vs_published.png              our sagittal RMSE next to published validation errors
  hip_flexion_<trial>_<side>.png  hip flexion overlays, to pick a slide from

Usage:
  python scripts/opencap_vs_theia_joints.py [--out DIR]
"""

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle  # noqa: E402
from compare_theia_opencap import find_shift, read_mot  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RAW = REPO / "data/raw"
TRIALS = {  # name: (Theia3D csv, OpenCap mot)
    "stairs": (RAW / "mocap_angles/stairs.csv", RAW / "opencap_2026-09-25/stair-test-1.mot"),
    "ramp": (RAW / "mocap_angles/ramp.csv", RAW / "opencap_2026-09-25/ramp-test-2.mot"),
}
SIDES = {"right": ("R", "r"), "left": ("L", "l")}

# (label, Theia3D column, OpenCap column, sign applied to OpenCap)
LOWER_LIMB = [
    ("Hip flexion", "hip_{S}_flexion", "hip_flexion_{s}", 1),
    ("Hip adduction", "hip_{S}_adduction", "hip_adduction_{s}", 1),
    ("Hip rotation", "hip_{S}_int_rotation", "hip_rotation_{s}", 1),
    ("Knee flexion", "knee_{S}_flexion", "knee_angle_{s}", 1),
    ("Ankle dorsiflexion", "ankle_{S}_dorsiflexion", "ankle_angle_{s}", 1),
]
SAGITTAL = ("Hip flexion", "Knee flexion", "Ankle dorsiflexion")
OTHER_SIDED = [
    ("Ankle inversion / subtalar", "ankle_{S}_inversion", "subtalar_angle_{s}", 1),
    ("Shoulder flexion", "shoulder_{S}_flexion", "arm_flex_{s}", 1),
    ("Shoulder adduction", "shoulder_{S}_adduction", "arm_add_{s}", 1),
    ("Shoulder rotation", "shoulder_{S}_int_rotation", "arm_rot_{s}", 1),
    ("Elbow flexion", "elbow_{S}_flexion", "elbow_flex_{s}", 1),
]
OTHER_MIDLINE = [  # OpenCap lumbar_extension is + extension, Theia3D trunk + flexion
    ("Trunk flexion", "trunk_flexion", "lumbar_extension", -1),
    ("Trunk lateral bend", "trunk_lateral_bend_R", "lumbar_bending", 1),
    ("Trunk axial rotation", "trunk_axial_rot_L", "lumbar_rotation", 1),
    ("Pelvis tilt", "pelvis_global_tilt_ant", "pelvis_tilt", 1),
    ("Pelvis obliquity", "pelvis_global_obliquity_Rup", "pelvis_list", 1),
]

# Error thresholds and published sagittal errors (degrees), for context.
CONCERN_DEG = 5.0  # McGinley et al. 2009, Gait Posture 29:360: >5 deg is "concerning"
PUBLISHED = {  # series label: {joint: RMSE/RMSD deg}
    "Published: OpenCap vs. markers": {  # Zhang X et al. 2026, Front Digit Health
        "Hip flexion": 5.99, "Knee flexion": 6.07, "Ankle dorsiflexion": 7.30},  # 8:1882536, Table 3 medians
    "Published: Theia3D vs. markers": {  # Kanko et al. 2021, J Biomech 127:110665
        "Hip flexion": 11.0, "Knee flexion": 3.3, "Ankle dorsiflexion": 6.7},  # (preprint v2, sec. 3.3)
}


def compare(theia, opencap, shift, th_col, oc_col, sign):
    t = opencap["time"].to_numpy() + shift
    th = np.interp(t, theia["time_s"], theia[th_col], left=np.nan, right=np.nan)
    oc = sign * opencap[oc_col].to_numpy()
    ok = ~np.isnan(th) & ~np.isnan(oc)
    d = oc[ok] - th[ok]
    return t[ok], th[ok], oc[ok], {
        "rmse_deg": float(np.sqrt(np.mean(d ** 2))),
        "offset_deg": float(d.mean()),
        "rmse_offset_removed_deg": float(d.std()),
        "r": float(np.corrcoef(th[ok], oc[ok])[0, 1]),
        "theia_range_deg": float(np.ptp(th[ok])),
        "frames": int(ok.sum()),
    }


def hip_figure(trial, side, t, th, oc, m, path):
    figstyle.overlay(
        t, th, oc,
        names=["Theia3D (baseline)", "OpenCap"],
        colors=[figstyle.THEIA, figstyle.OPENCAP],
        title=f"{side.capitalize()} hip flexion: OpenCap vs. Theia3D",
        subtitle=(f"{trial.capitalize()} trial  ·  r = {m['r']:.2f}  ·  RMSE = {m['rmse_deg']:.1f}°"
                  f"  ({m['rmse_offset_removed_deg']:.1f}° without the {figstyle.signed(m['offset_deg'])}° offset)"),
        xlabel="Time (s)", ylabel="Hip angle (degrees)", path=path,
        up="Flexion", down="Extension")


def bar_figure(summary, path):
    """Per-joint RMSE, mean over trials and sides; raw vs. offset removed."""
    order = summary.sort_values("rmse_deg")
    y = np.arange(len(order))
    h = 0.38
    fig, ax = plt.subplots(figsize=(13, 6.5), dpi=200)
    raw = ax.barh(y + h / 2, order["rmse_deg"], height=h - 0.03,
                  color=figstyle.OPENCAP, label="RMSE")
    adj = ax.barh(y - h / 2, order["rmse_offset_removed_deg"], height=h - 0.03,
                  color="#f9b996", label="RMSE without constant offset")
    for bars in (raw, adj):
        for b in bars:
            ax.text(b.get_width() + 0.15, b.get_y() + b.get_height() / 2,
                    f"{b.get_width():.1f}°", va="center", fontsize=14, color=figstyle.TEXT)
    ax.set_yticks(y, order.index)
    figstyle.style_axes(ax, "Error vs. Theia3D (degrees)", "", xstep=2)
    ax.tick_params(axis="y", length=0, labelsize=16)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(order["rmse_deg"].max(), 1) * 1.15)
    ax.axvline(CONCERN_DEG, color=figstyle.TEXT, lw=1.6, ls=(0, (5, 4)), zorder=5)
    ax.text(CONCERN_DEG + 0.1, 1.0, " 5°", transform=ax.get_xaxis_transform(),
            va="top", fontsize=figstyle.NOTE_PT, color=figstyle.TEXT)
    figstyle.header(ax, "OpenCap joint-angle error vs. Theia3D",
                    "Stairs + ramp, mean of left and right  ·  dashed: 5°, above which "
                    "error is “concerning” (McGinley 2009)")
    figstyle.save(fig, path)


def published_figure(per_joint, path):
    """Our sagittal RMSE (OpenCap vs. Theia3D) next to published errors vs. markers."""
    joints = list(SAGITTAL)
    series = [("Ours: OpenCap vs. Theia3D", [per_joint.loc[j, "rmse_deg"] for j in joints],
               dict(color=figstyle.OPENCAP))]
    for label, vals in PUBLISHED.items():
        col = figstyle.OPENCAP if "OpenCap" in label else figstyle.THEIA
        series.append((label, [vals[j] for j in joints],
                       dict(facecolor="white", edgecolor=col, hatch="///", lw=1.8)))
    x = np.arange(len(joints))
    w = 0.26
    fig, ax = plt.subplots(figsize=(13, 6.5), dpi=200)
    for k, (label, vals, style) in enumerate(series):
        bars = ax.bar(x + (k - 1) * w, vals, width=w - 0.03, label=label, **style)
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.2,
                    f"{b.get_height():.1f}°", ha="center", va="bottom", fontsize=14,
                    color=figstyle.TEXT)
    ax.axhline(CONCERN_DEG, color=figstyle.TEXT, lw=1.6, ls=(0, (5, 4)), zorder=0.5)
    ax.text(1.0, CONCERN_DEG, " 5°", transform=ax.get_yaxis_transform(), va="center",
            fontsize=figstyle.NOTE_PT, color=figstyle.TEXT)
    ax.set_xticks(x, joints)
    figstyle.style_axes(ax, "", "RMSE (degrees)", ystep=2)
    ax.tick_params(axis="x", length=0, labelsize=16)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(0, max(max(v) for _, v, _ in series) * 1.15)
    figstyle.header(ax, "How big is OpenCap’s error?",
                    "Sagittal joint angles  ·  hatched: published validation studies  ·  "
                    "dashed: 5° “concerning” threshold")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.012), ncol=3, frameon=False,
              fontsize=14, handlelength=1.6, columnspacing=1.4, borderaxespad=0)
    figstyle.save(fig, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=REPO / "data/processed/opencap_vs_theia")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    rows, sync_lines = [], []
    for trial, (th_path, oc_path) in TRIALS.items():
        theia, opencap = pd.read_csv(th_path), read_mot(oc_path)
        shift, r_sync = find_shift(theia, opencap)
        sync_lines.append(f"  {trial}: {th_path.name} vs {oc_path.name}, OpenCap t = 0 is "
                          f"Theia3D t = {shift:.3f} s (sync r = {r_sync:.3f})")
        for group, joints in (("lower_limb", LOWER_LIMB), ("other", OTHER_SIDED)):
            for label, th_c, oc_c, sign in joints:
                for side, (S, s) in SIDES.items():
                    t, th, oc, m = compare(theia, opencap, shift,
                                           th_c.format(S=S), oc_c.format(s=s), sign)
                    rows.append({"trial": trial, "group": group, "joint": label,
                                 "side": side, **m})
                    if label == "Hip flexion":
                        hip_figure(trial, side, t, th, oc, m,
                                   args.out / f"hip_flexion_{trial}_{side}.png")
        for label, th_c, oc_c, sign in OTHER_MIDLINE:
            *_, m = compare(theia, opencap, shift, th_c, oc_c, sign)
            rows.append({"trial": trial, "group": "other", "joint": label,
                         "side": "midline", **m})

    df = pd.DataFrame(rows)
    df.round(3).to_csv(args.out / "joint_errors.csv", index=False)

    metrics = ["rmse_deg", "offset_deg", "rmse_offset_removed_deg", "r"]
    lower = df[df.group == "lower_limb"]
    per_joint = lower.groupby("joint", sort=False)[metrics].mean()
    bar_figure(per_joint, args.out / "joint_rmse_bars.png")
    published_figure(per_joint, args.out / "vs_published.png")

    sag = lower[lower.joint.isin(SAGITTAL)]
    lines = [
        "OpenCap vs. Theia3D (baseline): joint-angle error",
        "Trials (60 Hz, synced on hip + knee flexion):", *sync_lines, "",
        "HEADLINE (lower limb: hip flex/add/rot, knee flex, ankle dorsiflexion; both sides, both trials)",
        f"  Mean RMSE, all lower-limb angles:   {lower.rmse_deg.mean():.1f} deg"
        f"   (offset removed: {lower.rmse_offset_removed_deg.mean():.1f} deg)",
        f"  Mean RMSE, sagittal (hip/knee/ankle): {sag.rmse_deg.mean():.1f} deg"
        f"   (offset removed: {sag.rmse_offset_removed_deg.mean():.1f} deg)",
        f"  Mean r, sagittal: {sag.r.mean():.2f}",
        "",
        "Per joint (mean of both sides and both trials):",
        f"  {'joint':<22}{'RMSE':>7}{'offset':>9}{'RMSE-off':>10}{'r':>7}",
    ]
    for j, m in per_joint.iterrows():
        lines.append(f"  {j:<22}{m.rmse_deg:>6.1f}°{m.offset_deg:>+8.1f}°"
                     f"{m.rmse_offset_removed_deg:>9.1f}°{m.r:>7.2f}")
    lines += ["", "Per trial and side (RMSE deg / r):"]
    for (trial, joint), g in lower.groupby(["trial", "joint"], sort=False):
        cells = "   ".join(f"{s}: {x.rmse_deg:5.1f} / {x.r:.2f}" for s, x in
                           zip(g.side, g.itertuples()))
        lines.append(f"  {trial:<7}{joint:<22}{cells}")
    other = df[df.group == "other"].groupby("joint", sort=False)[metrics].mean()
    lines += ["", "Other angles, NOT in the average (definitions differ between the models):",
              f"  {'joint':<28}{'RMSE':>7}{'offset':>9}{'r':>7}"]
    for j, m in other.iterrows():
        lines.append(f"  {j:<28}{m.rmse_deg:>6.1f}°{m.offset_deg:>+8.1f}°{m.r:>7.2f}")
    text = "\n".join(lines) + "\n"
    (args.out / "opencap_vs_theia_numbers.txt").write_text(text, encoding="utf-8")
    sys.stdout.buffer.write(text.encode("ascii", "replace"))


if __name__ == "__main__":
    main()
