# K9 bench: solder, S-parameters, turntable (LiteVNA)

Guide 9.5, done on VNA instead of E200. In radar E200's own TX1 -> RX1
leak sits in same range cell as turntable path, only ~5-10 dB under it, and bends
A-B phase by tens of deg (`TODO.md`, K9). VNA has no such leak. It measures
curve shape. Radar later adds one constant, psi0 (`TODO.md`, K11).

Out: batch eps_r (sets fc), S11 per column, A-B coupling, TX-RX isolation, TX
board azimuth pattern (A and B), column gain, beam tilt, and A-B phase vs
angle K10 uses as lookup.

## Checklist

Prep, indoors:

- [x] 0 - solder, witness, column S11, coupling (2026-11-09, `results.md` K9).
- [x] Print (`mount/make_stl.sh` -> `local/mount/`): `bracket_tx`, `bracket_rx`, `mast_head`,
      `mast_base`, `pole_top`, `clamp_35` (~100 g PLA; radar adds 3x `clamp_20`). Hardware, each with a nut:

      - M2.5x12 x8, 
      - M2.5x20 x1, 
      - M2.5x8 x4 (switch), 
      -M2x12-16 x8 (boards); 
      - no socket screws: tape the pipe / pole ends snug, tape round each joint; 
      - gaffer or double-sided foam tape (lazy susan to `pole_top` and `mast_base`). 
      - 20 mm PVC pipe ~200 mm (mast).
- [ ] Boards on brackets, feed end at `< FEED`.
- [ ] Nano: flash `k9_switch` (1.1, done), wire it, bench test: `a` / `b` flips S21 between A and B.
- [ ] Links labelled: A (J1) -> RF2, B (J2) -> RF1 (1.2).
- [ ] Turntable: `pole_top` on the TX tripod, lazy susan, `mast_base`, mast, `mast_head`,
      `bracket_tx` upright, feed end up (1.3). Angle scale on the rim (1.4).
- [ ] Pack Kit list.

Field, calm dry day (~3 h): 2 set up -> 3 calibrate -> 4 zero + switch check -> 5 azimuth
sweep (39 angles x A, B) -> 6 gain -> 7 isolation -> 8 elevation cut. Home: 9 analyse.

## Kit

- Section 0: K5 soldering kit, calipers, 5 Molex SMAs (TX 3, RX 2), K8 line-pair
  `.s2p` files (`~/work/projects/sdr/nanovna/patch_witness/`).

- LiteVNA-64 + cal kit; laptop with NanoVNA-Saver >= 0.7.0 (USB).
- Port 1 cable: both 2 m HF240s joined by f-f barrel (4 m). Port 2 cable: 0.3 m VNA
  cable. Second f-f barrel for calibration.
- TX board, RX board, switch module that goes on radar, and two m-m links
  (adapters or jumpers) from its RF1 / RF2 to board. Part of calibration:
  never swap or replace afterwards.
- 3.3 V bench supply (current limit 100 mA), Arduino, Dupont leads that reach board
  (~2 m), 1 k + 2 k resistor if Arduino is 5 V board.
- Two tripods (35 mm poles), lazy susan, printed mount (`mount/k9_mount.scad`) with
  bolts, 20 mm pipe mast, printed angle scale (1.4), tape,
  tape measure, spirit level, laser pointer, small mirror.
- Mains at site for supply.

## Rules

- **VNA radiates.** Outdoors sweep 5.725-5.875 GHz only (SRD band). Even 0 dBm out is
  ~+3 dBm EIRP, far under 14 dBm cap. Section 0's wide sweep indoors and brief, as K8.
- **ESD** (switch class 1A): touch ground before touching module, lead or antenna.
- **Power order**: supply on then Arduino. Off in reverse. V_CTL must never exceed
  VDD + 1 V.
