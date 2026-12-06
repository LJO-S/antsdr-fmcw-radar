# AntSDR E200 - Phase 6: RF bench, patch antennas, 2T1R angle (Part K)

Follows Phase 5 (archived). Assumes Parts A-G and I done. Fabric chirp NCO,
dechirp and /8 decimation proven in digital loopback (MAGIC FMC4, up to ~30
fps). Part G passed in software mode with COTS antennas (sector + grid, ~1.5 m
apart, all defaults). Fabric path has not yet seen real RF.

Same contract as before: guide specifies, you write code. Register map,
sequencing rules and conventions in `CLAUDE.md` and `.claude/rules/`. Guide only states what
is new.

Rewritten 2026-09-28. Angle now from two switched TX antennas (2T1R) not two
receivers, and phase gained RF bench lane (VNA, soldering). Section 1.2 says
why. K0 (2R2T boot check) done, results in Appendix B.

Tracking moved to own guide: K3 and tracker half of K11 are
Part L, `docs/AntSDR_Phase7_Tracking_Guide.md`. Section numbers kept.
Sections 4 and 13.3 are stubs.

## 1. What and why

Phase where project turns from software and FPGA work into RF
engineering: VNA, soldering, RF component chosen and measured, antennas
designed and characterized. Software lane (host profile, recorder) ran first
bc it needed nothing new.

| Work | Payoff | Gated by |
|---|---|---|
| Host profile, recorder (K1, K2) | Known host limits, replayable field data | Nothing |
| Field day 1 (K6) | Fabric mode on real RF, first IQ recordings | K2, weather |
| RF bench (K4, K5) | VNA, S-parameters, soldering: the tools every later step uses | A VNA and a soldering kit |
| TX switch (K7) | An RF component chosen, measured and integrated; the 2T1R hardware | K4, K5 |
| Patch antennas (K8, K9) | Antenna design, simulation and measurement; a compact rig | K4, K5, PCB lead time |
| Angle and field day 2 (K10, K11) | Targets on a map | K7, K9 |
| Fabric FFT/CFAR | Latency, detections-only link | Decision gate (Section 11) |

```
software lane:  K1 profile -> K2 recorder   (tracker: Phase 7)
                                  \-> K6 field day 1 (COTS antennas)
RF lane:        K4 VNA on owned gear -> K5 soldering + J30 header -> K7 TX switch
                                                     \-> K8 single patch -> K9 columns
then:           K10 angle on host -> K11 field day 2
gate:           Section 11, fabric FFT/CFAR
```

Order kit (K4, K5) while K1-K2 run: shipping takes weeks. Order patch PCBs
(K8) once simulation done and do K7 while they ship. Each lane opens
with its reading in Section 13.

Why fabric FFT goes last: ~30 fps falls as detections rise so host
bottleneck sits after FFT (CFAR/NMS/sub-bin/pairing or GUI scatter). 128 x 707
FFT is few ms in numpy. Moving FFT into fabric alone would not raise
frame rate.

### 1.1 How angle works here: 2T1R time-division MIMO

One receiver, two TX antennas lambda/2 apart, RF switch after TX1 alternating
between them every chirp: chirp A leaves antenna A, chirp B antenna B.
For target at angle theta B echoes carry extra phase `pi sin(theta)`
relative to A echoes. Two TX positions and one RX form two-element *virtual
array*: same phase measurement as 1T2R radar with two receivers. This is
time-division MIMO, scheme TI's mmWave radars use.

What it costs:

- Each antenna gets every second chirp so slow-time interval is `T_rep = 2T`,
  as in triangle mode: unambiguous velocity 129 -> 64 m/s. With `CHIRP_REPS` chirps
  per antenna CPI doubles to 25.6 ms and velocity bins shrink to 1.01 m/s. CPI
  rate falls with it: ~18 CPIs/s at best (25.6 ms of capture + ~28 ms on the host), ~9
  with triangle (estimates from the K1 and K10 timings).
- Moving target's phase also advances between A chirp and next B chirp.
  Host removes that term with measured Doppler (Section 10.1).
- Fabric drives switch from NCO chirp boundary so TDM needs fabric
  mode. Software mode does not know where chirp starts.

### 1.2 Why not two receivers (2R2T)

K0 proved 2R2T boots and fabric is transparent to it, but E200 connects
AD9361 over CMOS interface (1.8 V bank, `CMOS_OR_LVDS_N 1`): at most 61.44 MHz
data clock shared by both RX channels. So 2R2T caps FS at **30.72 MSPS**:
~25 MHz chirp and ~6 m range bins instead of 3 m. LVDS needs 2.5 V bank - a
board change. Sources in Appendix B.

| | 2R2T | 2T1R, switched TX |
|---|---|---|
| Range bins | ~6 m | 3 m |
| FPGA work | second mixer + decimator, equal latency, +~27 DSPs | one output pin, sync per chirp pair |
| Hardware | 2 IPEX pigtails (RX2/TX2 are IPEX, not SMA) | switch module, soldered J30 header |
| Host | simultaneous channels, no motion term | Doppler correction, v_max halves |
| RF content | little: mostly FPGA | an RF component end to end |

2T1R wins on resolution and RF content, which is what phase is for. 2R2T
stays documented as fallback.

### 1.3 The link-budget consequence of patches

