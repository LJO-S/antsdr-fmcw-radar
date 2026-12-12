---
paths:
  - "src/python/common/tracking.py"
  - "src/python/tests/test_tracking.py"
  - "scripts/tracking/**"
---

# Tracker (`common/tracking.py`)

Turns CPI detections into tracks with stable IDs + smoothed state so one-CPI false
alarms never reach GUI. Numpy/scipy only. Worker / playback / replay wiring in `app.md`.

## Per CPI (`Tracker.update(dets, t, mti_en)`)

1. Predict all tracks by dt from capture timestamps bc CPI length varies.
2. Associate by GNN (`linear_sum_assignment` on Mahalanobis d2, gate chi-square 99 % =
   9.21 for 2 dof, 11.34 for 3). Confirmed first vs all detections then
   tentative vs leftovers so fresh tentative track with big covariance cannot steal
   confirmed detection.
3. Update matched tracks, count miss on rest.
4. Birth tentative track from each leftover detection except inside +-`NMS_SIZE` range and
   velocity bins of confirmed (or M-of-N-met) track = same target's second dot. No births
   at `TRACK_MAX` or under `TRACK_MIN_SPEED`.
5. Track management, then duplicate merge.

## Filters

- Constant velocity + DWNA process noise bc manoeuvre error grows as `a dt`. CWNA
  noise grows as `sqrt(dt)` so falls behind at low CPI rates.
- `TDM_EN` picks class once so one session = one filter.
- `CvKalmanFilter` on `[r, v]` measures (r, v) with fixed R (`TRACK_STD_R`, `TRACK_STD_V`).
- `CvExtendedKalmanFilter` on `[x, y, vx, vy]` (y along boresight) measures
  (r, theta, v_r). R per detection with sigma_theta from `snr_db` floored at
  `TRACK_STD_THETA_MIN_DEG`. New track: position from (r, theta), v_r along
  line of sight, sideways velocity unknown (sigma 10 m/s).
- Range carries Doppler coupling per detection kind ("up" +k v, "down" -k v, "both"
  none), removed at track start.
- v > 0 = receding. Theta and v innovations wrapped bc both axes circular.
- `Tracker` owns tracks + IDs. Touches filters only through batched classmethods
  plus `init`, `rv`, `stop_if_slow` so new filter (UKF, IMM) plugs in without Tracker
  changes. `predict` / `update` = one-filter calls of batched versions so filter tests run
  what tracker runs.

## Track management

- Confirm when 3 of last 4 CPIs hit (`TRACK_CONFIRM_M/N`), kinematic check passed and
  this CPI hit. Display number `num` given at confirmation. IDs increase, never reused.
- Kinematic check rejects spurs (fixed r, nonzero v). Fits slope of measured r over
  last `TRACK_KINEMATIC_WINDOW_S` vs mean measured v. Fail deletes track any
  time. Fail floor |v|/2 so coloured range noise + braking keep real tracks. Undecided
  after window -> pass as stationary.
- Tentative track dies after 2 misses in row until M of N met. After that delete by time
  (`TRACK_DELETE_S` without update).
- MTI on + confirmed |v_r| under one velocity bin -> target in MTI notch so
  coast `TRACK_STOP_COAST_S`. Velocity zeroed when speed under one bin so stopped person
  does not drift. EKF tests speed bc crossing target has v_r ~ 0 while moving.
- Two confirmed tracks in each other's gate `TRACK_MERGE_N` CPIs in row -> delete younger.
- Accepted limit. Two targets in one NMS window = one detection = one track.

## Speed

- No stacked `np.linalg.solve` over track x detection pairs bc numpy makes one LAPACK
  call per 3x3 (thousands per CPI). Build symmetric 3x3 entries elementwise. Use
  `_sym3_quad`.
- Batch per-track and per-detection work so CPI loop has no numpy-scalar calls.
- Safety net for any change = `run_tests.py tracking` green, `ekf_nees(20., 100., 5.)` mean
  after 1 s exactly 3.3738767475, `ekf_nees(13., 300., 10.)` after 7.5 s exactly
  3.8341299396, `replay --track` byte-identical on TDM and sawtooth session.

## Tests (current suite, may change)

- `ekf_ref_*` = references independent of filter methods so mismatch = bug in batched code.
- Field-like cases assert share over seeds bc single seeds fragile.
- NEES bars one-sided. Truth `sa` 5 under filter `sa` 10 puts mean below 4 by design so
  only overconfidence fails.
- `ekf_nees` runs at floor 0.5 deg, not the default 4: checks filter maths at SNR-limited
  angle noise. At 4 deg / 100 m the EKF reads NEES 4.75 (linearization, mild
  overconfidence); real data at 4 deg is underconfident. UKF if it matters (G7 10).

## Real data

- Fake targets give NIS ~0 so NIS checks need real targets.
- Uncalibrated angle (psi0 not set) -> EKF rejects detections on theta alone + splits
  tracks. Default floor 4 deg absorbs most of it; psi0 for the K11 sessions: -20.6 deg.
- Defaults `sa` 10, `sr` 0.7, `sv` 0.5 are car-safe, confirmed on real data (L7a). People
  alone want `sa` 5, `sr` 0.2-0.33 m; cars `sa` ~10, `sr` ~0.55 m. Lower values fail car
  tests (o, p, q, r). One filter covers both: IMM only if data demands (G7 10).
- `sv` 0.4-0.47 m/s in every mode = body micro-Doppler, not bin grid. Static clutter
  cannot give `sv`: its peak sits on Doppler bin 0.
- Mover NIS 0.9-1.2 (under 1.9) on purpose: tighter R breaks walker tracks. Gaps 12-16 %
  at any setting = detection fades, not gating.
- `TRACK_STD_THETA_MIN_DEG` 4 (L7b, psi0 applied): theta `y^2 / S` ~1 at 3 deg on both
  days and RX antennas, best continuity at 4. SNR formula alone promises < 1 deg at
  25-30 dB; body extent, multipath and calibration residual stop it at ~3 deg.
- EKF holds tracks as long as KF beyond 6 m, loses people under 6 m (33 % of KF track
  time under 4 m) bc 10-30 % of angles there are > 13.5 deg off (body glint) and fail
  theta gate. Accepted: near zone = operator by radar. Fix if needed: angle floor in
  metres `atan(1.2 m / r)` (tested offline: loss 2 %).
- EKF paths (floor 4, psi0 set), sideways RMS over 2 s: 0.15 m under 15 m, 0.3 m at
  15-30 m, 0.5 m at 30-60 m = 2-3x smoother than detections beyond 6 m. Floor 0.5-6
  changes it < 15 %.
- `stop_if_slow` (EKF speed test) safe: 13 zeroings in 9 sessions, 12 under 5 m (speed
  from noisy angle), each 0.07-0.4 s until next update. No drift, no track lost. No long
  crossing at mid range recorded (crossings 0.3-1 s): untested.
