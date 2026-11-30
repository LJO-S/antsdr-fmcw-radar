
# TODO

---------------------------------------------------------------
Ludvig's DO-NOT-FORGET:
- Range IF filter
- 0 Angle with splitter
- Angle tracker with fake targets

---------------------------------------------------------------

# Order
1. Start on angle estimation:
2. SMA Tee?
3. Fix 3D-case and order the case parts + JPH shit

# Roadmap

Roadmap for the FMCW radar.

**This file tracks unfinished work only.** Completed parts get one line; design
conclusions go to `.claude/rules/` (area) or `CLAUDE.md` (project-wide) per the close-out
rule in `CLAUDE.md` - no narrative here.

Current state (2026-11-16): Parts A-G and I done. **Parts K (Phase 6) and L
(Phase 7, tracking) active**:
K0-K2, K4, K5, K7, K8, K10, L0-L4 done. FMC5 (TDM +
`tx_sel` on J30) on hardware; fabric /8 ran on cable RF (K7 bench, K10) not
on air (K6). K9 boards arrived 2026-11-09, S-params measured, turntable next.
**Next: K6 on first dry day** - only source of real data for L6a; tracker tuned on
synthetic noise until then. Meanwhile K9 turntable, then L5 (PPI takes x, y from it).
Part H deferred. Part J (`docs/archive/optionals.md`) blocks nothing, can run in parallel.

---

## Done

- **A - offline consolidation**: detector self-test, `config.py` as the source of truth.
- **B - online scaffolding**: `sdr.py`, `capture.py`, `processing.py`, `app.py`.
- **C - GUI + runtime reconfiguration**: generated config tab, RE-CONFIGURE with revert.
- **D - moving fake targets**: `online/target_sim.py`.
- **E - DSP hardening**: MTI + live checkbox, 5.8 GHz at 128 reps, close-in CFAR mask.
- **F - cable loopback, first real RF**: `CFAR_MASK_N`, MGC window, leakage shape.
- **G - antennas, no PA** (2026-08, software mode): TX sector + RX grid ~1.5 m apart;
  cars, people on foot and bikes detected with every setting at its default (close-in
  mask, MTI, gains). Video recordings only, no IQ data. Isolation experiments skipped.
- **I - HDL offload** (2026-07-27 to 2026-09-26): register bank (I1), chirp NCO (I2),
  I3 skipped (the capture jitter was in the RX/DMA path), fabric dechirp with
  loopback delay 34 (I4), `fabric_ctl.py` + worker wiring (I4b), fake targets on the
  IF stream (I4c), /8 halfband decimation (I5), no frame sync in the fabric path (I6).
  Conclusions in `.claude/rules/hdl.md`, guides in `docs/archive/`.
- **Host DSP pass**: CFAR `box_sum`, circular Doppler axis,
  log-power sub-bin, velocity axis on `T_EFF`, ~20x faster fake-target synthesis, range
  FFT padding skipped. Rules in `.claude/rules/dsp.md`. Reference sessions
  `data/sessions/20261102-19*` (real RF, fake targets: TDM sawtooth, triangle + TDM,
  MTI toggle, software mode), all `replay --check` OK.

## Open small items

- [ ] MTI beyond mean subtraction: 2-pulse canceller (`x[k] - x[k-1]`, wider notch,
      3 dB SNR cost), then exponential-average clutter map. Part G field test
      needed no change, so only if clutter becomes a problem.
- [ ] Frame sync (software mode): earliest-peak-above-threshold lock instead of argmax.
- [ ] 1/R^2 amplitude realism via `soft_model.add_amplitude`.
- [ ] Offline soft model runs with MTI_EN both ways (detector self-test regression).
- [ ] I5b - ADI FIR reclaim, deferred until a fabric FFT runs short of DSPs (99/220
      used; range + Doppler FFT ~10-35, 2D FFT bound by corner-turn
      BRAM not DSPs). Delete four unused ADI FIRs (44 DSPs; recipe in archived
      Phase 5 guide, Section 4.2 - easy to miss: `logic_or/Op1 <- dac_valid_i0`, and
      `rm` e200 `.dtb` after dtsi edit). Halfband fold done (folded FIR,
      48 -> 24). Done when software mode and `dechirp_verify.py --ab` still pass.
