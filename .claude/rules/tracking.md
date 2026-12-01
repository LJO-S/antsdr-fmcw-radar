---
paths:
  - "src/python/common/tracking.py"
  - "src/python/tests/test_tracking.py"
  - "scripts/tracking/**"
---

# Tracker (`common/tracking.py`)

Turns each CPI's detections into tracks with stable IDs and smoothed state so one-CPI
false alarms never reach GUI. Numpy/scipy only. Worker / playback / replay wiring in
`app.md`.

## Per CPI (`Tracker.update(dets, t, mti_en)`)

1. Predict all tracks by dt from capture timestamps bc CPI length varies.
2. Associate by GNN (`linear_sum_assignment` on Mahalanobis d2, gate chi-square 99 % =
   9.21 for 2 dof, 11.34 for 3). Confirmed tracks first vs all detections, then
   tentative vs leftovers so fresh tentative track with big covariance cannot steal
   confirmed track's detection.
3. Update matched tracks, count miss on rest.
4. Birth tentative track from each leftover detection except inside +-`NMS_SIZE` range and
   velocity bins of confirmed (or M-of-N-met) track = same target's second dot. No births
   at `TRACK_MAX` or under `TRACK_MIN_SPEED`.
5. Track management, then duplicate merge.

## Filters

- Constant velocity with DWNA process noise bc manoeuvre error grows as `a dt`. CWNA
  noise grows as `sqrt(dt)` so falls behind at low CPI rates.
- `TDM_EN` picks class once so one session = one filter.
- `CvKalmanFilter` on `[r, v]` measures (r, v) with fixed R (`TRACK_STD_R`, `TRACK_STD_V`).
- `CvExtendedKalmanFilter` on `[x, y, vx, vy]` (y along boresight) measures
  (r, theta, v_r). R per detection with sigma_theta from `snr_db` floored at
  `TRACK_STD_THETA_MIN_DEG`. New track takes position from (r, theta), v_r along line
  of sight, sideways velocity unknown (sigma 10 m/s).
- Range carries Doppler coupling per detection kind ("up" +k v, "down" -k v, "both"
  none), removed at track start.
- v > 0 = receding. Theta and v innovations wrapped bc both axes circular.
- `Tracker` owns tracks and IDs, touches filters only through batched classmethods
  plus `init`, `rv`, `stop_if_slow` so new filter (UKF, IMM) plugs in without Tracker
  changes. `predict` / `update` = one-filter calls of batched versions so filter tests run
  what tracker runs.

## Track management

- Confirm when 3 of last 4 CPIs hit (`TRACK_CONFIRM_M/N`), kinematic check passed and
  this CPI hit. Display number `num` given at confirmation. IDs increase, never reused.
- Kinematic check rejects spurs (fixed r, nonzero v). Fits slope of measured r over
  last `TRACK_KINEMATIC_WINDOW_S`, compares with mean measured v. Fail deletes track any
  time. Fail floor |v|/2 so coloured range noise and braking keep real tracks. Undecided
  after window -> pass as stationary.
- Tentative track dies after 2 misses in row until M of N met. After that delete by time
  (`TRACK_DELETE_S` without update).
- MTI on and confirmed track's |v_r| under one velocity bin -> target in MTI notch so
  coast `TRACK_STOP_COAST_S`. Velocity zeroed when speed under one bin so stopped person
  does not drift. EKF tests speed bc crossing target has v_r ~ 0 while moving.
- Two confirmed tracks in each other's gate `TRACK_MERGE_N` CPIs in row -> delete younger.
- Accepted limit. Two targets in one NMS window = one detection = one track.

## Speed

- No stacked `np.linalg.solve` over track x detection pairs bc numpy makes one LAPACK
  call per 3x3 (thousands per CPI). Build symmetric 3x3 entries elementwise, use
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

## Real data

- Fake targets give NIS ~0 so NIS checks need real targets.
- Uncalibrated angle (psi0 not set) makes EKF reject detections on theta alone, split
  tracks. Play such sessions with `--set TRACK_STD_THETA_MIN_DEG=4`.
