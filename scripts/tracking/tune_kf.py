"""
L7a KF tuning runner. Runs the (r, v) tracker on recorded sessions with tracking
overrides, dumps one CSV row per track update (innovation columns for the user to tune
TRACK_STD_A / _R / _V). Plumbing only: no statistics beyond bookkeeping.

    python scripts/tracking/tune_kf.py [SESSION_DIR ...] [--set TRACK_X=V ...]
           [--sweep TRACK_X=v1,v2,...] [--jobs N] [--out DIR] [--ekf] [--psi0 DEG]

No SESSION_DIR: the 15 default sessions under data/sessions/. Overrides, in order:
TRACK_EN=1, TRACK_FORCE_RV=1 (--ekf: TRACK_FORCE_RV=0), --set pairs, sweep point.
--sweep is repeatable (full grid, one run per point). Output per run:
<out>/<tag>/{updates,sessions}.csv, run.json. --ekf = EKF on TDM sessions, tag ekf_AXY.._R.._V.._TH..
--psi0 DEG re-calibrates the detection angles (TDM sessions only), tag adds P0<deg>.
Units: theta, z_th, th deg; y_th, s_*th* rad (y = [r, theta, v_r], S = HPH' + R); px, py, speed
m, m/s. px..theta, z_th, y_th, s_rth, s_thth, s_thv empty in KF mode.

Needs the repo venv: source .venv/bin/activate
"""

import argparse
import contextlib
import csv
import dataclasses
import itertools
import json
import math
import multiprocessing
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src" / "python"))
import numpy as np  # noqa: E402
from common import dsp, tracking  # noqa: E402
from common.config import c  # noqa: E402
from offline import replay  # noqa: E402

DEFAULT_GLOBS = ("20261119-22*", "20261121-12*", "20261121-13*")
DEFAULT_OUT = REPO / "scripts" / "tracking" / "local" / "l7a"
# speed classes by median |v| (m/s): upper bounds, last = car
STATIC_MAX, WALKER_MAX, RUNNER_BIKE_MAX = 0.5, 2.5, 6.0
SHORT = {"TRACK_STD_A": "A", "TRACK_STD_R": "R", "TRACK_STD_V": "V"}
# always-in-tag fields per mode: (field, tag letters)
KF_KEY = (("TRACK_STD_A", "A"), ("TRACK_STD_R", "R"), ("TRACK_STD_V", "V"))
EKF_KEY = (
    ("TRACK_STD_A_XY", "AXY"),
    ("TRACK_STD_R", "R"),
    ("TRACK_STD_V", "V"),
    ("TRACK_STD_THETA_MIN_DEG", "TH"),
)
UPDATE_COLS = (
    "session block t mti id num status age speed_class kind r v px py speed theta "
    "z_r z_v z_th snr_db nis y_r y_th y_v s_rr s_rth s_rv s_thth s_thv s_vv"
).split()
SESSION_COLS = (
    "session notes triangle_en chirp_reps chirp_fc_hz n_cpi duration_s cpi_rate vbin "
    "n_confirmed median_confirmed_life_s n_skipped"
).split()


def speed_class(a_median_v: float) -> str:
    if a_median_v < STATIC_MAX:
        return "static"
    if a_median_v < WALKER_MAX:
        return "walker"
    if a_median_v < RUNNER_BIKE_MAX:
        return "runner_bike"
    return "car"


def match_detection(a_snap: dict, a_targets: list[dict]) -> dict:
    """The one detection with the snapshot's snr_db (and theta, if it has one)."""
    hits = [
        d
        for d in a_targets
        if d["snr_db"] == a_snap["snr_db"]
        and (a_snap["theta"] is None or d.get("theta") == a_snap["theta"])
    ]
    if len(hits) != 1:
        raise RuntimeError(f"{len(hits)} detections match track {a_snap['id']}")
    return hits[0]


def recalibrate(a_targets, a_cfg, a_psi0_deg):
    """Detection thetas for psi0 a_psi0_deg: invert estimate_angle, re-apply. In place."""
    d_psi = np.radians(a_psi0_deg - a_cfg.ANGLE_PSI0_DEG)
    if d_psi == 0.0:
        return  # round trip would only add ULP noise
    k = c / (2 * np.pi * a_cfg.CHIRP_FC_HZ * a_cfg.TDM_TX_ANT_SEP_M)
    for d in a_targets:
        th = d.get("theta")
        if th is None:
            continue
        psi_old = -np.sin(np.radians(th)) / k
        psi_new = dsp.wrap_rad(psi_old - d_psi)
        d["theta"] = float(np.degrees(np.arcsin(np.clip(-psi_new * k, -1, 1))))


