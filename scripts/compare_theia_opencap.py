"""Compare OpenCap ankle angles against Theia3D (the baseline) for one trial.

The two files share no clock. Theia3D's CSV starts at its own t = 0, and
OpenCap's .mot starts at the first frame of its synced phone videos (the phones'
world-clock creation_time is only stored to the whole second, so it can't place
the trial either). Both are 60 Hz, so the only unknown is a time shift. It is
found by cross-correlating hip and knee flexion, which both systems track well
and define the same way. The ankles are left out of the sync so the signal
being compared isn't also used to line itself up.

After shifting, Theia3D is linearly resampled onto OpenCap's frame times and
the RMSE of (OpenCap - Theia3D) dorsiflexion is taken over the overlap.
Neither signal is filtered again: both are compared as exported.

Writes to the output folder:
  ankle_rmse.txt    sync offset and the RMSE for each ankle
  ankle_right.png   right ankle, Theia3D vs OpenCap
  ankle_left.png    left ankle, Theia3D vs OpenCap
  synced.csv        the aligned ankle angles behind the numbers

Usage (OpenSim venv or any Python with numpy/pandas/matplotlib):
  python scripts/compare_theia_opencap.py
  python scripts/compare_theia_opencap.py --theia X.csv --opencap Y.mot --out DIR
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle  # noqa: E402

REPO = Path(__file__).resolve().parents[1]

# Signals used to find the time shift: (Theia3D column, OpenCap column).
SYNC_PAIRS = [
    ("hip_R_flexion", "hip_flexion_r"),
    ("hip_L_flexion", "hip_flexion_l"),
    ("knee_R_flexion", "knee_angle_r"),
    ("knee_L_flexion", "knee_angle_l"),
]
# Signals compared. Both systems use + = dorsiflexion, in degrees.
ANKLES = {
    "right": ("ankle_R_dorsiflexion", "ankle_angle_r"),
    "left": ("ankle_L_dorsiflexion", "ankle_angle_l"),
}
MAX_SHIFT_S = 5.0  # search range for the shift, either direction

def read_mot(path):
    """Read an OpenSim .mot (header ends at the 'endheader' line)."""
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if line.strip().lower() == "endheader":
                break
    return pd.read_csv(path, sep=r"\s+", skiprows=n)


def mean_corr(theia, opencap, shift, pairs):
    """Mean Pearson r over pairs when OpenCap time t is Theia time t + shift."""
    t = opencap["time"].to_numpy() + shift
    rs = []
    for th_col, oc_col in pairs:
        x = np.interp(t, theia["time_s"], theia[th_col], left=np.nan, right=np.nan)
        y = opencap[oc_col].to_numpy()
        ok = ~np.isnan(x) & ~np.isnan(y)
        if ok.sum() < 0.5 * len(t):  # require at least half of OpenCap to overlap
            return np.nan
        rs.append(np.corrcoef(x[ok], y[ok])[0, 1])
    return float(np.mean(rs))


def find_shift(theia, opencap):
    """Coarse 10 ms search over +/-MAX_SHIFT_S, then refine to 1 ms."""
    def best(shifts):
        r = np.array([mean_corr(theia, opencap, s, SYNC_PAIRS) for s in shifts])
        i = int(np.nanargmax(r))
        return shifts[i], r[i]

    coarse, _ = best(np.arange(-MAX_SHIFT_S, MAX_SHIFT_S, 0.01))
    return best(np.arange(coarse - 0.02, coarse + 0.02, 0.001))


def plot_side(side, t, theia_deg, opencap_deg, rmse, path):
    """Both systems superimposed on one axis, sized to read on a slide."""
    figstyle.overlay(
        t, theia_deg, opencap_deg,
        names=["Theia3D (baseline)", "OpenCap"],
        colors=[figstyle.THEIA, figstyle.OPENCAP],
        title=f"{side.capitalize()} ankle angle: OpenCap vs. Theia3D",
        subtitle=f"Stair trial  ·  RMSE = {rmse:.1f}°",
        xlabel="Time (s)", ylabel="Ankle angle (degrees)", path=path,
        up="Dorsiflexion", down="Plantarflexion")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--theia", type=Path,
                    default=REPO / "data/raw/mocap_angles/stairs.csv")
    ap.add_argument("--opencap", type=Path,
                    default=REPO / "data/raw/opencap_2026-09-25/stair-test-1.mot")
    ap.add_argument("--out", type=Path,
                    default=REPO / "data/processed/theia_vs_opencap_stairs")
    args = ap.parse_args()

    theia = pd.read_csv(args.theia)
    opencap = read_mot(args.opencap)
    shift, r = find_shift(theia, opencap)

    # Theia3D resampled onto OpenCap's frames; keep only the overlap.
    t_theia = opencap["time"].to_numpy() + shift
    synced = pd.DataFrame({"time_theia_s": t_theia,
                           "time_opencap_s": opencap["time"].to_numpy()})
    for side, (th_col, oc_col) in ANKLES.items():
        synced[f"ankle_{side}_theia_deg"] = np.interp(
            t_theia, theia["time_s"], theia[th_col], left=np.nan, right=np.nan)
        synced[f"ankle_{side}_opencap_deg"] = opencap[oc_col].to_numpy()
    synced = synced.dropna().reset_index(drop=True)

    args.out.mkdir(parents=True, exist_ok=True)
    t = synced["time_theia_s"].to_numpy()
    results = {}
    for side in ANKLES:
        th = synced[f"ankle_{side}_theia_deg"].to_numpy()
        oc = synced[f"ankle_{side}_opencap_deg"].to_numpy()
        err = oc - th
        results[side] = (np.sqrt(np.mean(err ** 2)), err.mean())
        plot_side(side, t, th, oc, results[side][0], args.out / f"ankle_{side}.png")

    synced.round(4).to_csv(args.out / "synced.csv", index=False)

    lines = [
        "Ankle angle (dorsiflexion): OpenCap vs Theia3D baseline",
        f"Theia3D: {args.theia.name}",
        f"OpenCap: {args.opencap.name}",
        "",
        f"Sync: OpenCap t = 0 is Theia3D t = {shift:.3f} s "
        f"(hip + knee flexion cross-correlation, mean r = {r:.3f})",
        f"Compared: {len(synced)} frames at 60 Hz, "
        f"Theia3D t = {t[0]:.3f} to {t[-1]:.3f} s",
        "",
    ]
    for side, (rmse, bias) in results.items():
        lines.append(f"RMSE {side} ankle: {rmse:.2f} deg   "
                     f"(mean offset, OpenCap - Theia3D: {bias:+.2f} deg)")
    (args.out / "ankle_rmse.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nWrote {args.out}")


if __name__ == "__main__":
    main()
