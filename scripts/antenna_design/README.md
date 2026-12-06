# Antenna design (K8, guide 9.3)

openEMS FDTD sims of 5.8 GHz inset-fed patch on FR4.

| File | What |
|---|---|
| `Simple_Patch_Antenna.py` | One patch: S11 at the board edge, Zin at the feed point, pattern, efficiency, gain, tuning hints, KiCad summary |
| `sweep_eps_r.py` | The eps_r 4.4 geometry on eps_r 4.2-4.6: the calibration curve, `--measured <GHz>` -> eps_r |
| `results.md` | K8 and K9 designs, sims and measurements (hand-kept) |
| `eps_r_sweep.png` | Sweep plot (generated; `sweep_eps_r.py` prints the table) |
| `sweep/` | Per-run `.npz` sweep reads, plus plots. Delete `.npz` to re-simulate |
| `antenna-bringup/` | KiCad: the patch board (= the simulated board) |
| `line-pair/` | KiCad: two 50 Ohm lines, 95 and 25 mm, for eps_eff and loss |
| `line_pair_sim.py` | The line pair in openEMS: predicted phase, eps_eff, lambda_g, loss vs eps_r |
| `line_pair_sim/` | Its per-run `.npz` / `.s2p` (local, git-ignored; `--all` regenerates) |
| `k8_analyze.py` | VNA Touchstone files -> patch eps_r (launch removed via the line pair); line pair eps_eff, lambda_g, dB/mm, tan d, eps_r |
| `test_k8_analyze.py` | Its board-free tests (`python test_k8_analyze.py`) |
| `column_sim.py` | K9: series-fed 1xN column(s), one port per column, S11/S21, pattern cuts, A-B phase, KiCad summary |
| `column/` | Its per-run data (local, git-ignored) |
| `sma_launch_sim.py`, `sma_launch/` | The Molex edge SMA in openEMS: its bias on the K8 readings (data local) |
| `make_footprints.py` | Simulated copper -> KiCad 10 footprints in `antenna.pretty/` (K9 column, K8 witness patch); `test_make_footprints.py` |
| `k9_turntable.md` | K9 bench recipe on the LiteVNA: solder, witness eps_r, S11, coupling, isolation, pattern, gain, A-B phase curve |
| `tx/`, `rx/` | KiCad: the K9 boards (TX two columns, RX one column, witness tab on each) |
| `mount/`, `k9_switch/` | K9 turntable: printed brackets + protractor, Nano sketch driving the switch |

## Run

```bash
source ~/opt/openEMS/venv/bin/activate     # deactivate the radar .venv first
python Simple_Patch_Antenna.py [--design 4.4] [--eps-r E] [--out DIR] [--refine R]
python sweep_eps_r.py [--measured GHz]
python line_pair_sim.py --all              # simulate what is missing (the table k8_analyze reads)
python k8_analyze.py --patch p.s1p --short s.s2p --long l.s2p [--out DIR]   # any subset
```

- `k8_analyze.py` reads both tables (`sweep/`, `line_pair_sim/`) and runs simulated
  lines through same code as measurement. Line loss and eps_eff come from the
  eigenvalues of `T_long inv(T_short)`, which cancels identical launches exactly. Plain S21 difference printed as cross-check. LiteVNA measures no S22: assumes S22 = S11.

- Runs are tagged `d<design eps_r>_e<substrate eps_r>_r<refine>`: field data in
  `/tmp/Patch_Inset_<tag>`, saved results in `<out>/<tag>.*`.
- `--refine` scales the mesh (xy and substrate cells together). Converged (2026-10-05):
  the S11 null sits at 5.789 / 5.801 / 5.804 GHz at refine 1 / 1.5 / 2 (1.8 / 5.5 / 13 M
  cells, ~45 s / ~3.5 min / ~10 min). Sweep uses 1.5. 1 is fine for tuning, ~15 MHz low.
- x is resonant direction (feed runs along x): reverse of Balanis' L/W naming.
- Copper is PEC zero thickness no solder mask: open mask over patch.

## Boards (KiCad 10, 2026-10-05)