Under 25 mW SRD EIRP cap **TX antenna gain and TX-side loss nearly free**:
lower-gain TX antenna or switch insertion loss just takes more TX port power
until port runs out. Limit: with +5 to +6.5 dBm at the port (6.5 typ), 3.0 dB of
switch (HMC849A module, measured in K7; 2.0 predicted) and 1.9 dB of cable (2 m HF240,
measured in K4), the TX antenna needs 12.4-13.9 dBi to reach the cap. A column in the TX
pair has ~10.3 dBi (sim), so **patch rig runs at full TX power and lands 2-3.5 dB under
cap**: 0.82-0.89 of range, on top of table below. Shorter TX cable buys it
back dB for dB. Only one TX antenna radiates at a time so cap applies per antenna.
**RX gain is the cost**: range goes as `G_rx^(1/4)`.

| RX antenna | vs the 30 dBi grid | Range factor |
|---|---|---|
| COTS sector, 16 dBi | -14 dB | 0.45 |
| 1x8 column, RO4350B 1.52 mm, ~14.5 dBi (model) | -15.5 dB | 0.41 |
| 1x8 column, FR4, 10.8 dBi (sim, eps_r 4.6) | -19 dB | 0.33 |
| 1x8 column, K9 batch (eps_r ~4.8), ~9.1 dBi (expected) | -21 dB | 0.30 |

So roughly third of grid's range (~0.28 with EIRP shortfall above): person at
couple of hundred metres, cars further. K6 step 6 tests this before patches exist.
`G_rx^(1/4)` only holds below two-ray crossover (~350 m for person at
1.5 m antenna height). Beyond it antenna height helps more than RX gain. Beams
get wide (~80 deg azimuth vs few degrees for grid) so more ground clutter
enters and MTI matters more than in Part G.

---

## 2. K1 - profile the host (no board)

Measured: up to ~30 CPIs/s at /8, falling with detection count. Limits
elsewhere far above: CPI is 12.8 ms (up to ~78 CPIs/s back to back) and
365 kB per CPI over ~118 MB/s is ~320 CPIs/s.

- Bench script: synthesize IF block with K beat tones plus noise (reuse
  `TargetSim.apply_if`) for K = 0, 5, 20, 50. Time each stage of `process_cpi`
  with `perf_counter`, median over ~50 runs: range FFT, Doppler FFT, close-in mask,
  CFAR, NMS, sub-bin refine, pairing, target-dict building.
- In app time GUI slot too (`setImage` + scatter `setData`). DEBUG log
  line per CPI is enough.
- Stages that grow with K are suspects. Per-detection Python loops get
  vectorized. Scatter redraw can be throttled like spectrogram.

Done when you know which stage grows with detections and it is fixed or
knowingly accepted. Write ms-per-stage table into `TODO.md`: K3 and K10 add
per-CPI work on top.

---

## 3. K2 - recorder and replay (no board)

Part G produced video only so nothing replayable. From now on every
field day records IQ. Recordings drive tracker (Phase 7) and angle work (K10)
at desk against real clutter.

**Format**, one directory per session:

- `session.json`: `dataclasses.asdict(cfg)`, MAGIC, `git describe` of this repo,
  wall-clock start, free-text notes.
- `blocks.bin`: raw capture blocks appended exactly as DMA delivered them
  (int16, interleaved, before trim and before `TargetSim`).
- `index.csv`: one line per block, `monotonic_t, byte_offset, n_bytes`, flushed
  per line so a crash loses at most one block. `monotonic_t` = block capture
  midpoint (`BlockClock`). Old sessions (4 kernel buffers) hold read-return time,
  ~3 loops late (`.claude/rules/sdr.md`).
- `detections.jsonl`: live detection list per CPI. Makes replay
  self-checking.

**Hook**: record in `capture_rx_data` on raw block before `TargetSim`. Needs
int16 block from `sdr.py` (return raw view and normalize after) not
normalized complex64.

**Ownership**: worker-owned per app invariants. GUI checkbox sends
`record_changed(bool)` like MTI. Worker opens and closes sessions between
CPIs. RE-CONFIGURE closes session and opens new one bc one session has one
config.

**Disk**: /8 is ~11 MB/s at 30 fps (~0.65 GB/min). Software mode similar
(bigger blocks, fewer per second). Size field laptop disk for it.

**Replay** (`offline/replay.py`): rebuild `RadarConfig(**fields)` (properties
recompute), `build_cpi_context`, then run each block through same path as
worker (fabric trim, or software frame sync + mix) into `process_cpi` and
tracker. Timestamps from `index.csv` so replay deterministic and can run
faster than real time.

Done when 60 s loopback session with loopback noise off (added noise is
random) replays to identical per-CPI detection list stored in
`detections.jsonl`.

---

## 4. K3 - tracker in range and velocity: moved to Phase 7

Now Part L, steps L1-L4, in `docs/AntSDR_Phase7_Tracking_Guide.md` (2026-11-05).

---

## 5. K4 - RF bench kit and VNA basics (no soldering)

Read first: 13.1.

VNA is the instrument an RF engineer uses most and every later step uses it.
Start on gear you own, where datasheets give something to check against.

### 5.1 Kit

- A VNA covering >= 6 GHz (LiteVNA-64 class; a NanoVNA-H4 stops at 1.5 GHz), with
  its SMA calibration standards.
- The soldering kit for K5 (Appendix A). Order both while K1-K2 run.

### 5.2 Measurements on owned gear

Calibrate at ends of test cables over 4.5-6.3 GHz (LiteVNA-64 stops at
6.3 GHz. VBFZ passband starts at 4.9 GHz). For every item **write
prediction down first** (datasheet or hand calculation) then measure then
explain difference. Prediction is where learning is.

- **VNA floor**: S21 with both ports terminated. Bounds every isolation reading.
  Trust reading only ~10 dB above it.
