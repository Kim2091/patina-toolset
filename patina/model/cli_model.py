"""check, mesh, sheet and export for a recipe with ``model([...])``; the commands themselves are in patina.mesh.cli_mesh."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic, dumps_json, format_text, summary, to_json
from patina.lang.asset import AssetResult
from patina.model.build import LookError, Model, build, pictures, recipe

EXIT_OK, EXIT_RECIPE = 0, 1
MODES = ("material", "clay")


class ModelError(RuntimeError):
    def __init__(self, *diagnostics: Diagnostic):
        super().__init__(diagnostics[0].message)
        self.diagnostics = list(diagnostics)


def is_model(r: AssetResult) -> bool:
    return r.model is not None


def record(r: AssetResult) -> dict:
    """The recipe's model with the paths of its own textures found from the recipe's folder."""
    m, base = r.model, Path(r.file).resolve().parent
    looks = {}
    for name, f in (m.get("looks") or {}).items():
        p = (base / f).resolve()
        if not p.is_file():
            raise ModelError(Diagnostic("E304", f'looks: there is no file {f} for "{name}"', f"the path is read from the recipe's folder, {base}", r.file))
        looks[name] = str(p)
    return {**m, "looks": looks}


def make(r: AssetResult, use_cache: bool = True, textures: bool = False) -> Model:
    """The model of a compiled recipe. textures: also compiles its pictures, so that a mistake in one is found now."""
    if r.ir is None:
        raise ModelError(*r.diagnostics)
    try:
        model = build(record(r), use_cache)
        if textures:
            for m in model.meshes:
                recipe(m)
    except LookError as e:
        raise ModelError(Diagnostic("E304", str(e), None, r.file)) from None
    return model


def warnings(model: Model, file: str, kind: str | None = None) -> list[Diagnostic]:
    from patina.model.check import findings

    return [Diagnostic(c, what, hint, file) for c, what, hint in findings(model, kind or "wide")]


def lines(model: Model) -> list[str]:
    s = model.summary()
    return [f"{s['triangles']:,} triangles, {s['corners']:,} corners, {' x '.join(f'{x:.2f}' for x in s['size_m'])} m",
            "textures: " + ", ".join(f"{n} ({t:,} triangles)" for n, t in s["looks"].items())]


def _failed(a, diags, file=None) -> int:
    if a.json:
        print(dumps_json(diags))
    else:
        print(format_text(diags), file=sys.stderr)
        print(f"{file or a.file}: {summary(diags)}", file=sys.stderr)
    return EXIT_RECIPE


def cmd_check(a, r: AssetResult) -> int:
    from patina.lang.asset import asset_hash

    try:
        make(r, textures=True)
    except ModelError as e:
        return _failed(a, e.diagnostics)
    h, n = asset_hash(r.ir), len(r.model["parts"])
    if a.json:
        print(dumps_json(r.diagnostics, h))
        return EXIT_OK
    if r.diagnostics:
        print(format_text(r.diagnostics))
    print(f"ok: {a.file} (model, {n} part{'s' * (n != 1)}, ir {h[:12]})")
    return EXIT_OK


def cmd_mesh(a, r: AssetResult) -> int:
    try:
        m = make(r, use_cache=not a.no_cache)
    except ModelError as e:
        return _failed(a, e.diagnostics)
    from patina.mesh import report
    from patina.model.check import topology

    net, kind = topology(m), a.budget or "wide"
    w = warnings(m, a.file, kind) + [Diagnostic(c, what, hint, a.file) for c, what, hint in report.findings(net, kind)]
    if a.o:
        Path(a.o).parent.mkdir(parents=True, exist_ok=True)
        np.savez(a.o, looks=np.array([x.name for x in m.meshes]), **{f"{k}{i}": getattr(x, k) for i, x in enumerate(m.meshes) for k in ("P", "N", "UV", "T", "C", "W")})
    if a.json:
        print(json.dumps({**to_json(w), "file": a.file, "cached": m.cached, "ms": round(m.ms, 1), "summary": m.summary(), "topology": net, "npz": a.o}, indent=2))
        return EXIT_OK
    print(f"{a.file}: a model, built in {m.ms:.0f} ms" + (" (kept from before)" if m.cached else ""))
    print("\n".join("  " + x for x in lines(m) + report.lines(net, kind)))
    if w:
        print(format_text(w))
    if a.o:
        print(f"wrote {a.o}")
    return EXIT_OK


def spots(model: Model, n: int = 2) -> list[np.ndarray]:
    """Places worth a close look: on each of the looks with the most surface, its corner nearest to its own middle."""
    out = []
    for m in sorted(model.meshes, key=lambda m: -np.linalg.norm(np.cross(m.P[m.T[:, 1]] - m.P[m.T[:, 0]], m.P[m.T[:, 2]] - m.P[m.T[:, 0]]), axis=1).sum()):
        up = m.P[m.P[:, 2] > max(0, model.lo[2])]
        if not len(up):
            continue
        t = np.quantile(up, 0.62, axis=0)
        p = up[np.linalg.norm(up - t, axis=1).argmin()]
        if all(np.linalg.norm(p - q) > 0.1 * np.linalg.norm(model.hi - model.lo) for q in out):
            out.append(p.astype(float))
        if len(out) == n:
            return out
    P = np.concatenate([m.P[::max(1, len(m.P) // 4000)] for m in model.meshes])          # one look only: far from what is shown already, but not at the rim
    lo, hi = np.quantile(P, 0.1, axis=0), np.quantile(P, 0.9, axis=0)
    P = P[np.all((P >= lo - 1e-6) & (P <= hi + 1e-6), 1)]
    while len(out) < n and len(P):
        out.append(P[np.min([np.linalg.norm(P - q, axis=1) for q in out] or [np.ones(len(P))], 0).argmax()].astype(float))
    return out


def shots(model: Model, focus=None, clay: bool = False) -> list:
    """The pictures of a sheet: all of it from two sides and two places close up; with ``focus`` (six numbers of a box, or a part's name) only that."""
    from patina.model.view import Shot

    size = float(np.linalg.norm(model.hi - model.lo))
    if focus is not None:
        if isinstance(focus, str):
            P = [m.P[np.unique(m.T[a:b])] for m in model.meshes for n, a, b in m.parts if n == focus]
            if not P:
                names = sorted({n for m in model.meshes for n, _, _ in m.parts})
                raise ModelError(Diagnostic("E401", f"focus: unknown part name '{focus}'", "parts: " + ", ".join(names)))
            lo, hi = np.min([p.min(0) for p in P], 0), np.max([p.max(0) for p in P], 0)
        else:
            lo, hi = np.array(focus[:3], float), np.array(focus[3:], float)
        zoom, at = size / max(1e-3, float(np.linalg.norm(hi - lo))), tuple((lo + hi) / 2)
        return [Shot(25, 8, zoom, at, clay=clay, title="close-up"), Shot(-40, 25, zoom, at, clay=clay, title="from the other side")]
    out = [Shot(25, 8, clay=clay, title="front"), Shot(205, 18, clay=clay, title="back")]
    return out + [Shot(20, 8, max(6.0, size / 0.45), tuple(p), clay=clay, title="close-up") for p in spots(model)]


def sheet(model: Model, title: str, width: int = 1536, *, mode: str = "material", focus=None, size: int = 1024, frames: int | None = None, device=None):
    """A PIL picture: the shots, two in a row, and the numbers below."""
    from PIL import Image, ImageDraw

    from patina.model.view import FRAMES, pictures_of
    from patina.preview.mesh3d import _font

    s = shots(model, focus, mode == "clay")
    w = width // 2
    h = w * 3 // 4
    ims = pictures_of(model, s, w, h, frames=frames or FRAMES, size=size, device=device)
    text = [title, *lines(model)]
    rows = (len(ims) + 1) // 2
    out = Image.new("RGB", (w * 2, rows * h + 22 * len(text) + 14), (24, 25, 27))
    d, f = ImageDraw.Draw(out), _font(15)
    for i, (im, x) in enumerate(zip(ims, s)):
        at = (i % 2 * w, i // 2 * h)
        out.paste(Image.fromarray(im), at)
        what = x.title + (f", {2 * 0.2679 * _far(model, x, w, h) * 100:.0f} cm high" if x.at is not None else "")
        d.text((at[0] + 9, at[1] + 7), what, (0, 0, 0), f)
        d.text((at[0] + 8, at[1] + 6), what, (255, 255, 255), f)
    for i, t in enumerate(text):
        d.text((10, rows * h + 8 + 22 * i), t, (215, 215, 215) if i else (255, 255, 255), f)
    return out


def _far(model: Model, shot, w: int, h: int) -> float:
    from patina.model.view import distance

    return distance(model.lo, model.hi, shot, w, h)


def cmd_sheet(a, r: AssetResult) -> int:
    from patina.mesh import pipeline as PL
    from patina.mesh.cli_mesh import parse_focus

    mode = a.mode or "material"
    if mode not in MODES:
        return _failed(a, [Diagnostic("E213", f"a model has no sheet in mode {mode!r}", "modes for a model: " + ", ".join(MODES), a.file)])
    if a.against:
        return _failed(a, [Diagnostic("E213", "--against compares meshes, not models", "render both and look at them side by side", a.file)])
    try:
        m = make(r, use_cache=not a.no_cache, textures=True)
        im = sheet(m, f"{Path(a.file).name}", a.width or 1536, mode=mode, focus=parse_focus(a.focus), size=a.size or 1024)
    except (ModelError, PL.PipelineError) as e:
        return _failed(a, e.diagnostics)
    out = Path(a.o) if a.o else Path(a.file).with_suffix(".sheet.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    w = warnings(m, a.file)
    if a.json:
        print(json.dumps({**to_json(w), "ok": True, "image": str(out), "report": m.summary()}, indent=2))
        return EXIT_OK
    print("\n".join(lines(m)))
    if w:
        print(format_text(w))
    print(f"wrote {out} ({im.width} x {im.height})")
    return EXIT_OK


def cmd_export(a, r: AssetResult) -> int:
    from patina.export import ExportError
    from patina.model.export import export_model

    if a.interim_preset or a.subsets:
        return _failed(a, [Diagnostic("E603", f"--{'interim-preset' if a.interim_preset else 'subsets'} is for meshes; a model has a mesh and a material for each of its textures", None, a.file)])
    try:
        m = make(r, use_cache=not a.no_cache, textures=True)
        x = export_model(m, r.ir, Path(a.file).stem, a.o, size=a.size, source=Path(a.file).name, format=a.format, profile=a.profile, replaces=a.replaces, lods=a.lods)
    except ModelError as e:
        return _failed(a, e.diagnostics)
    except ExportError as e:
        return _failed(a, [e.diagnostic])
    return exported(a, x, warnings(m, a.file))


def exported(a, x, more: list[Diagnostic]) -> int:
    """Says what was written."""
    from patina.export.asset import lod_lines

    diags = [Diagnostic(w["code"], w["message"], w.get("hint"), a.file) for w in x.warnings] + more
    if a.json:
        print(json.dumps({"ok": True, "files": [{"path": str(f.path), "bytes": f.bytes, "kind": f.kind, "channel": f.channel} for f in x.files], "settings": x.settings,
                          "timings": x.timings, "diagnostics": [d.to_json() for d in diags]}, indent=2, default=str))
        return EXIT_OK
    if diags:
        print(format_text(diags), file=sys.stderr)
    s, out = x.settings, Path(a.o).resolve()
    print(f"wrote {len(x.files)} files to {out} ({sum(f.bytes for f in x.files) / 1e6:.1f} MB): {s['name']}, {s['triangles']:,} triangles, {len(s['materials'])} materials with {s['size']} px textures, "
          f"{s['units_per_metre']:g} units per metre, replaces mesh_{s['mesh_hash']}{' (placeholder)' if s['placeholder_hash'] else ''}")
    if a.profile is None and s["units_per_metre"] != 1 and any(f.kind == "usda" for f in x.files):
        print(f"  the USD is made for Fallout 4 ({s['units_per_metre']:g} units per metre); for other games: --profile remix:metres")
    for f in x.files:
        if f.kind != "png":
            print(f"  {f.path.relative_to(out)!s:<48} {f.bytes:>12,d} bytes")
    if s.get("glb_repeats"):
        print(f"  the GLB stores {len(s['glb_repeats'])} repeated pieces once and places them {sum(len(r['nodes']) for r in s['glb_repeats'])} times: {s['glb_triangles_stored']:,} triangles in the file")
    for line in lod_lines(s):
        print(line)
    return EXIT_OK


__all__ = ["ModelError", "cmd_check", "cmd_export", "cmd_mesh", "cmd_sheet", "is_model", "lines", "make", "pictures", "sheet", "shots", "spots", "warnings"]
