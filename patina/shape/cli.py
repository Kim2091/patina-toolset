"""check, mesh, sheet and export for shape files (Python with a ``build()``), and ``patina shape``: the list of tools, one tool in full, a starter file."""

from __future__ import annotations

import inspect
import json
import math
import sys
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic, dumps_json, format_text, summary, to_json
from patina.shape.net import area_of, unit
from patina.shape.run import ShapeFailed, load

EXIT_OK, EXIT_RECIPE = 0, 1
MODES = {"material": "as it is", "clay": "grey, the mesh alone; what one sees from behind is pink", "relief": "grey, with the heights of its worn stuffs: look at this before any colour", "stripes": "mirrors a room of stripes: dents, kinks and waves break them", "wire": "with its triangles",
         "all": "the first view in all four"}
SIDES = {"front": (0, 6), "back": (180, 6), "left": (90, 6), "right": (-90, 6), "top": (0, 88), "below": (30, -35), "corner": (32, 16), "far_corner": (212, 20)}
CODES = {"behind": "W440", "below": "W444", "twice": "W441", "turned": "W442", "heavy": "W443", "loose": "W445", "gap": "W446", "through": "W447", "sharp": "W449", "coarse": "W450", "net": "W451"}


def _failed(a, e: ShapeFailed) -> int:
    if getattr(a, "json", False):
        print(dumps_json(e.diagnostics))
    else:
        print(format_text(e.diagnostics), file=sys.stderr)
        for d in e.diagnostics:
            if d.data and d.data.get("traceback"):
                print(d.data["traceback"].rstrip(), file=sys.stderr)
        print(f"{a.file}: {summary(e.diagnostics)}", file=sys.stderr)
    return EXIT_RECIPE


def _only(a) -> tuple[str, ...] | None:
    v = getattr(a, "only", None)
    return tuple(x.strip() for x in v.split(",") if x.strip()) or None if v else None


def _load(a):
    from patina.shape import kept

    kept.ON[0], kept.TELL[0] = not getattr(a, "no_cache", False), _slow(a.file)
    try:
        return load(a.file, _only(a))
    finally:
        kept.ON[0], kept.TELL[0] = True, None


def _built(m, a, ms: float = 0.0, skins: bool = True):
    """The model of a shape; a mistake in the recipe of a worn stuff is told with its line."""
    from patina.shape.net import ShapeError

    try:
        return m.build(ms, skins)
    except ShapeError as e:
        raise ShapeFailed(*(getattr(e, "diagnostics", None) or [Diagnostic("E442", str(e), None, a.file)])) from None


def _slow(file):
    """Says on stderr which line of the file takes long, so that a long build is not silent."""
    here = Path(file).resolve().parent

    def tell(tool: str, took: float) -> None:
        f, at = sys._getframe(2), ""
        while f is not None and not at:
            p = Path(f.f_code.co_filename)
            at = f"{p.name} line {f.f_lineno}: " if p.is_absolute() and p.parent == here else ""
            f = f.f_back
        print(f"{at}{tool} took {took:.0f} s", file=sys.stderr, flush=True)
    return tell


def warnings(m, a) -> list[Diagnostic]:
    from patina.shape.check import everything

    single = {n.stuff for x in m.parts for n in x.part.nets if m.look(n.stuff or "grey").two_sided}
    out, told = [], set()
    clear = {n.stuff for x in m.parts for n in x.part.nets if m.look(n.stuff or "grey").clear}
    whole = set(m.asked) <= {x.name for x in m.parts}
    for f in everything([(x.name, x.part) for x in m.parts], single, clear, m.open, whole, keep=not getattr(a, "no_cache", False), into=m.into):
        out.append(Diagnostic(CODES[f.kind], f.what, None if f.kind in told else f.hint, a.file))     # the same advice once
        told.add(f.kind)
    return out + about_sizes(m, a, whole)


def about_sizes(m, a, whole: bool = True) -> list[Diagnostic]:
    """What was built in other measures than m.measures() says."""
    out = []
    for n, (want, source) in m.sizes.items():
        parts = [x.part for x in m.parts if n == "whole" or x.name == n or x.name.startswith(n + "_")]
        if not parts:
            if n != "whole" and whole:
                out.append(Diagnostic("W448", f'measures: no part is called "{n}"', "the names are those of m.add(), or \"whole\"", a.file))
            continue
        if n == "whole" and not whole:                   # only some parts were built
            continue
        got = np.max([p.hi for p in parts if p.nets], 0) - np.min([p.lo for p in parts if p.nets], 0)
        off = [f"{w} {g:.4g} m instead of {x:.4g} ({g / x - 1:+.0%})" for w, g, x in zip(("wide", "deep", "high"), got, want) if x and abs(g / x - 1) > (0.05 if n == "whole" else 0.10)]
        if off:
            out.append(Diagnostic("W448", f"{n}: " + ", ".join(off) + (f", by {source}" if source else ""), "correct the form, not the number: proportions are the first thing an eye finds wrong", a.file))
    return out