- **HF240 cables**: S21 vs 0.676 dB/m plus ~0.1-0.2 dB per connector; S11. The
  electrical length from the S21 phase slope (group delay) gives the velocity factor.
- **Wuerth RG316 jumper**: the same, ~3.9 dB/m.
- **VAT-15A+ pads**: S21 ~ -15 dB and flat; S11.
- **VBFZ-5500-S+ filters**: passband 4.9-6.2 GHz, IL 1.26 dB typ at 5.8 GHz
  (datasheet in `docs/datasheets/`).
- **Molex terminations**: return loss at 5.8 GHz.
- **Sector and grid antennas**: S11 over 5.7-5.9 GHz. Point at open sky away
  from walls. Anything in near field changes reading.
- **Smith chart**: open-ended cable's S11 turns around chart as frequency
  rises. Predict rate from electrical length then check.

Done when every item has prediction, measurement and explanation in table
(`hardware/bench_measurements.md`).

---

## 6. K5 - soldering and the J30 GPIO header

Read first: 13.1 (soldering).

E200's 3.3 V GPIO sits on **J30**, 10-pin **2.0 mm** pitch header footprint not
fitted (schematic `ANT-E200_Public.pdf`, p.10): pin 1 VCC_3V3, pin 2 GND, pins 3-10
GPIO_00-07, ESD-protected. In the HDL these are `GPIOB[7:0]` (bank 13, LVCMOS33),
today routed to the PS GPIO through `ad_iobuf` (EMIO 35-42, Linux sysfs gpio
995-1002). Upstream MicroPhase constraints reuse Y9/Y6 (`GPIOB[7:6]`) as a UART;
this project's `system_constr.xdc` maps all eight to `GPIOB`.

1. **Practice first**: 20+ through-hole joints on scrap board or cheap
   practice kit until shiny and concave.
2. **Fit header**: board unpowered, ESD care, straight 10-pin header in J30.
3. **Map pins from Linux** before any HDL: `echo 995 > /sys/class/gpio/export`,
   `direction` = `out`, toggle `value`, find each line on J30 with multimeter. The
   XDC order `GPIOB[0..7]` = V5, U7, V7, T9, U10, Y7, Y6, Y9 probably matches
   GPIO_00-07; confirm it.

Done when every J30 GPIO pin is mapped and toggles 0 / 3.3 V.

---

## 7. K6 - field day 1: fabric on real RF (board, weather)

Needs K2. COTS antennas only: known-good RF. Rule stands - never
debug new RF and new HDL at once.

1. **COTS, software mode**, recording on: a static scene, then movers. Put corner
   reflector at tape- or laser-measured range. Trihedral with 30 cm edges is
   ~12.7 m^2 (`4 pi a^4 / (3 lambda^2)`). Also end-to-end range-axis check
   Part F skipped. MTI off for this: reflector static and MTI removes it. Find it
   by A/B (reflector in, reflector out) on tripod >= 1 m up, clear of other metal.
2. **Delay**: `dechirp_verify.py --no-loopback --sweep` (`SDR_LOOPBACK_EN = False`),
   starting the sweep at 0. Expect 61 +-1: 1.5 m of air is ~5 ns, ~0.3 samples.
3. **A/B**: `dechirp_verify.py --no-loopback --decimate 8`, software vs fabric /8.
   Compare only static content (leakage, reflector, clutter). Movers differ
   between the two phases.
4. **Fabric /8 in the app**, recording on: cars, people on foot, bikes, at several
   ranges, plus a quiet stretch.
5. **Range walk**, fabric /8, recording on: person walks out along boresight until
   lost and back. `snr_db` vs range is real link budget: R^-4 slope, range at
   loss, and ground-bounce ripple (Phase 7 guide, Section 12).
6. **Patch-budget preview**: VAT-15A+ between grid and RX1 then repeat 5 and few
   cars. Pad takes 15 dB of SNR, like ~15 dBi RX antenna (RX column ~4 dB
   below that). Tests 1.3's table and gives Phase 7 recordings at SNR field day 2
   will have, before patch exists.

Done when fabric /8 matches software mode on real RF and delay recorded.
Then flip `FABRIC_DECHIRP_EN` default.

---

## 8. K7 - the TX switch

Read first: 13.1 (the datasheet exercise), 13.4.

### 8.1 The part

- **AliExpress "RF switch module SPDT 6 GHz", HMC849A variant** (bought). Chip
  datasheet at 5.8 GHz: ~1.7 dB IL (2.5 max), ~40 dB isolation (35 min), 150 ns
  switching (600 max), one control line (VIH 2.0 V), single 3-5 V supply, ESD class
  1A (fragile). SMA ports and header fitted so wires with Dupont leads. Same
  listing sells HMC8038 variant (less IL, more isolation) and **HMC349
  variant (4 GHz max: wrong part)**. Buy two: clones vary.
- Measured in K7 (`hardware/bench_measurements.md`): IL 3 dB on both units (chip 1.7),
  isolation 40-45 dB, RFC S11 -8 to -10 dB, ~60 mA, polarity as the datasheet. Still open:
  chip marking.
- Known-good fallback: Mini-Circuits ZFSWA2-63DR+ (DC-6 GHz, one CMOS line, 2.0 dB
  IL at 6 GHz; +V on a feed-through pin).
- Avoid parts that need two complementary control lines or a negative supply
  (PE42420, ADRF5020 and similar).
- Supply: J30 pin 1 (3.3 V) if module accepts 3.3 V. Check supply current
  first.

### 8.2 Characterize it on the VNA

Control pin tied to 3.3 V or GND through module jumper, one state at a time:

