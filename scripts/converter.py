"""Convert Bertec treadmill force data to OpenSim ground reaction force .mot files.

Two kinds of input:

1. The 2026-09-25 pickles (FIRE_0_8, FIRE_1_2; see "2026-09-25 pickles" below).
   Forces are already filtered N, moments raw volts, and the sync and plate
   geometry are hand-fitted constants for walking-08.

2. The 2026-10-30 session (see "2026-10-30 session" below): raw-volt CSVs from
   the lab recorder, XSENSOR pressure insoles on both feet, and an OpenCap
   session recorded at the same time. The time sync and plate geometry are
   found from the data, and the insole COP fills in where the plates can't be
   trusted (the left plate's Mx carries no COP information, and every plate's
   COP is noisy at light loads).

Usage:
    python scripts/converter.py              # both
    python scripts/converter.py legacy       # 2026-09-25 pickles only
    python scripts/converter.py 2026-10-30   # 2026-10-30 session only

Plate axes: the force signs match Bertec's native convention, where the data
is the load the foot puts on the plate, with +x = left, +y = forward
(walking direction), and +z = down. Evidence: early stance has +Fy (the foot
pushes the plate forward while braking), the right foot has -Fx (it pushes
the plate outward), and the COP from the moments moves toward -y during stance
as the belt carries the foot back. The 2026-10-30 CSVs follow the same
convention. COP and free torque are computed in these plate axes and converted
to OpenSim's axes at the end.
"""

import json
import math
import shutil
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd  # type: ignore[reportMissingModuleSource]
from scipy.signal import butter, sosfilt, sosfiltfilt  # type: ignore[reportMissingModuleSource]

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw" / "treadmill"
OUT_DIR = ROOT / "data" / "processed"

# Bertec ITC-11-20 calibration at ±5 V and unity gain: N per volt and N·m per volt.
FORCE_CAL = {"Fx": 500.0, "Fy": 500.0, "Fz": 1000.0}
MOMENT_CAL = {"Mx": 800.0, "My": 400.0, "Mz": 400}

# Amplifier gain. Unknown: ask Finn. With the moments filtered like the forces,
# gain 1 keeps the COP closest to the foot in walking-08 (about 1.4 cm RMS).
# The 2026-10-30 right plate agrees: its COP moves 0.73 m when the subject
# steps 0.75 m back in 4_point_ref, and it fits the insole COP with no scaling.
MOMENT_GAIN = 1

# Depth of the plate origin below the belt surface, in m. Unconfirmed.
PLATE_DZ = 0.0

# Below this vertical force (N) the foot counts as off the plate.
FZ_MIN = 45.0

FILTER_ORDER = 4
FILTER_CUTOFF_HZ = 6.0


# ---------------------------------------------------------------------------
# 2026-09-25 pickles
# ---------------------------------------------------------------------------

TRIALS = ["FIRE_0_8", "FIRE_1_2"]

# Seconds subtracted from rel_time to line the forces up with the OpenCap
# trial. FIRE_0_8 -> walking-08 is 18.2 s, from the iPhone video timestamp and
# the best COP-to-foot fit (10.85 lines up the contacts too, but it's about six
# strides off and fits half as well). FIRE_1_2 isn't synced to walking-12 yet.
TIME_OFFSET = {"FIRE_0_8": 18.2, "FIRE_1_2": 10.85}

# Time range (after the offset) to keep, matching the ID time range. OpenSim's
# player runs over the whole GRF file, so forces that run past the end of the
# motion drift out of step with it when playback loops. Widen this if the ID
# range grows; ID needs forces over its whole range.
TIME_WINDOW = {"FIRE_0_8": (0.5, 7.4)}

# Direction the belt carries the walker forward in the OpenCap ground frame,
# in degrees from +X toward +Z. From stance-foot velocity in walking-08.
BELT_ANGLE_DEG = 30.2

# (X, Z) position of each plate's origin in OpenSim ground, in m. Fitted so the
# COP stays on the foot in walking-08, so they depend on the gain, time offset,
# and belt angle above. Refit if those change.
PLATE_ORIGIN = {"L": (-0.542, -0.166), "R": (-1.084, 0.803)}

# Seconds to skip after the belt is switched on, while it spins up.
SKIP_START_S = 2.0

# The forces in the pickles were already low-passed with a one-pass (causal)
# 4th-order 6 Hz Butterworth (FILTER_ORDER, FILTER_CUTOFF_HZ above), but the
# moments weren't. The moments get the same filter so they stay in step with
# the forces. Otherwise COP = M / F spikes at heel strike and toe-off, where F
# is small and changing fast.

# The samples are irregular, so the filter runs on a uniform grid at this rate.
FILTER_GRID_HZ = 1000.0

# Even after the same filter, the moments trail the forces by about this much,
# so they're shifted earlier. Fitted on walking-08 (the best fits were 20–25 ms).
MOMENT_LEAD_S = 0.020

MOMENTS = [f"{m}_{side}" for m in ("Mx", "My", "Mz") for side in "LR"]


def filter_moments(df):
    """Low-pass the moment columns the way the forces already are, then line them up."""
    t = df["rel_time"].to_numpy()
    grid = np.arange(t[0], t[-1], 1 / FILTER_GRID_HZ)
    sos = butter(FILTER_ORDER, FILTER_CUTOFF_HZ, fs=FILTER_GRID_HZ, output="sos")

    df = df.copy()
    for col in MOMENTS:
        smooth = sosfilt(sos, np.interp(grid, t, df[col].to_numpy()))
        df[col] = np.interp(t + MOMENT_LEAD_S, grid, smooth)
    return df


def belt_on(df):
    """Keep only the rows where the belt is set to its walking speed."""
    walking = df[df["speed"] > df["speed"].max() - 0.01]
    start = walking["rel_time"].iloc[0]
    return walking[walking["rel_time"] > start + SKIP_START_S]


