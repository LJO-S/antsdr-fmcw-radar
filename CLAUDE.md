# ANTSDR FMCW Radar

FMCW radar at **5.8 GHz** on an ANTSDR E200 (Zynq + AD9361). Two tracks run in parallel:

1. **Python radar** - reusable `common` DSP/GUI core, `offline` simulation, `online` (live SDR) path.
2. **PL fabric offload** - custom HDL in forked firmware stack moving chirp generation,
   dechirp and decimation into FPGA (fabric mode, `FABRIC_DECHIRP_EN`). Goal: make it default.

**Terminology:** *offline* = simulation / soft model. *online* = real-time hardware.

**`TODO.md` is the roadmap and authority on status** - read before planning work.
It tracks **unfinished work only**: closed part = one line there. Conclusions go
where they get loaded: each rule with one-line reason into area's rule file (this file
if project-wide). Measurements and history into `docs/` or commit message. No narrative
growing back in `TODO.md`.
User goal is learning RF engineering so Part K favours hands-on RF over more FPGA work.

## Where knowledge lives

| File | Covers | Loads |
|---|---|---|
| `CLAUDE.md` | Project-wide: sign conventions, config, firmware stack, RF safety | Always |
| `.claude/rules/dsp.md` | DSP conventions, detection pipeline, TargetSim / `apply_if`, soft model | `dsp.py`, `target_sim.py`, `processing.py`, `offline/` soft model + profiler, `scripts/angle/` |
| `.claude/rules/app.md` | Worker invariants, recording, playback, GUI (incl. its speed rules) | `app.py`, `capture.py`, `recorder.py`, `gui.py`, `gui_tracks.py`, `replay.py`, `playback.py`, `test_gui.py`, `profile_gui.py` |
| `.claude/rules/sdr.md` | AntSDR lifecycle, libiio, real-board behaviour | `sdr.py`, `capture.py`, `block_clock.py` |
| `.claude/rules/tracking.md` | Tracker: KF / EKF filter interface, conventions, speed rules, test oracles | `tracking.py`, `test_tracking.py`, `scripts/tracking/` |
| `.claude/rules/hdl.md` | Firmware/HDL, register map, hardware rules, fabric control, decimator, 2R2T, J30 | `firmware/**`, `scripts/bringup/`, `fabric_regs.py`, `fabric_ctl.py` |
| `docs/rf_and_regulatory.md` | AD9361 RF numbers, bench and field results, PTS/EMF rules, link budget | On demand |
| `docs/*Guide*.md` | Phase specs (Phases 6 and 7 active, 1-5 in `archive/`) | On demand |

**Before discussing or planning in an area, read its rule file** even with no code open.

## Project structure