- [ ] Spur source (`docs/rf_and_regulatory.md` "Spurs riding the chirp"): halve
      `CHIRP_BW_HZ` (spur ranges double, targets stay), then power board from
      another supply (which family is external).

---

## Part K - Phase 6: RF bench, patch antennas, 2T1R angle (active)

Spec: `docs/AntSDR_Phase6_Antennas_Angle_Guide.md` ("G" = its sections).
Rewritten 2026-09-28: angle from two switched TX antennas (2T1R TDM), not two
receivers - 2R2T caps E200 at 30.72 MSPS = ~6 m bins (G1.2). Phase is for
learning RF: VNA, soldering, RF component, antennas. Software lane first; order
RF kit (K4, K5) meanwhile. Each lane starts with its reading in G13.
Fabric FFT/CFAR not planned - decision gate in G11. Tracking (K3, K11 tracker)
moved to Part L 2026-11-05.

- [x] K0 - 2R2T boot check (2026-09-28): boots, fabric transparent, FS capped at
      30.72 MSPS, which moved the angle plan to 2T1R. Fallback in G App. B,
      details in `.claude/rules/hdl.md` "2R2T mode".
- [X] K1 - profile the host (G2), `offline/profile_cpi.py` (2026-09-28, fabric /8,
      sawtooth): `process_cpi` ~25 ms whatever the fake-target count K (CFAR 19 ms of
      it); `apply_if` ~2.5 ms per fake target (7 ms at K 0, 131 at K 50), so ~30 CPI/s
      at K 0 and 6 at K 50. Triangle + MTI doubles both. The optionals moved to the
      host DSP pass (Open small items); the GUI slot was dropped (2026-10-30: ~5 ms
      at 20 detections, in the GUI thread).
- [X] K2 - recorder + replay (G3, 2026-09-29): `online/recorder.py`, `offline/replay.py`
      (`--check` exact on a 60 s loopback session), `offline/playback.py`.
- K3 - tracker in (r, v): moved to Part L (L1-L4), 2026-11-05.
- [x] K4 - VNA basics (G5), LiteVNA-64: owned gear predicted, measured.
- [X] K5 - soldering + J30 header (G6): fitted, GPIO_00-07 = sysfs 995-1002 (2026-10-13).
- [ ] K6 - field day 1 (G7, needs K2, weather): COTS only; delay sweep (expect
      61 +-1), software vs fabric /8; record everything; flip the
      `FABRIC_DECHIRP_EN` default. Gaps filled 2026-11-12:
  - [ ] MTI off for the static corner reflector (MTI removes it); find it by A/B (G7 step 1)
  - [ ] Range walk: a person out along boresight until lost, and back; `snr_db` vs range
        (G7 step 5)
  - [ ] The same plus a few cars behind a VAT-15A+ on RX: patch-class SNR, tests G1.3
        (G7 step 6)
- [X] K7 - TX switch (G8, 2026-10-19): HMC849A, FMC5 (`tdm_en`, `tx_sel` on J30); A/B 30 dB
      both ways incl. triangle + TDM, floor = the E200's TX1 -> RX1 leak
      (`hardware/bench_measurements.md`).
- [X] K8 - single patch on FR4 (G9.3): sim, fab, SMAs, VNA, eps_r. Closed 2026-10-23
      (`scripts/antenna_design/results.md`, K8 "Measured"): patch eps_r **4.61** (launch
      removed), line pair 4.85 (eps_eff 3.83, lambda_g 26.4 mm, 0.0195 dB/mm, tan d
      0.018-0.019). The 0.24 gap misses the 0.1 target; the lines' value is taken as a
      setup artefact (unverified) and K9 is designed at **4.6**. The patch value is
      robust to launch differences (4.37-4.65). SMA launch S11 -6 to -8 dB (sim -33),
      cause open (not fixed for K9).
