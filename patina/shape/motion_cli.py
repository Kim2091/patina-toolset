"""`patina motion FILE.py`: a shape that moves. The file has, beside build(): J (its Joints), pose(t) and END (seconds); and if it likes view(t) -> Shot, scene() -> Part (the ground), link(part, stuff),
around(t) -> (middle, radius) of what throws shadows, REST (the moment in which build() draws it, else 0)."""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic
from patina.shape.motion import Rig
from patina.shape.net import ShapeError
from patina.shape.run import load, ShapeFailed

PIECE = 4.0                                              # seconds of film in one piece


def _open(file: str):
    """(rig, what the file says)"""
    m = load(file)
    has = {k: v for k, v in m.space.items() if not (callable(v) and str(getattr(v, "__module__", "")).startswith("patina."))}        # its own: patina.shape has an around() as well
    if missing := [n for n in ("J", "pose", "END") if n not in has]:
        raise ShapeFailed(Diagnostic("E440", f"to move, the file needs {', '.join(missing)}", "J = Joints() with its joints, pose(t) -> {joint: angle}, END = seconds (patina guide motion)", file))
    J, pose = has["J"], has["pose"]
    return Rig(m, lambda t: J.mirrored(pose(t[0])) if isinstance(t, tuple) else pose(t), has.get("link"), rest=has.get("REST", 0), joints=J), has


def _check(rig, has, a) -> int:
    J, pose, end = rig.joints, has["pose"], has["END"]
    fine = np.arange(0, end, 0.05)
    V = [J.values(pose(t)) for t in fine]
    print(f"{'':24}{'from':>9}{'to':>9}{'may':>16}")
    for k, (lo, hi) in J.range.items():
        v = [x[k] for x in V]
        if lo < hi:
            what = "stretch" if k in J.hoses else "run out" if k in J.cylinders else "slides" if J.all[k].slide else ""
            print(f"{k:24}{min(v):9.2f}{max(v):9.2f}{lo:8.2f}{hi:8.2f}  {what}{'  <-- leaves its range' if min(v) < lo - 1e-6 or max(v) > hi + 1e-6 else ''}")
    bad = J.check(pose, fine)
    for k, v in bad.items():
        print(f"{k} leaves its range at {v[2]} of {len(fine)} moments, worst at {v[3]:.2f} s")
    times = np.arange(0, end, a.every)
    found = rig.sweep(times)
    for l, o, n, hits, t, lo, hi in found:
        print(f"{l} and {o} touch at {n} of {len(times)} moments, most at {t:.2f} s, {np.round(lo, 3).tolist()} to {np.round(hi, 3).tolist()} in the frame of {l}")
    print(f"{len(bad)} leave their range, {len(found)} pairs touch ({len(times)} moments, one every {a.every} s)")
    return 1 if bad else 0


def _hoses(rig, has, a) -> int:
    from patina.shape.route import route

    J = rig.joints
    sizes = {k: r for k, r in has.get("HOSES", {}).items() if k in J.hoses and k.startswith(a.only or "")}
    if not sizes:
        raise ShapeError("no hoses to lay: the file needs HOSES = {name: outside radius} with names that J.hose() gave" + (f" and that begin with '{a.only}'" if a.only else ""))
    times: list = list(np.linspace(0, has["END"], a.moments))
    if all(k.endswith("_l") and k[:-2] + "_r" in J.hoses for k in sizes):                  # one side is laid and then mirrored: it has to fit what the other side does as well
        times += [(t,) for t in np.linspace(0, has["END"], a.moments)]
    for k, (da, db, long, air, bend) in route(rig, sizes, times, gap=a.gap).items():
        print(f'"{k}": ({da}, {db}, {long}),' + f"   # air {air * 1000:.0f} mm, bend {bend} radii{'  <-- no room: move its fittings' if air < a.gap / 2 else ''}")
    return 0


def _view(rig, has):
    if "view" in has:
        return has["view"]
    from patina.model.view import Shot

    at = [rig.model(t) for t in np.linspace(0, has["END"], 7)]
    lo, hi = np.min([m.lo for m in at], axis=0), np.max([m.hi for m in at], axis=0)
    return lambda t: Shot(35, 8, 1.0, tuple((lo + hi) / 2), box=(tuple(lo), tuple(hi)))