def topology(m, M, keep: bool = True) -> dict:
    """The report about its net, remembered on disk for a shape that is the same as before."""
    from patina.model.check import topology as measured
    from patina.shape.check import _remembered

    def net(parts, clear):                               # what it depends on is in its arguments: the parts, and which stuffs are clear
        return [(json.dumps(measured(M)),)]

    parts, clear = [(x.name, x.part) for x in m.parts], sorted({x.name for x in M.meshes if x.about.clear})
    return json.loads((_remembered(net, parts, clear) if keep else net(parts, clear))[0][0])


def about_net(net: dict, a) -> list[Diagnostic]:
    from patina.mesh import report

    kind = getattr(a, "budget", None) or report.kind_of(net["size_m"])
    over = [(c, what, "a larger detail(), fewer copies; `patina mesh` lists the triangles of each part") for c, what, _ in report.over_budget(net["triangles"], kind)]
    from patina.mesh import lean

    if not lean.ready():
        over.append(("W424", "meshoptimizer is not there, so every part keeps all the triangles it was made with", "once: bash scripts/fetch_toolchain.sh meshoptimizer"))
    return [Diagnostic(c, what, hint, a.file) for c, what, hint in over + report.findings(net, kind)]


def lines(m) -> list[str]:
    from patina.mesh import lean

    w = m.whole()
    full = "" if lean.ready() else " (about twice as many as needed: the simplifier is not there, bash scripts/fetch_toolchain.sh meshoptimizer)"
    s = " x ".join(f"{x:.3g}" for x in w.size)
    return [f"{w.triangles:,} triangles in {len(m.parts)} parts, {s} m (wide, deep, high), lowest point {w.lo[2]:.3g} m{full}",
            "made of: " + ", ".join(f"{k} {n:,}" for k, n in sorted(_by_stuff(m).items(), key=lambda x: -x[1]))]


def _by_stuff(m) -> dict[str, int]:
    out: dict[str, int] = {}
    for x in m.parts:
        for n in x.part.nets:
            out[n.stuff or "grey"] = out.get(n.stuff or "grey", 0) + len(n.T)
    return out


def table(m) -> list[str]:
    """One line for each part: how many triangles, where, how long it took."""
    rows: dict[str, list] = {}
    for x in m.parts:
        rows.setdefault(x.name, []).append(x)
    wide = max(len(k) for k in rows)
    out = []
    for k, l in rows.items():  # noqa: E741
        if not any(x.part.nets for x in l):
            out.append(f"{k:<{wide}}  empty")
            continue
        lo, hi = np.min([x.part.lo for x in l if x.part.nets], 0), np.max([x.part.hi for x in l if x.part.nets], 0)
        s = sum(x.seconds for x in l)
        out.append(f"{k:<{wide}} {sum(x.part.triangles for x in l):>9,}  from {_at(lo)} to {_at(hi)}" + (f"  {s:.1f} s" if s > 0.3 else ""))
    return out


def _at(v) -> str:
    return "(" + ", ".join(f"{x:.3f}" for x in v) + ")"


def _parts(m) -> dict:
    return {k: sum((x.part for x in m.parts if x.name == k), type(m.parts[0].part)()) for k in dict.fromkeys(x.name for x in m.parts)}


def about_pictures(m, a) -> list[Diagnostic]:
    """What is wrong with the pictures of worn stuffs, as far as it shows before one is made: room, sharpness, places that share a spot."""
    out = []
    for x in _built(m, a).meshes:
        if x.skin is not None:
            out += [Diagnostic(w["code"], w["message"], w.get("hint"), a.file, data=w.get("data")) for w in x.skin.thin(x.skin.pixels)]
    spare = [d for d in out if d.code == "W322"]
    if len(spare) > 1:                                   # one line for all of them
        out = [d for d in out if d.code != "W322"]
        out.append(Diagnostic("W322", "UV islands cover little of the pictures of " + ", ".join(f"{d.message.split(':')[0].removeprefix('stuff ')} ({d.data['filled']:.0%})" for d in spare),
                              spare[0].hint, a.file, data={"stuffs": [d.data for d in spare]}))
    return out