- [ ] K9 - columns + bench (G9.4-9.5): TX 2x(1x8) at lambda/2, RX 1x8; S11,
      coupling, isolation vs spacing, gain +-1 dB, pattern + A-B phase vs angle.
      Re-tuned at eps_r 4.6 2026-10-23 (`results.md`, K9; run files in
      `scripts/antenna_design/column/`): 10.8 dBi, S11 -18 dB, tilt -0.7 deg.
      Boards (KiCad + Gerbers in `scripts/antenna_design/tx/`, `rx/`) measured on the VNA
      2026-11-09 (`results.md`, K9 "Measured"): batch eps_r **~4.8** not 4.6 (witness
      tab) -> expect 1.5-1.8 dB less gain, ~5 deg tilt at 5.8 GHz. Column S11 -6.5 to
      -8.4 dB worst in band (launch; S11 cannot set fc), coupling A-B -25.8 dB. Cut witness
      tab off only after turntable calibration (9.5).
      Turntable (9.5) on the LiteVNA, not the E200: recipe in
      `scripts/antenna_design/k9_turntable.md` (2026-11-02; **not in git and not on the
      desktop as of 2026-11-12**: commit it from the laptop). In the radar the E200's
      TX1 -> RX1 leak lands ~1 range bin from the path, common to A and B and only ~5-10 dB
      under it (estimate from K7): psi off by tens of deg; under 1 deg at 30 deg needs it
      ~30 dB down. VNA gives the curve's shape. Radar adds one offset, constant to
      ~1 deg of psi (E200 TX1 port against switch's state-dependent RFC match,
      -8 / -10 dB): psi0, set on field day 2 (K11) from a corner reflector carried
      radially along boresight at >= 1.5 m/s, >= 20 m out, MTI on (moving, so MTI removes
      leak, TX-RX coupling and clutter from its cell). K10's cable test skipped step 0
      and in-rig VNA, so offset model unconfirmed: psi0 comes from the field.
  - [ ] Elevation cut on the turntable (`k9_turntable.md` 8): gives tilt -> fc (window in
        `CLAUDE.md`) and mount tilt
  - [ ] Gain by the two-antenna method on the VNA too, not the E200: same leak (G9.5)
  - [ ] Redo the TX gain with the measured gain and the switch's 3.0 dB: sim says 0 dB,
        ~12 dBm EIRP, 2-3.5 dB under the cap (G1.3, G9.6)

- [x] K10 - angle on the host (G10.1, 2026-10-29..11-02): `dsp.tdm_phasor` +
      `estimate_angle`, `FakeTarget.theta0`, Sector-PPI. Fake targets at +-30 deg within
      1 deg at 0 and +-20 m/s, sawtooth and triangle (`test_target_sim.py`); TDM adds ~3 ms
      to `process_cpi`, `apply_if` doubles. Cable test (sessions `20261102-201835` pad,
      `-211213` baseline, `-212202` saver): sign confirmed (`CLAUDE.md`), psi std ~0.03 deg,
      no A/B offset; the saver step read 19 deg over its bare VNA phase, in-rig VNA and
      step 0 skipped. Rules in `.claude/rules/dsp.md`.

- [ ] K11 - field day 2 (G10.2): patches on air, one change at a time. psi0 first,
      from the walked corner reflector (K9). Records the sessions L6b validates on;
      the (x, y) tracker itself moved to Part L (L5).
  - [ ] **TX gain at every TX antenna swap**: ~-5 dB for the sector, 0 dB for the patches.
        0 dB into the sector is ~20 dBm EIRP, 6 dB over the cap (G9.6)
  - [ ] psi0 to +-3 deg of psi is enough: an error is mostly a rotation of the map (G10.2)
  - [ ] Short on SNR: the sector (V port) as RX, +5 dB over the column (G10.2)