- IL, common -> A and common -> B, at 5.8 GHz.
- Isolation, common -> off port. 40-50 dB can sit at cheap VNA floor:
  compare with K4 floor measurement.
- S11 of each port, in both states.

Finite isolation means off antenna radiates too. Leak `e = 10^(-I/20)` at
phase `a` (the same in both states) biases psi by `-2e cos(a) sin(psi)`: towards
boresight at a = 0, away at 180, none at +-90. Worst over +-60 deg is 1.4 deg of
angle at 30 dB, 0.43 deg at 40 dB, near +-36 deg (K10 exercise `--exp iso`,
2026-10-29).

### 8.3 HDL (MAGIC -> FMC5 = `0x464D4335`)

- New CTRL **bit6 `tdm_en`**. Like `triangle_en` changes period structure
  so takes effect on COMMIT: write in pre-COMMIT CTRL word.
- **A period is a pair of chirps.** Reuse the triangle machinery in
  `chirp_generator`: with `tdm_en`, a period has two legs (leg 0 = A, leg 1 = B)
  with the **same** slope. The leg tag still fires every chirp, so the decimator
  restart is unchanged. Period tag - and with it DMA sync and CHIRP_COUNT
  (5000/s, 2500/s with `triangle_en`) - fires once per period. So every capture starts on A chirp and
  host relies on row 0 being A.
- New output **`o_tx_sel`** = antenna of current chirp (0 = A, 1 = B),
  carried through DDS pipeline with sample. Held 0 while `tdm_en` = 0.
  `system_bd.tcl`: a `create_bd_port` plus `ad_connect`. `system_top.v`: take
  J30 pin chosen in K5 (say `GPIOB[0]`) out of PS `ad_iobuf` and drive from
  `tx_sel`. Square wave at 1 / (2 x chirp) or slower has no timing concern:
  false-path port.
- `tdm_en` with `triangle_en`: four legs per period, A-up, A-down, B-up, B-down.
  Down chirps stay on odd rows; `MAX_VELOCITY` drops to a quarter of sawtooth.
- Timing: `tx_sel` flips at NCO leg boundary. RF chirp leaves AD9361
  fraction of microsecond later. Mismatch lands in chirp-boundary
  transient that already exists (~13 IF samples at /8). Add `TX_SEL_DELAY`
  register only if 8.4 shows it matters.
- Python: `TDM_EN` config field (requires `FABRIC_DECHIRP_EN`). `register_image`
  sets bit6. `fabric_ctl.enable` passes bit6 in pre-COMMIT CTRL word. Capture
  holds `LEGS_PER_PERIOD x CHIRP_REPS` rows.
- VUnit (`tb_fmcw_core`): `o_tx_sel` toggles every chirp (every 2 with
  `triangle_en`); the period tag and DMA sync fire on the first A chirp only; with `tdm_en` = 0 everything is bit-identical to FMC4;
  decimate-legs still yields `SWEEP_LEN // 8` per leg.

### 8.4 Bench test in the radar (no antennas)

`SDR_LOOPBACK_EN = False`, fabric /8, `TDM_EN`. TX1 -> switch common; port A (RF2,
`tx_sel` 0 -> V_CTL low) -> RX1 **without a pad**; port B -> a 50 ohm termination. TX
-30 dB with `SDR_TX_GAIN_MAX_DB` -20 for the session (~-30 dBm at RX1). 30 dB pad does
not work here: E200's own TX1 -> RX1 leak (~40-44 dB) sits only ~9 dB under
padded path and hides switch. Module VDD from J30 pin 1 (draws ~60 mA, too much
for GPIO pin). Per row mean IF power:

- even rows (A) show cable path at full level. Odd rows (B) lower by
  in-system isolation. Compare with 8.2.
- loud row is row 0 in **every** capture: sync per pair works.
- swap A and B at switch: pattern flips.
- first IF samples of each chirp: switch transient stays inside
  existing boundary transient.

Done when VNA numbers written down, VUnit green and bench test
passes.

---

## 9. K8, K9 - patch antennas

Read first: 13.2.

### 9.1 Targets

- **Match**: S11 < -10 dB over 5.75-5.85 GHz (the chirp spans 5.775-5.825).
- **Gain**: ~10.8 dBi per column on FR4 (sim at eps_r 4.6; 10.3 in the TX pair; FR4 loss
  costs ~4 dB).
- **Beam**: azimuth HPBW >= 60 deg, elevation ~13 deg.
- **Polarization**: linear, same on TX and RX. When mixing with COTS
  antennas match their polarization.

### 9.2 Why columns, not square arrays

Angle comes from phase difference between two TX positions and is only
unambiguous for `|sin(theta)| < lambda / (2 d)` with `d` distance between
two TX columns' phase centres.

| Centre spacing d | Unambiguous field of view |
|---|---|
| lambda/2 = 25.9 mm | +-90 deg |
| 0.6 lambda = 31 mm | +-56 deg |
| two 4x4 arrays side by side (~2.8 lambda) | +-10 deg, about the beam itself |

Series-fed **1x8 column** is ~16 mm wide so two fit at lambda/2. They
give narrow elevation beam, wide azimuth beam and angle unambiguous
across it. Standard automotive FMCW layout.

### 9.3 K8 - single patch first

- Substrate: FR4, 1.6 mm, 2 layers. Nominal eps_r 4.4, but 4.2-4.6 in practice
  at 5.8 GHz, tan d ~0.02. Spread moves resonance ~60 MHz per 0.1 eps_r,
  more than patch bandwidth allows, hence calibration board first.