def cop_and_torque(fx, fy, fz, mx, my, mz):
    """Return COP (x, y) relative to the plate origin and free torque, all in plate axes.

    Solves M_origin = r_cop x F + Tz for r_cop and Tz, with the moments
    measured about a plate origin PLATE_DZ below the surface.
    """
    cx = (-my - PLATE_DZ * fx) / fz
    cy = (mx - PLATE_DZ * fy) / fz
    tz = mz - cx * fy + cy * fx
    return cx, cy, tz


# OpenSim axes: X = forward, Y = up, Z = right, before turning to the belt.


def rotate_to_belt(x, z, angle_deg=BELT_ANGLE_DEG):
    """Turn a horizontal (X, Z) vector so +X points along the belt."""
    a = math.radians(angle_deg)
    return x * math.cos(a) - z * math.sin(a), x * math.sin(a) + z * math.cos(a)


def force_to_opensim(fx, fy, fz):
    """Load on the plate (plate axes) to ground reaction force on the foot."""
    x, z = rotate_to_belt(-fy, fx)
    return x, fz, z


def point_to_opensim(cx, cy, side):
    """COP relative to the plate origin (plate axes) to a point in ground."""
    x, z = rotate_to_belt(cy, -cx)
    ox, oz = PLATE_ORIGIN[side]
    return x + ox, 0.0, z + oz


def torque_to_opensim(tz):
    """Free torque on the plate about down equals torque on the foot about up."""
    return 0.0, tz, 0.0


def foot_columns(row, side):
    """One foot in OpenSim axes: (force + COP, 6 values), (torque, 3 values).

    Off the plate, the force and torque are zero and the COP is NaN, to be
    filled in by hold_cop_off_plate.
    """
    fx = getattr(row, f"Fx_{side}")
    fy = getattr(row, f"Fy_{side}")
    fz = getattr(row, f"Fz_{side}")

    if fz < FZ_MIN:
        return [0.0] * 3 + [math.nan] * 3, [0.0] * 3

    mx = getattr(row, f"Mx_{side}") * MOMENT_CAL["Mx"] / MOMENT_GAIN
    my = getattr(row, f"My_{side}") * MOMENT_CAL["My"] / MOMENT_GAIN
    mz = getattr(row, f"Mz_{side}") * MOMENT_CAL["Mz"] / MOMENT_GAIN

    cx, cy, tz = cop_and_torque(fx, fy, fz, mx, my, mz)

    force = force_to_opensim(fx, fy, fz)
    point = point_to_opensim(cx, cy, side)
    torque = torque_to_opensim(tz)
    return [*force, *point], list(torque)


# Right foot has no prefix, left foot is "1_". Order: right force + COP,
# left force + COP, right torque, left torque.
PREFIXES = ("", "1_")


def column_names():
    names = ["time"]
    for prefix in PREFIXES:
        names += [f"{prefix}ground_force_v{a}" for a in "xyz"]
        names += [f"{prefix}ground_force_p{a}" for a in "xyz"]
    for prefix in PREFIXES:
        names += [f"{prefix}ground_torque_{a}" for a in "xyz"]
    return names


def hold_cop_off_plate(out):
    """Fill the COP of a foot that's off the plate with its last COP on it.

    The force is zero then, so the point doesn't matter to ID, but OpenSim
    still draws it, at the ground origin if it's left at 0. Before a foot's
    first contact, its first COP is used instead.
    """
    cols = [f"{prefix}ground_force_p{a}" for prefix in PREFIXES for a in "xyz"]
    out[cols] = out[cols].ffill().bfill()
    return out


def trim(out, start, end):
    """Cut the rows to [start, end], adding rows interpolated at exactly both ends."""
    t = out["time"].to_numpy()
    ends = pd.DataFrame({col: np.interp([start, end], t, out[col]) for col in out.columns})
    inside = out[(out["time"] > start) & (out["time"] < end)]
    return pd.concat([ends.iloc[:1], inside, ends.iloc[1:]], ignore_index=True)


def write_mot(out, out_path):
    """Write a GRF table (columns from column_names()) as an OpenSim .mot file."""
    with open(out_path, "w", newline="\n") as f:
        f.write(f"{out_path.name}\n")
        f.write("version=1\n")
        f.write(f"nRows={len(out)}\n")
        f.write(f"nColumns={len(out.columns)}\n")
        f.write("inDegrees=yes\n")
        f.write("endheader\n")
        f.write("\t".join(out.columns) + "\n")

        for values in out.itertuples(index=False):
            f.write("\t".join(f"{v:.6f}" for v in values) + "\n")


def convert(trial):
    df = filter_moments(pd.read_pickle(RAW_DIR / f"{trial}_processed.pkl"))
    walking = belt_on(df)
    names = column_names()
    out_path = OUT_DIR / f"{trial}_grf.mot"

    rows = []
    for row in walking.itertuples(index=False):
        r_force_cop, r_torque = foot_columns(row, "R")
        l_force_cop, l_torque = foot_columns(row, "L")
        time = row.rel_time - TIME_OFFSET[trial]
        rows.append([time, *r_force_cop, *l_force_cop, *r_torque, *l_torque])
    out = hold_cop_off_plate(pd.DataFrame(rows, columns=names))
    if trial in TIME_WINDOW:
        out = trim(out, *TIME_WINDOW[trial])

    write_mot(out, out_path)
    t0, t1 = out["time"].iloc[[0, -1]]
    print(
        f"{trial}: {len(out)} rows, {t0:.2f}-{t1:.2f} s -> {out_path.relative_to(ROOT)}"
    )


