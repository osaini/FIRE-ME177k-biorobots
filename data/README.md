# Data

`raw/` holds files exactly as received. Don't edit them; write derived files to `processed/`.

## raw/treadmill/

Instrumented-treadmill force data from the mentor, recorded 2026-09-25. Pandas DataFrames, roughly 100 Hz with **irregular** spacing (2–30 ms between samples).

GRFs are **already filtered** with a 4th-order Butterworth low-pass at **6 Hz**, so don't filter them again. Filter the kinematics at the same 6 Hz before ID. Still unknown: whether it was zero-lag (`filtfilt`) or a single forward pass, which would delay the GRFs slightly. The first few rows ramp up from 0 N, which is likely the filter's start-up transient, so trim them.

| File | Belt speed | Belt on (rel_time) | Duration |
|---|---|---|---|
| `FIRE_0_8_processed.pkl` | 0.8 m/s | 8.6–28.9 s | 34.0 s |
| `FIRE_1_2_processed.pkl` | 1.2 m/s | 2.2–22.2 s | 25.4 s |

Columns:
- `Fx/Fy/Fz_{L,R}`: GRF in N. x = M-L, y = A-P, z = vertical (z is positive up; standing total is about 735 N).
- `Mx/My/Mz_{L,R}`: moments, **in raw amplifier volts** (confirmed by Finn, 2026-10-03: forces were scaled to N, moments were not). Scale them to N·m with Finn's calibration values before computing COP. Reference point (plate origin) still to confirm.
  - Calibration: `bertec_ITC-11-20_calibration.pdf` (Bertec ITC-11-20). At ±5 V and unity gain: Mx (C4) = 800, My (C5) = 400, Mz (C6) = 400 N·m/V. The sheet's header lists "Mz" twice; the first one is Mx. Forces: Fx, Fy = 500 N/V, Fz = 1000 N/V.
  - **Applying these factors as-is gives implausible COP**, even after filtering the moments at 6 Hz to match the forces. A-P travel is about 1.05 m per stance at 0.8 m/s (the belt only moves about 0.6 m per stance), and M-L sway within a stance is about 0.35 m. All of it would be plausible if every moment were about 2.5–3× smaller, which suggests the amplifier gain was not unity (the sheet says the factors are for unity gain). Ask Finn what gain was used and what factor he applied to the forces.
  - Earlier analysis, kept for reference: the values are about ±1. They are **not plain N·m about a surface origin**: Mx/Fz moves only about 1.3 mm per stance, where the expected travel is about 0.33 m at 0.8 m/s and 0.48 m at 1.2 m/s. They are not kN·m either (that would be about 1.3 m, more than the belt moves). The direction and timing do look like real moments (COP moves backward during stance, and the moments are near 0 in swing). The implied scale factor is about 260–300×, which matches no standard unit. Use the expected travel figures above to check the converted moments: COP should move about 0.33 m per stance at 0.8 m/s and about 0.48 m at 1.2 m/s.
- `rel_time`: s since the recording started.
- `world_time`: Unix time, for syncing with mocap.
- `speed`: set belt speed. The belt ramps down slowly, so cut the data where the set speed drops.
- `position_estimate`: currently identical to `speed`, probably a bug.

Load with `pd.read_pickle(...)`; see `notebooks/load_treadmill.ipynb`.

## raw/treadmill/2026-10-30/

Four trials from the lab recorder, 2026-10-30 (subject "finn", ~78.7 kg from the plates), copied as received. Each folder has:

| File | Contents |
|---|---|
| `treadmill_grf.csv` | L/R Fx Fy Fz Mx My Mz at 200 Hz, **raw volts, unfiltered (forces too)**. Scale with the calibration sheet (Fx, Fy 500, Fz 1000 N/V; Mx 800, My 400, Mz 400 N·m/V). |
| `treadmill_state.csv` | Belt speed and incline, commanded and measured, 20 Hz. |
| `treadmill_steps.csv` | The treadmill software's per-step log. |
| `xsensor_{left,right}_features.csv` | Insole load (lbf), COP (`cop_row`, `cop_col`), contact area, IMU; ~75 Hz. |
| `xsensor_{left,right}_pressure.csv` | Full 235-cell pressure map (psi). |
| `xsensor_sync.json`, `meta.json`, `fsm_params.json` | Insole-to-treadmill sync, stream info, and prosthesis-controller settings (identical in all trials). |

Every row has `t_world` (Unix s), `t_rel` (s since start) and `t_recv`.