- Starting dimensions (transmission-line model, eps_r 4.4): W ~ 15.7 mm,
  L ~ 11.8 mm, inset feed from a 50 ohm line. "1.6 mm" 2-layer board is ~1.5 mm
  dielectric plus copper so simulate h = 1.5 mm (line ~2.9 mm wide). Final
  numbers from openEMS (`scripts/antenna_design/`): ~60 % radiation efficiency
  on FR4, ~5.7 dBi per patch.
- One fixed geometry, eps_r 4.4 design. Its simulated resonance vs eps_r is
  calibration table (`sweep_eps_r.py`).
- Second board: line pair, 95 and 25 mm. S21 phase difference gives eps_eff
  with SMA launches cancelled. Loss difference gives dB/mm and tan d.
- Edge-mount SMAs (Molex 73251-1150), soldered with the K5 skills.
- Measure S11 and back out eps_r: `sweep_eps_r.py --measured <GHz>` (the formula
  `eps_r_real ~ eps_r_sim * (f_sim / f_meas)^2` is a cross-check). Launch can
  move S11 minimum 20-35 MHz, about 0.05 eps_r.
- K9 uses lines' eps_eff for element pitch and phase and patch eps_r for
  patch dimensions. FR4 anisotropic so two can differ few %.
- Fallback: Move LO carrier to resonance frequency. If too big deviation then RO4350B or JLCPCB's PTFE at 1.52 mm (JLCPCB has no RO4003C, and 0.5 mm is too thin for a patch). On RO4350B,
  simulate with the design Dk 3.66.

Done when eps_r from patch and from lines' eps_eff agree within ~0.1
and eps_eff, lambda_g and dB/mm written into `results.md`.

Result (2026-10-23, `results.md` "Measured"): patch 4.61, lines 4.85. 0.24 gap misses
target. K9 designed at 4.6. K9 witness settled gap (2026-11-09): two laminate
panels, lines right (`results.md`).

### 9.4 K9 - columns

Designed in `scripts/antenna_design/column_sim.py`; results in `results.md`.

- Series-fed 1x8, end-fed, vertical polarization. Pitch set by in-phase
  condition (patch + connector): 23.98 mm at eps_r 4.6 (0.46 lambda0, no grating lobes;
  24.6 mm in the 4.4 baseline). The board is 226 mm long.
- **Uniform, no taper.** Elevation sidelobes hit ground within ~4 m inside
  close-in mask. Clutter that matters is main-beam ground from ~15 m out,
  which only MTI removes. Taylor taper is learning variant (sim: -19 / -22 dB,
  with per-section connector lengths).
- **TX board**: two columns, translated copies, centre spacing lambda/2 = 25.9 mm.
  Identical straight feeds to SMAs. Sim coupling -24 dB. Do not widen
  spacing: at 0.6 lambda strong close targets alias at +-56 deg. Tab with
  mounting holes for switch module, behind ground plane or past feed end.
- **RX board**: one column of same design so two-antenna gain method holds.
  For first angle field day COTS sector (V port, tilted up ~4 deg) is
  better RX: 16 dBi and 120 deg.
- Witness coupon (single patch or short line pair) on every board: K9 FR4
  batch may not be K8's.
- Expected (sim, re-tuned at eps_r 4.6 on 2026-10-23): 10.8 dBi (10.3 in the TX pair),
  azimuth HPBW ~79 deg, elevation 13.4 deg, ~2 deg of beam tilt per 0.1 eps_r. If the
  board is really 4.85 (the K8 lines): -1.8 dB, S11 -11.8 dB, tilt +5 deg. Witness
  patch tells which.
- **fc is trim for batch drift.** Patch resonance and section phase both scale
  with `f * sqrt(eps_eff)` so board with eps_r 0.1 high is right board ~60 MHz
  lower: moving `CHIRP_FC_HZ` fixes match and tilt together. Legal window for
  50 MHz chirp: fc 5.750-5.850 GHz (SRD), about +-0.08 eps_r. Untuned column
  already holds at eps_r +-0.1 (S11 <= -15 dB, tilt <= 2 deg, gain -0.7 dB) so
  witness coupon picks fc. Redesign only if shift exceeds window.
- **Outcome**: K9 batch reads ~4.8 past window. Boards kept (2026-12-05): fc and
  mount tilt from elevation cut (9.5), 1.5-1.8 dB gain lost (`results.md`, K9).
- Order TX and RX boards together: one batch, one fc. Run 9.5 turntable
  curve at fc you will use.

### 9.5 K9 - bench measurements

- **S-parameters** (VNA from K4):
  - S11 of every column.
  - S21 between the two TX columns (coupling, target <= -20 dB, sim -24 dB. At
    -15 dB uncalibrated angle error reaches ~8 deg).
  - S21 between TX and RX boards vs spacing (isolation - replaces Part G's
    skipped isolation item). Reference: leakage E200 sees with COTS
    antennas at 1.5 m, measured once with same RX gain.
- **Gain, pattern and phase curve on the LiteVNA, not the E200** (decided 2026-11-02;
  recipe `scripts/antenna_design/k9_turntable.md`). In radar E200's own TX1 -> RX1
  leak (~40-44 dB) lands within range bin of 2 m antenna path (~32 dB plus cables),
  only 5-10 dB under it: several dB on level, tens of degrees on psi. VNA has no
  such leak (floor -81 dB at IFBW 12 Hz).