def convert_legacy():
    for old in OUT_DIR.glob("*_grf.mot"):
        old.unlink()
        print(f"Removed {old.relative_to(ROOT)}")

    for trial in TRIALS:
        convert(trial)


# ---------------------------------------------------------------------------
# 2026-10-30 session
# ---------------------------------------------------------------------------
#
# Pipeline, per OpenCap trial:
#   1. Treadmill CSV: volts -> N and N·m, timestamps rebuilt from the sample
#      count, zero-lag 6 Hz filter on forces and moments alike.
#   2. Insoles: each foot's COP (row/col on the 31 x 11 sensel grid) placed in
#      OpenCap ground with that foot's heel, toe and 5th-metatarsal markers.
#   3. Sync: the video creation times put OpenCap's t = 0 within a few seconds
#      of a known treadmill time. The exact offset is where the plate COP best
#      matches the insole COP (fitted with a free rotation and translation).
#   4. Plate geometry, shared by all trials of the session: the belt angle and
#      right plate origin from the same COP fit; each plate's origin also from
#      making its free torque small (the left plate's only usable estimate).
#   5. Per foot: force from its plate (split by insole load when both feet are
#      on one plate), COP from the plate where it's trustworthy and from the
#      insole where it isn't, free torque from the plate.

SESSION = "2026-10-30"
SESSION_TREADMILL = RAW_DIR / SESSION
SESSION_OPENCAP = ROOT / "data" / "raw" / "opencap" / SESSION
SESSION_OUT = OUT_DIR / SESSION

# OpenCap trial -> treadmill trial recorded at the same time (matched by clock
# time). Treadmill trial_02 (standing, 19:51:00 UTC) has no OpenCap recording,
# and OpenCap "neutral" (the scaling pose, 19:37:58 UTC) has no treadmill trial.
SESSION_PAIRS = {
    "walking": "2026-10-30_trial_01",
    "walking_stomp": "2026-10-30_trial_03",
    "4_point_ref": "2026-10-30_trial_04",
}

# creation_time of each phone's raw .mov (ffprobe), in whole seconds, UTC:
# (Cam0, Cam1). The videos aren't copied into the repo. OpenCap's t = 0 fell
# between 0.2 s before and 0.8 s after the later camera's stamp in all three
# trials, so the sync search below spans that and more.
VIDEO_CREATED = {
    "walking": ("2026-10-30T19:49:35Z", "2026-10-30T19:49:34Z"),
    "walking_stomp": ("2026-10-30T19:51:51Z", "2026-10-30T19:51:50Z"),
    "4_point_ref": ("2026-10-30T19:52:52Z", "2026-10-30T19:52:51Z"),
}

# Which COP axes each plate measures correctly ("ap" = fore-aft, from Mx;
# "ml" = side to side, from My). The left plate's Mx is 0.35*Fz + 0.66*Fy
# (volts) in all four trials with R^2 >= 0.997: it doesn't change when the
# subject stands 0.85 m further forward (4_point_ref), its per-step mean doesn't
# follow the subject's drift on the belt, and regressing it on the insole COP
# gives a coefficient of about 0 (the right plate gives 0.8-1.0). So the left
# foot's fore-aft COP comes from its insole. Ask Finn about the left Mx channel.
PLATE_COP_VALID = {"L": {"ap": False, "ml": True}, "R": {"ap": True, "ml": True}}

# Plate COP is used alone above this vertical force (N). Between FZ_MIN and
# this, it's blended linearly with the insole COP, because COP = M / F gets
# noisy as F gets small (heel strike, toe-off).
FZ_FULL = 200.0

# Insole load (N) below which the foot counts as unloaded when deciding which
# plate it stands on, and below which its COP columns are ignored (they hold
# stale values when nothing is pressing).
INSOLE_MIN_N = 50.0
INSOLE_COP_MIN_N = 5.0
LBF_TO_N = 4.448222

# XSENSOR insole geometry. 235 sensels and 150.4 cm^2 total, so 0.64 cm^2 each:
# an 8 mm grid of 31 rows x 11 columns. Row 1 is at the toes (the COP runs
# from row ~24 at heel strike to ~6 at toe-off) and column 1 is medial on both
# insoles (the big-toe pressure is at columns 2-3, the lateral midfoot band at
# 8-11). The foot axis runs from the heel pressure center to the second toe.
INSOLE_PITCH_M = 0.008
INSOLE_ROWS = 31
INSOLE_HEEL_CELL = (27.5, 8.0)  # (row, col)
INSOLE_TOE_CELL = (2.0, 4.0)  # (row, col)

# OpenCap markers that define each foot. The posterior-heel marker (calc) is
# taken to sit above the insole's back edge.
FOOT_MARKERS = {
    "L": ("L_calc_study", "L_toe_study", "L_5meta_study"),
    "R": ("r_calc_study", "r_toe_study", "r_5meta_study"),
}

# Sync search, relative to the later camera's creation second.
SYNC_WINDOW_S = (-1.5, 2.5)
SYNC_STEP_S = 0.01
SYNC_FINE_STEP_S = 0.002
# Plate samples used to score the sync and fit the geometry need at least this
# much vertical force (N), so the plate COP is trustworthy.
SYNC_FZ_MIN = 200.0
# Steady walking repeats every stride, so offsets a stride apart score almost
# the same. Minima within this ratio of the best (and at least
# SYNC_MIN_SEPARATION_S apart) are treated as candidates and separated by how
# well the per-step mean fore-aft COP matches (the subject's slow drift along
# the belt doesn't repeat). In walking_stomp, where the stomp fixes the answer,
# this test picks it too (1.1 cm vs 5.6 cm one stride off). The side-to-side
# per-step means are left out on purpose: they match best one stride off in
# both walking trials, including the one where the stomp rules that out.
SYNC_AMBIGUOUS_RATIO = 1.15
SYNC_MIN_SEPARATION_S = 0.3