def _opt(a_v):
    return "" if a_v is None else a_v


def run_session(a_task):
    """One (run, session) task -> (run_idx, session_dir, rows, info, key, seconds)."""
    run_idx, a_dir, overrides, a_ekf, a_psi0 = a_task
    t0 = time.time()
    with contextlib.redirect_stdout(sys.stderr):
        cfg, session = replay.load_session(a_dir)
        cfg = dataclasses.replace(cfg, **overrides)
        index = replay.load_index(a_dir)
        lines = replay.load_detections(a_dir)
        tracker = tracking.Tracker(cfg)
        if a_psi0 is not None and not cfg.TDM_EN:
            raise RuntimeError(f"{a_dir}: --psi0 needs a TDM_EN session")
        name = Path(a_dir).name
        rows, n_skipped = [], 0
        for block, (t, _, _) in enumerate(index):
            line = lines.get(block)
            if line is None:
                n_skipped += 1
                continue
            if a_psi0 is not None:
                recalibrate(line["targets"], cfg, a_psi0)
            # snr_db float32 as dsp makes it (jsonl holds it widened); the scalar
            # R path in EKF init rounds in float32, so replay equality needs this
            dets = [
                {**d, "snr_db": np.float32(d["snr_db"])} if d.get("snr_db") is not None else d
                for d in line["targets"]
            ]
            trks = tracker.update(dets, t, line["mti"])
            for trk in trks:
                if trk.nis is None:
                    continue
                s = trk.snapshot()
                det = match_detection(s, line["targets"])
                y = getattr(trk.filter, "y", None)
                S = getattr(trk.filter, "S", None)
                if a_ekf:
                    sx = trk.filter.x
                    ekf = {
                        "px": s["x"],
                        "py": s["y"],
                        "speed": math.hypot(sx[2], sx[3]),
                        "theta": s["theta"],
                        "z_th": det.get("theta"),
                        "y_r": None if y is None else y[0],
                        "y_th": None if y is None else y[1],
                        "y_v": None if y is None else y[2],
                        "s_rr": None if S is None else S[0][0],
                        "s_rth": None if S is None else S[0][1],
                        "s_rv": None if S is None else S[0][2],
                        "s_thth": None if S is None else S[1][1],
                        "s_thv": None if S is None else S[1][2],
                        "s_vv": None if S is None else S[2][2],
                    }
                else:
                    ekf = {
                        "y_r": None if y is None else y[0],
                        "y_v": None if y is None else y[1],
                        "s_rr": None if S is None else S[0][0],
                        "s_rv": None if S is None else S[0][1],
                        "s_vv": None if S is None else S[1][1],
                    }
                rows.append(
                    {
                        "session": name,
                        "block": block,
                        "t": t,
                        "mti": line["mti"],
                        "id": s["id"],
                        "num": s["num"],
                        "status": s["status"],
                        "age": s["age"],
                        "speed_class": "",
                        "kind": det["kind"],
                        "r": s["r"],
                        "v": s["v"],
                        "z_r": det["r"],
                        "z_v": det["v"],
                        "snr_db": s["snr_db"],
                        "nis": s["nis"],
                        **{k: _opt(v) for k, v in ekf.items()},
                    }
                )
    if n_skipped:
        print(f"WARNING: {name}: {n_skipped} blocks without detections", file=sys.stderr)

    # post-pass: speed class, confirmed lives
    by_id = {}
    for r in rows:
        by_id.setdefault(r["id"], []).append(r)
    lives = []
    for recs in by_id.values():
        cls = speed_class(statistics.median(abs(r["v"]) for r in recs))
        for r in recs:
            r["speed_class"] = cls
        conf = [r["t"] for r in recs if r["status"] == tracking.CONFIRMED]
        if conf:
            lives.append(recs[-1]["t"] - conf[0])

    n_cpi = len(index)
    dur = index[-1][0] - index[0][0] if index else 0.0
    info = {
        "session": name,
        "notes": session.get("notes", ""),
        "triangle_en": cfg.TRIANGLE_EN,
        "chirp_reps": cfg.CHIRP_REPS,
        "chirp_fc_hz": cfg.CHIRP_FC_HZ,
        "n_cpi": n_cpi,
        "duration_s": dur,
        "cpi_rate": (n_cpi - 1) / dur if dur > 0 else "",
        "vbin": tracker.vbin,
        "n_confirmed": len(lives),
        "median_confirmed_life_s": statistics.median(lives) if lives else "",
        "n_skipped": n_skipped,
        "_lives": lives,
    }
    key = tuple(getattr(cfg, f) for f, _ in (EKF_KEY if a_ekf else KF_KEY))
    return run_idx, str(a_dir), rows, info, key, time.time() - t0