- **Gain, two-antenna method**: RX column and one TX column (same design) face to
  face at R >= 2 m (far field `2 D^2 / lambda` ~ 2.0 m for 226 mm board. At 2 m it
  reads ~0.2 dB low). Calibrate at cable ends that meet antennas then:

  ```
  G_dBi = 0.5 * (S21_dB + FSPL(R))
  FSPL(R) = 20*log10(4*pi*R / lambda)      # 53.7 dB at 2 m, 57.3 dB at 3 m
  ```

  Other TX column sits on 50 ohm load as switch leaves it (nonreflective).
- **Pattern**: rotate TX board on marked turntable (5 deg steps), RX column
  fixed >= 2 m away. Port 1 on column A then on B (other on load), port 2 on
  RX column: |S21| gives A and B patterns (HPBW, sidelobes) and S21 phase,
  A minus B, vs angle is **K10's calibration curve**. Mandatory: in sim
  curve is 4.6 deg rms off `pi sin(theta)`, ~2 deg of angle at 30 deg.
  - Moving port-1 cable between A and B adds constant phase. Only curve
    shape used: constant, switch and E200 all in psi0, set in
    field (10.2).
  - E200 version (TDM on, levels from `dechirp_verify.range_profile_db`) reads
    through leak: cross-check at most.
- Measure outdoors or with walls and floor far away, antennas >= 1.5 m high. Floor
  bounce ruins pattern.

Done when both boards characterized (S11, coupling, isolation vs spacing, gain
+-1 dB, azimuth pattern, A-B phase curve) and numbers written down.

### 9.6 TX power with patches

```
SDR_TX_GAIN_DB ~ 14 - G_tx + L_txcable + L_switch - 6.5   # dB; 6.5 dBm = typ port at 0 dB
```

`L_switch` is IL measured in 8.2 (3.0 dB). With TX pair's 10.3 dBi (sim) and
1.9 dB cable it gives +2.1: above 0 so patches run at 0 dB, ~12 dBm EIRP (1.3).
Redo with measured gain (9.5): above 12.4 dBi result goes negative again.

**Value belongs to antenna.** 0 dB into 16 dBi sector is ~20 dBm EIRP, 6 dB
over cap (needs ~-5 dB, `CLAUDE.md`). Set `SDR_TX_GAIN_DB` again at every TX
antenna swap and put same value into `SDR_TX_GAIN_MAX_DB` for field sessions so
typo cannot exceed limit.

---

## 10. K10 - angle on the host; K11 - field day 2

### 10.1 K10 - angle (TDM)

Read first: 13.4.

- `process_cpi` with `TDM_EN`: `A = full[0::2]`, `B = full[1::2]`, both up-chirps
  (no conj, no Doppler re-alignment). `T_rep = 2T` in `build_cpi_context` and
  `MAX_VELOCITY`, as triangle mode already does. Keep **complex** RD matrices:
  angle needs phase. Detect on `|X_A|^2 + |X_B|^2`.
- Per detection: `dphi = angle(X_B * conj(X_A))`. Remove the motion term:
  `psi = dphi - 2*pi*f_d*T - phi_cal`, where `f_d` is detection's slow-time
  frequency read off Doppler FFT's own frequency axis (sample interval `2T`,
  sub-bin refined) - not derived from v, sidestepping velocity sign
  convention. Then `theta = asin(psi * lambda / (2*pi*d))`, or a lookup on the K9
  turntable curve, which also absorbs mutual coupling. `lambda` from
  `CHIRP_FC_HZ` (fc may move, 9.4). `d` is physical 25.9 mm.
- A half-bin error in `f_d` leaves 0.7 deg of psi at 128 chirps per antenna: ~0.22 deg
  of angle at boresight, 0.26 at 30 deg. Sub-bin refinement on log power takes it
  under 0.01 deg (K10 exercise, 2026-10-28).
- **Sign**: `IF = TX * conj(RX)` conjugates echo phase so sign of psi vs
  theta runs opposite to textbook. Fix by experiment (walk to one side) and
  write into `CLAUDE.md` next to Doppler sign.
- **Accuracy** (d = lambda/2): `sigma_dphi ~ 1/sqrt(SNR)` and
  `sigma_theta ~ sigma_dphi / (pi cos theta)`. That is 1.8 deg at 20 dB SNR, 0.6 deg
  at 30 dB. 1.8 deg is ~9.5 m of cross-range at 300 m.
- **Limits**: two virtual elements measure one angle per range-Doppler cell. Two
  targets in one cell give blended angle, ghost between them. Separation comes
  from range and Doppler only. Accuracy collapses towards +-90 deg (cos theta
  term).
- `TargetSim.apply_if` with `TDM_EN`: every row is an up-chirp (no sign flip on odd
  rows); odd rows get `exp(-j 2 pi d sin(theta) / lambda)` (estimator's d and
  lambda not `pi sin(theta)`: d not exactly lambda/2) on top of continuous
  Doppler, sign matched to hardware once found. `FakeTarget` gains `theta0`. Tests
  whole chain offline and in loopback before any antenna exists.
- Targets gain `theta` (deg). GUI: a Sector-PPI (x-y scatter) next to the RD maps,
  `x = r sin(theta)`, `y = r cos(theta)` computed there not in `process_cpi`.

Done when fake targets at +-30 deg come back within 1 deg at 0 and +-20 m/s (Doppler
correction at work) and in field person walking known line traces
it.

### 10.2 K11 - field day 2

(x, y) tracker moved to Phase 7 (L5). This step records what it validates on (L7b).

- One change at a time: RX column in place of grid (COTS sector still TX)
  then TX board through switch with TDM on. Set the TX gain per 9.6 at each TX
  swap: ~-5 dB for the sector, 0 dB for the patches. Short on SNR: sector (V port,
  free once TX board up) as RX is +5 dB over column (9.4).