```
src/python/                 # import root
  common/
    config.py    # RadarConfig dataclass — ALL parameters (source of truth)
    fabric_regs.py # fmcw_core register map (offsets, CTRL bits, MAGIC) + register_image(cfg):
                 #   the ONLY encoder of RadarConfig -> register values (chirp_ftw, _u32)
    dsp.py       # pure DSP: generate_chirp(_sequence), estimate_chirp_offset,
                 #   frame_sync_linear/circ, mix_signal, cfar_ca_2d (+ box_sum), nms, subbin_refine,
                 #   dilate_doppler, wrap_velocity,
                 #   align_down_doppler, apply_doppler_shift, apply_noise, inst_freq,
                 #   spectrogram, CPIContext, build_cpi_context, process_cpi,
                 #   iq_from_raw (int16 block -> complex64; live and replay both use it)
    gui.py       # RadarDisplay (PySide6 + pyqtgraph), tabs Tracks / Signal / History /
                 #   Config; update*() only take data in, one timer draws the current
                 #   tab; set_playback_mode() + PlayerBar (the playback toolbar)
    gui_tracks.py # Tracks-tab parts: TrackStore (no Qt), TrackLayer, DotImage (fading
                 #   detection dots), TrackTableModel (track list)
    tracking.py  # Tracker (GNN): KF on (r, v), EKF on (x, y) with TDM_EN
  offline/
    soft_model.py        # SoftFMCWModel — target/noise/impairment sim, __main__ entry
    profile_cpi.py       # K1: median ms per process_cpi stage + apply_if vs fake-target
                         #   count (staged mirror of process_cpi, asserted equal to it)
    profile_gui.py       # L4: RadarDisplay ms per CPI (intake, draw) per tab and mode,
                         #   offscreen, synthetic frames, one process per cell
    replay.py            # K2: recorded session -> prepare_block -> process_rx_data;
                         #   --check compares with detections.jsonl, exact. No libiio
                         #   needed (never imports online.sdr). Player = random access
                         #   to any block; replay() walks it in order
    playback.py          # K2 visual playback: PlaybackWorker (QThread, owns a Player)
                         #   + RadarDisplay in playback mode + PlayerBar
  online/
    sdr.py         # AntSDR: connect/find_device in __init__; attrs+buffers in start();
                   #   read_raw_block() -> (int16 block, capture t), read_block() =
                   #   dsp.iq_from_raw of it; 2 kernel RX buffers
    block_clock.py # BlockClock: RX block capture midpoint from refill() entry times
                   #   (.claude/rules/sdr.md)
    capture.py     # capture_rx_data(): read_raw_block -> Recorder.write_block ->
                   #   prepare_block(): TargetSim.apply -> frame_sync_linear
                   #   (fabric mode: FABRIC_FRAME_TRIM slice -> TargetSim.apply_if, no sync)
    recorder.py    # K2 Recorder: session dir = session.json, blocks.bin, index.csv,
                   #   detections.jsonl (Phase 6 guide Section 3); written to
                   #   data/sessions/<timestamp>/ (Record checkbox in the Tracks tab toolbar)
    target_sim.py  # FakeTarget / TargetSim — moving fake targets: apply() on raw RX (roll delay),
                   #   apply_if() on the fabric IF stream (beat-tone synthesis)
    processing.py  # process_rx_data(): stateless mix_signal + process_cpi wrapper
                   #   (skips mix_signal when FABRIC_DECHIRP_EN); spectrograms() for
                   #   the Signal tab (live and playback)
    app.py         # RadarWorker (QThread) + main(); owns (config, ctx, sdr)
    fabric_ctl.py  # FabricCtl (enable/disable/set_calib_delay sequencing) + SshDevmem transport
  tests/           # board-free suites (test_dsp, test_soft_model, test_target_sim, test_recorder,
                   #   test_fabric_ctl, test_tracking, test_block_clock,
                   #   test_gui (offscreen Qt)), each run as __main__
  image.png, image-1.png  # screenshots of other radar GUIs, kept as reference
docs/              # AntSDR_Phase6_Antennas_Angle_Guide.md (Part K spec, active),
                   #   AntSDR_Phase7_Tracking_Guide.md (Part L spec, tracking, active),
                   #   firmware-branch-workflow.md, rf_and_regulatory.md,
                   #   rf-power-and-spectrum-sweden.pdf, fmcw_fabric_architecture.svg,
                   #   datasheets/, archive/ (Phase 1-5 guides)
hardware/          # materials.md (phased buy list), bench_measurements.md (K4/K7 predict /
                   #   measure / explain tables), fmcw_58ghz_block_diagram.svg
firmware/          # submodule stack (see `.claude/rules/hdl.md`), branch e200-custom
scripts/bringup/   # hardware bringup references (reference.py, trx_loopback.py, pluto_sdr_ref.py)
                   #   + dechirp_verify.py (sw vs fabric RD map at --decimate 1|8; --ab fabric
                   #   /1 vs /8 with fake targets; --rate S headless CPIs/s; --sweep delay)
                   #   + decim_ramp_check.py (ramp through the decimator, bit-exact vs
                   #   decimate_golden; --sync measures the frame trim)
scripts/angle/     # K10 TDM angle exercise (tdm_exercise.py)
scripts/tracking/  # L0 exercises (ex1 NIS, ex2 crossing, ex3 EKF vs UKF) + field_cases.py
scripts/antenna_design/  # K8 openEMS patch sim + eps_r sweep + KiCad (patch, line-pair); own README
                   #   (runs in the openEMS venv, not .venv)
data/info.txt      # iio_info dump of the board
vhdl_ls.toml       # rust_hdl LSP config, points at firmware/.../projects/e200
pypkgs.txt         # numpy, matplotlib, pylibiio, scipy, PySide6, pyqtgraph, vunit_hdl
```

`src/python/run_tests.py` runs every `tests/test_*.py` suite as
`python -m`, one process each, failing on a non-zero exit.

## Running

`src/python/` is import root. Activate venv first: `source .venv/bin/activate`.

```bash
cd src/python
python -m offline.soft_model        # run simulation + GUI
python -m common.gui                # GUI with pseudo-data only
python -m online.app                # live SDR app (needs AntSDR at SDR_IP)
python -m online.sdr                # standalone loopback test with matplotlib debug plots
python -m offline.playback [dir] [--track] [--set TRACK_X=V]  # recorded session in the GUI (no board); Open... picks one
python -m offline.replay <dir> [--check | --track] [--set TRACK_X=V]  # headless replay (JSON line per CPI, with tracks); --check vs the live detections
python run_tests.py [-v] [name]     # all board-free test suites (name = substring filter)
```

Antenna sims run in openEMS own venv (`~/opt/openEMS/venv`, built from source)
not `.venv`: see `scripts/antenna_design/README.md`.

## Key classes / functions