Two designs, one JLCPCB order: FR-4 TG135-140, 1.6 mm, 1 oz, HASL, order number at the
`JLCJLCJLCJLC` text (bottom). Gerbers read back and checked against `results.md`.

- **SMA**: Molex 73251-1153 (18 GHz, 1.60 mm board), stock footprint
  `SMA_Molex_73251-1153_EdgeMount_Horizontal`. Checked against `docs/datasheets/SD-73251-115.PDF`:
  widths and pitch match; pads 5.08 mm vs 5.84 drawn, holes 0.75 mm nearer the edge. Kept (4.75 mm legs still land). Board edge = pad start = footprint x -4.26.
- **Launch**: line starts at end of 2.29 mm centre pad (x 5.0) not over it. Narrow pad
  offsets pin capacitance (Molex's launch). Not in sim: S11 null depth
  will differ. Resonance and line pair's phase difference do not care.
- **Patch board**: `results.md` geometry as filled F.Cu rectangles (stroke 0), whole top
  mask open, no top silk plotted, solid GND plane on B.Cu.
- **Line pair**: 2.868 mm lines (the feed width), edge to edge 95 and 25 mm, so dL = 70 mm.
  Phase difference -> eps_eff with launches cancelled and no antenna model: check on
  sim and K9's element pitch (lambda_g). Loss difference -> tan d (~1.2 of ~1.4 dB is
  dielectric). Z0 ~50-56 Ohm expected, irrelevant to dphi. Measure with TDR.
- **KiCad habits**: grid origin at board edge on line centre, display origin = grid
  origin so dialogs read `results.md` numbers. Whole-top mask opening -> mask-bridge rule
  ignored. Pads at the edge: excluded (patch) or the `line-pair.kicad_dru` rule (min -0.01 mm:
  touching counts as a collision at 0). After every zone fill view that layer alone: DRC
  passes no-net or thermal-relieved plane.

## openEMS install

Built from source: apt package is 2019 snapshot (never `sudo apt install
openems`). Installs to `~/opt/openEMS` with own Python venv.

```bash
sudo apt-get install build-essential cmake git libhdf5-dev libvtk9-dev \
    libboost-all-dev libcgal-dev libtinyxml-dev qtbase5-dev libvtk9-qt-dev \
    python3-pip python3-venv
git clone --recursive https://github.com/thliebig/openEMS-Project.git
cd openEMS-Project && ./update_openEMS.sh ~/opt/openEMS --python --njobs=4
echo 'export PATH="$HOME/opt/openEMS/bin:$PATH"' >> ~/.bashrc
```

- `Killed` or compiler internal error = out of RAM: rerun with `--njobs=2`.
- The dependency check may list `python3-numpy`, `cython3`, `python3-h5py`, ... as missing:
  harmless with `--python` bc venv has own copies.
- Check: `openEMS` prints a banner, `AppCSXCAD` opens an empty viewer,
  `python3 -c "import CSXCAD, openEMS"` works inside the venv.

## K9 layout (`make_footprints.py`)

- `python make_footprints.py [column_sim options]` writes `antenna.pretty/`: column and
  witness patch, each one custom pad "1" (F.Cu + F.Mask). Same options as
  `column_sim.py` so re-tune or taper is one command. Origin = board edge on line
  centre. First 5 mm of line left to SMA centre pad, as on K8 (`--launch-gap`).
- Board to fabricate is eps_r 4.6 re-tune (`results.md`, K9): pass its options bc
  defaults are still 4.4 baseline.
- TX board: two columns at y = +-12.95 mm, Edge.Cuts 225.99 x 71.63 mm (y +-35.81). RX
  board: one column, 225.99 x 45.73 mm (y +-22.86). Solid GND on B.Cu, as simulated.
- SMA footprint's two plated ground holes are launch sim's vias: drill file
  must be in order. K8 launch measured like one without them (`results.md`, K8).
- Gerbers git-ignored: regenerate from KiCad (Fabrication Outputs) when needed.
- Witness patch: K8 table assumes K8 board. Keep its ground margins (about
  20 mm every side) and compare with K8 measurement not table alone.