def utc_seconds(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def uniform_times(t_world, name):
    """Rebuild the GRF timestamps from the sample count.

    Rows arrive in pairs with repeated stamps, so per-row times are off a
    steady clock by 5-7 ms RMS (up to 96 ms). The samples themselves are a
    steady 200 Hz with none dropped, so a straight-line fit of time against
    sample number is accurate to about 1 ms.
    """
    i = np.arange(len(t_world))
    slope, intercept = np.polyfit(i, t_world, 1)
    t = intercept + slope * i
    drift = pd.Series(t_world - t).rolling(200, center=True, min_periods=1).median()
    if drift.abs().max() > 0.010:
        print(f"  WARNING {name}: GRF timestamps step by {drift.abs().max()*1e3:.0f} ms; samples may be missing")
    return t


def load_session_grf(trial_dir):
    """Treadmill forces (N) and moments (N·m) on a uniform clock, zero-lag low-passed."""
    raw = pd.read_csv(trial_dir / "treadmill_grf.csv")
    t = uniform_times(raw["t_world"].to_numpy(), trial_dir.name)
    sos = butter(FILTER_ORDER, FILTER_CUTOFF_HZ, fs=1 / np.median(np.diff(t)), output="sos")
    cal = {**FORCE_CAL, **{k: v / MOMENT_GAIN for k, v in MOMENT_CAL.items()}}
    grf = {"t": t}
    for side in "LR":
        for q, scale in cal.items():
            grf[f"{q}_{side}"] = sosfiltfilt(sos, raw[f"{side}_{q}"].to_numpy() * scale)
    return pd.DataFrame(grf)


def load_insoles(trial_dir):
    """Per foot: world time, load (N), and COP row/col on the sensel grid."""
    insoles = {}
    for side, name in (("L", "left"), ("R", "right")):
        f = pd.read_csv(trial_dir / f"xsensor_{name}_features.csv")
        insoles[side] = pd.DataFrame(
            {"t": f["t_world"], "load": f["load"] * LBF_TO_N, "row": f["cop_row"], "col": f["cop_col"]}
        )
    return insoles


def read_trc(path):
    """OpenCap .trc -> (time, {marker: (n, 3) array in m})."""
    lines = Path(path).read_text().splitlines()
    names = [n for n in lines[3].split("\t")[2:] if n]
    rows = [[float(v) if v.strip() else np.nan for v in line.split("\t")] for line in lines[5:] if line.strip()]
    data = np.array(rows)
    return data[:, 1], {n: data[:, 2 + 3 * i : 5 + 3 * i] for i, n in enumerate(names)}


def read_mot_time(path):
    lines = Path(path).read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "endheader") + 1
    return pd.read_csv(path, sep="\t", skiprows=start)["time"].to_numpy()


def insole_foot_coords(row, col):
    """Sensel (row, col) -> (forward of the heel pressure center along the foot axis, lateral of the axis), m."""

    def cell(r, c):
        return np.array([(INSOLE_ROWS + 0.5 - r) * INSOLE_PITCH_M, (c - 0.5) * INSOLE_PITCH_M])

    heel, toe = cell(*INSOLE_HEEL_CELL), cell(*INSOLE_TOE_CELL)
    axis = (toe - heel) / np.linalg.norm(toe - heel)
    lateral = np.array([-axis[1], axis[0]])
    if lateral[1] < 0:  # columns grow toward lateral
        lateral = -lateral
    a = (INSOLE_ROWS + 0.5 - row) * INSOLE_PITCH_M - heel[0]
    b = (col - 0.5) * INSOLE_PITCH_M - heel[1]
    return a * axis[0] + b * axis[1], a * lateral[0] + b * lateral[1]


def foot_frames(markers, side):
    """Heel pressure center, unit forward axis, and unit lateral axis of a foot, (n, 3) each."""
    calc, toe, meta5 = (markers[m] for m in FOOT_MARKERS[side])
    fwd = toe - calc
    fwd /= np.linalg.norm(fwd, axis=1, keepdims=True)
    lat = meta5 - calc
    lat -= np.sum(lat * fwd, axis=1, keepdims=True) * fwd
    lat /= np.linalg.norm(lat, axis=1, keepdims=True)
    heel_offset = (INSOLE_ROWS + 0.5 - INSOLE_HEEL_CELL[0]) * INSOLE_PITCH_M
    return {"heel": calc + heel_offset * fwd, "fwd": fwd, "lat": lat}


def interp_frames(frames, t_frames, t):
    """Foot frames at other times (axes renormalized)."""
    out = {}
    for key, v in frames.items():
        w = np.column_stack([np.interp(t, t_frames, v[:, k]) for k in range(3)])
        if key != "heel":
            w /= np.linalg.norm(w, axis=1, keepdims=True)
        out[key] = w
    return out


def insole_cop_ground(frames, insole, t_world):
    """Insole COP in OpenCap ground (X, Z), and insole load (N), at the frames' times.

    The COP is NaN where the foot is unloaded.
    """
    row = np.interp(t_world, insole["t"], insole["row"])
    col = np.interp(t_world, insole["t"], insole["col"])
    load = np.interp(t_world, insole["t"], insole["load"])
    a, b = insole_foot_coords(row, col)
    p = frames["heel"] + a[:, None] * frames["fwd"] + b[:, None] * frames["lat"]
    cop = p[:, [0, 2]]
    cop[load < INSOLE_COP_MIN_N] = np.nan
    return cop, load