def make_tag(a_key, a_extra: dict, a_ekf=False, a_psi0=None) -> str:
    fields = EKF_KEY if a_ekf else KF_KEY
    parts = ["ekf"] if a_ekf else []
    parts += [f"{k}{v:g}" for (_, k), v in zip(fields, a_key)]
    skip = {f for f, _ in fields}
    for name, val in a_extra.items():
        if name in skip:
            continue
        key = name.removeprefix("TRACK_")
        parts.append(f"{key}{val:g}" if not isinstance(val, bool) else f"{key}{int(val)}")
    if a_psi0 is not None:
        parts.append(f"P0{a_psi0:g}")
    return "_".join(parts)


def git_describe() -> str:
    try:
        return subprocess.run(
            ["git", "describe", "--always", "--dirty"],
            cwd=REPO,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except OSError:
        return ""


def main():
    ap = argparse.ArgumentParser(description="L7a KF tuning runner")
    ap.add_argument("sessions", nargs="*", type=Path)
    ap.add_argument("--set", action="append", default=[], metavar="TRACK_X=V")
    ap.add_argument("--sweep", action="append", default=[], metavar="TRACK_X=v1,v2")
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--ekf", action="store_true", help="EKF (TRACK_FORCE_RV=0)")
    ap.add_argument("--psi0", type=float, metavar="DEG", help="re-calibrate angles")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    if args.sessions:
        dirs = [Path(d).resolve() for d in args.sessions]
    else:
        dirs = sorted(d for g in DEFAULT_GLOBS for d in (REPO / "data/sessions").glob(g))

    try:
        base = replay.parse_overrides(["TRACK_EN=1", f"TRACK_FORCE_RV={int(not args.ekf)}"] + args.set)
        set_only = replay.parse_overrides(args.set)
        sweeps = []  # [(name, [pairs])]
        for sw in args.sweep:
            name, _, vals = sw.partition("=")
            pairs = [f"{name}={v}" for v in vals.split(",") if v != ""]
            if not pairs:
                raise ValueError(f"{sw}: no values")
            for p in pairs:
                replay.parse_overrides([p])
            sweeps.append((name, pairs))
        grid = list(itertools.product(*[p for _, p in sweeps]))
        runs = []  # (overrides, extra tag fields)
        for point in grid:
            sw_ov = replay.parse_overrides(list(point))
            runs.append(({**base, **sw_ov}, {**set_only, **sw_ov}))
    except ValueError as e:
        ap.error(str(e))

    tasks = [(i, d, ov, args.ekf, args.psi0) for i, (ov, _) in enumerate(runs) for d in dirs]
    t_wall = time.time()
    with multiprocessing.Pool(args.jobs) as pool:
        results = pool.map(run_session, tasks)

    for i, (ov, extra) in enumerate(runs):
        res = sorted((r for r in results if r[0] == i), key=lambda r: r[1])
        keys = {r[4] for r in res}
        if len(keys) != 1:
            names = [k for _, k in (EKF_KEY if args.ekf else KF_KEY)]
            sys.exit(f"sessions disagree on {'/'.join(names)}: {sorted(keys)}")
        tag = make_tag(res[0][4], extra, args.ekf, args.psi0)
        out = args.out / tag
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)

        n_rows = 0
        with open(out / "updates.csv", "w", newline="") as f:
            w = csv.DictWriter(f, UPDATE_COLS)
            w.writeheader()
            for r in res:
                w.writerows(r[2])
                n_rows += len(r[2])
        with open(out / "sessions.csv", "w", newline="") as f:
            w = csv.DictWriter(f, SESSION_COLS, extrasaction="ignore")
            w.writeheader()
            for r in res:
                w.writerow(r[3])
        secs = sum(r[5] for r in res)
        (out / "run.json").write_text(
            json.dumps(
                {
                    "overrides": ov,
                    "ekf": args.ekf,
                    "psi0_deg": args.psi0,
                    "git": git_describe(),
                    "sessions": [Path(r[1]).name for r in res],
                    "time_s": secs,
                },
                indent=2,
            )
        )
        lives = [x for r in res for x in r[3]["_lives"]]
        med = f"{statistics.median(lives):.2f}" if lives else "-"
        print(
            f"{tag}: rows {n_rows}, confirmed {len(lives)}, "
            f"median life {med} s, time {secs:.1f} s"
        )
    print(f"total wall {time.time() - t_wall:.1f} s")


if __name__ == "__main__":
    main()
