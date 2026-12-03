# Final presentation: graphs and key numbers

Slide-ready graphs are in `figures/`. They are copies of what the scripts write to `data/processed/`; if you rerun a script, copy them again. The talk is **about 5 minutes** and can run over if it's engaging, so plan on about 6 graphs plus backups.

The criteria score labelled graphs, a beginning/middle/end, methods, results, and future work.

## Graphs

| File | Shows | To-do item |
|---|---|---|
| `01_opencap_vs_theia_hip.png` | Left hip flexion on stairs, OpenCap over Theia3D (r = 0.94) | OpenCap vs Theia: "prettiest graph: hip" |
| `02_opencap_error_vs_published.png` | Our hip/knee/ankle error next to published OpenCap and Theia3D errors vs markers | Compare to the Theia paper and OpenCap studies |
| `03_opencap_error_by_joint.png` | Error for each lower-limb angle, with and without the constant offset, plus the 5° line | Average error across joints |
| `04_opencap_vs_theia_ankle_right.png` | Right ankle on stairs, OpenCap over Theia3D | Backup |
| `05_stride_averaging.png` | Methods: cut at heel strikes, stretch each stride to 0–100%, average | Stride averaging |
| `06_exo_ankle_angle.png` | Ankle angle, no exo vs exo 150, with a difference panel | Delta, superimposed no exo vs exo 150 |
| `07_exo_ankle_moment.png` | Ankle moment, same layout | Torque difference plot |
| `08_exo_ankle_power.png` | Ankle power, same layout | Backup |
| `09_exo_levels.png` | Push-off plantarflexion and peak moment at every assistance level (shoes, 0, 50, 100, 150), one dot per stride | Does the exo do anything? (strongest evidence) |
| `10_exo_levels_ankle_angle.png` | Mean ankle angle at each level: the push-off dip deepens with assistance | Engaging visual / backup |

Left-side versions of 05–10 are in `data/processed/exo_vs_noexo/` and `data/processed/exo_levels/`. Hip graphs for the other trial and side are in `data/processed/opencap_vs_theia/`.

## 1. Is OpenCap as good as Theia3D?

**Data:** one subject, two overground trials recorded by both systems on 2026-09-25: stairs and ramp. Theia3D is the baseline. The two systems had no shared clock, so I aligned them by cross-correlating hip and knee flexion. The OpenCap–Theia3D offset was 0.26 s on stairs and 0.24 s on ramp (r ≈ 0.94).

**Average error across the lower-limb joints** (hip flexion/adduction/rotation, knee flexion, ankle dorsiflexion; both sides, both trials):
- **8.2° RMSE**
- 6.5° once each joint's constant offset is removed

| Joint | RMSE | Without constant offset | r |
|---|---|---|---|
| Knee flexion | **5.5°** | 5.4° | 0.97 |
| Hip adduction | 5.8° | 5.4° | 0.32 |
| Hip rotation | 8.0° | 7.1° | 0.45 |
| Ankle dorsiflexion | 10.6° | 8.6° | 0.62 |
| Hip flexion | 11.0° | **6.0°** | 0.92 |

- **Hip flexion:** the shape matches well (r = 0.92). OpenCap reads about 9° less flexion all the way through, because the two models define the pelvis differently.
- **Ankle:**
  - Right stairs: 7.8°, a typical value for OpenCap.
  - Left stairs: 16.4°. The stair railings hid the left foot from the side camera, and the camera behind the subject was too far away.
- **Comparison with published errors against markers.** Hip and knee land in the same range; our ankle is higher because of the railings.

  | Joint | Ours (OpenCap vs Theia3D) | OpenCap vs markers (median of 13 studies) [1] | Theia3D vs markers [2] |
  |---|---|---|---|
  | Hip | 11.0° | 6.0° | 11° |
  | Knee | 5.5° | 6.1° | 3.3° |
  | Ankle | 10.6° | 7.3° | 6.7° |

  Theia3D's own 11° hip error is also mostly a constant offset [2].
- **Is the error below the detectable-change threshold? No.**
  - Every sagittal angle is above 5°. McGinley [3] calls errors above 5° "concerning".
  - Between-session changes smaller than about 5° can't be detected [4], and OpenCap's own minimal detectable change for walking is 6.0° [5].
  - So OpenCap and Theia3D aren't interchangeable for absolute angles. Comparing conditions within one system is safer, because constant offsets cancel.
- **HARKing note:** present the 5° threshold as a criterion chosen before looking at the results.

**Not comparable:** ankle inversion, trunk, pelvis and arms. The two models define those angles differently. They're listed in `data/processed/opencap_vs_theia/opencap_vs_theia_numbers.txt`.

## 2. Does the exo do anything?