def foot_center_ground(frames):
    """A point under the middle of the foot, (X, Z): where an unloaded foot's COP is drawn."""
    mid = 0.5 * np.subtract(INSOLE_TOE_CELL, INSOLE_HEEL_CELL)[0]  # rows, negative = toward the toes
    a, b = insole_foot_coords(INSOLE_HEEL_CELL[0] + mid, 0.5 * (INSOLE_HEEL_CELL[1] + INSOLE_TOE_CELL[1]))
    p = frames["heel"] + a * frames["fwd"] + b * frames["lat"]
    return p[:, [0, 2]]


def feet_on_plates(fz, load):
    """Share of each plate's force carried by each foot: w[plate][foot], arrays.

    A foot is on its own plate unless that plate is unloaded while the foot's
    insole is loaded and the other plate is loaded (a crossover step, or both
    feet on one plate as in 4_point_ref). A plate's force is split between the
    feet on it by insole load. If no loaded foot is on a loaded plate (insole
    timing at contact edges), the plate's own foot gets all of it.
    """
    other = {"L": "R", "R": "L"}
    loaded = {f: load[f] > INSOLE_MIN_N for f in "LR"}
    on = {}
    for f in "LR":
        crossed = loaded[f] & (fz[f] < FZ_MIN) & (fz[other[f]] >= FZ_MIN)
        on[f] = np.where(crossed, other[f], f)
    w = {}
    for p in "LR":
        share = {f: np.where((on[f] == p) & loaded[f], load[f], 0.0) for f in "LR"}
        total = share["L"] + share["R"]
        w[p] = {f: np.where(total > 0, share[f] / np.where(total > 0, total, 1), float(f == p)) for f in "LR"}
    return w


def plate_cop_axes(grf_at, p):
    """Plate COP as (forward, right) in plate-aligned axes, m, relative to the plate origin. NaN when unloaded."""
    fz = grf_at[f"Fz_{p}"]
    cx, cy, _ = cop_and_torque(
        grf_at[f"Fx_{p}"], grf_at[f"Fy_{p}"], np.where(fz > FZ_MIN, fz, np.nan),
        grf_at[f"Mx_{p}"], grf_at[f"My_{p}"], grf_at[f"Mz_{p}"],
    )
    return np.column_stack([cy, -cx])


def rot(angle_deg):
    a = math.radians(angle_deg)
    return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])


def fit_rigid(src, dst, groups):
    """Least-squares dst ~ R @ src + origin[group]: one rotation, a translation per group.

    Returns (angle in degrees, {group: origin}, residual distances).
    """
    centered_src, centered_dst, means = [], [], {}
    for g in np.unique(groups):
        k = groups == g
        means[g] = (src[k].mean(0), dst[k].mean(0))
        centered_src.append(src[k] - means[g][0])
        centered_dst.append(dst[k] - means[g][1])
    a, b = np.vstack(centered_src), np.vstack(centered_dst)
    u, _, vt = np.linalg.svd(a.T @ b)
    r = (u @ vt).T
    if np.linalg.det(r) < 0:
        vt[-1] *= -1
        r = (u @ vt).T
    origins = {g: dm - r @ sm for g, (sm, dm) in means.items()}
    res = np.empty(len(src))
    for g in origins:
        k = groups == g
        res[k] = np.linalg.norm(src[k] @ r.T + origins[g] - dst[k], axis=1)
    return math.degrees(math.atan2(r[1, 0], r[0, 0])), origins, res