- psi0 next (needs TX board) from corner reflector carried radially along
  boresight (K9 in `TODO.md`). +-3 deg of psi enough: psi0 error is mostly
  map rotation (1 deg per 3 deg of psi) with 0.3 deg distortion at 40 deg. Do
  not chase further than you can aim board.
- Then person walking known path and car along road. Record everything.

Done when psi0 set, person walking known line traces it on PPI (K10's
field check) and recordings exist for Phase 7's L7b.

---

## 11. Decision gate - fabric FFT/CFAR

Not planned in Phase 6. Revisit when one of these holds:

- After K1's fixes host fps with TDM + tracking falls below what tracker needs
  (~10-15 CPIs/s).
- Standalone sensor (detections-only link) or microsecond latency becomes goal.

Design notes for when it comes:

- `N_IF` = 707 is not a power of two. Xilinx FFT wants 512 or 1024: zero-pad
  to 1024 or pick `SWEEP_LEN` = 8 x 512 = 4096 (72 us) or 8 x 1024 = 8192 (145 us)
  so leg is power of two.
- Budget: 99/220 DSPs used since the folded FIR (TDM adds none); range + Doppler FFT ~10-35 DSPs
  and corner turn BRAM-bound (archived Phase 5 guide, Section 4.2).

---

## 12. Troubleshooting

- **Patch resonance >100 MHz off** -> eps_r. Re-extract from single patch
  (9.3) instead of trimming blindly.
- **Pattern full of ripple** -> multipath, usually floor or wall bounce. Go
  outdoors and higher.
- **Isolation reads same whatever the switch** -> at VNA floor
  (K4). Quote as ">= floor".
- **Gain or A-B phase measured in the radar disagrees with the VNA** -> the E200's own
  TX1 -> RX1 leak, 5-10 dB under a 2 m antenna path (9.5). Trust the VNA.
- **Range shorter than 1.3's table** -> check the TX gain first: patches run at 0 dB,
  sector at ~-5 dB (9.6). Value left over from other antenna is either 5 dB
  short or over cap.
- **Even and odd rows at same level in 8.4** -> switch not switching:
  EN not low, no VDD, the wrong J30 pin, or `tdm_en` not committed.
- **Loud row changes between captures** -> DMA sync still fires per chirp
  not per pair (8.3).
- **Angle drifts with target speed** -> Doppler term missing or wrong
  sign (10.1).
- **Angles mirrored** -> conj convention or A and B swapped (10.1). Fix by
  experiment then write down.
- **RX saturates with the patches close together** -> isolation: more spacing, a
  metal fence between the boards, or lower RX gain. Check against the 9.5 S21
  numbers.

## 13. Reading - before each lane

Phase 6 mostly new ground: RF measurement, antennas, array signal processing
(tracking reading: Phase 7, Section 4). Per lane: concepts worth owning before building,
what to read, small exercise that makes them stick. Read lane's list
before its first step. Exercises are hour or two each, in numpy, openEMS or
on paper.

### 13.1 RF measurement and soldering (before K4)

Concepts:
- Transmission lines: characteristic impedance, reflection, standing waves,
  electrical length, velocity factor, loss per metre and why it rises with
  frequency.
- S-parameters: S11 and S21, return loss, VSWR, insertion loss, isolation; enough
  Smith chart to read a match.
- VNA calibration: error terms, SOLT, reference planes, what calibration removes
  and what it cannot (a bad connector after the reference plane).
- Reading an RF component datasheet: IL, isolation, return loss, P1dB, switching
  time, control logic levels.
- Soldering: wetting, heat transfer, why flux matters, what a good joint looks
  like; ESD.

Read:
- Pozar, *Microwave Engineering* (Wiley): transmission lines, microwave network
  analysis (S-parameters), the Smith chart.
- Hiebel, *Fundamentals of Vector Network Analysis* (Rohde & Schwarz): calibration
  and error terms, for when a reading looks wrong.
- Your VNA's manual, including its calibration procedure.
- Adafruit, "Adafruit Guide to Excellent Soldering" (learn.adafruit.com).

Exercises:
- Predict S21 for 2 m of HF240 and for one VAT-15A+ at 5.8 GHz before K4 measures
  them.
- On a paper Smith chart: an open-ended 50 ohm line, S11 vs electrical length. Then
  measure it.
- Read the HMC849A datasheet and write one line per spec: what it means, and what it
  does to the radar (IL -> TX power, isolation -> angle error, switching time ->
  boundary transient).

### 13.2 Antennas (before K8)

Concepts:
- Microstrip: effective permittivity, guided wavelength (why a series-fed pitch is
  ~lambda_g), 50 ohm line width.
- The patch itself: the cavity and transmission-line models, fringing and the
  resonant length, inset-feed impedance, bandwidth vs substrate thickness and
  eps_r, surface waves.
- Antenna parameters: directivity vs gain vs efficiency, HPBW, sidelobes,
  polarization, the far field (`2 D^2 / lambda`), Friis.
- Arrays: array factor, grating lobes, series vs corporate feeds, amplitude taper
  (Dolph-Chebyshev, Taylor) vs sidelobes, mutual coupling.
- EM simulation (FDTD): mesh resolution (~lambda/20 in the dielectric, finer at
  edges), ports, absorbing boundaries (PML), checking convergence.

Read:
- Balanis, *Antenna Theory: Analysis and Design* (Wiley): the chapters on
  fundamental antenna parameters, on arrays, and on microstrip antennas. The patch
  equations behind 9.3 come from the last one. The standard reference.
- openEMS tutorials (docs.openems.de), "Simple Patch Antenna": run it unchanged
  first, then retarget it to 5.8 GHz on FR4.
