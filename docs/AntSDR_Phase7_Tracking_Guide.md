# AntSDR E200 - Phase 7: tracking (Part L)

Parallel with Phase 6 (Part K). Split out of Phase 6 on 2026-11-05: takes K3
(tracker in range and velocity) and tracker half of K11 (x, y). Phase 6 keeps field
days (RF work); they record sessions this phase validates on (Section 12).

Same contract: guide specifies, you write code. Conventions in `CLAUDE.md` and
`.claude/rules/` (`dsp.md` detection pipeline, `app.md` worker and GUI); guide states only what is new. "G6" = the Phase 6 guide.

## 1. What and why

Today each CPI's detections go straight to screen: list flickers at 25 CPI/s
with targets near threshold, CFAR false alarms (~0.1 per CPI), four chirp spurs
and in triangle mode up-only and down-only detections. Tracker gives
stable IDs, smoothed range and velocity (later x and y), no one-CPI false alarms on
screen. Also first estimation work of project: Kalman filters, consistency
tests, data association.

| Step | Payoff | Gated by |
|---|---|---|
| L0 reading + exercises | Kalman/NIS intuition, the gtrack blueprint | Nothing |
| L1 SNR per detection | Measurement noise per detection | Nothing |
| L2 tracker in (r, v) | Tracks from detections, offline tests | L1 |
| L3 app, playback, replay | Tracks live and on recordings | L2 |
| L4 GUI | PPI-first Tracks tab, track list | L3 |
| L5 tracker in (x, y) | EKF on (r, theta, v_r) | L2 (L4 to display) |
| L6 real targets | Validation on field recordings | K6 for (r, v), field day 2 for (x, y) |

```
L0 reading -> L1 SNR -> L2 tracker (r, v) -> L3 app/replay -> L4 GUI
                                 \
                                  \
                                  --> L5 tracker (x, y), fake targets with theta0
Phase 6 K6, field day 1 ----------------------------------> L6a validate (r, v)
Phase 6 field day 2 (patches + TDM on air, psi0 set) -----> L6b validate (x, y)
```

**Done** when synthetic tests pass, loopback fake targets track live, real targets
track on recordings: (r, v) on K6's, (x, y) on field day 2's. Phase closes after
Phase 6's field days; everything before L6 can run now.

**Not in this phase**: drones; JPDA, MHT, PMBM/PHD; a particle filter; clustering in the
core; recording tracks (they are deterministic from detections and timestamps, so replay
regenerates them); tracking in the fabric.

## 2. The problem as this radar poses it

- **Measured** per detection: range r and radial velocity v; with `TDM_EN` also theta
  (1.8 deg at 20 dB SNR, 4 deg at 13 dB, worse off boresight; G6 10.1); SNR from L1.
- **Targets**: cars at 0-80 km/h (<= 22 m/s), people on foot, bikes. Accelerations: cars
  2-3 m/s^2, ~8 in hard braking; people and bikes 1-3. Every mode's `MAX_VELOCITY` is above
  22 m/s (lowest: 32 m/s in triangle + TDM), so nothing aliases short of ~115 km/h. A
  target first seen above it can't be tracked: its aliased v predicts the wrong range
  (gtrack resolves this by unrolling Doppler; out of scope).
- **Detections per target**: Part G showed mostly one dot per car, person or bike,
  sometimes two for walkers. NMS (`dsp.NMS_SIZE` 3, 7x7 window, `dsp.py` `nms`) already acts
  as rough cluster: +-3 range bins (+-9 m) and +-3 velocity bins.