class SessionTrial:
    """One OpenCap trial with its treadmill and insole data."""

    def __init__(self, name, treadmill_dir):
        self.name = name
        self.treadmill_dir = treadmill_dir
        self.grf = load_session_grf(treadmill_dir)
        self.insoles = load_insoles(treadmill_dir)
        self.t_rel0 = pd.read_csv(treadmill_dir / "treadmill_grf.csv", nrows=1).eval("t_world - t_rel")[0]
        self.t_oc, self.markers = read_trc(SESSION_OPENCAP / "MarkerData" / f"{name}.trc")
        self.t_end = read_mot_time(SESSION_OPENCAP / "OpenSimData" / "Kinematics" / f"{name}.mot")[-1]
        self.frames = {s: foot_frames(self.markers, s) for s in "LR"}
        self.created = [utc_seconds(s) for s in VIDEO_CREATED[name]]
        self.t0 = None  # world time of OpenCap t = 0

    def grf_at(self, t_world):
        return {c: np.interp(t_world, self.grf["t"], self.grf[c]) for c in self.grf.columns if c != "t"}

    def matched_cop(self, t0):
        """Plate COP (plate-aligned axes) paired with the insole-predicted COP (ground), at OpenCap frame times.

        Only samples where the plate is firmly loaded, measures both COP axes,
        and every foot on it has a defined insole COP. When both feet are on
        the plate, the prediction is their load-weighted mean. Returns (src,
        dst, plate labels, stance ids).
        """
        t_world = self.t_oc + t0
        g = self.grf_at(t_world)
        cop, load = {}, {}
        for f in "LR":
            cop[f], load[f] = insole_cop_ground(self.frames[f], self.insoles[f], t_world)
        w = feet_on_plates({p: g[f"Fz_{p}"] for p in "LR"}, load)
        src, dst, labels, stance = [], [], [], []
        for p in (p for p in "LR" if all(PLATE_COP_VALID[p].values())):
            pred = sum(np.nan_to_num(cop[f]) * w[p][f][:, None] for f in "LR")
            defined = np.ones(len(t_world), bool)
            for f in "LR":
                defined &= ~((w[p][f] > 0) & np.isnan(cop[f]).any(1))
            ok = (g[f"Fz_{p}"] > SYNC_FZ_MIN) & defined
            ids = np.cumsum(np.r_[True, np.diff(ok.astype(int)) != 0])
            src.append(plate_cop_axes(g, p)[ok])
            dst.append(pred[ok])
            labels += [p] * ok.sum()
            stance.append(ids[ok] + (0 if p == "L" else 100000))
        return np.vstack(src), np.vstack(dst), np.array(labels), np.concatenate(stance)

    def sync_score(self, t0):
        """RMS distance between plate and insole COP after the best rigid fit, m; and per-step fore-aft drift mismatch, m."""
        src, dst, labels, stance = self.matched_cop(t0)
        if len(src) < 50:
            return np.inf, np.inf
        angle, origins, _ = fit_rigid(src, dst, labels)
        diff = np.empty_like(src)
        for p, o in origins.items():
            k = labels == p
            diff[k] = src[k] @ rot(angle).T + o - dst[k]
        rms = float(np.sqrt(np.mean(np.sum(diff**2, axis=1))))
        fore_aft = diff @ rot(angle)[:, 0]
        step_means = np.array([fore_aft[stance == s].mean() for s in np.unique(stance) if np.sum(stance == s) >= 10])
        drift = float(np.sqrt(np.mean(step_means**2))) if len(step_means) >= 4 else np.inf
        return rms, drift

    def sync(self):
        """Find the world time of OpenCap t = 0."""
        later = max(self.created)
        offsets = np.arange(*SYNC_WINDOW_S, SYNC_STEP_S)
        rms = np.array([self.sync_score(later + d)[0] for d in offsets])
        minima = [i for i in range(1, len(rms) - 1) if rms[i] <= rms[i - 1] and rms[i] <= rms[i + 1] and np.isfinite(rms[i])]
        minima.sort(key=lambda i: rms[i])
        distinct = []
        for i in minima:  # best minimum of each dip
            if all(abs(offsets[i] - offsets[j]) >= SYNC_MIN_SEPARATION_S for j in distinct):
                distinct.append(i)
        best = rms[distinct[0]]
        candidates = [i for i in distinct if rms[i] <= best * SYNC_AMBIGUOUS_RATIO]
        drifts = {i: self.sync_score(later + offsets[i])[1] for i in candidates}
        pick = min(candidates, key=lambda i: drifts[i]) if len(candidates) > 1 else distinct[0]
        fine = np.arange(offsets[pick] - 0.02, offsets[pick] + 0.02 + 1e-9, SYNC_FINE_STEP_S)
        fine_rms = [self.sync_score(later + d)[0] for d in fine]
        self.t0 = later + fine[int(np.argmin(fine_rms))]
        self.sync_report = {
            "opencap_t0_world": self.t0,
            "opencap_t0_treadmill_t_rel": self.t0 - self.t_rel0,
            "after_later_video_stamp_s": self.t0 - later,
            "cop_fit_rms_m": float(min(fine_rms)),
            "candidates": [
                {"after_later_video_stamp_s": float(offsets[i]), "cop_fit_rms_m": float(rms[i]),
                 "step_drift_mismatch_m": float(drifts[i])}
                for i in candidates
            ],
        }
        return self.sync_report


def fit_session_geometry(trials):
    """Belt angle and plate origins shared by all trials, from the synced COP pairs and the free torque.

    The angle and the origin of each plate that measures both COP axes come
    from the rigid COP fit. Every plate's origin is also found by choosing the
    point that makes its free torque smallest, Tz = Mz - (cx*Fy - cy*Fx) with
    the insole COP as (cx, cy). That's the only estimate for the left plate.
    """
    src, dst, labels = [], [], []
    for tr in trials:
        s, d, lab, _ = tr.matched_cop(tr.t0)
        src.append(s)
        dst.append(d)
        labels.append(lab)
    angle, origins, res = fit_rigid(np.vstack(src), np.vstack(dst), np.concatenate(labels))
    report = {"belt_angle_deg": angle, "cop_fit_rms_m": float(np.sqrt(np.mean(res**2))), "origins": {}}

    rinv = rot(angle).T
    for p in "LR":
        rows_a, rows_b = [], []
        for tr in trials:
            t_world = tr.t_oc + tr.t0
            g = tr.grf_at(t_world)
            cop, load = {}, {}
            for f in "LR":
                cop[f], load[f] = insole_cop_ground(tr.frames[f], tr.insoles[f], t_world)
            w = feet_on_plates({q: g[f"Fz_{q}"] for q in "LR"}, load)
            for f in "LR":  # samples with this foot alone on plate p
                ok = (g[f"Fz_{p}"] > SYNC_FZ_MIN) & (w[p][f] > 0.99) & ~np.isnan(cop[f]).any(1)
                fwd_right = cop[f][ok] @ rinv.T  # ground -> plate-aligned axes, before the origin
                cy, cx = fwd_right[:, 0], -fwd_right[:, 1]
                fx, fy, mz = g[f"Fx_{p}"][ok], g[f"Fy_{p}"][ok], g[f"Mz_{p}"][ok]
                # Tz = Mz - ((cx - ox)*Fy - (cy - oy)*Fx), with (ox, oy) the plate origin in the same axes
                rows_a.append(np.column_stack([-fy, fx]))
                rows_b.append(mz - cx * fy + cy * fx)
        a, b = np.vstack(rows_a), np.concatenate(rows_b)
        (ox, oy), *_ = np.linalg.lstsq(a, b, rcond=None)
        tz = b - a @ np.array([ox, oy])
        origin_torque = rot(angle) @ np.array([oy, -ox])  # plate-aligned (fwd, right) -> ground (X, Z)
        entry = {"from_free_torque": origin_torque.tolist(), "free_torque_sd_Nm": float(tz.std())}
        if p in origins:
            entry["from_cop_fit"] = origins[p].tolist()
        entry["used"] = entry.get("from_cop_fit", entry["from_free_torque"])
        report["origins"][p] = entry
    return report