- **A = RF2 = V_CTL low** (the radar's `tx_sel` 0), **B = RF1 = V_CTL high**.
  **+theta = RX board on B's side** of TX board's normal (as `FakeTarget.theta0`).
- Between A and B reading of one angle touch nothing.

## 0. Solder and check (indoors) [DONE]

Sweep 5.0-6.3 GHz, 401 points, as K8 (`k8_analyze.py` needs K8's grid). Files into
`scripts/antenna_design/local/k9_bench/<date>/`.

1. **Before iron**: calipers on each board at tab and column's far end (K8
   cores 1.49 / 1.54 mm: tests two-panel fit, `results.md`). Mask open over
   copper, SMA ground holes plated.
2. **Witness SMAs, both boards, first.** Solder as on K8: same solder amount, centre pin
   flat on trace. eps_r readout removes K8's launch so launch must match.

   ```
   python k8_analyze.py --patch <witness>.s1p --short <K8 short>.s2p --long <K8 long>.s2p
   ```

   Raw dip near K8's 5.819 GHz / -11.5 dB = same launch. Launch-removed eps_r -> fc
   (5.750-5.850 GHz, guide 9.4). Both boards should agree. Keep tab until done.
3. **RX column, then TX A and B.** S11 of each right after soldering. Launch dominates
   (-6 to -8 dB): judge resonance and whether A matches B, not depth.
4. **Coupling**: S21 between A and B (port 1 on A, port 2 on B). Target <= -20 dB, sim -24.

## 1. Prepare (indoors)

1. **Switch control.** Toggle V_CTL not EN: EN stays at GND (EN high
   switches both ports off).

   | Module pin | To |
   |---|---|
   | VDD | supply +3.3 V |
   | GND | supply minus and Arduino GND |
   | EN | GND |
   | V_CTL | 3.3 V Arduino: a digital pin. 5 V Arduino: pin -> 1 k -> V_CTL, V_CTL -> 2 k -> GND (3.3 V high) |

   Sketch: `k9_switch/k9_switch.ino` (Nano, D2; serial 115200, `a` / `b` / `?`):

   ```
   arduino-cli core install arduino:avr
   arduino-cli compile --fqbn arduino:avr:nano scripts/antenna_design/k9_switch
   arduino-cli upload -p /dev/ttyUSB0 --fqbn arduino:avr:nano:cpu=atmega328old scripts/antenna_design/k9_switch
   arduino-cli monitor -p /dev/ttyUSB0 -c baudrate=115200
   ```

   `atmega328old` is clone bootloader. If upload fails drop `:cpu=...`. Port access
   like NanoVNA-Saver: `sg dialout -c "..."`.
2. **Links**: column A (J1, outer) -> switch RF2, column B (J2, next to the witness) -> RF1.
   Label both columns and both links.
3. **Mast**: mark lazy susan centre (two diameters). `mast_base` with centre hole
   over mark, arrow towards RX tripod. Tape it down. Mount puts
   patch face in plane through centre and centre line between columns
   over it (spec: within 1 cm. 5 cm off gives 0.6 deg at 30 deg). Columns vertical (spirit
   level). Nylon bolts near board, no metal within 10 cm. **Feed end up**: switch
   sits on bracket back near feed end and would hit pipe below head. Two Wurth links
   loop from switch to J1 / J2. Tape loops so they never move.
   Leads and port 1 cable down back of mast.
4. **Angle scale**: print `local/mount/protractor.pdf` at 100 % (`mount/protractor.py`,
   `--d` = rim diameter, default 295 mm). Check 100 mm bar. Cut out set 1, join two
   pieces at overlap, wrap round top's rim, ticks down. Pointer: card strip
   taped to fixed base, bent up to rim. Tape base to `pole_top` so it cannot turn.

## 2. Set up (outdoors)

1. Calm day, open ground, no walls or cars within ~10 m. Column centres same
   height, >= 1.5 m. Patch faces 2.5 m apart (far field 2.05 m). RX board vertical, feed
   end same way as TX board, aimed at turntable by eye (never moves so aim is common to
   every angle).
2. VNA on RX tripod below RX board. Port 2 -> 0.3 m cable -> RX column. Port 1 ->
   4 m cable -> switch RFC, hanging >= 0.5 m below line between boards, with
   ~30 cm loose loop at mast so 90 deg turn does not pull it. If it does not reach
   without crossing that line get longer cable rather than raise it into beam.
3. Supply and Arduino on ground behind RX tripod, leads to module. Supply on
   then Arduino (USB to laptop).

## 3. Calibrate

1. **Settings**: 5.725-5.875 GHz, 201 points, IFBW 100 Hz (or the nearest), default output
   power. NanoVNA-Saver sweeps exactly this span.
2. **Cal** (as K7), port 1 cable looped back to the VNA: barrel on the port 1 cable end;
   SOL on the barrel face; isolation with loads on the barrel and on the port 2 cable;
   thru = port 2 cable into the barrel. Remove barrel (S21 then reads ~0.1 dB high).
   Save to memory slot.
3. **Check**: thru again, 0 dB and 0 deg flat. Loads on both ends: S21 <= -75 dB, else
   lower the IFBW and recalibrate.
4. **Connect**: port 1 cable -> switch RFC, port 2 cable -> RX column. Laying 4 m cable
   out moves it ~0.1 dB and phase common to A and B: harmless. From here only
   turntable moves cables.

## 4. Zero and switch check

1. **Zero**: tape mirror flat on TX board front, centred. Hold laser at
   RX column centre height just in front of it, aimed at mirror. Turn lazy susan
   until spot lands back on laser (1 deg off moves it ~9 cm). Re-tape pointer
   (not board) to read 0. Remove mirror.
2. **Switch check**: at 0 read (do not save) S21 phase at fc after `a` then after
   `b`. Turn to +30 and repeat. `(angle B - angle A)` at +30, minus the same at 0,
   should be about +96 deg (sim).
   - About -96: + and - or A and B swapped. Fix labels now (+ and -: scale set 2).
   - No change between `a` and `b`: switch not switching (VDD, EN, V_CTL).

## 5. Sweep

Order: 0, +5, ..., +90, back to 0, -5, ..., -90, back to 0. At each angle:

1. Turn, let board stop moving, walk back to same spot behind RX tripod.
2. `a`, sweep, save `<angle>_A.s2p`; `b`, sweep, save `<angle>_B.s2p`. Angles as `p030`,
   `m030`; the three zeros `z1`, `z2`, `z3`.
3. Into `scripts/antenna_design/local/k9_turntable/<date>/` (git-ignored).

**Drift**: at `z2` and `z3`, `(angle B - angle A)` within 1 deg of `z1` and the levels
within 0.2 dB. Else something moved (cable, board on mast): find it, redo that half.

## 6. Gain

At 0: R = patch face to patch face (tape measure). Per column, at fc:

```
G = 0.5 * (S21_dB + 3.0 + FSPL)     # dBi: mean of TX column (in pair) and RX column
FSPL = 20*log10(4*pi*R*fc / c)       # 55.7 dB at 2.5 m
```

3.0 dB is switch (K7). Add link loss. Expect ~10.5 dBi (sim 10.3 TX, 10.8 RX).
Beam tilted up reads low here (both columns, ~1.7 dB each at 5 deg): section 8 separates
them.

## 7. Isolation

Turntable at 0 state `a`. RX board beside TX board, faces in one plane as on
radar. S21 at 3-4 spacings (edge gap 5 to 50 cm), saved as `iso_<cm>.s2p`. Reference:
E200 leak with COTS antennas at 1.5 m (guide 9.5).

## 8. Elevation cut (beam tilt)

K9 batch is eps_r ~4.8 not design 4.6: expect beam ~+4-5 deg off broadside
at 5.8 GHz (sim slope ~2.8 deg per 100 MHz). This measures it. Last bc it re-mounts both
boards.

1. Both boards on their side (columns horizontal, co-pol kept): unbolt each bracket, turn
   90 deg, bolt back (TX on `mast_head`, RX on `clamp_35`). Column middle stays over
   centre. Note which side feed end points to.
2. Zero with mirror (section 4). State `a` only.
3. -20 to +20 deg in 2 deg steps (mark them), `el_p04.s2p`, `el_m04.s2p`, ...

## 9. Analyse (your script)

At fc (5.750-5.850 GHz):

- **Pattern**: |S21_A| and |S21_B| vs angle, dB re their peak. HPBW (sim ~90 deg, embedded),
  first sidelobes; A and B should be mirror images. Ripple = multipath (guide 12).
- **Curve**: `psi(theta) = -(angle(S21_B) - angle(S21_A))` (the radar's sign: conj(RX)),
  unwrapped over angle. `c(theta) = psi(theta) - psi(0)`. Sim: ~-96 deg at +30, 4.6 deg
  rms off `-2*pi*d*sin(theta)/lambda` (d 25.9 mm) over +-60.
- **Zero check**: `c(theta) + c(-theta)` ~ 0. A steady sign means the zero is off: fit the
  shift that makes `c` odd.
- **Tilt**: elevation |S21| at 5.75 / 5.80 / 5.85 GHz, parabola through the top +-6 deg (dB)
  -> peak angle, towards or away from the feed end. Tilt vs f extrapolated to 0 = the
  broadside frequency. Mount the boards tilted by minus the tilt at the chosen fc.
- **Write down** in `results.md`, K9 "Measured": thickness, witness eps_r, fc, S11 per
  column, coupling, isolation vs spacing, R, gain, tilt vs f, HPBW, sidelobes, and `c` at
  5 deg steps over +-60.

Radar then reads `theta = c^-1(psi - psi0)` with psi0 from field (`TODO.md`, K11).