- **Velocity bins**: 2.02 m/s sawtooth, 1.01 triangle or TDM, 0.5 triangle + TDM.
- **False alarms**: CFAR at 1e-6 over ~90k cells, ~0.1 per CPI; clutter residue near
  v = 0; four fixed spurs at 56, 168, 337 and 360 m (`docs/rf_and_regulatory.md`, "Spurs
  riding the chirp"), fixed r with a nonzero v that differs per mode.
- **Timing**: 6-30 CPIs/s, irregular (the rate falls with detections and fake targets).
  TDM doubles CPI: recorded 22-25 CPIs/s at 128 reps (13 at 256), 13.7 with
  triangle + TDM. 6.5 delays stretch with it (walker ~1.9 s at 15 CPIs/s);
  L5 runs at these rates: test there, not at 25.

## 3. Filter choice

### 3.1 Nonlinear is not the same as manoeuvring

| Question | Means | Tools |
|---|---|---|
| Is the model nonlinear? | f(x) or h(x) is not a matrix times x | KF -> EKF / UKF -> particle filter |
| Does the target change behaviour? | the motion model is sometimes wrong | Q (`sa`) -> adaptive Q -> IMM |

Target that stops, starts or brakes is still linear: constant velocity plus random
acceleration. Q carries it. `sa` = how hard targets may manoeuvre.

### 3.2 The choices

- **(r, v): linear Kalman filter.** F linear and H = I (both measured) so KF is
  optimal. EKF or UKF reduce to same equations. Even sawtooth
  range-Doppler coupling is linear (6.3).
- **(x, y): EKF.** Constant velocity in Cartesian is linear, measurement
  (r, theta, v_r) is not. TI's gtrack uses this EKF. Jacobian is 12 closed-form
  terms (9.1). Not polar state: straight-line target is not constant-velocity in polar.
- **No particle filter**: pays only for multi-modal or strongly non-Gaussian
  uncertainty (angle-only tracking, track-before-detect).
- **UKF, adaptive Q, IMM**: only on evidence (Section 10).

### 3.3 Measured v is the advantage

Constant-velocity filter, steady state under 8 m/s^2 braking, 25 CPI/s, `sr` 0.7 m,
`sv` 0.5 m/s (numpy, 2026-11-05):

| Filter | Range lag | v lag | Output sigma_v | Mean NIS (2 = consistent) |
|---|---|---|---|---|
| r and v measured, `sa` 3 | 0.17 m | 1.18 m/s | 0.23 m/s | 9.1 |
| r and v measured, `sa` 5 | 0.06 m | 0.65 m/s | 0.29 m/s | 4.6 |
| r and v measured, `sa` 10 | 0.01 m | 0.27 m/s | 0.37 m/s | 2.6 |
| r only, `sa` 3 | 1.76 m | 5.31 m/s | 0.49 m/s | - |

- Measured v cuts lag ~tenfold: braking car shows new speed next CPI.
- At `sa` 3 hard braking puts mean NIS at 9.21 gate, track drops out.
  Normal braking (3 m/s^2) gives NIS 3. Raising `sa` costs little noise bc v is measured. **Default `sa` = 10** (5 until 2026-11-12), tuned by NIS (L0 exercise 1, L6).
- Why 10: mean NIS hides tail. On L2 tracker (30 runs each, 25 CPI/s, Pd 0.9,
  6.5's fail floor in place) share of runs keeping one ID:

  | Scene | `sa` 5 | `sa` 10 |
  |---|---|---|
  | Car braking 8 m/s^2, 15 -> 3 m/s | 67 % | 100 % |
  | Car at 15 m/s passing 30 m off (radial 7.5 m/s^2, 3.4) | 67 % | 100 % |
  | Same, 20 m off (11 m/s^2) | 0 % | 87 % |

  `sa` 15 adds nothing. 6.9's tracker tests and the delay check pass at 10, except (g) at
  seed 0 (see 6.9). A pass 10 m off (22 m/s^2) always loses ID: accepted, inside
  close-in mask.

### 3.4 Where the (x, y) EKF is weak

- **Sideways motion** seen only through theta. Cross-range noise is r * sigma_theta:
  3.5 m at 100 m and 10 m at 300 m at 2 deg. Sideways velocity comes from differencing
  positions ("r only" row above, ten times the noise). Turns and crossings lag,
  no single `sa` is both smooth and fast. Test (m) in 9.2 measures it.
- **The banana**: at long range position uncertainty is curved arc. EKF
  linearization can make filter overconfident when `r sigma_theta^2 / sigma_r` > ~0.4
  (Lerro and Bar-Shalom, 1993):

  | | 100 m | 300 m |
  |---|---|---|
  | 20 dB SNR (sigma_theta 1.8 deg) | 0.14 | 0.43 |
  | 13 dB SNR (sigma_theta 4 deg) | 0.7 | 2.2 |

  L0 exercise 3 (300 m, 13 dB): UKF lowers NEES ~30 %, not enough to switch. EKF
  stays, larger `sa` (9.1).
- **Track start**: v_r gives only radial part of velocity, sideways part starts
  with large variance. `v_r = (x vx + y vy) / r` reads (x, vx) and (-x, -vx) alike
  while x uncertain: near boresight at 300 m and 13 dB few tracks start on wrong
  sideways sign, take seconds to recover. No Gaussian filter (EKF or UKF) fixes that.
- Same geometry shows in (r, v) as apparent radial acceleration: target at speed
  s passing at distance d has `d2r/dt2 = s^2 d^2 / r^3`, up to `s^2 / r` at closest
  approach (11 m/s^2 for 15 m/s at 20 m). In (r, v) `sa` must absorb it, Cartesian state removes it.

---

## 4. L0 - reading and exercises (no board)

Read:
- [x] Labbe, *Kalman and Bayesian Filters in Python*: 
    - fundamentals
    - EKF, UKF, particle filters, IMM
- [x] TI, *Tracking radar targets with multiple reflection points* (gtrack,
  [PDF](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/1023/Tracking-radar-targets-with-multiple-reflection-points.pdf)):
    - L5 blueprint
    - EKF on (r, theta, v_r)
    - tracking via gating + scoring + allocation
- [ ] Bar-Shalom, Li, Kirubarajan, *Estimation with Applications to Tracking and Navigation*:
  (look up, don't read cover to cover) 
  - Kinematic-models chapter (discrete white-noise acceleration, DWNA: Q in 6.3, not continuous CWNA) when writing Q 
  - Consistency of state estimators (NEES/NIS and chi-square bounds) when tuning 
  - IMM only if Section 10 deems it necessary
- [ ] Blackman, Popoli, *Design and Analysis of Modern Tracking Systems*: look up the SPRT track
  score if false tracks appear.
- Optional: 
  - [ ] *Systematic Analysis of the PMBM, PHD, JPDA and GNN Multi-Target Tracking Filters* ([IEEE](https://ieeexplore.ieee.org/document/9011349/)), the four families side by side; 
  - [ ] *A Survey of Manoeuvring Target Tracking Methods* ([arXiv 1503.07828](https://arxiv.org/pdf/1503.07828)), motion models and IMM.

Tools: 
- FilterPy: 
  - for the exercises 
  - don't use in `common/tracking.py`
- Stone Soup: 
  - ([docs](https://stonesoup.readthedocs.io/)) 
  - Reference: run its JPDA on replayed detections, compare with your GNN. 
  - Metrics: NIS/NEES to tune, OSPA/GOSPA to compare trackers.

Exercises (numpy, an evening each):
1. [x] **NIS**: 
      - constant-velocity KF on one synthetic target
      - r and v measured 
      - Plot NIS over time, check mean ~2 (measurement dimension) 
      - Mistune `sa` 10x each way, watch NIS and lag
2. [x] **Measured v in association**: 
      - two crossing targets 
      - tracked with and without v measurement (how much v buys)
      - Result: with v no swaps from dv 2 m/s at `sa` 5; r only swaps up to 6-8 times
        (2-3 at matched `sa`). NMS merges first; GNN is enough.
3. [x] **EKF vs UKF**: 
      - constant-velocity target at 300 m in (x, y) 
      - measure as (r, theta, v_r) at 13 and 20 dB SNR (sigma_theta from G6 10.1)
      - Run both filters over Monte Carlo runs, compare mean NEES (4 for 4-state filter)
      - Settles whether L5 needs UKF at long range
      - Result (`ex3_ekf_ukf.py`, random heading): 20 dB both consistent. 13 dB neither in
        the first 5 s (wrong-sign start, 3.4); UKF ~30 % lower NEES, alpha flat; `sa` 10
        consistent after that, with lower RMS. EKF for L5.

Done when three exercises run and results noted.

---

## 5. L1 - SNR per detection (no board)

- Every target dict gains `snr_db`: 
  - detection cell's power over CFAR noise estimate (same cell-averaging estimate threshold uses), in dB. 
  - Triangle "both": `avg_pwr` over mean of two ramps' noise estimates (down one Doppler-aligned like `avg_pwr`)
  - up-only and down-only on their own ramp's map. 
  - TDM: on `|X_A|^2 + |X_B|^2`. Signal and noise estimate both double: per-channel SNR angle-noise formula wants (9.1), not 3 dB above it (Monte Carlo on `cfar_ca_2d`, 2026-11-11).
- `offline/profile_cpi.py` mirrors `process_cpi` and asserts it equal: change both.
- `replay --check` compares whole dicts (`offline/replay.py`, `check()` and `Player`'s per-CPI check): 
  - Problem: new key fails every older session. 
  - Solution: compare only keys recorded line has. Older sessions keep checking exact, new sessions record `snr_db` and check it too.

Done when:
  - old reference sessions still pass `replay --check` 
  - fresh session with `snr_db` passes, 
  - a fake target's `snr_db` moves 20 dB per decade of `amp`.

---

## 6. L2 - tracker in (r, v) (no board)

### 6.1 Conventions

- **Sign**: `TargetSim` moves `r = r0 + v0*t`; `test_target_sim.py` asserts `process_cpi`
  reports `v0` with that sign. So **v > 0 is receding**, `dr/dt = +v`. Confirm on
  first real recording: approaching car must read v < 0.
- **Time**: dt from CPI timestamps (live: monotonic at capture return; replay and
  playback: recorded `index.csv` time), never nominal frame period.

### 6.2 Filter interface

Filter level, not matrix level: KF, EKF, UKF and IMM plug in
without touching association or track management:

```
class TrackFilter:                 # one instance per track
    __init__(cfg), init(det)       # a track from one detection
    predict(dt)
    innovation(det) -> (y, S)      # y wrapped on circular axes
    update(det)
    state, cov                     # for the GUI and the tests

    # Batched classmethods, one pass over all tracks; the Tracker calls only these (6.8)
    predict_batch(filters, dt)
    update_batch(filters, dets) -> (v, r, nis)  # one det per filter: v unrolled, r decoupled
    d2_matrix(filters, dets) -> d2 (n_f, n_d)   # gating
    pair_d2(filters) -> d2 (n, n)               # duplicates
```

`predict` and `update` are one-filter calls of batched versions: one
code path, filter tests run what tracker runs.

Model chosen once from config: 
- `TDM_EN` = True -> EKF (or UKF) 
- `TDM_EN` = False -> KF 

One session = one config, nothing switches mid-run. Until L5 exists `TDM_EN` also gets (r, v) KF, theta ignored.

### 6.3 The (r, v) Kalman filter

```
# state variable
x = [r, v]

# process model
F = [[1, dt], 
     [0, 1]]

# discrete white-noise acceleration (DWNA, piecewise constant; "Why DWNA" below)
Q = sa^2 * [[dt^4/4, dt^3/2], 
            [dt^3/2, dt^2]]

# measurement 
z = [r, v]  
R = diag(sr^2, sv^2),  

# a track starts from one detection
P0 = R          

# kind: sawtooth detections are all "up"; triangle gives "both" (the coupling
# cancels) plus up-only ("up") and down-only ("down")
H by kind:  "up"   [[1,  k], 
                    [0, 1]]                 
            "down" [[1, -k], 
                    [0, 1]]                 
            "both" I 
where k = CHIRP_FC_HZ * T_EFF / CHIRP_BW_HZ   # ~0.012 s, dsp.md "Range-Doppler coupling"
```

- v innovation wrapped into [-`MAX_VELOCITY`, `MAX_VELOCITY`): Doppler axis
  circular (`dsp.md`). Matters only near edge.
- Defaults: 
    - `sr` = 0.7 m (sub-bin refined, bins are 3.0 m)
    - `sv` = 0.5 m/s
    - `sa` = 10 m/s^2 (3.3)
    - Fixed R to start; per-detection scaling from `snr_db` is upgrade (Section 10).
    - `sr` and `sv` cover measurement noise only. On car strongest reflection wanders
      over body (gtrack car gate +-4 m, +-2 m/s): expect L6a to need larger
      `sr` for cars (Section 10).
- **Why DWNA**: Labbe and gtrack (2.3) recommend continuous model (CWNA,
  `Q = q * [[dt^3/3, dt^2/2], [dt^2/2, dt]]`) for irregular dt. Measured 2026-11-06, 8 m/s^2
  braking, CWNA's `q` matched to `sa` 5 at 25 CPI/s, mean NIS:

  | CPI rate | DWNA | CWNA |
  |---|---|---|
  | 25/s | 4.4 | 4.4 |
  | 6/s | 3.9 | 12.3 |
  | 20-50 ms jitter | 4.2 | 4.1 |

  Manoeuvre prediction error grows as `a*dt`, so does DWNA's noise (`sa*dt`); CWNA's
  grows as `sqrt(dt)`, falls behind at low CPI rates. CWNA fits white-noise truth, not
  sustained braking or turns.

### 6.4 Association

- **Gate**: Mahalanobis `d^2 = y' S^-1 y < 9.21` (chi-square, 2 dof, 99 %).
- **Two-stage GNN**, each stage `scipy.optimize.linear_sum_assignment` on d^2 with
  out-of-gate pairs at a large cost (and dropped after assignment):
  1. confirmed tracks against all detections;
  2. tentative tracks against the detections left over;
  3. what is left starts tentative tracks, **except within a confirmed track's NMS window**
     (+-3 range and +-3 velocity bins around its prediction). A walker's second dot sits
     1-2 velocity bins off, at d^2 12-48: outside the gate, inside the window.

  Why two stages: fresh tentative track has large S so d^2 to everything small,
  in one stage steals detections from confirmed tracks. (Textbook alternative: cost
  `d^2 + ln|S|`.)
- Triangle: every `kind` is accepted, each with its own H.
- **Accepted limit**: two targets in one NMS window = one detection = one track (two
  people side by side). Angle cannot split: two virtual elements give
  one blended angle per cell (G6 10.1).

### 6.5 Track management

- **Confirm**:
  - M of N CPIs hit (3 of 4) **and** the kinematic check has passed, on a CPI with a hit (a coasting track never confirms; the check passes at age W). 
  - Tentative tracks not shown (L4 has toggle).
- **Kinematic check (`dr/dt = v`)**, i.e. the spur filter: rejects any detection stream
  whose range does not move with its v (only spurs tested, (i)):
  - Over track's history (last `W` = `TRACK_KINEMATIC_WINDOW_S`, 3 s) fit slope of *measured* r vs t
    (filter's r follows its own v, would always pass).
  - Compare with the mean measured v over the same window, unrolled to the track (6.6). Both are window's mean velocity: constant acceleration cancels exactly. Change of acceleration `da` inside window does not: leaves `d ~ 0.03 * da * W` (0.75 m/s for 8 m/s^2 braking that starts mid-window).
  - `d = slope - v_mean`, `sigma_d = sqrt(sigma_slope^2 + sigma_vmean^2)`, with
    `sigma_slope = sr / sqrt(sum((t - t_mean)^2))` (exact for any dt and misses),
    `sigma_vmean = sv / sqrt(N)`, `k = TRACK_KINEMATIC_SIGMA` (3).
    - *Pass*: `sigma_d < |v_mean| / (2k)` and `|d| < k * sigma_d`.
    - *Fail* (delete): `|d| > max(2k * sigma_d, |v_mean| / 2)`, every CPI, confirmed tracks
      too.
    - Neither: wait. Still undecided at age W: pass as stationary (too slow to tell from a
      spur within W).
  - **Why pass at 2k**: real target d ~ 0, spur (fixed r) d ~ v_mean. Two bells |v|
    apart, each needs k sigma room, so gap must hold 2k sigma. Then spur passes
    with at most Phi(-k) (k 3: 0.13 %) whatever sr, sv, CPI rate and v (Monte
    Carlo over all four, 2026-11-11). Passing once `sigma_slope < |v| / k` let up to 90 % of
    spurs through (~50 % at defaults). Leaving sigma_vmean out of condition did too
    for large sv.
  - **Why fail at 2k, not k**: check runs every CPI for track's whole life. Failing
    at k sigma deleted ~80 % of real tracks within 2 min, at 2k none (2 Phi(-2k) per CPI).
    Costs nothing on spurs: their d ~ |v| crosses 2k sigma_d when decisive.
  - **Why the `|v_mean| / 2` floor** (2026-11-12): sigma_d assumes white noise, shrinks
    to ~0.1 m/s over W so bare 2k rule fails at 0.66 m/s. Car's strongest reflection
    wanders over body (correlated range noise), braking or pass leaves `da`
    term above: real confirmed tracks were deleted. Spur d ~ |v|, real target
    d << |v|: half of |v| splits them whatever noise colour. Measured on L2
    tracker, 30 runs each, confirmed IDs per target (1 = ideal):

    | Scene | 2k only | With the floor |
    |---|---|---|
    | Car 10 m/s, 60 s, range wander 1 m rms (1 s correlation) | 10.3 | 1.0 |
    | Same, 2 m rms (2 s), `sa` 10, `sr` 1.5 | 9.0 | 1.0 |
    | Braking 8 m/s^2, `sa` 10 | 2.0 | 1.0 |
    | Passing 20 m off at 15 m/s, `sa` 10 | 2.1 | 1.1 |

    Spurs unaffected: 6.9 (i) passes, track pulled onto stronger spur by
    target passing at spur's v dies as fast (0.2 s mean, 0.9 max). Cost: stream
    whose range moves at more than half its v no longer fails, spur does not move.
  - **k alone sets the error rates**; sr, sv and the CPI rate only set the delay T, where
    `sigma_d(T) = |v| / (2k)` and `sigma_d^2 ~= 12 sr^2 / (rate T^3) + sv^2 / (rate T)`.
    At the defaults (25 CPI/s): car 15 m/s ~0.35 s, bike 5 m/s ~0.7 s, walker 1.5 m/s
    ~1.6 s; below ~0.65 m/s nothing decides within W, so 3 s.
  - Pass delay assumes sr and sv match real noise: NIS (mean 2) on real targets
    checks that (L6a). Fake targets give NIS ~0, so L3 could not.
  - Spur too slow to decide within W passes as stationary; with MTI on, one near v = 0
    sits in notch, removed before detection anyway.
- **Delete by time**, not by CPI count:
  - a tentative track after 2 consecutive misses, until it has met M of N;
  - a tentative track that has met M of N (sticky: once met, always met) and only waits
    for kinematic check: by time,
    like confirmed one. Walker waits ~1.6 s (40 CPIs), at Pd 0.9 two misses in a row
    somewhere in 40 CPIs happen ~30 % of time;
  - a confirmed track after `TRACK_DELETE_S` (0.5 s) without an update;
  - a confirmed track with |v| under one velocity bin while MTI is on: after
    `TRACK_STOP_COAST_S` (5 s), coasting with v set to 0 (stopped target should not
    drift). Person who stops keeps ID for 5 s, then gets new one. One bin is
    enough: MTI drops walker at 0.5-1.5 m/s (by SNR), inside 2.02 m/s bin.
    Checked on L2 tracker (2026-11-12, 30 runs of 60 s each):
    - Zeroing v on a miss does not shake off slow walker still detected:
      1.2, 1.5 and 1.8 m/s, MTI on, sawtooth and TDM bins, one ID in every run.
    - Capping P while it coasts (sigma_v <= one bin, sigma_r <= bin x coast time) changes
      nothing: the 4 s stop keeps the ID in 35 of 40 seeds with and without it (32 and 34
      at `sa` 10). Not worth adding.
  Tracker needs each CPI's MTI state.
- **Duplicates**: two confirmed tracks within the gate of each other for `TRACK_MERGE_N`
  CPIs (10), measured as d^2 between predicted measurements with `S = S_a + S_b`:
  delete younger.
- **Cap**: `TRACK_MAX` (100) tracks; at cap no new tentative tracks start (logged
  once). Protects CPU when MTI off in clutter (6.8).
- **`TRACK_MIN_SPEED`** (0 = off): minimum |v| to start track, for parked-car scenes
  with MTI off.
- **Accepted: a slow crossing loses one ID.** Two targets inside one NMS window merge into
  one detection for `18 m / dv`: ~3.6 s for two cars at dv 5 m/s, ~36 s for one walker
  overtaking another at 0.5 m/s. Track without detections coasts out, target
  returns under new ID. Coasting for seconds to save ID causes more wrong
  reassociations than it fixes.
- IDs are increasing integers, never reused within a run.

### 6.6 Placement

- `common/tracking.py`: 
  - pure numpy/scipy, no Qt.
  - `Tracker(cfg).update(detections, t, mti_en) -> list[Track]`, all tracks; 
  - GUI filters by status.
  - no FilterPy
- `Track`: 
  - Content: id, status (tentative / confirmed), filter (state, covariance), hits, misses,
  time of last update, age, last detection's `snr_db` (for track list), W
  (3 s, trimmed by time) history of measured `(t, r, v)` (plus `x, y` in L5) for
  kinematic check and ~2 s tails,
  with v unrolled to track (predicted v + wrapped innovation, so track that speeds
  past `MAX_VELOCITY` keeps passing check), and last update's NIS (written each CPI
  by L3's `replay`).
  "Coasting" = confirmed and not updated this CPI.
  - Size: history is `deque(maxlen=...)`, ~19 kB per track as Python tuples (90
    entries of 5 floats, measured), ~2 MB at `TRACK_MAX`. Nothing grows with age.


### 6.7 Config (group `tracking`; the GUI rows come for free)

| Field | Default | Unit |
|---|---|---|
| `TRACK_EN` | True | |
| `TRACK_STD_A` | 10 | m/s^2 |
| `TRACK_STD_THETA_MIN_DEG` (L5, 9.1) | 0.5 | deg |
| `TRACK_STD_A_XY` | 10 | m/s^2 |
| `TRACK_STD_R` | 0.7 | m |
| `TRACK_STD_V` | 0.5 | m/s |
| `TRACK_CONFIRM_M` / `TRACK_CONFIRM_N` | 3 / 4 | CPIs |
| `TRACK_KINEMATIC_SIGMA` | 3 | sigma |
| `TRACK_KINEMATIC_WINDOW_S` (W) | 3 | s |
| `TRACK_DELETE_S` | 0.5 | s |
| `TRACK_STOP_COAST_S` | 5 | s |
| `TRACK_MERGE_N` | 10 | CPIs |
| `TRACK_MAX` | 100 | tracks |
| `TRACK_MIN_SPEED` | 0 | m/s |

Gates (9.21, 11.34) are chi-square constants, not config.

### 6.8 Cost

CPI budget ~33 ms, `process_cpi` takes ~25: tracker gets few ms at most.
Measured 2026-11-12 on the L2 tracker, 98 confirmed tracks, Pd 0.9, 2 false alarms per CPI:

| Version | ms per CPI |
|---|---|
| Per-track Python loop | ~10 (kinematic refit ~1/3, 2x2 numpy calls ~1/2) |
| Batched over tracks + kinematic check on running sums | **~1.5**, identical output |

- Batched: classmethods of 6.2, one numpy pass for all tracks.
- Running sums: `[n, t, t^2, r, t*r, v]` per track, t relative to its birth, added on
  append and subtracted on drop: O(1) per CPI. Drift over a 24 h track: 1e-5 m/s.
- Left: gathering x and P from tracks ~6x per CPI; struct of arrays
  would remove it if needed.
- L5's EKF must batch same way: per-track loop measured ~45 us per track
  (2026-11-05), ~5 ms at `TRACK_MAX` before track management.

### 6.9 Tests (`tests/test_tracking.py`, `__main__` asserts)

Synthesize detection streams from ground-truth kinematics with seeded Generator:
measurement noise at (`sr`, `sv`), Pd = 0.9, ~2 false alarms per CPI uniform over the map,
dt jittered over 20-50 ms.

- (a) One target: one confirmed track, the same ID for 20 s, RMS range error below `sr`.
- (b) Two targets crossing in range, more than 3 velocity bins apart: the IDs do not swap.
- (c) False alarms only: no confirmed track (or fewer than one per minute).
- (d) Target vanishes: track deleted within `TRACK_DELETE_S`.
- (e) Fixed vs jittered dt: the same tracks.
- (f) Slow crossing, under 3 bins apart, generator emitting one detection (the
  stronger) while both targets share 7x7 window: no swap; at most one ID lost.
- (g) Stop and go, MTI on: walker stops, detections cease while |v| in
  notch. 4 s: same ID. 6 s: new ID.
- (h) Second dot: a walker with an extra detection 1-2 velocity bins off in 30 % of CPIs:
  one confirmed track.
- (i) Spurs: fixed r with v = 2, 10 and 40 m/s at Pd 1, 60 s x 20 seeds per spur: at
  most 0.5 % of spur-born tracks confirm and none stays confirmed 1 s (measured 0 / 0.29 /
  0.13 %, ~0.55 s: the check's Phi(-k) pass, then r runs off at v and the track times
  out; the pre-2026-11-14 leak gave 3 % at 2 m/s). Then
  reference sessions (`data/sessions/20261102-19*`, real RF, all four spurs) through
  tracker: no confirmed track sits at spur range for 1 s (fake targets pass through
  them, spur stays while its v says it moves). They live on laptop; this
  part skips with message where absent.
- (j) Consistency: one target, truth random acceleration drawn from
  N(0, `sa`^2) each CPI and held over it (DWNA model): mean NIS inside 95 %
  chi-square band for 2 dof.
- (k) Triangle kinds: mix of "up", "down" and "both" from one target: one track, range has no `k*v` bias.
- Confirmation delay: a walker at 1.5 m/s and a car at 15 m/s confirm within 1.25x the 6.5
  delay T computed from the config (median; p90 within 2x). At the defaults ~1.6 s and ~0.35 s.

Field cases (added 2026-11-12; (a)-(k) use white noise and gentle motion). Each over ~30
seeds, as a share of runs:
- (p) Hard braking: a car at 15 m/s brakes at 8 m/s^2 to 3 m/s: one ID in >= 90 %.
- (q) Passing: car at 15 m/s on straight line 30 m off boresight, in (r, v):
  one ID in >= 90 %.
- (r) Coloured range noise: car at 10 m/s for 60 s with AR(1) range error of 1 m rms,
  1 s correlation, on top of `sr`: one ID in >= 90 %.
- (s) Spur hand-over: walker (1.5 and 2 m/s) hands confirmed track to stronger
  fixed-r stream of own v (+-0.5 m/s) starting at its r, one detection while
  both share 7x7 window. Once walker clear, track sits on spur no later
  than `TRACK_KINEMATIC_WINDOW_S` after hand-over, in >= 90 %. Not 6.5 delay T:
  window still holds walker's motion, so floor fails track once spur data
  fills about half of it (~1.5 s at any v). From ~3 m/s gate drops spur first (same
  with check off), so faster targets do not test check.
- (g) is seed-fragile: at 2 false alarms per CPI the 4 s stop keeps the ID in 35 of 40
  seeds at `sa` 5 and 32 of 40 at 10 (38 and 40 at 0.1 per CPI), and seed 0 fails at 10.
  Assert a share (>= 70 %), not one seed.

Done when (a)-(k), (p)-(s) and the delay check pass.

---

## 7. L3 - app, playback, replay

- **Worker**: owns tracker (state across CPIs), calls
  `tracker.update(targets, t_cpi, mti_en)` right after `process_rx_data` with CPI's
  capture timestamp (one recorder writes to `index.csv`, so replay reproduces it)
  and MTI state, rebuilds it on RE-CONFIGURE (incl. revert).
  Fake-target edit does not rebuild it: old tracks coast out.
- **New signal `tracks`**: snapshots (plain dicts or copies), never live `Track`
  objects (worker keeps mutating them). With `TRACK_EN` off there is no tracker and no
  signal. Built (8.1): `(snapshots, capture t)`, and `results` carries the capture t too.
- **Playback**: `PlaybackWorker` owns its own tracker, runs it on recorded times and
  emits `tracks`. Seek resets tracker, warms up again from new
  position.
- **Replay**: default output is one JSON line per CPI with tracks, incl. NIS, for
  offline tuning (L6). `--track` runs tracker on session recorded without it;
  `--set TRACK_X=V` (repeatable) overrides tracking fields only, so the detections stay
  exact. `--check` stays detections-only.

Done when each loopback fake target gives one stable track live, `replay` output
deterministic (two runs, identical output), and fps cost measured against K1
table in `TODO.md`.

---

## 8. L4 - GUI (layout A)

Build changes in 8.1. Tabs: Tracks, Signal, History, Config.

**Tracks tab**
- One toolbar row: MTI, Detections, Tentative, Up/Down, Record and notes field. Replaces
  checkboxes under plots.
- Left, ~60 %: Sector-PPI. With TDM off, range-velocity plot takes this slot,
  right column holds only track list.
- Right top: range-velocity plot, tracks and detections, drawn over up-chirp RD
  map, dimmed: moving noise floor shows radar live. In playback magenta rings
  for recorded detections stay here.
- Right bottom: track list. Confirmed tracks only, sorted by track number so rows do
  not jump. Columns: ID, r, v, az (TDM only), SNR, age. Current RCS column goes:
  nothing fills it.

**Tracks on the plots**: appear automatically once confirmed, as label with ~2 s
tail. One colour for all (green), red while approaching (v < 0), blue while receding;
colour follows track's v, with hysteresis (in at 0.5 m/s, out at 0.3). Coasting tracks
dimmed (e.g. person stopped in MTI notch). Tentative tracks hidden unless
toggle on.
- **Track number**: assigned at confirmation (`num` in the snapshot: T0, T1, ...). `id`
  stays the birth ID, spent at 23-40/s.
- **PPI before L5**: track sits at (filtered r, theta of last detection), so it
  jitters sideways by angle noise. GUI takes `x`, `y` from snapshot once L5
  adds them.

**Detections**: faint dots fading over ~1 s; the Detections toggle hides them.

**Selecting**: click track in either plot or list. Gets yellow ring and
thicker tail in both plots, row selected; keeps direction colour and
stands out in History tab.

**Other tabs**
- Signal: up and down RD maps on top, spectrogram(s) below (one in fabric mode).
- History: tracks over range-vs-time and velocity-vs-time images, coloured as on
  plots; selected one as yellow line.

**Speed**: GUI shares GIL with worker. Old Radar tab cost ~13.5 ms per CPI
at 20 detections and ~25 ms at 100 (table below). So: every CPI taken in, only
current tab drawn, tables refresh at <= 5 Hz. Budget for one Tracks-tab draw: 8 ms at 20
detections per CPI + 10 tracks with TDM, 15 ms at 100 + 96 with Tentative on.

Done when live and playback show layout with fake targets tracked in loopback, at no
lower CPI rate than before (45.8 CPIs/s, L3).

### 8.1 As built

Built 2026-11-15 (8224403, 141e42f to 7b8c0c6, then the History tab). Rules in
`.claude/rules/app.md`. Spec above stands, except:

- **Draw rate**: adaptive instead of fixed ~30/s (user's choice): GUI takes ~25 % of
  time whatever on screen.
- **`tracks` signal** carries the capture time too, `(snapshots, t)`; `([], None)` clears.
  `TRACK_EN` defaults to True.
- **Detection dots**: coarse ~5 px image per plot, not scatter. Blocky; kept (user's
  choice). Four age steps at alpha 0.3 / 0.2 / 0.12 / 0.06.
- **Track list**: default (white) Qt style (user's choice). Coasting rows are grey.
- **History**: detections are white at 50 %, because yellow is the selection colour.

Known limits:
- History: tracks arriving before very first map not written (one CPI).
- T-numbers have gaps: merged-away duplicate takes its number with it.
- Profiler's draw leaves out track-list repaint (5 Hz, ~6 ms each, ~3 % of
  time).

Profiler, `python -m offline.profile_gui --tracks 10`: laptop (Ryzen 5 4500U), offscreen,
1600x900, 128 x 707 map, median ms at 0 / 20 / 100 detections per CPI.

Before (WP1 baseline: the old Radar tab, drawn every CPI):

| Mode | intake | paint |
|---|---|---|
| Sawtooth | 0.5 / 2.3 / 8.3 | 1.7 / 8.0 / 9.0 |
| TDM | 0.6 / 2.4 / 8.7 | 2.3 / 8.2 / 9.3 |
| Triangle + TDM | 0.6 / 2.4 / 8.4 | 3.9 / 10.0 / 11.2 |

After (Tracks tab, 10 confirmed tracks). Intake per CPI, draw per draw; draws/s is
rate adaptive interval settles at, duty = draw x draws/s:

| Mode | intake | draw | draws/s | duty |
|---|---|---|---|---|
| Sawtooth | 0.3 / 0.4 / 0.4 | 7.5 / 8.3 / 8.4 | 30 / 30 / 30 | 23 / 25 / 25 % |
| TDM | 0.4 / 0.5 / 0.8 | 8.1 / 9.2 / 9.5 | 30 / 27 / 26 | 24 / 25 / 25 % |
| Triangle + TDM | 0.4 / 0.4 / 0.6 | 7.9 / 9.5 / 9.3 | 30 / 26 / 27 | 24 / 25 / 25 % |

- Other tabs, 10 tracks: History ~10.5 ms per draw, Signal 5.2-5.7 ms.
- 96 tracks with Tentative on: ~17 ms per Tracks draw at ~15 draws/s, still ~25 %.
- 8 / 15 ms budget missed a little (9.2 and ~17 ms): costs draw rate, not CPI rate.
- GUI share at ~47 CPIs/s (sawtooth; TDM runs slower): before 48-58 % at 20 detections and
  81-92 % at 100; after ~27 % and 27-29 %.

Board 2026-11-16 (sawtooth, loopback /8, 3 fake targets, tracker on, Record on, ~3
detections per CPI), from the sessions' `index.csv`:

| Tab | CPIs/s | Loop median | Loop p90 | Loops > 30 ms |
|---|---|---|---|---|
| Tracks | 40.6 | 21.5 ms | 33.2 ms | 23 % |
| Signal | 42.3 | 23.2 ms | 26.6 ms | 4 % |
| History | 44.3 | 21.1 ms | 28.8 ms | 9 % |

- All under L3's 45.8; accepted. How 45.8 was measured (Record, machine) not recorded.
- Fastest 10 % of loops took 20.6 ms, 17.5 ms on 2026-11-14 (1 fake target, tracker
  off): ~3 ms per CPI is worker side (target synthesis, tracker), not drawing.
- Tracks tab adds ~2 ms per CPI over History: its draws (~8 ms, ~27/s) hold GIL
  while worker waits. If rate matters later: record on Config tab (draws
  nothing) for ceiling, then raise draw-cost multiplier 4 -> 6 (GUI <= ~17 %).
- TDM and triangle + TDM: layout, selection and playback checked, rates not recorded.

---

## 9. L5 - tracker in (x, y) (no board to build it)

### 9.1 Model

- State `[x, y, vx, vy]`, constant velocity. `x = r sin(theta)`, `y = r cos(theta)`:
  radar at origin, y along boresight, theta > 0 towards antenna B (`CLAUDE.md`).
- Q: 6.3 block on (x, vx) and on (y, vy), with `TRACK_STD_A_XY` (10, from L0
  exercise 3: covers linearization error). Cartesian state removes passing
  geometry that set (r, v) value (3.3), so tune the two apart in L6.
- Units: `theta` in target dicts is degrees; filter works in radians.
- Measurement and Jacobian:

  ```
  h(x) = [ r = sqrt(x^2 + y^2),  theta = atan2(x, y),  v_r = (x vx + y vy) / r ]
  H = [ [ x/r,                 y/r,                 0,   0   ],
        [ y/r^2,              -x/r^2,               0,   0   ],
        [ y(vx y - vy x)/r^3,  x(vy x - vx y)/r^3,  x/r, y/r ] ]
  ```

- R per detection: `diag(sr^2, sigma_theta^2, sv^2)`, with
  `sigma_theta = 1 / (pi cos(theta) sqrt(SNR_ch))` rad (G6 10.1) and
  `SNR_ch` = `snr_db` (5). Triangle + TDM "both" sums two looks (up and down phasors):
  sigma_theta / sqrt(2). Floor sigma_theta at `TRACK_STD_THETA_MIN_DEG` (0.5 deg) for
  calibration error.
  - Clamp `cos(theta)` at 0.5: theta is measured one, near +-90 deg (spurs read
    60-75 deg) R would blow up.
  - 0.5 deg suits fake targets. On air expect 1-2 deg: psi0 set by walking reflector
    (G6 10.2), turntable curve leaves residual, near car wider than
    thermal sigma (4.5 m at 30 m is 8 deg). L6b sets it by NIS.
- Innovations: theta wrapped to [-pi, pi), v_r wrapped as in 6.3. Range row carries
  per-kind coupling of 6.3 (`r + k v_r` for "up").
- Start from one detection: position from (r, theta); velocity = v_r along line of
  sight, sigma `sv`; sideways velocity unknown, sigma ~10 m/s; rotate that covariance into
  (x, y).
- Gate 11.34 (chi-square, 3 dof, 99 %). Association, track management and kinematic
  check (on r and v_r) unchanged.
- **Stop-coast changes** (6.5 sets v to 0 below one bin with MTI on). Notch is on
  *radial* speed; in (x, y) target can sit in it while moving: walker at 1.5 m/s
  has |v_r| < 0.5 m/s whenever heading within ~20 deg of sideways, for as long as
  that lasts (~14 s around closest approach on straight pass 30 m off). So: if
  track's speed `hypot(vx, vy)` under one bin it stopped: zero velocity. Otherwise
  crossing: coast on its velocity for `TRACK_STOP_COAST_S`. Sideways walker still
  outlasts 5 s, comes back under new ID. Accepted, it is what MTI costs. Test (o)
  with MTI on shows it.

### 9.2 Tests (same file)

- (l) Straight-line target at 100 m, 20 dB: mean NEES <= ~4 over Monte Carlo runs
  (under 4 is price of `sa` 10).
- (m) **Turn**: car at 15 m/s turning 90 deg at 100 m. Report sideways lag and
  NIS through turn. Test decides adaptive Q, CA model or IMM (Section 10).
- (n) **Long range**: 300 m at 13 dB, random heading (`ex3_ekf_ukf.py` is the template):
  mean NEES under 95 % band's upper edge after first 7.5 s (one-sided: truth `sa` 5
  vs filter 10 puts it below 4 by design, only overconfidence fails). Start-up bump
  expected (3.4):
  at TDM rate (~15 updates/s) wrong-sign starts take ~7.5 s to recover (ex3's 5 s
  was at 25/s).
- (o) Target crossing beam at 30 m: one track, no ID loss.
  - Car at 15 m/s, MTI off and on: one ID both ways (in notch ~0.1 s).
  - Walker at 1.5 m/s, MTI on: ID lost around closest approach (9.1). Report
    gap and how often coasting velocity is zeroed (report only, 9.3).
- Run (l)-(o) at the TDM rate (dt 55-75 ms) and at the recorded 23 and 14 CPIs/s
  (Section 2), not at L2's 20-50 ms.

Done when (l)-(o) pass, or failures understood and resolved through Section 10,
and loopback fake targets with `theta0` track live on PPI.

### 9.3 As built

Rules in `.claude/rules/tracking.md`. The spec above stands, except:

- (o) walker report-only: at TDM bin stop rule cannot tell 1.5 m/s walker
  from stopped one (Section 10).
- (m) needs no Section 10 upgrade: position holds, only heading lags (sideways
  velocity off by up to ~6 m/s for few seconds). NIS stays ~3 through turn, so
  NIS-triggered adaptive Q would never fire; if lag matters in L6b, try CA or IMM.
- Uncalibrated angle (psi0 not set, TX1 -> RX1 leak): on the `20261121-12*` / `-13*`
  runner sessions 13-52 % of confirmed-track misses are detections in the (r, v) gate with
  theta 5-15 deg off, so the EKF splits tracks the KF holds. A 4-8 deg
  `TRACK_STD_THETA_MIN_DEG` recovers most of it; L6b sets it by NIS once psi0 is set.

---

## 10. Upgrades - only when the data demands them

| Symptom (tests or recordings) | Add |
|---|---|
| NIS spikes at manoeuvres, tracks lag (test m, recordings) | Adaptive Q (Labbe's continuous adjustment: scale Q up when the NIS passes ~4-5, well under the gate) or an IMM (a quiet CV model plus an agile one), or a constant-acceleration (CA) state `[x, y, vx, vy, ax, ay]` (gtrack's default) |
| EKF NEES inconsistent after track start (test n, L6b) | UKF behind the same interface (~30 % lower NEES at 300 m, 13 dB) |
| NIS depends on SNR | R scaled per detection from `snr_db` |
| NIS high on cars, normal on walkers (L6a) | A target-extent term in R (gtrack's dispersion `C_D`, estimated per track) |
| Theta NIS high on near cars, normal far out (L6b) | An extent term in R's theta: `(width / r)^2` added to sigma_theta^2 |
| Slow tracks on trees and bushes in wind (pass as stationary after W) | `TRACK_MIN_SPEED`, then the 2-pulse canceller (`TODO.md`, open small items) |
| Crossing walker's velocity zeroed while coasting in TDM (speed estimate +-0.5 m/s vs the 1.01 m/s bin; the check also fires on single misses while still detected; test (o) prints the shares) | P-aware stop test or threshold margin in `stop_if_slow`; decide on L6b data |
| L5 tentative tracks (sideways sigma 10 m/s) grab clutter | Cap the gate's size in metres (gtrack's `DepthLimit`, `WidthLimit`) |
| Duplicate tracks on one car or person | NMS Doppler window in m/s instead of bins (TDM doubles micro-Doppler in bins; this changes detections, so `replay --check` on older sessions needs the old setting), then clustering (DBSCAN in (r, v), or gtrack's centroid) |
| Tracks swap when targets crowd | JPDA |
| Many false tracks | SPRT track score (Blackman), or a minimum `snr_db` to start a track (gtrack's `setSNRThre`) |
| Weak far targets never confirm | Track-before-detect (research topic, skip) |

Adaptive Q must trigger before gate rejects detection, else track lost with
Q unchanged. Clutter associated to track looks like manoeuvre, can trigger it too.

---

## 11. Troubleshooting

- **Track IDs swap on crossings** -> gate too wide or `sa` too large. v normally separates
  crossing targets.
- **Tracks drop out during braking** -> `sa` too small: mean NIS sits near gate
  (3.3).
- **A car's ID changes every few seconds, walkers hold** -> the kinematic fail on
  non-white range noise (6.5's floor missing), or `sr` too small for cars.
- **Detections fade at same ranges on every pass** -> ground bounce, not
  tracker (Section 12).
- **A second track behind a car, same v, weaker** -> a multipath ghost. It obeys
  `dr/dt = v`, so the kinematic check passes it (Section 12).
- **Walkers take long to confirm** -> compare with the 6.5 delay T: it grows with k, sr and
  sv and with a lower CPI rate.
- **A spur confirms** -> too slow to decide within W (treated as stationary), or `sr`/`sv`
  are smaller than the real noise (mean NIS above 2).
- **Two tracks on one walker** -> second dot falls outside gate (Section 10).
- **Velocities mirrored** -> sign convention (6.1).
- **Angle tracks lag sideways on turns** -> expected (3.4); test (m) and Section 10.
- **The EKF drops tracks the KF holds** -> angle rejects: real theta noise above the floor
  (psi0 not set, leak). Raise `TRACK_STD_THETA_MIN_DEG` (9.3).
- **Tracks restart after seek** -> expected: playback resets tracker.

## 12. L6 - real targets

- **L6a, (r, v), on K6's recordings** (Phase 6 field day 1: cars, people, bikes, a quiet
  stretch; software mode and fabric /8):
  - approaching car reads v < 0;
  - tune `sa`, `sr`, `sv` by NIS (`replay --track --set TRACK_STD_A=...`): mean NIS ~2 on steady targets, per
    class (cars likely need a larger `sr`, 6.3);
  - count detections per target (one dot or several) against the Section 10 rows;
  - spurs never confirm;
  - IDs hold in normal traffic; slow crossings lose IDs only as documented in 6.5.
  - Expected, not bugs:
    - **Multipath ghosts confirm.** Bounce off wall or second car is longer path
      with consistent Doppler: obeys `dr/dt = v`. Note how often; fix (ghost =
      same v, longer r, weaker, appears and dies with parent) out of scope.
    - **Fades at fixed ranges.** Direct and ground-bounced paths cancel where
      `R = 2 h_radar h_target / (n lambda)`: for 1.5 m and 1.0 m, at 58, 29, 19 m...
      Beyond 58 m there is one last lobe (peak ~116 m), then the R^-8 fall-off (G6 1.3).
      Person spans many heights, blurs it; car's low reflection points do not.
      K6's range walk (G6 7, step 5) shows ripple in `snr_db`. Walker can sit in
      fade longer than `TRACK_DELETE_S`: count those ID losses before raising it.
    - **Slow tracks on vegetation** in wind (Section 10).
  - K6's padded recording (G6 7, step 6) is SNR field day 2 will have: check
    confirmation and ID hold survive there, not only at grid's 30 dBi.
- **L6b, (x, y), on field day 2's recordings** (patches on air, TDM, psi0 set): person
  walking known line and car along road trace their paths on PPI; NEES and NIS
  are sane; sideways lag is judged against test (m).

Done when both hold. Phase 7 closes then.

## 13. What moved from Phase 6

K3 became L1-L4; K11's tracker became L5; K11's field day 2 stays in Phase 6, feeds L6b.
G6 13.3 (tracking reading) became Section 4, and the 2026-09-30 research note
`docs/tracking_algorithms.md` was folded into Sections 2-4 and 10.