def session_foot_table(tr, geometry):
    """GRF table (column_names()) for one trial on the treadmill's 200 Hz clock, OpenCap time."""
    angle = geometry["belt_angle_deg"]
    r, rinv = rot(angle), rot(angle).T
    origin = {p: np.array(geometry["origins"][p]["used"]) for p in "LR"}

    keep = (tr.grf["t"] - tr.t0 > -0.05) & (tr.grf["t"] - tr.t0 < tr.t_end + 0.05)
    t_world = tr.grf["t"][keep].to_numpy()
    g = {c: tr.grf[c][keep].to_numpy() for c in tr.grf.columns if c != "t"}
    frames = {f: interp_frames(tr.frames[f], tr.t_oc, t_world - tr.t0) for f in "LR"}
    cop_ins, load = {}, {}
    for f in "LR":
        cop_ins[f], load[f] = insole_cop_ground(frames[f], tr.insoles[f], t_world)
    w = feet_on_plates({p: g[f"Fz_{p}"] for p in "LR"}, load)
    n = len(t_world)

    # Per plate: its force in ground, its COP per foot (fused), and its free torque.
    force = {f: np.zeros((n, 3)) for f in "LR"}
    torque = {f: np.zeros(n) for f in "LR"}
    cop = {f: np.full((n, 2), np.nan) for f in "LR"}
    stats = {"crossover_s": 0.0}
    for p in "LR":
        fz = g[f"Fz_{p}"]
        on = fz > FZ_MIN
        plate_fr = plate_cop_axes(g, p)  # (fwd, right) from the moments, relative to the origin
        blend = np.clip((fz - FZ_MIN) / (FZ_FULL - FZ_MIN), 0, 1)
        fx, fy = rotate_to_belt(-g[f"Fy_{p}"], g[f"Fx_{p}"], angle)
        plate_force = np.column_stack([fx, fz, fy]) * on[:, None]
        combined = np.zeros((n, 2))  # force-weighted COP of the feet on this plate, plate-aligned axes
        for f in "LR":
            share = w[p][f] * on
            # Everything in this plate's (fwd, right) axes, relative to its origin.
            ins_fr = (cop_ins[f] - origin[p]) @ rinv.T
            center_fr = (foot_center_ground(frames[f]) - origin[p]) @ rinv.T
            alone = w[p][f] > 0.99
            fused = np.where(np.isnan(ins_fr), center_fr, ins_fr)
            for k, axis in enumerate(("ap", "ml")):
                if PLATE_COP_VALID[p][axis]:
                    # Plate alone above FZ_FULL, blended with the insole below it,
                    # insole only when the plate is shared by both feet.
                    plate_k = np.where(np.isnan(plate_fr[:, k]), fused[:, k], plate_fr[:, k])
                    plate_k = np.where(np.isnan(ins_fr[:, k]), plate_k, blend * plate_k + (1 - blend) * ins_fr[:, k])
                    fused[:, k] = np.where(alone, plate_k, fused[:, k])
            combined += fused * w[p][f][:, None]
            ground = fused @ r.T + origin[p]
            use = share > 0
            cop[f][use] = ground[use]
            force[f] += plate_force * share[:, None]
            if f != p:
                stats["crossover_s"] += float(np.sum(use & (share > 0.01)) / 200.0)
        cy, cx = combined[:, 0], -combined[:, 1]
        tz = g[f"Mz_{p}"] - (cx * g[f"Fy_{p}"] - cy * g[f"Fx_{p}"])
        for f in "LR":
            torque[f] += tz * w[p][f] * on

    out = {"time": t_world - tr.t0}
    for f, prefix in (("R", ""), ("L", "1_")):
        unloaded = np.isnan(cop[f]).any(1)
        cop[f][unloaded] = foot_center_ground(frames[f])[unloaded]
        out[f"{prefix}ground_force_vx"] = force[f][:, 0]
        out[f"{prefix}ground_force_vy"] = force[f][:, 1]
        out[f"{prefix}ground_force_vz"] = force[f][:, 2]
        out[f"{prefix}ground_force_px"] = cop[f][:, 0]
        out[f"{prefix}ground_force_py"] = 0.0
        out[f"{prefix}ground_force_pz"] = cop[f][:, 1]
    for f, prefix in (("R", ""), ("L", "1_")):
        out[f"{prefix}ground_torque_x"] = 0.0
        out[f"{prefix}ground_torque_y"] = torque[f]
        out[f"{prefix}ground_torque_z"] = 0.0
    table = pd.DataFrame(out)[column_names()]
    # The treadmill recording can stop before the video does (4_point_ref).
    start, end = max(0.0, table["time"].iloc[0]), min(tr.t_end, table["time"].iloc[-1])
    return trim(table, start, end), stats