---

## Part L - Phase 7: tracking (active, in parallel with Part K)

Spec: `docs/AntSDR_Phase7_Tracking_Guide.md` ("G7" = its sections). Split out of
Phase 6 on 2026-11-05. L0-L5 run now; L6 waits on K6 and K11. The `20261102-19*`
reference sessions (spur test, L1 check) are on the laptop and the desktop.

- [x] L0 - reading + exercises (G7 4, 2026-11-09): `scripts/tracking/`. GNN is enough;
      EKF for L5 with `sa` 10. Results in G7 4.
- [x] L1 - `snr_db` per detection (G7 5, 0bc278d, rules in `dsp.md`): old sessions check
      exact (eight `20261102-*`, laptop 2026-11-13), +20 dB/decade of `amp`, new session
      `20261114-141729` (fabric, loopback, 762 CPIs) `replay --check` OK.
- [x] L2 - tracker in (r, v), `common/tracking.py` (G7 6; 3152b8f, fba89b4, f22ea44):
      tests (a)-(k), (p)-(s) pass (2026-11-15, bars and numbers in G7 6.9); confirm needs
      a hit on that CPI; 0.3 ms/CPI at 4 tracks, 1.7 at 96. Fail floor -> L6a
- [x] L3 - app, playback, replay (G7 7, fba89b4, rules in `app.md`; capture stamp in
      `sdr.md`): board 2026-11-14, loopback /8, 3 fake targets: one ID each, held 100 %,
      no other confirmed track; tracker 0.47 ms/CPI, 45.8 vs 47.0 CPIs/s off.
- [x] L4 - GUI layout A (G7 8 + 8.1, from 141e42f; rules in `app.md`): board 2026-11-16,
      loopback /8, 3 fake targets, also TDM and triangle + TDM: click-select, History
      track colours, MTI, Record, RE-CONFIGURE incl. a failing one, playback with seek OK.
      Sawtooth 40.6 / 42.3 / 44.3 CPIs/s on Tracks / Signal / History, under L3's 45.8:
      accepted (G7 8.1).