**Data:** one subject, 2026-11-19, treadmill at 1.0 m/s, no exo (regular shoes) vs exo 150. "Exo 150" is the highest of the four ExoBoot assistance levels used that day (150, 100, 50, 0), as set with the recorder's "EXO Level" button; the units weren't recorded. OpenCap IK and OpenSim inverse dynamics (ID) with plate GRFs. Strides run heel strike to heel strike (12–14 per condition per side). Everything is divided by body mass without boots (74.2 kg).

**Push-off plantarflexion** = the most plantarflexed point between 50% and 90% of the stride (toe-off is at about 64%). The window keeps out the small plantarflexion just after heel strike.

| Per-stride peak (mean ± SD) | Right: no exo → exo 150 | Left: no exo → exo 150 |
|---|---|---|
| Push-off plantarflexion angle | 2.3 ± 1.1° → **14.0 ± 2.1°** (p < 10⁻¹³) | 7.0 ± 2.8° → **22.2 ± 2.1°** (p < 10⁻¹¹) |
| Plantarflexion moment, total | 1.01 ± 0.06 → **0.84 ± 0.14 N·m/kg** (p < 0.001) | 1.22 ± 0.06 → **0.95 ± 0.06** (p < 10⁻⁹) |
| Ankle power | 1.76 ± 0.21 → 1.76 ± 0.56 W/kg (no change) | 1.48 ± 0.25 → 1.09 ± 0.30 W/kg (p = 0.002) |

**Push-off plantarflexion goes up a lot:** +12° on the right and +15° on the left.
- Part of that is just wearing the boots (see the levels section below). The assistance alone adds +7°, which matches Poggensee & Collins [6]: peak plantarflexion went from 18° to 25° (+7°) with generic assistance and to 32° with optimized assistance.
- It is well above the 5° threshold, so it's a real change.
- The peak comes just after toe-off, at about 73% of the stride.

**Timing:** with the exo, the total ankle moment rises early (+0.42 N·m/kg at 36% of the stride). The ankle also gains a burst of positive power around 40%, and graph 10 shows the ankle starting to plantarflex in mid-stance (40–47% of the stride) at higher levels. All three point to the boot's torque arriving in mid-stance, before natural push-off.

**Peak total moment goes down by 17–22%. That's unusual.**
- In the literature, the *total* moment stays about the same and the person's *biological* share drops:
  - Biological moment −28 to −31% [6].
  - Total moment pattern r² = 0.98 vs no exo [7].
- Possible reasons:
  - the person cut their own push-off more than the boot added
  - the early torque timing
  - the known center-of-pressure / insole-edge uncertainty in this session
- ID can't separate the boot from the person. The **ExoBoot torque logs** (ask Finn) would.

### More assistance, more effect (graphs 09 and 10)

The same session also has the boots at levels 0, 50 and 100. Level 0 (boots on, no assistance) separates the assistance from the boots' weight and fit.

| Per-stride mean | Shoes | Exo 0 | Exo 50 | Exo 100 | Exo 150 |
|---|---|---|---|---|---|
| Push-off plantarflexion, right | 2.3° | 6.9° | 8.5° | 10.3° | 14.0° |
| Push-off plantarflexion, left | 7.0° | 15.7° | 16.0° | 19.2° | 22.2° |
| Peak moment, right (N·m/kg) | 1.01 | 0.99 | 0.93 | 0.84 | 0.84 |
| Peak moment, left (N·m/kg) | 1.22 | 1.09 | 1.06 | 0.99 | 0.95 |

- **Dose-response:** each 50 units of assistance adds **2.3° of push-off plantarflexion** on both sides (p < 10⁻⁷) and takes **0.05 N·m/kg** off the peak total moment on both sides (p < 10⁻⁴). A steady trend with level is stronger evidence than one before/after pair.
- **Assistance alone (Exo 0 → Exo 150):** push-off +7.1° right, +6.5° left; peak total moment −15% right, −13% left.
- **Boots alone (shoes → Exo 0):** push-off +4.6° right, +8.7° left; moment −2% right (not significant), −11% left. The left ankle reads about 6° more plantarflexed through the whole stride with the boot on, so part of the left boot effect may be how the boot sits or how OpenCap tracks it.
- **Peak power** shows no trend with level.
- **Caveat:** the trials ran 150 → 100 → 50 → 0 → shoes, not in random order, so a trend over level is also a trend over time in the session (fatigue or getting used to the boots). Randomize the order next time.

**Literature context:**
- Metabolic cost: −24% (Zhang 2017 [8]); −17% energy and +9% speed in real-world walking (Slade 2022 [9], a custom boot, not Dephy).
- People can't reliably feel metabolic changes smaller than about 23% (Medrano 2022 [10], Dephy ExoBoot).

## 3. Power analysis (what N do we need?)

Two-sided test, α = 0.05, 80% power.