| Trial | Length | What happens | OpenCap trial |
|---|---|---|---|
| 01 | 27 s | Walking, 1.0 m/s | `walking` |
| 02 | 31 s | Belt off, standing, steps off at ~23 s | none |
| 03 | 29 s | Belt off until ~9 s (stomp at ~5 s), then 1.0 m/s | `walking_stomp` |
| 04 | 12 s | Belt off, both feet on the left plate (back, then front), then the right plate (front, then back) | `4_point_ref` |

Things to know:
- **The left plate's Mx carries no COP information.** It's 0.35·Fz + 0.66·Fy (volts) in every trial (R² ≥ 0.997) and doesn't change when the subject moves 0.85 m forward on the plate. The right plate's Mx, both My channels and both Mz channels behave. The converter takes the left foot's fore-aft COP from its insole. Ask Finn about the channel.
- **Per-row GRF timestamps jitter** (rows come in pairs with repeated stamps; 5-7 ms RMS, up to 96 ms), but no samples are dropped, so time is rebuilt from the sample count.
- Insole sync to the plates is good on the walking trials (r = 0.99); on 02 and 04 the recorder fell back to a clock model.
- Insole grid: 31 rows × 11 columns, 8 mm pitch. Row 1 is at the toes, column 1 is medial on both insoles.
- Insole load under-reads peaks (~750 N vs 870-990 N on the plates): use it for COP and contact, not force.

## raw/opencap/2026-10-30/

The parts of OpenCap session `4a6cf968-…` (same day) that the converter needs: marker `.trc`, kinematics `.mot`, the scaled model, and `sessionMetadata.yaml`. The videos (110 MB) aren't copied; their creation times are in `scripts/converter.py` (`VIDEO_CREATED`).

## raw/mocap_angles/

Joint angles in degrees at 60 Hz, 45 angles per file (hip, knee, ankle, upper body, trunk, neck, pelvis). These are overground trials, **not** the treadmill trials, and have no `world_time`.

| File | Duration | Notes |
|---|---|---|
| `sit_stand.csv` | 18.4 s | clean |
| `levelground.csv` | 10.4 s | first 1 s is NaN; more NaN gaps later |
| `ramp.csv` | 13.75 s | includes a turnaround |
| `stairs.csv` | 13.4 s | includes a turnaround |
| `lg_bars.csv` | 10.9 s | tracking glitches around 4.2–6.2 s; NaN gaps |

## raw/opencap_2026-09-25/

OpenCap kinematics (`.mot`, 60 Hz, LaiUhlrich2022 model) for the same overground session as `mocap_angles/`, from OpenCap session `fa6a19e2` (2 iPhones, subject o, recorded 2026-09-25). The full session zip with videos is `OpenCapData_fa6a19e2-..._db07400a-....zip` in Downloads.

- `stair-test-1.mot` is the same trial as `mocap_angles/stairs.csv`. OpenCap t = 0 is Theia3D t = 0.261 s, found from hip and knee cross-correlation; see `scripts/compare_theia_opencap.py`.
- `ramp-test-2.mot` is the same trial as `mocap_angles/ramp.csv` (Theia3D t = 0.239 s). The session's `ramp-test-1` is a short, separate attempt.
- No OpenCap trial on this machine matches `levelground`, `sit_stand` or `lg_bars` (best r ≈ 0.8 vs 0.94 for real matches).

## processed/

Outputs of `scripts/`, e.g. OpenSim `.mot` GRF files.

`processed/2026-10-30/` (from `python scripts/converter.py 2026-10-30`): per OpenCap trial, `<trial>_grf.mot` on OpenCap's time base and `<trial>_grf.xml` (ExternalLoads for ID: right foot → `calcn_r`, left → `calcn_l`), plus `sync_and_geometry.json` with the time offsets and plate geometry the converter found.

- `theia_vs_opencap_stairs/`: ankle-angle RMSE for OpenCap against Theia3D, with the two plots and the synced data (`scripts/compare_theia_opencap.py`).
- `opencap_vs_theia/`: every joint angle, stairs + ramp: error table, per-joint bars, comparison with published errors, hip overlays (`scripts/opencap_vs_theia_joints.py`).
- `exo_vs_noexo/`: 2026-11-19, no exo vs exo 150: stride-averaged ankle angle/moment/power with difference panels, per-stride peaks, power analysis (`scripts/exo_vs_noexo.py <session folder>`).
- `exo_levels/`: 2026-11-19, every assistance level (shoes, 0, 50, 100, 150): per-stride push-off plantarflexion and peak moment, mean ankle angle per level, trend over level (`scripts/exo_levels.py <session folder>`).

Slide-ready copies and the key numbers with references are in `presentation/`.