- **`RadarConfig`** (`common/config.py`) - dataclass holding every parameter. **Authoritative
  source for parameter values**. `describe()` prints them with derived values.
  Fields carry `metadata` (`label`/`unit`/`scale`/`group`, optional `readonly`) that GUI
  config tab auto-generates its form from - tagged field = GUI row for free.
  `MAX_RANGE` / `MAX_VELOCITY` are `@property` (recomputed per access. `MAX_VELOCITY` is
  triangle-aware via `T_rep`) and so are I5 rate properties `FS_IF`, `SWEEP_LEN`
  (rounded down to multiple of 8 when decimating), `T_EFF = SWEEP_LEN / FS`, `N_IF`,
  `EFFECTIVE_RANGE`, with `MAX_RANGE = min(MAX_RANGE_M, EFFECTIVE_RANGE)`. Range and velocity
  axes (incl. `MAX_VELOCITY`) use `T_EFF` (real chirp period) never
  `CHIRP_DUR_S`. Do NOT turn them back into class attributes. RE-CONFIGURE
  builds fresh instances. Parameter banner is `describe()` called by entry points
  never at import. Configs are **immutable by convention**: never mutate live instance
  construct new one and swap reference. (Only exception: `config.MTI_EN`, written per-CPI
  by worker so live checkbox survives config swaps.)

## Signal processing conventions — do not change these

### IF mixing
`IF = TX * conj(RX)` (`mix_signal`) - positive beat frequency for positive range. Swapping to
`conj(TX) * RX` flips range beats negative and kills all detections via `pos` mask.

### Doppler sign
`apply_doppler_shift` uses `exp(-j*2π*f_d*t)` (minus sign). Plus sign gives measured
velocity = -v_true. Minus matches stop-and-hop model where slow-time frequency =
+f_d for approaching target.

### Angle sign (TDM)
Longer B path raises `psi` (`angle(X_B * conj(X_A))`) and lowers `theta` so theta > 0 means
towards antenna B (`FakeTarget.theta0` same). Opposite to textbook bc
`IF = TX * conj(RX)` conjugates echo phase.

## Firmware stack

- Parent repo records only gitlink SHA. Commit **inside** repo where files live then
  bump pointers **bottom-up**. Feature branches (`feature/chirp-nco`, `feature/fabric-dechirp`,
  ...) exist in `hdl` only.
- **Do not run `resetGit.sh`** - strips MicroPhase patches and fork checkpoints.
- Fabric cutover waited for Parts F+G on real RF. Both passed in software mode so unblocked.
  Rule stands: never debug new RF and new HDL at same time.

## RF safety

Applies the moment anything is radiated. Cable/attenuator work (Part F) unregulated.

- **RF input absolute maximum is +2.5 dBm peak.** With `SDR_TX_GAIN_MAX_DB = 0.0` mistyped
  gain puts ~+6.5 dBm straight at RX port over absolute max so **pads are now the
  only protection**: keep >=30 dB attenuation in any TX->RX cable path and check pad is
  actually in line before raising `SDR_TX_GAIN_DB`.
- TX gain **clamped** in `start()` to `SDR_TX_GAIN_MAX_DB` (warns, no raise). Clamp is
  **0.0 dB** so full TX power (~+6.5 dBm at 5.8 GHz) reachable:
  with physical attenuators on bench software ceiling only got in the way.
  So **EIRP guard is now operator and pads, not code** -
  read `docs/rf_and_regulatory.md` before radiating and set `SDR_TX_GAIN_DB` by hand.
- SRD route with **16 dBi TX sector** (Ubiquiti AM-5G16-120, used in Part G):
  EIRP = port - losses + 16 dBi <= 14 dBm. Ignoring losses port must be **<= -2 dBm**:
  `SDR_TX_GAIN_DB` ~ **-9 dB** (full power ~+6.5 dBm). Counting Part G TX chain (2 m
  HF240 1.9 dB measured in K4 + VBFZ filter ~1.4 dB. One unit measured 1.8 so 1.4 errs
  safe) port may reach +1.3 dBm: **-5.2 dB**
  (Part G planned -5.7 from 1.4 dB datasheet cable figure. Start at -15 dB and walk up). Clamp is 0.0 dB and enforces nothing so set
  gain by hand. If unattended/long radiated run is ever left running put ceiling
  into `SDR_TX_GAIN_MAX_DB` for that session, don't trust the field.
- **Legal fc window** for 50 MHz chirp: 5.750-5.850 GHz (SRD) or 5.675-5.825 GHz
  (amateur). Room for trimming fc to PCB batch eps_r (Phase 6 guide 9.4).
  Never 5.6 GHz: outside both and C-band weather radar.
- 880-960 MHz (old 900 MHz carrier) is cellular uplink/downlink - never radiate there.

## Rules
- Be short, concise and to the point in your answers. No extra jargong and over-explaining unless necessary to convey a vital point.
- The user commits/pushes, never the agent.
