# Force arrows before and after: notes for `force_arrows_before_after.png`

## What the figure shows

- **Trial:** OpenCap `walking-08` (session `OpenCapData_1bdede03-…`, recorded 2026-09-25) with Bertec treadmill trial `FIRE_0_8` (belt at 0.8 m/s).
- **Foot:** the right foot of `LaiUhlrich2022_scaled.osim`. The outlines are the `calcn_r` and `toes_r` bone meshes, placed by OpenSim forward kinematics of `walking-08.mot`. Each outline is the convex hull of the mesh seen from the side or from above.
- **Instants:** walking-08 times 2.70, 2.90, 3.10 and 3.30 s (60 Hz frames). They fall in one right stance and are the same in both panels. Each instant uses the GRF sample closest in time, which is less than 5 ms away.
- **Axes:** OpenCap ground turned 30.2° about vertical. "Along the belt" is the walking direction, and the top view is seen from above, so the subject's right is down the page.
- **Arrows:** the ground reaction force at the COP, at 1 m per 1500 N, showing the vertical and along-belt parts. The gray line in the top view is every loaded sample (Fz ≥ 45 N) of that stance.

## Files and commits

| | Before | After |
|---|---|---|
| Converter | `a01c929` code plus four constants that were edited locally and never committed (below) | `8fa9666`, as committed |
| GRF file the user loaded in the GUI | `Documents\OpenSim\4.6\Models\Oaj-Ulrich-Simbody\oaj_08_grf.mot` (Oct 28 14:28; the file in `issue10-28.mp4`, 1835 rows) | `…\Oaj-Ulrich-Simbody\oaj_08_grf_fixed.mot` (same as main's `data/processed/FIRE_0_8_grf.mot`) |
| Rebuilt here | byte-identical to `oaj_08_grf.mot` | byte-identical to `oaj_08_grf_fixed.mot` |
| Saved next to these notes | `force_arrows_before_grf.mot` + `.xml` | `force_arrows_after_grf.mot` + `.xml` |

- The local edits to `a01c929` were:
  - subtract a time offset of 10.85 s from `rel_time`
  - `MOMENT_GAIN = 5`
  - `PLATE_ORIGIN = {"L": (-0.75, 0), "R": (-1.1, 0)}`, in plate axes (x = left, y = forward)
  - `FZ_MIN = 45`

  With exactly these four changes, `a01c929`'s code reproduces `oaj_08_grf.mot` byte for byte, so they're the whole difference.
- **`a01c929` as committed can't be shown against walking-08.** It has no time offset, so its forces run from 10.59 to 28.93 s while the motion ends at 7.93 s. Its plate origins are (0, 0), its gain is 1 and its `FZ_MIN` is 20. The misaligned arrows the team saw came from the local version above, not from the commit.
- `d7ef575` → `a01c929` only renamed and reordered columns. The numbers are the same.
- **The .mot files next to these notes** are the files above with one change: the first header line is now the file's own name, so the GUI navigator can tell the two apart. Every other byte matches. Each `.xml` is a copy of the user's `oaj_08_grf.xml` (forces on `calcn_r` / `calcn_l`) pointing at its `.mot` by bare name. Both load with `opensim.ExternalLoads` and `Storage`.
- **To view them in the GUI:**
  1. Open `LaiUhlrich2022_scaled.osim` and load `walking-08.mot`.
  2. Right-click the motion, choose Associate Motion Data, and pick one of the `.mot` files.
  3. Scrub to 2.70–3.30 s.
- **Scripts** are in `scratch/force_arrows/` in this worktree:
  - `make_grf_versions.py` rebuilds both versions and diffs them against the user's files.
  - `foot_kinematics.py` does the forward kinematics.
  - `cop_metric.py` computes the number below.
  - `make_figure.py` draws the figure.
  - `write_deliverable_files.py` writes the files next to these notes.
  - `session_1030_variants.py` runs the 2026-10-30 check below.
  - Each script runs with `C:\Users\oajsa\.venvs\opensim\Scripts\python.exe`.

## Caption

Ground reaction force arrows (blue, darker = later) and center of pressure (dots; gray line = whole stance) against the right foot during one treadmill stance of walking-08, from the side (top) and from above (bottom). With the converter as it was run on 10-28 (left), the COP barely moves while the belt carries the foot back, so it ends up ahead of the toes and off to the side, and it lands 0.5–0.85 m from the foot at first contact. With the fixed converter (right), it runs under the foot from heel to toe. The force-weighted RMS distance from the COP to the foot over the whole trial fell from 8.7 cm to 1.4 cm.

Short version: *Force arrows against the right foot over one stance of walking-08, before (left) and after (right) the converter fix; COP-to-foot distance 8.7 cm → 1.4 cm.*

## What changed between before and after

All of these changes are in `scripts/converter.py`. Neither version uses insole data, because the 2026-09-25 session had no insoles.

| | Before (a01c929 + local edits) | After (8fa9666) |
|---|---|---|
| Moment filter | none (raw volts) | the same one-pass 4th-order 6 Hz Butterworth the forces already had, then shifted 20 ms earlier |
| Belt direction | 0°: plate forward = OpenSim +X | forces and COP rotated 30.2° about vertical |
| Time sync | OpenSim time = rel_time − 10.85 s | rel_time − 18.2 s |
| Moment gain | 5 | 1 |
| Plate origins | plate axes L (−0.75, 0), R (−1.1, 0); in ground (X, Z): L (0, 0.75), R (0, 1.1) | ground (X, Z), after rotation: L (−0.542, −0.166), R (−1.084, 0.803), fitted to the foot |
| Unloaded foot COP | (0, 0, 0): drawn at the ground origin | last on-plate COP held |
| File time range | −0.26 to 18.08 s | 0.50 to 7.40 s (the ID range) |
| Contact threshold | Fz ≥ 45 N | Fz ≥ 45 N (unchanged) |

What you can see in the figure:

- **Unfiltered moments with filtered forces.** These make the COP jump at contact and inflate how far it moves (well over 1 m per stance at gain 1).
- **Gain of 5.** This shrinks the COP's travel to a fifth, so mid-stance the COP sits nearly still while the belt carries the foot about 0.5 m back under it.
- **No belt rotation.** The COP moves along OpenSim X, not along the belt, so it drifts sideways off the foot late in stance.

## The number

**COP-to-foot distance.** For every GRF sample with Fz ≥ 45 N between 0.5 and 7.4 s, this is the horizontal distance from the COP to the foot line. The foot line runs from the `calcn` origin to `calcn + 1.4 × (toes − calcn)`, which is the same definition as the 10-28 analysis. The samples are weighted by Fz.

| | Right | Left | Both feet | Farthest sample |
|---|---|---|---|---|
| Before | 10.2 cm | 6.8 cm | **8.7 cm** | 1.44 m |
| After | 1.3 cm | 1.5 cm | **1.4 cm** | 0.21 m |

- This matches `docs/treadmill-grf-report.md`: 6.7–9.9 cm before, 1.4 cm after, and 1.44 m / 0.21 m for the farthest samples.
- The plotted stance (before 2.55–3.36 s, after 2.63–3.44 s) is on the mild side, not picked to look bad:
  - Before: 9.4 cm, farthest sample 0.85 m. The full right stances range from 9.4 to 11.7 cm, with spikes of 0.85–1.44 m, so this one is near the bottom on both counts.
  - After: 1.1 cm, farthest sample 0.11 m.

## How this compares with the report's wording

The report says the arrows came under the foot "with the insole center of pressure and the clock correction". **That isn't what happened in this figure, and I don't think it's accurate for the force-arrow fix in general.**

- **The fix for the misaligned arrows used no insoles.** The walking-08 data has none. What moved the arrows under the foot:
  - the 30.2° belt rotation
  - filtering the moments like the forces
  - the correct treadmill-to-OpenCap offset (18.2 s, not 10.85 s)
  - gain 1 and fitted plate origins

  If "clock correction" in the report means the 10.85 → 18.2 s offset, that part fits.
- **The insoles came in later sessions, for other reasons.**
  - On 2026-10-30 the left plate's Mx channel is broken, so the left foot's fore-aft COP comes from its insole.
  - In both later sessions the insoles also sync the treadmill to OpenCap, decide which foot is on which plate, and fill in the COP below 200 N.
  - The 2026-11-19 insole clock-drift fix corrected when the arrows appear (up to about 80 ms early, before heel strike). It didn't change where they sit.
- **I checked whether a "plates only vs. insole" pair on 2026-10-30 would show the effect better. It wouldn't.** I ran the committed converter with the insole COP switched off. This is a what-if; nobody saw it in the GUI.
  - With the committed left plate origin, the plates-only left COP is 52 cm off the foot (insole: 1.9 cm). But that origin was itself fitted with the insole.
  - With the best origin the plates allow, the plates-only COP is 3.5 cm from the foot line. It still sits at the wrong place along the foot, 7 cm RMS and up to 49 cm from the insole COP.
  - The right foot is 2.1 cm either way.
  - So on 10-30 the insole mainly decides where along the foot the force acts, which matters for the ankle moment and the pelvis residuals. It doesn't decide whether the arrow is under the foot.
- **The team's slide** says the insoles were needed "to find the center of pressure of each foot". That only fully holds for the left foot on 10-30. Otherwise the plate COP is used above 200 N.

Suggested wording:

> Before we corrected the force-plate processing, the force arrows in OpenSim didn't follow the foot (Figure X, left). After syncing the treadmill clock to OpenCap, rotating the forces 30° to match the belt direction, and filtering the plate moments the same way as the forces, the center of pressure stays under the foot from heel to toe (right); its distance from the foot fell from 8.7 cm to 1.4 cm. In later sessions we added the XSENSOR insoles to sync the systems, to place the center of pressure along the foot where a plate channel was broken, and corrected the insole's clock drift.

## Uncertain or worth knowing

- **The foot-line distance mostly measures sideways error.** It's zero anywhere between the heel and 1.4 × the toe joint, so fore-aft errors inside the foot don't count. The before number therefore understates how wrong the before COP was along the foot.
- **The force onset doesn't line up in time.** In the plotted stance, the before file's right-foot force starts about 80 ms before the after file's (2.55 s vs 2.63 s). The 10.85 s offset is about six strides from the true 18.2 s, so the contacts only roughly line up. At 3.30 s the before force is already falling (Fz about 350 N, against about 700 N after), so its arrow is shorter.
- **The after file isn't perfect.** Its first sample of each stance can still be 10–20 cm off (worst 0.21 m over the trial; 0.11 m in the plotted stance, visible at the right end of the gray path). The force there is under 70 N.
- **The before file also writes an unloaded foot's COP at the ground origin.** The GUI draws it there, about 1 m from the feet. That isn't shown in the figure, because only the right foot is drawn and it's loaded at all four instants.
- **The foot outlines are convex hulls**, so the arch isn't drawn.
- **No OpenSim GUI screenshots.** I started to drive the GUI and the run was interrupted, so I stopped and didn't make `force_arrows_gui_before.png` / `force_arrows_gui_after.png`. The `.mot` / `.xml` files here let you take them yourself; 2.90 s is a good instant.
- **I wrote two log entries outside the worktree and removed them.** Running the OpenSim API on the session models made OpenSim write `opensim.log` next to each model. On 2026-10-30 that meant a new `opensim.log` in the main checkout's `data/raw/opencap/2026-10-30/OpenSimData/Model/`, and two appended lines in the `OpenCapData_1bdede03-…\OpenSimData\Model\opensim.log` that was already there. I deleted the new file and cut the two lines back out, so both are as they were. The scripts now load copies of the models from the scratch folder and send the log there.