- Garg, Bhartia, Bahl, Ittipiboon, *Microstrip Antenna Design Handbook* (Artech
  House): practical design data, including series-fed arrays.
- Search terms for the column: "series-fed microstrip patch array", "comb-line
  array", "automotive radar antenna" (24/77 GHz radars use the same topology).

Exercises:
- Compute W, L and the 50 ohm line width by hand from the Balanis and Pozar
  formulas, and compare with 9.3.
- Simulate your 5.8 GHz patch and sweep eps_r over 4.2-4.6. Watching the
  resonance move is the argument for K8's calibration spin.
- Plot array factors in numpy: 8 elements at 0.46 lambda (the column in
  elevation), two elements at lambda/2 and at 2.8 lambda (9.2's ambiguity table).

### 13.3 Tracking: moved to Phase 7

Section 4 of `docs/AntSDR_Phase7_Tracking_Guide.md` (2026-11-05).

### 13.4 Angle estimation and TDM-MIMO (before K7 and K10)

Concepts:
- Phase interferometry and the uniform linear array steering vector; lambda/2
  spacing and ambiguity.
- MIMO virtual arrays: M TX and N RX act like M x N receivers at the sums of the
  positions; TDM separates the TX in time.
- Motion in TDM: the Doppler phase between TX slots, and why it must come out before
  the angle.
- The Cramer-Rao bound for angle vs SNR (where 10.1's 1.8 deg at 20 dB comes from).
- Array calibration: channel phase and gain offsets, mutual coupling.
- Beamforming and the angle FFT, for more than two elements.

Read:
- Texas Instruments, "Introduction to mmWave Sensing: FMCW Radars" (training
  series by Sandeep Rao): range, velocity and angle estimation on the same
  processing chain as this radar.
- Texas Instruments application report "MIMO Radar" (SWRA554): virtual arrays and
  TDM-MIMO.
- Richards, *Fundamentals of Radar Signal Processing* (McGraw-Hill): Doppler
  processing, CFAR and detection theory for what already exists, and the
  beamforming chapter for angle.

Exercise:
- Simulate 2T1R TDM in numpy: a target at theta and v, estimate theta with and
  without the Doppler correction, and plot the angle error vs v. Then check
  sigma_theta vs SNR against 10.1's formula.

## Appendix A - Phase 6 kit

Owned: pads, terminations, HF240 cables, VBFZ filters, jumpers, COTS antennas,
tripods (`hardware/materials.md`).

To buy, in the order the steps need it:

- K4: VNA to >= 6 GHz (LiteVNA-64 class) with SMA calibration standards.
- K5: temperature-controlled soldering iron with a fine conical and a small chisel
  tip, 0.5-0.8 mm leaded solder, flux, desoldering wick, a tip cleaner, ventilation;
  a straight 10-pin 2.0 mm pitch header (J30 is 2.0 mm, not 2.54); 2.0 mm female
  leads or a 2.0 -> 2.54 mm adapter; a practice board.
- K6: a trihedral corner reflector, ~30 cm edges (stiff cardboard and kitchen foil
  will do for the range check).
- K7: the HMC849A switch module (8.1), two of them.
- K8/K9: PCBs, FR4 1.6 mm, 2 layers (RO4350B 1.52 mm quote as fallback); edge-mount SMAs
  rated well past 6 GHz.
- K9: a turntable (lazy susan + printed protractor) and a tripod mount for the
  boards.

## Appendix B - 2R2T fallback (K0 results, 2026-09-28)

K0 passed on board. Procedure and details in `.claude/rules/hdl.md` ("2R2T mode").
In short:

- **Switch**: one dtb property on SD card,
  `fdtput -t s devicetree.dtb /amba/spi@e0006000/ad9361-phy@0 compatible adi,ad9361`.
  Card keeps `devicetree_1r1t.dtb` / `devicetree_2r2t.dtb`.
- **Cap**: FS <= 30.72 MSPS; 56.6 returns EINVAL ("Failed CMOS MODE DATA_CLK >
  61.44MSPS", `ad9361_validate_trx_clock_chain`). Sources: AD9361 datasheet (CMOS
  DATA_CLK 61.44 MHz max), UG-570 (the digital interface chapter), ADI's Pluto
  "hacking" page ("maximum sample rate is reduced from 61.44 MSPS to 30.72 MSPS"),
  the E200 schematic (AD9361 bus on bank 34 at 1.8 V).
- **Proven**: fabric transparent to 2R2T (`decim_ramp_check.py` bit-exact,
  `dechirp_verify.py --ab` PASS at 30.72 MSPS / 25 MHz); loopback dechirp delay 20
  at 30.72 MSPS; RX2 data path alive. Open: RX2 on a real signal.
- **Connectors**: RX2 and TX2 are IPEX (U.FL); short IPEX-to-SMA pigtails.
- **What 2R would still need** (old K7): second `mixer_dechirp` on channels
  2/3 with same DECHIRP_DELAY, second decimator pair, identical latency (channel
  skew is phase error growing with range which boresight calibration
  cannot remove), +~27 DSPs. Verified by identical-stimulus VUnit and splitter
  sweep.
- **Later option**: in 2R2T TX2 live too and fabric could put NCO on
  TX1 or TX2 per chirp: 2T2R TDM, four virtual elements, no external switch - step
  to take if angle *resolution* ever wanted. Still 30.72 MSPS.
- **Preview of 6 m bins without any of this**: replay 50 MHz recording using only
  first half of each chirp's samples (25 MHz of sweep, 6 m bins, 3 dB less SNR).