EXTERNAL_LOADS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<OpenSimDocument Version="40000">
\t<ExternalLoads name="{name}">
\t\t<objects>
\t\t\t<ExternalForce name="right">
\t\t\t\t<applied_to_body>calcn_r</applied_to_body>
\t\t\t\t<force_expressed_in_body>ground</force_expressed_in_body>
\t\t\t\t<point_expressed_in_body>ground</point_expressed_in_body>
\t\t\t\t<force_identifier>ground_force_v</force_identifier>
\t\t\t\t<point_identifier>ground_force_p</point_identifier>
\t\t\t\t<torque_identifier>ground_torque_</torque_identifier>
\t\t\t</ExternalForce>
\t\t\t<ExternalForce name="left">
\t\t\t\t<applied_to_body>calcn_l</applied_to_body>
\t\t\t\t<force_expressed_in_body>ground</force_expressed_in_body>
\t\t\t\t<point_expressed_in_body>ground</point_expressed_in_body>
\t\t\t\t<force_identifier>1_ground_force_v</force_identifier>
\t\t\t\t<point_identifier>1_ground_force_p</point_identifier>
\t\t\t\t<torque_identifier>1_ground_torque_</torque_identifier>
\t\t\t</ExternalForce>
\t\t</objects>
\t\t<groups/>
\t\t<datafile>{datafile}</datafile>
\t</ExternalLoads>
</OpenSimDocument>
"""


# Inverse dynamics setup, loadable in the GUI (Tools > Inverse Dynamics > Load)
# or runnable with `opensim-cmd run-tool`. The GUI finds bare file names next
# to the setup file but not relative paths with folders in them (it shows the
# motion file in red), so the OpenCap kinematics are copied next to the setup.
# The GUI ignores model_file and uses the open model; opensim-cmd uses it.
ID_SETUP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<OpenSimDocument Version="40000">
\t<InverseDynamicsTool name="{name}">
\t\t<results_directory>id_results</results_directory>
\t\t<model_file>{model}</model_file>
\t\t<time_range>{t0:.4f} {t1:.4f}</time_range>
\t\t<forces_to_exclude>Muscles</forces_to_exclude>
\t\t<external_loads_file>{loads}</external_loads_file>
\t\t<coordinates_file>{coords}</coordinates_file>
\t\t<lowpass_cutoff_frequency_for_coordinates>{cutoff}</lowpass_cutoff_frequency_for_coordinates>
\t\t<output_gen_force_file>{name}_id.sto</output_gen_force_file>
\t</InverseDynamicsTool>
</OpenSimDocument>
"""


def write_id_setup(tr, table, loads_path):
    model = SESSION_OPENCAP / "OpenSimData" / "Model" / "LaiUhlrich2022_scaled.osim"
    up = "../" * len(SESSION_OUT.relative_to(ROOT).parts)
    coords = SESSION_OUT / f"{tr.name}_kinematics.mot"
    shutil.copyfile(SESSION_OPENCAP / "OpenSimData" / "Kinematics" / f"{tr.name}.mot", coords)
    path = SESSION_OUT / f"{tr.name}_Setup_InverseDynamics.xml"
    path.write_text(
        ID_SETUP_XML.format(
            name=tr.name,
            model=up + model.relative_to(ROOT).as_posix(),
            coords=coords.name,
            loads=loads_path.name,
            t0=table["time"].iloc[0],
            t1=table["time"].iloc[-1],
            cutoff=FILTER_CUTOFF_HZ,
        ),
        newline="\n",
    )


def convert_session():
    SESSION_OUT.mkdir(parents=True, exist_ok=True)
    for pattern in ("*_grf.mot", "*_grf.xml", "*_Setup_InverseDynamics.xml", "*_kinematics.mot"):
        for old in SESSION_OUT.glob(pattern):
            old.unlink()

    trials = [SessionTrial(name, SESSION_TREADMILL / tdir) for name, tdir in SESSION_PAIRS.items()]
    report = {"session": SESSION, "trials": {}}
    for tr in trials:
        s = tr.sync()
        report["trials"][tr.name] = {"treadmill_trial": tr.treadmill_dir.name, "sync": s}
        alt = ", ".join(
            f"{c['after_later_video_stamp_s']:+.2f} s ({c['cop_fit_rms_m']*100:.1f} cm, drift {c['step_drift_mismatch_m']*100:.1f} cm)"
            for c in s["candidates"]
        )
        print(
            f"{tr.name}: OpenCap t=0 at treadmill t_rel {s['opencap_t0_treadmill_t_rel']:.3f} s "
            f"({s['after_later_video_stamp_s']:+.3f} s after the later video stamp), COP fit {s['cop_fit_rms_m']*100:.1f} cm"
            + (f"; candidates {alt}" if len(s["candidates"]) > 1 else "")
        )

    geometry = fit_session_geometry(trials)
    report["geometry"] = geometry
    print(f"Belt angle {geometry['belt_angle_deg']:+.2f} deg; COP fit over all trials {geometry['cop_fit_rms_m']*100:.1f} cm RMS")
    for p, o in geometry["origins"].items():
        extra = f", COP fit ({o['from_cop_fit'][0]:+.3f}, {o['from_cop_fit'][1]:+.3f})" if "from_cop_fit" in o else ""
        print(
            f"  {p} plate origin (X, Z): free torque ({o['from_free_torque'][0]:+.3f}, {o['from_free_torque'][1]:+.3f})"
            f"{extra}; free torque SD {o['free_torque_sd_Nm']:.1f} N m"
        )

    for tr in trials:
        table, stats = session_foot_table(tr, geometry)
        out_path = SESSION_OUT / f"{tr.name}_grf.mot"
        write_mot(table, out_path)
        xml_path = out_path.with_suffix(".xml")
        xml_path.write_text(EXTERNAL_LOADS_XML.format(name=f"{tr.name}_grf", datafile=out_path.name), newline="\n")
        write_id_setup(tr, table, xml_path)
        report["trials"][tr.name]["crossover_s"] = stats["crossover_s"]
        print(
            f"{tr.name}: {len(table)} rows, {table['time'].iloc[0]:.2f}-{table['time'].iloc[-1]:.2f} s"
            f" -> {out_path.relative_to(ROOT)} (+ external loads .xml, ID setup)"
            + (f"; a foot was on the other plate for {stats['crossover_s']:.1f} s" if stats["crossover_s"] >= 0.05 else "")
        )

    with open(SESSION_OUT / "sync_and_geometry.json", "w", newline="\n") as f:
        json.dump(report, f, indent=1)
    print(f"Sync and plate geometry -> {(SESSION_OUT / 'sync_and_geometry.json').relative_to(ROOT)}")


if __name__ == "__main__":
    which = sys.argv[1:] or ["legacy", SESSION]
    if "legacy" in which:
        convert_legacy()
    if SESSION in which:
        convert_session()