- [ ] L5 - tracker in (x, y) (G7 9): EKF `[x, y, vx, vy]` on (r, theta, v_r), `sa` 10,
      R per detection, gate 11.34. Done when (l)-(o) pass or are resolved via G7 10 and
      `theta0` fake targets track live on the PPI. Run all commands from `src/python`,
      venv on.
  - [x] 0 - Tracker filter-agnostic (`rv`, `rv_batch`, `stop_if_slow`, `filter_cls`, `GATE`)
  - [x] 1 - config `TRACK_STD_A_XY`, `TRACK_STD_THETA_MIN_DEG`
  - [x] 2 - one-filter `CvExtendedKalmanFilter` + filter tests: jacobian, init, missing
        SNR, (l), (n) (from 7.5 s, one-sided)
  - [ ] 3 - batch the EKF, same pattern as KF. Do A-F in order, run each check before the
        next. `T.ekf_ref_*` (in `test_tracking.py`) are independent of the filter: a
        mismatch is a bug in the new code (print `np.abs(a - b).max()`)
    - [x] `h`, `jacobian_h` take leading dims; `safe_range` guard; `state` / `cov`;
          `self.R` in `init`; `_R_batch`. Tested
    - REPL setup (`src/python`, venv on). Restart the REPL after edits. Compute the
      reference BEFORE the batch call, which mutates the filters:
      ```python
      import numpy as np, tests.test_tracking as T
      from common.config import RadarConfig
      from common.tracking import CvExtendedKalmanFilter as E
      cfg = RadarConfig(); rng = np.random.default_rng(1)
      def det(k): return {"r": rng.uniform(50,200), "theta": rng.uniform(-40,40), "v": rng.uniform(-15,15), "kind": k, "snr_db": rng.uniform(8,25)}
      fs = [E(cfg) for _ in range(5)]
      for f, k in zip(fs, ["up","down","both","up","both"]): f.init(det(k))
      for f in fs: f.predict(0.065)
      ds = [det(k) for k in ["up","down","both","up"]]
      ```
    - [x] A `predict_batch(filters, dt)`: classmethod, `f0 = filters[0]`, 4x4 `F`,
          `Q = f0.process_noise(dt)`; stack `x` (n, 4), `P` (n, 4, 4); `x = x @ F.T`,
          `P = F @ P @ F.T + Q`; write back per filter
      - Check: `ref = [T.ekf_ref_predict(cfg, f.x, f.P, 0.07) for f in fs]`;
        `E.predict_batch(fs, 0.07)`; each `f.x`, `f.P` `np.allclose` to `ref[i]` (1e-10)
    - [x] B `update_batch(filters, dets) -> (v, r, nis)`, one detection per filter:
      - stack `x` (n, 4), `P` (n, 4, 4), `z = [f0.z_of(d)]` (n, 3),
        `c = [f0._c(d["kind"])]` (n,), `R = f0._R_batch(dets)` (n, 3, 3)
      - `hx = f0.h(x, c)`, `y = z - hx`; wrap `y[:, 1]` to [-pi, pi), `y[:, 2]` to
        [-vmax, vmax)
      - `H = f0.jacobian_h(x, c)`, `S = H @ P @ H.swapaxes(-1, -2) + R`
      - `K = np.linalg.solve(S, H @ P).swapaxes(-1, -2)` (n, 4, 3): transpose trick,
        S and P symmetric
      - `x_new = x + (K @ y[..., None])[..., 0]`; 
      
      Joseph:
        `I_KH = np.eye(4) - K @ H`,
        `P_new = I_KH @ P @ I_KH.swapaxes(-1, -2) + K @ R @ K.swapaxes(-1, -2)`
      - `nis = np.einsum("ni,ni->n", y, np.linalg.solve(S, y[..., None])[..., 0])`
      - write back `f.x`, `f.P`, `f.nis`, `f.R = R[i]` (new arrays, no in-place `+=`)
      - return `v = hx[:, 2] + y[:, 2]`, `r = z[:, 0] - c * v`, `nis`. Take `hx` before
        writing the state back
      - Check: `pr = list(zip(fs[:4], ds))`;
        `ref = [T.ekf_ref_update(cfg, fs[0], f.x, f.P, d) for f, d in pr]` ->
        `(x, P, nis, v, r)` each; `v, r, nis = E.update_batch(fs[:4], ds)`; all match `ref`
    - [x] C `d2_matrix(filters, dets) -> (n_f, n_d)`. Coupling touches only the range
          row: `h`, `H` once per filter at c = 0, add coupling per detection
      - `h0 = f0.h(x, 0.0)` (n_f, 3), `H0 = f0.jacobian_h(x, 0.0)` (n_f, 3, 4)
      - `zp = np.broadcast_to(h0[:, None], (n_f, n_d, 3)).copy()`;
        `zp[..., 0] += c[None, :] * h0[:, None, 2]`
      - `H = np.broadcast_to(H0[:, None], (n_f, n_d, 3, 4)).copy()`;
        `H[..., 0, :] += c[None, :, None] * H0[:, None, 2, :]`
      - `y = z[None] - zp`, same two wraps; `S = H @ P[:, None] @ H.swapaxes(-1, -2) + R[None]`
        (n_f, n_d, 3, 3); `d2 = np.einsum("fdi,fdi->fd", y, np.linalg.solve(S, y[..., None])[..., 0])`
      - Check: `np.allclose(E.d2_matrix(fs, ds), T.ekf_ref_d2_matrix(cfg, fs[0], [(f.x, f.P) for f in fs], ds))`
    - [x] D `pair_d2(filters) -> (n, n)`:
      - `h0`, `H0` at c = 0; `S_i = H0 @ P @ H0.swapaxes(-1, -2) + np.array([f.R for f in filters])`
        (n, 3, 3)
      - `y = h0[:, None] - h0[None]` (n, n, 3), wraps; `S = S_i[:, None] + S_i[None]`; d2 as in C
      - Check: `np.allclose(E.pair_d2(fs), T.ekf_ref_pair_d2(cfg, fs[0], [(f.x, f.P, f.R) for f in fs]))`;
        symmetric, diagonal 0
    - [x] E `stop_if_slow(vbin)`: `if math.hypot(self.x[2], self.x[3]) < vbin: self.x[2:] = 0.0`
      - Check: `f.x[2:] = [0.1, 0.1]`, call with 1.0 -> `x[2:]` is 0; with `[5, 5]` unchanged
    - [ ] F delegate: `predict(dt)` -> `type(self).predict_batch([self], dt)`, `update(det)`
          -> `type(self).update_batch([self], [det])`. Fold `_innovation` back into
          `innovation` (one filter, returns `y, S`); `update` no longer uses it
    - Check (after F):
      - `python run_tests.py tracking` passes (`test_ekf_matches_reference` now covers the
        batch path against the oracle)
      - NEES unchanged (same math, now via batch), to ~6 digits:
        `python -c "import tests.test_tracking as T; n,t=T.ekf_nees(20.,100.,5.); print(n[t>=1].mean())"`
        -> 3.37387675; `ekf_nees(13.,300.,10.)` with `t>=7.5` -> 3.83412994
      - Speed, `time.perf_counter` in REPL: 100 filters (`init` with `det("both")`), 20
        dets, 100 loops of `predict_batch` + `d2_matrix` + `update_batch(fs[:20], ds)`:
        < ~3 ms (KF whole tracker 1.7 ms at 96 tracks). If slow, suspect the stacked
        `solve` in C
  - [ ] 4 - wire in
    - [ ] `Tracker.__init__`: `self.filter_cls = CvExtendedKalmanFilter if a_cfg.TDM_EN
          else CvKalmanFilter` (class, not instance); `self.gate = self.filter_cls.GATE`;
          `_birth` builds `self.filter_cls(self.cfg)`. Nothing else in `Tracker` is
          KF-specific: `_assign`, `_apply_all`, `_manage`, `_merge`, `_in_window` go
          through the batch classmethods
    - [ ] `Track.snapshot`: add `"x"`, `"y"`: `s = self.filter.state`,
          `float(s[0]) if len(s) == 4 else None` (KF state has 2 entries). PPI already
          uses them (`gui_tracks.py` `TrackStore.update`)
    - Check:
      - `python run_tests.py` all pass. `test_i_spurs_reference_sessions` now runs the
        EKF on the TDM `20261102-19*` sessions: no track sits on a spur
      - `python -m offline.playback ../../data/sessions/20261102-192124 --track`: fake
        targets at 30, 0, -30, 15 deg; one confirmed track each (if in range) on its
        radial line, steadier sideways than its dots. Again on `20261102-192406`
        (triangle + TDM, "both" path)
      - Numbers: `python -m offline.replay <dir> --track > /tmp/ekf.jsonl`, then
        `python -c "import json,math; [print(s['num'], round(s['r']), round(math.degrees(math.atan2(s['x'], s['y'])), 1), s['nis']) for s in json.loads(list(open('/tmp/ekf.jsonl'))[-1])['tracks'] if s['status'] == 'confirmed']"`:
        az within ~1 deg of theta0. NIS low on fake targets is normal (G7 6.5); often
        > 11.34 = bug
      - Real air `20261121-132257` (runner + corner reflector, MTI off): one track
        follows him on PPI. psi0 not set, so path may be rotated: judge shape only
    - [ ] Hand to Sonnet: tracker tests (l)-(o) per G7 9.2 in `test_tracking.py`
      - 2D path: `at(t) -> (r, v_r)` so `Scene` / `match` stay unchanged;
        `state(t) -> [x, y, vx, vy]` for NEES. `Scene._det` adds `theta` (deg, noise as
        `ekf_sigma`) when `cfg.TDM_EN`
      - (l), (n) through `Tracker`; (m) car 15 m/s, 90 deg turn at 100 m: print sideways
        lag and NIS; (o) crossing 30 m off: car one ID with MTI on and off; walker
        1.5 m/s MTI on: old track coasts on its velocity, not 0; print the gap
      - dt 55-75 ms and recorded rates ~23 / ~14 CPIs/s (TDM / triangle + TDM)
    - [ ] Read (m): lag and NIS spikes decide G7 10 (adaptive Q, CA or IMM) or nothing
  - [ ] 5 - live: loopback /8, `TDM_EN` on, 3 fake targets with Azimuth set (GUI table),
        e.g. -30, 0, 20 deg; also once in triangle + TDM
    - Check: PPI tracks on their azimuth lines, one ID each, held; track list `az`
      ~ theta0
    - Check cost: Record on, CPIs/s from the session `index.csv`, tracker on vs off
      (L3 did this: 45.8 vs 47.0 sawtooth)
  - [ ] 6 - close-out (hand to Claude): G7 9.2 (n) window + numbers, G7 9 as built,
        tracking rule file (also in docs item below), L5 down to one line here