def cmd_check(a) -> int:
    try:
        m = _load(a)
        from patina.model.build import LookError, recipe

        try:
            M = _built(m, a, skins=False)
            for x in M.meshes:
                recipe(x)
        except LookError as e:
            raise ShapeFailed(Diagnostic("E304", str(e), None, a.file)) from None
        w = warnings(m, a) + about_net(topology(m, M), a) + about_pictures(m, a)
    except ShapeFailed as e:
        return _failed(a, e)
    if a.json:
        print(dumps_json(w))
        return EXIT_OK
    if w:
        print(format_text(w))
    print(f"ok: {a.file} (shape, {len(_parts(m))} parts, {m.triangles:,} triangles" + (f"; {len(w)} thing{'s' * (len(w) != 1)} to look at" if w else "") + ")")
    return EXIT_OK


def cmd_mesh(a) -> int:
    try:
        m = _load(a)
        M = _built(m, a, skins=False)
    except ShapeFailed as e:
        return _failed(a, e)
    from patina.mesh import report

    net = topology(m, M, keep=not getattr(a, "no_cache", False))
    w = warnings(m, a) + about_net(net, a)
    if a.o:
        Path(a.o).parent.mkdir(parents=True, exist_ok=True)
        np.savez(a.o, looks=np.array([x.name for x in M.meshes]), **{f"{k}{i}": getattr(x, k) for i, x in enumerate(M.meshes) for k in ("P", "N", "UV", "T", "C", "W")})
    if a.json:
        parts = {k: {"triangles": p.triangles, "lo": p.lo.round(5).tolist(), "hi": p.hi.round(5).tolist()} for k, p in _parts(m).items() if p.nets}
        print(json.dumps({**to_json(w), "file": a.file, "ms": round(m.seconds * 1000), "summary": M.summary(), "parts": parts, "topology": net, "npz": a.o}, indent=2))
        return EXIT_OK
    print(f"{a.file}: built in {m.seconds:.1f} s")
    print("\n".join("  " + x for x in lines(m) + table(m) + report.lines(net, getattr(a, "budget", None) or report.kind_of(net["size_m"]))))
    if w:
        print(format_text(w))
    if a.o:
        print(f"wrote {a.o}")
    return EXIT_OK


# ------------------------------------------------------------------ pictures


def _views(text: str | None):
    if not text:
        return None
    out = []
    for v in text.replace(" ", "").split(";" if ";" in text else ","):
        if v in SIDES:
            out.append((v, SIDES[v]))
    rest = [v for v in text.replace(" ", "").replace(";", ",").split(",") if v and v not in SIDES]
    try:
        n = [float(v) for v in rest]
    except ValueError:
        bad = next(v for v in rest if not v.lstrip("-").replace(".", "", 1).isdigit())
        raise ShapeFailed(Diagnostic("E205", f"--view: there is no side called {bad!r}", "sides: " + ", ".join(SIDES) + "; or two numbers: degrees round it from the front, degrees above, as in 40,20")) from None
    if len(n) % 2:
        raise ShapeFailed(Diagnostic("E205", "--view: numbers come in pairs: degrees round it from the front (90 = its own left side, +x), degrees above", "--view 40,20"))
    out += [(f"{p:g}, {q:g}", (p, q)) for p, q in zip(n[::2], n[1::2])]
    return out