def _pictures(rig, has, a) -> int:
    file, end, film = Path(a.file), has["END"], a.what == "film"
    out = Path(a.o or file.with_name(file.stem + (".mp4" if film else "_stills")))
    scene = has["scene"]() if "scene" in has and not a.skins else None
    more = dict(scene=scene, fps=a.fps, size=a.size, frames=a.looks, around=has.get("around"), skins=a.skins, rays=a.rays)
    view = _view(rig, has)
    if not film:
        times = [float(x) for x in a.at.split(",")] if a.at else np.linspace(0, end, 9)[:-1]
        print(rig.film(out, times, view, **more))
        return 0
    if out.suffix != ".mp4":
        raise ShapeError("film: -o is a .mp4")
    # in pieces: a film that was stopped goes on where it was, unless the file, one beside it or a setting is another now
    key = hashlib.sha256(repr((a.fps, a.size, a.looks, a.skins, a.rays, [p.read_bytes() for p in sorted(file.resolve().parent.glob("*.py"))])).encode()).hexdigest()[:12]
    folder = out.with_suffix(".parts") / key
    folder.mkdir(parents=True, exist_ok=True)
    frames, per = np.arange(round(end * a.fps)) / a.fps, round(PIECE * a.fps)
    pieces = [(folder / f"{i:04}.mp4", frames[o:o + per]) for i, o in enumerate(range(0, len(frames), per))]
    for i, (p, times) in enumerate(pieces):
        if not p.exists():
            rig.film(p.with_suffix(".new.mp4"), times, view, **more)
            p.with_suffix(".new.mp4").rename(p)
        print(f"piece {i + 1} of {len(pieces)}", flush=True)
    (folder / "list.txt").write_text("".join(f"file '{p.name}'\n" for p, _ in pieces))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", str(out.resolve())], cwd=folder, check=True)
    shutil.rmtree(out.with_suffix(".parts"))
    print(f"{out}  {len(frames) / a.fps:.1f} s")
    return 0


def cmd_motion(a) -> int:
    try:
        rig, has = _open(a.file)
        return {"check": _check, "hoses": _hoses}.get(a.what, _pictures)(rig, has, a)
    except ShapeError as e:
        raise ShapeFailed(Diagnostic("E441", str(e), None, a.file)) from None


def _size(text: str) -> tuple[int, int]:
    w, h = map(int, text.lower().split("x"))
    return w, h


def add_parser(sub) -> None:
    c = sub.add_parser("motion", help="a shape that moves (the page: patina guide motion): its limits and collisions, the way of its hoses, pictures, a film")
    c.add_argument("what", choices=("check", "hoses", "stills", "film"), help="check: joints, cylinders and hoses against their ranges, and what touches on the way; hoses: lays those named in HOSES and prints them "
                   "for the file; stills: single pictures; film: a .mp4, made in pieces, goes on after a stop")
    c.add_argument("file", help="FILE.py with build(), J, pose(t) and END")
    c.add_argument("-o", metavar="PATH", help="the film, or the folder of the stills")
    c.add_argument("--at", metavar="S,S", help="stills: at these seconds (default: eight, evenly)")
    c.add_argument("--every", type=float, default=0.5, metavar="S", help="check: seconds between two looks for collisions (default 0.5)")
    c.add_argument("--only", metavar="WORD", help="hoses: those whose name begins with it")
    c.add_argument("--gap", type=float, default=0.015, help="hoses: metres of air around each (default 0.015)")
    c.add_argument("--moments", type=int, default=16, help="hoses: how many poses to look at, and as many of the other side (default 16)")
    c.add_argument("--skins", type=float, default=0, metavar="PX", help="finished, with so many pixels per metre, 400 for a machine that fills the film (default: grey)")
    c.add_argument("--size", type=_size, default=(1920, 1080), metavar="WxH")
    c.add_argument("--fps", type=int, default=30)
    c.add_argument("--looks", type=int, default=40, help="light added up per picture; below 20 the shade gets blotches (default 40)")
    c.add_argument("--rays", type=int, default=0, metavar="N", help="pictures by rays, with real shade, bounced and mirrored light: N rounds for each, 16 for a finished film, 4 for a look (default: none)")
    c.set_defaults(fn=cmd_motion)
