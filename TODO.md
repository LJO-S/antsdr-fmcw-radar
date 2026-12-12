
# TODO

# Order

# Roadmap

**Unfinished work only.** Closed part = one line. Conclusions -> `.claude/rules/` or `CLAUDE.md`. No narrative.

Current state: Parts A-L done or closed. `data/sessions/` (29 GB) = all E200 IQ data.

Part J (`docs/archive/optionals.md`) parked.

---

## Done

- **A - offline consolidation**: detector self-test, `config.py` as the source of truth.
- **B - online scaffolding**: `sdr.py`, `capture.py`, `processing.py`, `app.py`.
- **C - GUI + runtime reconfiguration**: generated config tab, RE-CONFIGURE with revert.
- **D - moving fake targets**: `online/target_sim.py`.
- **E - DSP hardening**: MTI + live checkbox, 5.8 GHz at 128 reps, close-in CFAR mask.
- **F - cable loopback, first real RF**: `CFAR_MASK_N`, MGC window, leakage shape.
- **G - antennas, no PA** (2026-08, software mode): TX sector + RX grid ~1.5 m apart.
  Cars, people, bikes detected at default settings. Video only, no IQ data.
- **I - HDL offload** (2026-07-27 to 2026-09-26): I1-I6, I3 skipped. Rules in
  `.claude/rules/hdl.md`, guides in `docs/archive/`.
- **Host DSP pass**: rules in `.claude/rules/dsp.md`. Reference sessions
  `data/sessions/20261102-19*` (real RF, fake targets), all `replay --check` OK.
- **H - PA + LNA + BPF**: dropped (PA pointless under SRD cap). BPF bought in Part G.
- **K - patch antennas and interferometry**: recorder + replay, VNA bench, TX switch,
  K9 patch boards (`scripts/antenna_design/results.md`), TDM angle.
- **L - tracking**: KF (r, v) + EKF (x, y) in app, replay, GUI. Tuned on K11 partial runs.
  Rules in `.claude/rules/tracking.md`. Full L7b not run.

## Open small items

- [ ] MTI beyond mean subtraction: 2-pulse canceller (`x[k] - x[k-1]` wider notch
      3 dB SNR cost) then exponential-average clutter map. Only if clutter a problem.
- [ ] Back up `data/sessions/` (29 GB) off-machine: all E200 IQ data.