- [ ] L6 - real targets (G7 12)
  - L6a, K6 recordings: approaching car v < 0; tune `sa`, `sr`, `sv` by NIS per class;
    spurs never confirm; decide the `|v_mean| / 2` fail floor on a walker's range wander
    (1 m/s, 0.5 m rms / 1 s keeps the ID in 20-27 % of runs, test (r) prints it; 100 % with
    an absolute 1 m/s floor). Expect a larger `sr` for cars: 2 m rms / 2 s range wander
    keeps the ID in 3 % of runs at `sr` 0.7, 97 % at 1.5. Fabric recordings only:
    software mode runs at ~4 CPIs/s
  - L6b, K11 recordings: walked line and a car traced on the PPI; NEES/NIS sane
  - Expect, and count instead of fixing (G7 12): multipath ghosts confirm (they obey
    dr/dt = v); fades at fixed ranges from the ground bounce (58, 29, 19 m for 1.5 m and
    1.0 m heights); slow tracks on vegetation
  - [ ] Check confirmation and ID hold on K6's padded recording (patch-class SNR)
- [ ] Docs from the 2026-11-13 review: G7 2 and 9.2 rates (recorded 21-25 CPIs/s TDM,
      13.7 triangle + TDM); G7 6.5 (fake targets give NIS ~0, L3 can't check `sr` / `sv`);
      duplicate row in G7 6.7; `common/tracking.py` into a rule file and `CLAUDE.md`
      tree; `tests/test_replay_tracks` is in `CLAUDE.md` but not in git

---

## Part H - PA + LNA + BPF (deferred purchases)

Part G worked without any, so buy only if real range limit shows up, and
only into dummy load, cage, or with amateur licence. LNA likely pays off before PA (NF buys SNR
linearly, TX power buys range^(1/4)).

- [ ] LNA at the RX antenna (sets system NF, ~+20 dB / NF ~1.3 dB class) + 3-6 dB
      pad between LNA and RX port. Re-run MGC window sweep.
- [ ] BPF 5725-5875 MHz on RX (blocks WiFi/LTE blockers once the LNA raises gain).
- [ ] PA last: FPV 2W class, 100% duty (FMCW!) -> heatsink + fan; bias sequencing
      via Zynq GPIO (Vg before Vd, never enable without load) per the block diagram.
- [ ] TX harmonic LPF (11.6 GHz) before the antenna once the PA is in.

---

## TODO - markdown cleanup

Too many markdown files. Fold or delete; git history keeps everything. Update
`CLAUDE.md` project map in same change.

- [ ] `scripts/antenna_design/eps_r_sweep.md`: generated; let `sweep_eps_r.py` print the
      table and keep only the PNG.