def busy(m, view, n: int = 2, share: float = 0.22) -> list[np.ndarray]:
    """Places with the most detail in sight."""
    from patina.shape.compare import _flat
    from patina.shape.raster import seen

    a, b = np.radians(view)
    P, T = _flat(m.whole())
    s = seen(P, T, (np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b), np.sin(b)), 220)
    h, w = s.tri.shape
    k = max(8, int(220 * share))
    out, score = [], []
    for i in range(0, max(h - k // 2, 1), max(k // 3, 1)):
        for j in range(0, max(w - k // 2, 1), max(k // 3, 1)):
            q = s.tri[i:i + k, j:j + k]
            f = q[q >= 0]
            if len(f) > 0.45 * k * k:
                score.append((len(np.unique(f)) * len(f) / q.size, i + min(k, h - i) // 2, j + min(k, w - j) // 2))
    for _, i, j in sorted(score, reverse=True):
        near = s.tri[max(0, i - 4):i + 5, max(0, j - 4):j + 5] >= 0
        if not near.any() or s.tri[i, j] < 0:
            continue
        X = s.at(np.array([i]), np.array([j]))[0]
        if all(np.linalg.norm(X - y) > 1.1 * k * s.pixel for y in out):
            out.append(X)
        if len(out) == n:
            break
    return out


def shots(m, M, view: str | None, focus, mode: str) -> list:
    from dataclasses import replace

    from patina.model.view import Shot

    size = float(np.linalg.norm(M.hi - M.lo))
    asked, look = _views(view), {"material": {}, "clay": {"clay": True}, "relief": {"relief": True}, "stripes": {"stripes": True}, "wire": {"clay": True, "wire": True}}
    if focus is not None:
        if isinstance(focus, str):
            parts = _parts(m)
            names = [k for k in parts if k == focus or k.startswith(focus + "_")] or [k for k in parts if k.startswith(focus)]
            if not names:
                raise ShapeFailed(Diagnostic("E401", f"focus: no part is called '{focus}'", "parts: " + ", ".join(parts)))
            lo, hi = np.min([parts[k].lo for k in names], 0), np.max([parts[k].hi for k in names], 0)
        else:
            lo, hi = np.array(focus[:3], float), np.array(focus[3:], float)
        zoom, at = size / max(1e-4, 1.1 * float(np.linalg.norm(hi - lo))), tuple(((lo + hi) / 2).tolist())
        out = [Shot(y, p, zoom, at, title=f"close-up, from {k}" if k in SIDES else f"close-up, from {k}") for k, (y, p) in asked or [("the front", (25, 14)), ("the other side", (-40, 28))]]
    elif asked:
        out = [Shot(y, p, title=k.replace("_", " ")) for k, (y, p) in asked]
    else:
        out = [Shot(*SIDES["corner"], title="corner"), Shot(*SIDES["far_corner"], title="far corner")]
        if mode != "all":
            out += [Shot(SIDES[k][0], SIDES[k][1], 4.5, tuple(x.tolist()), title="close-up") for k in ("corner",) for x in busy(m, SIDES[k])]
    if M.lo[2] < -0.02 * size:                            # it reaches below z = 0: hangs, floats, or stands in a pit
        out = [replace(s, ground=False) for s in out]
    if mode == "all":
        s = out[0]
        return [replace(s, title=k, **look.get(k, {})) for k in ("material", "clay", "stripes", "wire")]
    return [replace(s, **look.get(mode, {})) for s in out]


def _numbers(a, name: str, n: int):
    text = getattr(a, name, None)
    if text is None:
        return None
    try:
        out = tuple(float(x) for x in text.split(","))
    except ValueError:
        out = ()
    if len(out) != n or not np.isfinite(out).all():
        raise ShapeFailed(Diagnostic("E205", f"--{name} {text}: {n} numbers with commas between them", {"eye": "--eye 0.3,-0.5,0.2 --to 0,0,0.1 (metres)", "to": "--to 0,0,0.1 (metres)", "sun": "--sun -52,42 (degrees round from the front, degrees above)"}[name]))
    return out


def _picture_size(a) -> tuple[int, int] | None:
    text = getattr(a, "picture", None)
    if text is None:
        return None
    n = text.lower().replace("x", ",").split(",")
    if len(n) != 2 or not all(x.strip().isdigit() and 64 <= int(x) <= 3840 for x in n):
        raise ShapeFailed(Diagnostic("E205", f"--picture {text}: width and height in pixels, each from 64 to 3840", "--picture 2560x1440"))
    return int(n[0]), int(n[1])


def _asked(s: list, a) -> list:
    """The same shots with what --eye, --to, --sun and --studio say."""
    from dataclasses import replace

    eye, to, sun, studio = _numbers(a, "eye", 3), _numbers(a, "to", 3), _numbers(a, "sun", 2), getattr(a, "studio", False)
    if to and not eye:
        raise ShapeFailed(Diagnostic("E205", "--to says what is looked at from --eye", "--eye 0.3,-0.5,0.2 --to 0,0,0.1; or --view and --focus"))
    if eye:
        if to is not None and np.linalg.norm(np.subtract(eye, to)) < 1e-4:
            raise ShapeFailed(Diagnostic("E205", "--eye and --to are the same place"))
        if a.mode == "all":                              # one place in all modes, their names stay
            s = [replace(x, eye=eye, at=to) for x in s]
        else:
            s = [replace(s[0], eye=eye, at=to, title=f"from {', '.join(f'{v:g}' for v in eye)}")]
    if sun:
        s = [replace(x, sun=sun, turn=sun[0] + 51 if studio else None) for x in s]
    return [replace(x, studio=True) for x in s] if studio else s


def _original(m, a):
    from patina.shape.net import Part, ShapeError
    from patina.shape.read import read

    if a.against == "original":
        if not m.originals:
            raise ShapeFailed(Diagnostic("E401", "the shape names no original", 'old = m.original(read("old.glb")) in build(), or --against old.glb', a.file))
        return sum(m.originals, Part())
    f = Path(a.against)
    if f.suffix == ".py":
        return load(f)
    try:
        return read(f.resolve())
    except ShapeError as e:
        raise ShapeFailed(Diagnostic("E414", str(e), None, a.file)) from None


def sheet(m, a, focus=None):
    """(picture, [(name, picture)], lines of text)"""
    from dataclasses import replace

    from patina.model.view import FRAMES, View, distance, pictures_of
    from patina.shape.compare import coloured, difference, outline_picture
    from patina.shape.model import Model, as_model
    from patina.shape.net import join
    from patina.shape.stuff import stuff

    if getattr(a, "cut", None):
        return _cut(m, a, focus)
    mode = a.mode or "material"
    if mode not in MODES:
        raise ShapeFailed(Diagnostic("E213", f"a shape has no sheet in mode {mode!r}", "modes: " + "; ".join(f"{k}: {v}" for k, v in MODES.items()), a.file))
    width = a.width or 1536
    quick = getattr(a, "quick", False)
    frames, w, rays = (10 if quick else FRAMES), width // 2, getattr(a, "rays", 0)
    if not a.against and len(_asked(shots(m, m.build(skins=False), getattr(a, "view", None), focus, mode), a)) == 1:
        w = width
    w, h = _picture_size(a) or (w, getattr(a, "height", None) or w * 3 // 4)
    most = View.of().device.limits["max-storage-buffer-binding-size"] // (128 if rays else 16)
    if w * h > most:
        raise ShapeFailed(Diagnostic("E205", f"{w} x {h} pixels are more than this graphics card takes at once ({most / 1e6:.1f} million)", "a smaller --picture"))
    M, text, pics = _built(m, a, m.seconds * 1000, skins=mode in ("material", "relief", "all")), [Path(a.file).name, *lines(m)], []
    if a.against:
        old = _original(m, a)
        O, oldpart = (old.build(), old.whole()) if isinstance(old, Model) else (as_model([("original", old)], m.look), old)
        box = np.minimum(M.lo, O.lo), np.maximum(M.hi, O.hi)
        s = [replace(x, box=box) for x in _asked(shots(m, M, getattr(a, "view", None) or (None if focus is not None else "corner,far_corner"), focus, mode), a)]
        for x, p, q in zip(s, pictures_of(O, s, w, h, frames=frames, rays=rays), pictures_of(M, s, w, h, frames=frames, size=a.size, rays=rays)):
            pics += [(f"old, {x.title}", p, None), (f"new, {x.title}", q, None)]
        d = difference(oldpart, m.whole())
        text += d.lines()
        most = max(float(np.linalg.norm(box[1] - box[0])) / 100, 1e-4)
        H = as_model([("distance", coloured(m.whole(), oldpart, most))], lambda _: stuff("white", (1.0, 1.0, 1.0), 0.8))
        for x, p in zip(s[:1], pictures_of(H, s[:1], w, h, frames=frames)):
            pics.append((f"new, coloured by its distance from the old: green on it, red {most * 1000:.0f} mm off or more", p, None))
        from PIL import Image

        o = Image.new("RGB", (w, h), (250, 250, 250))
        cells = [outline_picture(A, B, 400) for A, B, _ in d.masks.values()]
        k = min((w - 40) / (cells[0].width + cells[1].width), (h - 60) / (cells[0].height + cells[2].height))
        cells = [c.resize((max(1, int(c.width * k)), max(1, int(c.height * k)))) for c in cells]
        o.paste(cells[0], (10, 34))
        o.paste(cells[1], (30 + cells[0].width, 34))
        o.paste(cells[2], (10, 46 + cells[0].height))
        pics.append(("outlines from front, left and above: grey in both, red only in the old, blue only in the new", np.asarray(o), None))
    else:
        s = _asked(shots(m, M, getattr(a, "view", None), focus, mode), a)
        for x, p in zip(s, pictures_of(M, s, w, h, frames=frames, size=a.size, rays=rays)):
            high = 2 * 0.2679 * distance(M.lo, M.hi, x, w, h)
            pics.append((x.title + (f", {high * 100:.3g} cm high" if x.at is not None else ""), p, None))
    del join
    return _laid(pics, text, w, h, 2 if len(pics) > 1 and w <= 1920 else 1), pics, text


def _cut(m, a, focus):
    """The sheet of a model that is cut open."""
    from patina.model.view import FRAMES, pictures_of
    from patina.shape import section as cut
    from patina.shape.model import as_model
    from patina.shape.net import ShapeError

    parts = [(x.name, x.part) for x in m.parts]
    try:
        axis, at = cut.asked(a.cut, np.min([p.lo for _, p in parts], 0), np.max([p.hi for _, p in parts], 0))
        parts, both = cut.cut_open(parts, axis, at)
    except ShapeError as e:
        raise ShapeFailed(Diagnostic("E205", str(e), None, a.file)) from None
    M, w = as_model(parts, cut.look), a.width or 1536
    s = shots(m, M, getattr(a, "view", None) or "{:g},{:g}".format(*cut.VIEWS["xyz"[axis]]), focus, "material")
    h = getattr(a, "height", None) or w * 3 // 4
    pics = [(f"cut at {'xyz'[axis]} = {at:.4g} m", p, None) for p in pictures_of(M, s, w, h, frames=10 if getattr(a, "quick", False) else FRAMES, rays=getattr(a, "rays", 0))]
    text = [Path(a.file).name, cut.SAYS, *([f"in the same place here: {', '.join(both[:8])}" + (f" and {len(both) - 8} more" if len(both) > 8 else "")] if both else [])]
    return _laid(pics, text, w, h, 2 if len(pics) > 1 else 1), pics, text


def _laid(pics, text, w: int, h: int, cols: int):
    from PIL import Image, ImageDraw

    from patina.preview.mesh3d import _font

    rows = (len(pics) + cols - 1) // cols
    out = Image.new("RGB", (w * cols, rows * h + 22 * len(text) + 14), (24, 25, 27))
    d, f = ImageDraw.Draw(out), _font(15)
    for i, (what, im, _) in enumerate(pics):
        at = (i % cols * w, i // cols * h)
        out.paste(Image.fromarray(im), at)
        d.text((at[0] + 9, at[1] + 7), what, (0, 0, 0), f)
        d.text((at[0] + 8, at[1] + 6), what, (255, 255, 255), f)
    for i, t in enumerate(text):
        d.text((10, rows * h + 8 + 22 * i), t, (215, 215, 215) if i else (255, 255, 255), f)
    return out


def closer(m, a) -> str:
    """The command for a look from 10 cm at the largest side of the largest worn part, near its edge where the wear is; "" when there is none or one looks at a place already."""
    if a.focus or a.mode not in (None, "material", "all"):
        return ""
    worn = [x.part for x in m.parts if any((k := m.look(n.stuff or "grey").wear) and k.worn for n in x.part.nets)]
    if not worn:
        return ""
    p = max(worn, key=lambda p: sum(area_of(n.P, n.T).sum() for n in p.nets))
    X = np.concatenate([n.P[n.T] for n in p.nets])
    N = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    A, C = np.linalg.norm(N, axis=1), X.mean(1)
    D = unit(N)
    seen = D[:, 2] > -0.3                                # not from below
    sides = np.array([(0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1)], float)
    n = sides[int((((D @ sides.T > 0.9) * (A * seen)[:, None]).sum(0) * [1.5, 1, 1, 1, 1]).argmax())]    # the front rather than an equal back
    on = np.flatnonzero(D @ n > 0.9)
    if not len(on):
        return ""
    far = X[on].reshape(-1, 3)
    place = C[on][np.linalg.norm(C[on] - (0.65 * far[np.linalg.norm(far - far.mean(0), axis=1).argmax()] + 0.35 * far.mean(0)), axis=1).argmin()]
    view = "20,60" if n[2] else f"{math.degrees(math.atan2(n[0], -n[1])) + 0:.0f},0"
    return f"closer, from 10 cm: patina sheet {a.file} --mode material --view {view} --focus=" + ",".join(f"{x:.3f}" for x in place)


def cmd_sheet(a) -> int:
    from PIL import Image

    from patina.mesh import pipeline as PL
    from patina.mesh.cli_mesh import parse_focus

    try:
        m = _load(a)
        try:
            focus = parse_focus(a.focus)
        except PL.PipelineError as e:
            raise ShapeFailed(*e.diagnostics) from None
        im, pics, text = sheet(m, a, focus)
    except ShapeFailed as e:
        return _failed(a, e)
    out = Path(a.o) if a.o else Path(a.file).with_suffix(".sheet.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    each = []
    if getattr(a, "each", False):
        d = out.with_suffix("")
        d.mkdir(exist_ok=True)
        for i, (what, p, _) in enumerate(pics):
            f = d / (f"{i + 1}-" + "-".join("".join(c if c.isalnum() else " " for c in what.split(":")[0]).split()[:5]) + ".png")
            Image.fromarray(p).save(f)
            each.append(str(f))
    w = warnings(m, a)
    if a.json:
        print(json.dumps({**to_json(w), "ok": True, "image": str(out), "each": each, "report": m.build(skins=False).summary(), "text": text[1:]}, indent=2))
        return EXIT_OK
    print("\n".join(text[1:]))
    if w:
        print(format_text(w))
    print(f"wrote {out} ({im.width} x {im.height})" + (f" and {len(each)} single pictures in {out.with_suffix('')}" if each else ""))
    if near := closer(m, a):
        print(near)
    return EXIT_OK


def cmd_export(a) -> int:
    from patina.export import ExportError
    from patina.model.build import LookError
    from patina.model.export import export_model

    try:
        if a.interim_preset or a.subsets:
            raise ShapeFailed(Diagnostic("E603", f"--{'interim-preset' if a.interim_preset else 'subsets'} is for .asset recipes; a shape has a mesh and a material for each of its stuffs", None, a.file))
        m = _load(a)
        try:
            x = export_model(_built(m, a), {}, m.name or Path(a.file).stem, a.o, size=a.size, source=Path(a.file).name, format=a.format, profile=a.profile, replaces=a.replaces, lods=a.lods)
        except LookError as e:
            raise ShapeFailed(Diagnostic("E304", str(e), None, a.file)) from None
        except ExportError as e:
            raise ShapeFailed(e.diagnostic) from None
    except ShapeFailed as e:
        return _failed(a, e)
    from patina.model.cli_model import exported

    return exported(a, x, warnings(m, a))


# ------------------------------------------------------------------ the tools


GROUPS = {
    "the model": ["Model", "read", "mend", "faults", "detail"],
    "flat drawings": ["rect", "circle", "ellipse", "ngon", "slot", "arc", "outline", "mirrored", "rounded", "curve", "grown", "evenly", "finer", "length", "area2", "inside", "helix", "hanging", "fill"],
    "solids": ["plate", "box", "block", "turned", "ball", "tube", "sweep", "loft", "spring", "bellows", "rope", "chain"],
    "solids joined and carved": ["fuse", "carve", "hit", "weld", "remesh"],
    "smooth bodies": ["ring", "rings", "Cage", "sheet"],
    "working on a surface": ["ground", "land", "nearest", "along", "around", "place", "press", "groove", "bead", "crest", "step", "seam", "cut", "punch", "rims", "thick", "move", "over", "wrapped", "lighter"],
    "ready-made details": [],
    "a part's own methods": ["Part"],
    "for tools of your own": ["Net", "Soup", "Surface", "join", "unit"],
}


def catalogue() -> dict[str, list[tuple[str, str, str]]]:
    """group: [(name, signature, first sentence)]"""
    import patina.shape as S
    from patina.shape import kit

    out = {}
    for g, names in {**GROUPS, "ready-made details": kit.__all__}.items():
        l = []  # noqa: E741
        for n in names:
            o = getattr(S, n)
            if inspect.isclass(o) and n in ("Part", "Cage", "Model"):
                l.append((n, "", _first(o)))
                l += [(f"{n}.{k}", _signature(f), _first(f)) for k, f in _methods(o)]
            else:
                l.append((n, _signature(o), _first(o)))
        out[g] = l
    return out


def _importing(name: str) -> str:
    return f"from patina.shape.extras.{name} import *"


def rare() -> dict[str, tuple[str, list[tuple[str, str, str]]]]:
    """The extras, {name: (what it is for, [(tool, signature, first sentence)])}."""
    from patina.shape.extras import extras

    return {n: (_first(m), [(k, _signature(getattr(m, k)), _first(getattr(m, k))) for k in m.__all__]) for n, m in extras().items()}


def _methods(c) -> list:
    return [(k, v) for k, v in vars(c).items() if not k.startswith("_") and callable(v) and getattr(v, "__doc__", None) and k != "build"] + \
           [(k, v.__func__) for k, v in vars(c).items() if isinstance(v, classmethod) and v.__func__.__doc__]


def _signature(o) -> str:
    try:
        s = inspect.signature(o)
    except (TypeError, ValueError):
        return ""
    p = [q.replace(annotation=inspect.Parameter.empty) for k, q in s.parameters.items() if k not in ("self", "cls")]
    return str(s.replace(parameters=p, return_annotation=inspect.Signature.empty)).replace("array([", "[").replace("])", "]")


def _first(o) -> str:
    t = " ".join((inspect.getdoc(o) or "").split())
    for i, c in enumerate(t):
        if c == "." and (i + 1 == len(t) or t[i + 1] == " ") and i > 12:
            return t[:i]
    return t


def cmd_shape(a) -> int:
    import patina.shape as S
    from patina.shape.skin import RECIPES
    from patina.shape.start import STARTER

    if a.new and (a.new.endswith(".pat") or a.name in RECIPES):
        from patina.lang.use import flatten
        from patina.shape.skin import FOLDER, ready

        if (a.name or "painted") not in RECIPES:
            print("a recipe for a worn stuff starts from one of: " + ", ".join(f"{k} ({v.says})" for k, v in RECIPES.items()), file=sys.stderr)
            return EXIT_RECIPE
        f = Path(a.new).with_suffix(".pat")
        if f.exists():
            print(f"{f} is already there; choose another name", file=sys.stderr)
            return EXIT_RECIPE
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(flatten(ready(a.name or "painted"), FOLDER), encoding="utf-8")                  # with the shared files in it: it stands alone
        print(f'wrote {f}; use it with: m.stuff("name", colour="#446688", skin="{f.name}")')
        return EXIT_OK
    if a.new:
        f = Path(a.new)
        f = f if f.suffix == ".py" else f.with_suffix(".py")
        if f.exists():
            print(f"{f} is already there; choose another name", file=sys.stderr)
            return EXIT_RECIPE
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(STARTER, encoding="utf-8")
        print(f"wrote {f}; look at it with: patina sheet {f}")
        return EXIT_OK
    if a.name in RECIPES:
        from patina.shape.skin import ready, settings

        print(f'the recipe for {RECIPES[a.name].says}. These numbers can be set with m.stuff(..., tune={{"name": value}}); for more, --new FILE.pat writes the whole recipe. Unless it is set, chip goes by the size of the thing\n')
        for n, (v, says) in settings(ready(a.name)).items():
            print(f"    {n:<8} {v:<8g} {says}")
        return EXIT_OK
    c = catalogue()
    if a.name:
        from patina.shape.extras import extras

        rare_ = rare()
        for g, m in extras().items():
            if a.name == g or a.name in m.__all__:
                print(f"{_importing(g)}\n")
                if a.name == g:
                    print(inspect.getdoc(m) + "\n")
                for k in [a.name] if a.name != g else m.__all__:
                    o = getattr(m, k)
                    print(f"{k}{_signature(o)}\n\n    " + "\n    ".join((inspect.getdoc(o) or "").splitlines()) + "\n")
                return EXIT_OK
        n = a.name.rsplit(".", 1)
        found = [(g, x) for g, l in c.items() for x in l if x[0] == a.name or x[0].endswith("." + a.name)]
        if not found:
            import difflib

            names = [x[0] for l in c.values() for x in l] + [n for g, (_, l) in rare_.items() for n in (g, *(x[0] for x in l))]
            near = difflib.get_close_matches(a.name, names, 4, 0.5)
            print(f"there is no tool called {a.name}" + (f"; perhaps {', '.join(near)}" if near else "; `patina shape` lists them"), file=sys.stderr)
            return EXIT_RECIPE
        for _, (name, sig, _) in found:
            n = name.split(".")
            o = getattr(S, n[0]) if len(n) == 1 else getattr(getattr(S, n[0]), n[1])
            print(f"{name}{sig}\n\n    " + "\n    ".join((inspect.getdoc(o) or "").splitlines()) + "\n")
        return EXIT_OK
    for g, l in c.items():  # noqa: E741
        print(f"\n{g}")
        for name, sig, doc in l:
            print(f"  {name}{sig}\n      {doc}")
    from patina.shape.stuff import READY

    print("\nready materials (m.add(name, part, \"steel\") or part.of(\"steel\"); your own: patina shape Model.stuff)")
    print("\n".join(f"  {k:<14}{v.doc}" for k, v in READY.items()))
    print("\nextras for rare jobs, imported by name (patina shape NAME shows one with an example)")
    print("\n".join(f"  {g}: {says}\n      {_importing(g)}   # {' '.join(x[0] for x in l)}" for g, (says, l) in rare().items()))
    print("\nOne tool in full: patina shape NAME. How to go about it: patina guide shape. A file to start from: patina shape --new FILE.py")
    return EXIT_OK


__all__ = ["catalogue", "cmd_check", "cmd_export", "cmd_mesh", "cmd_shape", "cmd_sheet"]