| Outcome | Strides per condition (this subject) | Subjects (paired study) |
|---|---|---|
| Push-off plantarflexion angle | 2 | **4–5** |
| Peak plantarflexion moment | 3–8 | **8–15** |
| Peak ankle power (left) | 10 | 12 |

**Strides:** strides are treated as independent samples from one person, so the stride numbers are only a measure of within-person reliability.

**Subjects:**
- We have only one person, so the between-person spread of the change has to come from literature. It's taken as the between-subject SD [11, 7]: 6.4° for angle, 0.22 N·m/kg for moment, 0.42 W/kg for power.
- The moment and power SDs are estimates and lean high.
- General rule: a large effect (dz = 1.0) needs 10 people, and dz = 0.8 needs 15.
- Published ankle-exo studies use 6–12 people (median 8) [12].

These are for no exo vs exo 150. For the assistance alone (Exo 0 vs Exo 150) the effects are smaller (+7° angle, −0.14 N·m/kg moment), so a study testing assistance would need more people: 9–10 for the angle (dz ≈ 1.0–1.1) and 19–22 for the moment (dz ≈ 0.65).

**How to present it:** a case study (n = 1) whose effect sizes justify a study of about 8–15 people.

## Caveats for Q&A
- The OpenCap-vs-Theia3D comparison has n = 1 subject and 2 trials. Level-ground, sit-to-stand and lg_bars have no OpenCap data yet.
- The exo moments are totals (person + boot). The boot's own torque isn't measured here.
- "Exo 150" is the top of four assistance levels (150/100/50/0) as logged by the recorder's button; the units weren't recorded.
- The assistance levels ran in a fixed order (150 first, shoes last), so level and time in the session are mixed together.
- The early-stance dorsiflexor hump in the ID moments is a known open issue for this session (COP sits 4–6 cm behind the ankle).

## Future work
1. Get the OpenCap level-ground, sit-to-stand and lg_bars trials.
2. Get the ExoBoot torque logs to split the moment into biological and exo parts.
3. Add more subjects (8–15), and randomize the order of the assistance levels.
4. Place the cameras so the railings don't hide the feet.
5. Bring in the Theia3D renders once Finn sends them.

## References
Numbers were checked against the papers' text. The exceptions: [2] values come from the bioRxiv preprint v2, and [3]'s 2°/5° band wording is confirmed only through secondary sources.

1. Zhang X et al. 2026. Validations and applications of markerless motion capture using OpenCap: a scoping review. *Front Digit Health* 8:1882536. doi:10.3389/fdgth.2026.1882536 (Table 3).
2. Kanko RM et al. 2021. Concurrent assessment of gait kinematics using marker-based and markerless motion capture. *J Biomech* 127:110665. doi:10.1016/j.jbiomech.2021.110665.
3. McGinley JL et al. 2009. The reliability of three-dimensional kinematic gait measurements: a systematic review. *Gait Posture* 29:360–369. doi:10.1016/j.gaitpost.2008.09.003.
4. Wilken JM et al. 2012. Reliability and minimal detectible change values for gait kinematics and kinetics in healthy adults. *Gait Posture* 35:301–307. doi:10.1016/j.gaitpost.2011.09.105.
5. Horsak B, Kainz H, Dumphart B. 2024. Repeatability and minimal detectable change including clothing effects for smartphone-based 3D markerless motion capture. *J Biomech* 175:112281. doi:10.1016/j.jbiomech.2024.112281.
6. Poggensee KL, Collins SH. 2024. Lower limb biomechanics of fully trained exoskeleton users… *Front Robot AI* 11:1283080. doi:10.3389/frobt.2024.1283080.
7. Kao PC, Lewis CL, Ferris DP. 2010. Invariant ankle moment patterns when walking with and without a robotic ankle exoskeleton. *J Biomech* 43:203–209. doi:10.1016/j.jbiomech.2009.09.030.
8. Zhang J et al. 2017. Human-in-the-loop optimization of exoskeleton assistance during walking. *Science* 356:1280–1284. doi:10.1126/science.aal5054.
9. Slade P et al. 2022. Personalizing exoskeleton assistance while walking in the real world. *Nature* 610:277–282. doi:10.1038/s41586-022-05191-1.
10. Medrano RL, Thomas GC, Rouse EJ. 2022. Can humans perceive the metabolic benefit provided by augmentative exoskeletons? *JNER* 19:26. doi:10.1186/s12984-022-01002-w.
11. Lewis CL, Ferris DP. 2008. Walking with increased ankle pushoff decreases hip muscle moments. *J Biomech* 41:2082–2089. doi:10.1016/j.jbiomech.2008.05.013.
12. Sawicki GS et al. 2020. The exoskeleton expansion: improving walking and running economy. *JNER* 17:25. doi:10.1186/s12984-020-00663-9.
