"""Asset tools of the patina MCP server: mesh recipes (`.asset`) without a shell.

    check_asset  -> patina check FILE.asset
    build_mesh   -> patina mesh FILE.asset        (plus the UV pack: utilisation, density, overlap)
    asset_sheet  -> patina sheet FILE.asset --mode M
    render_asset -> patina render FILE.asset      (every atlas channel and the seam check)
    export_asset -> patina export FILE.asset      (Remix mod and GLB)
    list_ops     -> patina ops                    (the asset language, from the compiler's tables)

Same rules as the texture tools in ``patina.mcp_server``: stateless (recipe text or a path in, every call),
JSON and image paths out, errors as diagnostics with codes and spans, one GPU/Blender job at a time under
``RENDER_LOCK``. Unlike the CLI, which starts Blender per command and leans on the disk cache, the server
keeps one Blender worker warm (``patina.mesh.client.warm_worker``); a crashed worker is restarted by the
next call.

Recipe text is saved as ``<out>/recipes/<hash>.asset``. Relative paths in it (``triplanar("tiles/x.pat")``,
``capture("crate.usda")``) resolve from ``base_dir`` when given, else from that folder: pass ``base_dir`` or
write absolute paths.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any

from pydantic import Field

from patina.core.diagnostics import Diagnostic, format_text, has_errors, missing_file_hint
from patina.mcp_server import (RENDER_LOCK, ToolError, _content_key, _diag_json, image_content, locked,
                               out_root, OUT_ENV)

ASSET_SUFFIXES = (".asset", ".json")
SIZE_LO, SIZE_HI = 64, 4096


# --------------------------------------------------------------------------- recipes


def is_asset_text(recipe: str) -> bool:
    if "\n" in recipe or "\r" in recipe:
        return True
    s = recipe.strip()
    if s.endswith(ASSET_SUFFIXES):
        return False
    try:
        return not Path(s).expanduser().is_file()
    except OSError:
        return True


def asset_file(recipe: str, base_dir: str | None = None) -> tuple[str, bool]:
    """Recipe text or path -> (a path the CLI functions load, whether it was text). Text is saved under
    ``<out>/recipes/``; with ``base_dir`` its relative paths resolve from that folder."""
    from patina.mesh.cli_mesh import SOURCE_NAMES

    if not isinstance(recipe, str) or not recipe.strip():
        raise ToolError([Diagnostic("E209", "the recipe is empty",
                                    "pass the .asset recipe text or a path to a .asset file; list_ops lists "
                                    "the language")])
    if not is_asset_text(recipe):
        p = Path(recipe.strip()).expanduser().resolve()
        if not p.is_file():
            raise ToolError([Diagnostic("E601", f"no such file: {p}", missing_file_hint(p) + "; or pass the recipe text")])
        if base_dir:
            raise ToolError([Diagnostic("E213", "base_dir is for recipe text",
                                        "relative paths in a recipe file resolve from the file's own folder")])
        return str(p), False
    bd = None
    if base_dir:
        bd = Path(base_dir).expanduser().resolve()
        if not bd.is_dir():
            raise ToolError([Diagnostic("E601", f"base_dir {bd} is not a folder",
                                        "give the folder that relative paths in the recipe start from")])
    data = recipe.encode("utf-8", "surrogatepass")
    if len(data) > 1 << 20:
        raise ToolError([Diagnostic("E217", f"the recipe is {len(data)} bytes", "split it into smaller recipes")])
    h = hashlib.sha256(data + b"\0" + str(bd or "").encode("utf-8", "surrogatepass")).hexdigest()[:12]
    d = out_root() / "recipes"
    p = d / f"{h}.asset"
    if not p.is_file():
        try:
            d.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, p)
        except OSError as e:
            raise ToolError([Diagnostic("E601", f"cannot write the recipe to {p}: {e.strerror or e}",
                                        f"set {OUT_ENV} to a writable folder")]) from None
    if bd is not None:
        SOURCE_NAMES[str(p.resolve())] = str(bd / p.name)
    return str(p), True


def _real_files(diags, path: str) -> list:
    """Diagnostics that name the base_dir alias of a saved recipe point at the saved file instead."""
    from patina.mesh.cli_mesh import SOURCE_NAMES

    alias = SOURCE_NAMES.get(str(Path(path).resolve()))
    out = []
    for d in diags:
        if alias:
            if isinstance(d, Diagnostic) and d.file == alias:
                d = Diagnostic(d.code, d.message, d.hint, path, d.span, data=d.data)
            elif isinstance(d, dict) and d.get("file") == alias:
                d = dict(d, file=path)
        out.append(d)
    return out


def _diags(ds, path: str) -> list[Diagnostic]:
    out = []
    for d in _real_files(ds, path):
        if isinstance(d, dict):
            d = Diagnostic(d["code"], d["message"], d.get("hint"), d.get("file") or path, data=d.get("data"))
        out.append(d)
    return out


def answer(ok: bool, diags, path: str, **extra) -> str:
    ds = _diags(diags, path)
    return json.dumps({"ok": ok and not has_errors(ds), **extra, "diagnostics": _diag_json(ds),
                       "text": format_text(ds)}, indent=2, ensure_ascii=False, default=_jsonable)


def _jsonable(x):
    try:
        import numpy as np

        if isinstance(x, np.generic):
            return x.item()
        if isinstance(x, np.ndarray):
            return x.tolist()
    except ImportError:
        pass
    if isinstance(x, Path):
        return str(x)
    return str(x)


def _size_or_none(v, what: str = "size") -> int | None:
    if v is None:
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = -1
    if n < SIZE_LO or n > SIZE_HI or n & (n - 1):
        raise ToolError([Diagnostic("E205", f"{what} = {v!r} is not a power of two from {SIZE_LO} to {SIZE_HI}",
                                    "leave it out for the atlas resolution, or use 512 or 1024 while editing")])
    return n


def pipeline_errors(fn):
    """Pipeline and worker failures -> ToolError (diagnostics), with the recipe's saved path in them."""
    def run(*args, **kwargs):
        from patina.mesh import pipeline as PL
        from patina.mesh.client import WorkerError

        try:
            return fn(*args, **kwargs)
        except PL.PipelineError as e:
            raise ToolError(list(e.diagnostics)) from None
        except WorkerError as e:
            from patina.mesh.cli_mesh import worker_diagnostic

            raise ToolError([worker_diagnostic(e, None, "")]) from None

    run.__name__ = fn.__name__
    run.__doc__ = fn.__doc__
    return run


def _fix_tool_error(path: str, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ToolError as e:
        raise ToolError(_diags(e.diagnostics, path)) from None


def worker():
    """The warm Blender worker of this process; also turns on the in-process UV pack memo."""
    from patina.mesh import pipeline as PL
    from patina.mesh.client import warm_worker

    if PL.PACK_MEMO is None:
        PL.PACK_MEMO = {}
    return warm_worker()


def _worker_info(w) -> dict:
    v = w.version if isinstance(w.version, dict) else {}
    return {"running": w.alive(), "pid": w.pid, "starts": w.starts, "blender": v.get("blender_string")}


def looks_like_asset(recipe) -> bool:
    """A .asset path, or recipe text whose top level calls mesh(...) or model(...) (the stats tool takes both kinds)."""
    if not isinstance(recipe, str) or not recipe.strip():
        return False
    s = recipe.strip()
    if "\n" not in s and "\r" not in s:
        return s.endswith(".asset")
    import ast

    try:
        tree = ast.parse(recipe)
    except SyntaxError:
        return False
    for st in tree.body:
        v = getattr(st, "value", None)
        if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id in ("mesh", "model"):
            return True
    return False


# --------------------------------------------------------------------------- tool bodies


@pipeline_errors
def _stats(path: str, targets, size, above, parts=None, materials=None):
    from patina.tex.atlas_cli import asset_stats_values, asset_stats_text

    rep, diags = asset_stats_values(path, targets, size, above, worker=worker(), parts=parts, materials=materials)
    rep["text"] = asset_stats_text(rep, diags)
    return rep


def tool_stats_asset(recipe: str, targets=None, size: int | None = 512, above=None,
                     base_dir: str | None = None, parts=None, materials=None) -> str:
    """The MCP stats tool on an asset: numbers of its atlas material, no image. The answer is the readable
    text first, then the same numbers as indented JSON (the text is also its "text" field)."""
    if isinstance(parts, str):
        parts = [parts]
    if isinstance(materials, str):
        materials = [materials]
    path, _ = asset_file(recipe, base_dir)
    rep, waited = locked(_fix_tool_error, path, _stats, path, targets, size, above, parts, materials)
    rep["queued_ms"] = round(waited, 1)
    rep["recipe_path"] = path
    text = rep["text"]
    return text + "\n\n" + json.dumps(rep, ensure_ascii=False, indent=1, default=_jsonable)



def tool_check_asset(recipe: str, base_dir: str | None = None) -> str:
    from patina.mesh.cli_mesh import MESH_SIDE_LATER, check_asset

    path, _ = asset_file(recipe, base_dir)
    ok, diags, h, n, r = check_asset(path)
    extra: dict[str, Any] = {"recipe_path": path}
    if base_dir:
        extra["base_dir"] = str(Path(base_dir).expanduser().resolve())
    if h is not None and r.model is not None:
        from patina.model import cli_model as C

        try:
            C.make(r, textures=True)
        except C.ModelError as e:
            raise ToolError(_diags(e.diagnostics, path)) from None
        extra.update(ir_hash=h, kind="model", parts=[p["name"] for p in r.model["parts"]], export=r.ir.get("export"), mesh_builds=True)
    elif h is not None:
        m = r.ir["mesh"]
        extra.update(ir_hash=h, mesh_hash=r.mesh_hash, parts=[p["name"] for p in m["parts"]],
                     materials=_materials(m["parts"]), bake=m.get("bake", []),
                     atlas=m.get("uv"), has_material=any(x.get("type") == "material" for x in r.ir.get("nodes", [])),
                     export=r.ir.get("export"))
        mesh_builds = r.mesh_ok and not any(d.is_error and not (d.code in MESH_SIDE_LATER or r.texture_side(d))
                                            for d in diags)
        extra["mesh_builds"] = bool(mesh_builds)
    else:
        extra["mesh_builds"] = False
    return answer(ok, diags, path, **extra)


def _materials(parts) -> list[str]:
    """The slots the parts really use (leaf shapes; combiners have none of their own), sorted."""
    from patina.lang.asset import ir_materials

    return sorted(ir_materials(parts))


def _model(r, use_cache: bool = True, textures: bool = False):
    from patina.model import cli_model as C

    try:
        return C.make(r, use_cache, textures)
    except C.ModelError as e:
        raise ToolError(e.diagnostics) from None


@pipeline_errors
def _build(path: str, no_cache: bool, save_npz: bool):
    from patina.core.diagnostics import Diagnostic as D
    from patina.mesh import pipeline as PL
    from patina.mesh import report
    from patina.mesh.build import topology as net_of
    from patina.mesh.cli_mesh import compile_any, summary_text

    r = compile_any(path)
    if r.model is not None:
        from patina.model import cli_model as C

        m = _model(r, not no_cache)
        from patina.model.check import topology

        s, net = m.summary(), topology(m)
        return ({"summary": s, "topology": net, "cached": m.cached, "build_ms": round(m.ms, 1), "text": f"{path}: a model\n" + "\n".join(C.lines(m) + report.lines(net, "wide"))},
                C.warnings(m, path) + [D(c, what, hint, path) for c, what, hint in report.findings(net, "wide")])
    w = worker()
    st = PL.prepare(r, size=None, bakes=(), worker=w, use_cache=not no_cache, raster=True, uv_fallback=True)
    b = st.build
    s = b.summary()
    lay = st.layout
    ratios = [i.ratio for i in lay.islands if i.uv_area_texels >= 64]
    worst = max(ratios, key=lambda x: abs(x - 1)) if ratios else 1.0
    overlap = int(st.maps.overlap_texels)
    net = net_of(b)
    warns = list(st.warnings) + [D(c, what, hint, path) for c, what, hint in report.findings(net, "prop")]
    if overlap:
        warns.append(D("W420", f"UV overlap: {overlap} texel centres are covered by more than one triangle at the "
                               f"pack resolution {lay.resolution}", "this is a patina bug at the pack resolution",
                       path))
    uv = {"resolution": lay.resolution, "padding": lay.settings.padding, "islands": len(lay.islands),
          "texel_density_px_per_m": round(float(lay.texel_density), 2),
          "utilisation": round(float(lay.utilization), 4), "worst_island_density_ratio": round(float(worst), 3),
          "overlap_texels": overlap, "covered_texels": int(st.maps.covered_texels)}
    text = summary_text(path, b, s) + "\n" + "\n".join(report.lines(net, "prop")) + (
        f"\nuv         atlas {lay.resolution} px, padding {lay.settings.padding}, {len(lay.islands)} islands, "
        f"{lay.texel_density:.1f} px/m, utilisation {lay.utilization:.2f}, worst island density x{worst:.2f}, "
        f"overlap {overlap} texels")
    npz = None
    if save_npz:
        npz = str(b.save_npz(out_root() / "meshes" / f"{Path(path).stem}.{r.mesh_hash[:10]}.npz"))
    if st.ghost_report is not None:
        g = st.ghost_report
        text += (f"\nghost      {g['file']}: size difference " +
                 ", ".join(f"{'xyz'[i]} {g['size_difference'][i]:+.4f} m" for i in range(3)))
    return {"summary": s, "topology": net, "uv": uv, "mesh_hash": r.mesh_hash, "cached": b.cached, "build_ms": round(b.ms, 1),
            "timings_ms": {k: round(v, 1) for k, v in st.timings.items()},
            "align_offset": [round(float(x), 6) for x in st.offset], "ghost": st.ghost_report, "npz": npz,
            "worker": _worker_info(w), "text": text}, warns


def tool_build_mesh(recipe: str, base_dir: str | None = None, no_cache: bool = False,
                    save_npz: bool = False) -> str:
    path, _ = asset_file(recipe, base_dir)
    (doc, warns), waited = locked(_fix_tool_error, path, _build, path, no_cache, save_npz)
    text = doc.pop("text")
    ds = _diags(warns, path)
    if ds:
        text += "\n" + format_text(ds)
    return text + "\n\n" + answer(True, ds, path, recipe_path=path, queued_ms=round(waited, 1), **doc)


@pipeline_errors
def _sheet(path: str, mode: str | None, texture: str | None, figure: bool, size: int | None, width: int,
           no_cache: bool, focus=None, against: str | None = None):
    from patina.mesh.cli_mesh import compile_any, make_asset_sheet

    r = compile_any(path)
    mode = mode or ("clay" if r.model is None else "material")
    extra = ([json.dumps(focus)] if focus is not None else []) + ([against] if against else [])
    key = _content_key(path, mode, texture, figure, size, width, *extra)
    out = out_root() / "renders" / (f"{Path(path).stem}.{key}.{mode}{'.focus' if focus is not None else ''}"
                                    f"{'.ab' if against else ''}.sheet.png")
    if r.model is not None:
        return _model_sheet(path, r, mode, texture or against or None, out, size or 1024, width, no_cache, focus)
    a = SimpleNamespace(file=path, mode=mode, texture=texture, figure=figure, size=size, width=width,
                        no_cache=no_cache, o=str(out), worker=worker(), focus=focus, against=against)
    res, out, rep, st, lines = make_asset_sheet(a)
    out.parent.mkdir(parents=True, exist_ok=True)
    res.image.save(out, format="PNG")
    return out, rep, st.warnings, [line for line, _ in lines]


def _model_sheet(path, r, mode, other, out, size, width, no_cache, focus):
    from patina.model import cli_model as C

    if mode not in C.MODES or other:
        raise ToolError([Diagnostic("E213", "a model has sheets in the modes " + " and ".join(C.MODES) + ", without texture= and against=", "look(recipe, before=true) shows it beside an earlier version")])
    m = _model(r, not no_cache, textures=True)
    try:
        im = C.sheet(m, Path(path).name, width, mode=mode, focus=focus, size=size)
    except C.ModelError as e:
        raise ToolError(e.diagnostics) from None
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, format="PNG")
    return out, m.summary(), C.warnings(m, path), C.lines(m)


def tool_asset_sheet(recipe: str, mode: str | None = None, texture: str | None = None, figure: bool = False,
                     size: int | None = None, width: int = 1536, base_dir: str | None = None,
                     no_cache: bool = False, focus=None, against: str | None = None) -> list:
    from mcp.types import TextContent

    from patina.preview import mesh3d as M3

    modes = M3.MODES + M3.MATERIAL_MODES + ("all",)
    mode = (mode or "").strip() or None                       # clay for a mesh, material for a model
    if mode is not None and mode not in modes:
        raise ToolError([Diagnostic("E205", f"unknown sheet mode {mode!r}", "modes: " + ", ".join(modes))])
    if texture and mode not in ("textured", "all"):
        raise ToolError([Diagnostic("E213", "texture= works with mode='textured' (or 'all') only",
                                    "material and material_normals show the recipe's own material")])
    try:
        width = int(width)
    except (TypeError, ValueError):
        width = -1
    if not 512 <= width <= 4096:
        raise ToolError([Diagnostic("E205", f"width = {width!r} is outside 512 to 4096",
                                    "the default 1536 fits the client's image limit")])
    size = _size_or_none(size)
    path, _ = asset_file(recipe, base_dir)
    if texture and texture not in ("ao", "edge_convex", "edge_concave"):
        texture = str(Path(texture).expanduser().resolve())
    if focus is not None and not isinstance(focus, (str, list, tuple)):
        raise ToolError([Diagnostic("E205", f"focus = {focus!r} is not a part name or six numbers",
                                    'focus="lid" or focus=[x0, y0, z0, x1, y1, z1] in metres')])
    if isinstance(focus, tuple):
        focus = list(focus)
    apath = None
    if against is not None:
        if not isinstance(against, str) or not against.strip():
            raise ToolError([Diagnostic("E213", "against= is empty",
                                        "pass the earlier recipe: its text or a .asset path (not its PNG)")])
        if mode in ("all", "uv_layout"):
            raise ToolError([Diagnostic("E213", f"against= does not work with mode {mode!r}",
                                        "compare one 3D mode: clay, wire, parts, textured, material, ...")])
        s = against.strip()
        if "\n" not in s and s.lower().endswith((".png", ".jpg", ".jpeg")):
            raise ToolError([Diagnostic("E213", "against= takes the earlier recipe, not an image",
                                        "copy the recipe before each edit (cp prop.asset prop_v1.asset) and pass "
                                        "that file or its text")])
        apath, _ = asset_file(against, base_dir if is_asset_text(against) else None)
    (out, rep, warns, lines), waited = locked(_fix_tool_error, path, _sheet, path, mode, texture, figure, size,
                                              width, no_cache, focus, apath)
    img, info = image_content(out)
    ds = _diags(warns, path)
    head = {"ok": True, "mode": mode or Path(out).name.split(".")[2], "image": info, "recipe_path": path, "queued_ms": round(waited, 1),
            "warnings": [d.code for d in ds], "report": rep}
    if apath:
        head["against_path"] = apath
    return [TextContent(type="text", text="\n".join(lines) + "\n\n" + json.dumps(head, ensure_ascii=False,
                                                                                  default=_jsonable)), img]


@pipeline_errors
def _render(path: str, size: int | None, no_cache: bool):
    from patina.tex.atlas_cli import asset_material_state, channel_images, material_lines, seam_summary

    st, res, warns = asset_material_state(path, size, use_cache=not no_cache, worker=worker())
    d = out_root() / "renders" / f"{Path(path).stem}.{_content_key(path, size)}.render"
    d.mkdir(parents=True, exist_ok=True)
    imgs = channel_images(res)
    files = {}
    for ch, im in imgs.items():
        p = d / f"{Path(path).stem}.{ch}.png"
        im.save(p, format="PNG")
        files[ch] = str(p)
    seams = seam_summary(st, res)
    grid = d / f"{Path(path).stem}.channels.png"
    channel_grid(imgs).save(grid, format="PNG")
    doc = {"size": st.size, "files": files, "channels_image": str(grid),
           "material": {k: v for k, v in res.material.items() if k != "layers"},
           "layers": res.material.get("layers", []), "seams": seams,
           "timings_ms": {k: round(v, 1) for k, v in st.timings.items()}}
    return doc, warns, material_lines(st, res, seams), grid


def channel_grid(imgs: dict, cell: int = 512):
    """The channel images in a 3 x 2 grid with a label on each, for one look at the whole atlas."""
    from PIL import Image, ImageDraw

    names = list(imgs)
    cols = 3
    rows = (len(names) + cols - 1) // cols
    label = 22
    out = Image.new("RGB", (cols * cell, rows * (cell + label)), (24, 24, 28))
    dr = ImageDraw.Draw(out)
    for i, n in enumerate(names):
        x, y = (i % cols) * cell, (i // cols) * (cell + label)
        im = imgs[n].convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
        out.paste(im, (x, y + label))
        dr.text((x + 6, y + 4), n, fill=(230, 230, 235))
    return out


def tool_render_asset(recipe: str, size: int | None = None, base_dir: str | None = None,
                      no_cache: bool = False) -> list:
    from mcp.types import TextContent

    size = _size_or_none(size)
    path, _ = asset_file(recipe, base_dir)
    (doc, warns, lines, grid), waited = locked(_fix_tool_error, path, _render, path, size, no_cache)
    img, info = image_content(grid)
    ds = _diags(warns, path)
    text = "\n".join(lines)
    if ds:
        text += "\n" + format_text(ds)
    body = answer(True, ds, path, recipe_path=path, queued_ms=round(waited, 1), image=info, **doc)
    return [TextContent(type="text", text=text + "\n\n" + body), img]


@pipeline_errors
def _export(path: str, out: Path, kw: dict):
    from patina.core.evaluator import EvaluationError
    from patina.export.asset import export_asset

    try:
        from patina.mesh.cli_mesh import compile_any

        r = compile_any(path)
        if r.model is not None:
            return _export_model(path, r, out, kw)
        return export_asset(path, out, worker=worker(), **kw)
    except EvaluationError as e:
        raise ToolError([Diagnostic(d["code"], d["message"], d.get("hint"), path) for d in e.diagnostics]) from None


def _export_model(path: str, r, out: Path, kw: dict):
    from patina.export import ExportError
    from patina.model.export import export_model

    if kw["subsets"] or kw["fallback_preset"]:
        raise ToolError([Diagnostic("E603", "subsets and interim_preset are for meshes; a model has a mesh and a material for each of its textures")])
    try:
        return export_model(_model(r, kw["use_cache"], textures=True), r.ir, kw["name"] or Path(path).stem, out, size=kw["size"], source=Path(path).name, format=kw["format"],
                            profile=kw["profile"], replaces=kw["replaces"], lods=kw["lods"])
    except ExportError as e:
        raise ToolError([e.diagnostic]) from None


def tool_export_asset(recipe: str, out_dir: str, format: str | None = None, profile: str | None = None,
                      replaces: str | None = None, size: int | None = None, subsets: str | None = None,
                      double_sided: bool | None = None, interim_preset: str | None = None,
                      name: str | None = None, base_dir: str | None = None, no_cache: bool = False, lods: int = 0) -> str:
    if not out_dir or not str(out_dir).strip():
        raise ToolError([Diagnostic("E601", "no out_dir given", "pass a folder for the exported files")])
    size = _size_or_none(size)
    path, was_text = asset_file(recipe, base_dir)
    out = Path(out_dir).expanduser()
    if not out.is_absolute():
        out = Path.cwd() / out
    out = out.resolve()
    if profile in ("png", "remix", "remix-png"):
        raise ToolError([Diagnostic("E603", f"profile {profile} is for tiling materials",
                                    "asset profiles: remix:fallout4, remix:metres")])
    if interim_preset:
        interim_preset = str(Path(interim_preset).expanduser().resolve())
    kw = dict(size=size, format=format, profile=profile, replaces=replaces, double_sided=double_sided,
              subsets=subsets, use_cache=not no_cache, fallback_preset=interim_preset,
              name=name or ("asset" if was_text else None), lods=int(lods or 0))
    r, waited = locked(_fix_tool_error, path, _export, path, out, kw)
    ds = _diags(r.warnings, path)
    s = r.settings
    files = [{"path": str(f.path), "bytes": f.bytes, "kind": f.kind, "channel": f.channel} for f in r.files]
    summary = (f"wrote {len(r.files)} files to {out} ({sum(f.bytes for f in r.files) / 1e6:.2f} MB): "
               f"{s.get('name')}, {s.get('triangles')} triangles, {s.get('size')} px {'textures' if s.get('kind') == 'model' else 'atlas'}, {s.get('profile')}, "
               f"replaces mesh_{s.get('mesh_hash')}{' (placeholder)' if s.get('placeholder_hash') else ''}")
    return answer(True, ds, path, recipe_path=path, out_dir=str(out), summary=summary, files=files,
                  settings=s, timings_ms={k: round(v, 1) for k, v in r.timings.items()},
                  queued_ms=round(waited, 1))


def tool_list_ops(group: str | None = None, as_json: bool = False) -> str:
    from patina.lang import asset_ops as O

    if group and group not in O.GROUPS:
        raise ToolError([Diagnostic("E205", f"unknown group {group!r}", "groups: " + ", ".join(O.GROUPS))])
    if as_json:
        return json.dumps(O.listing(group or None), indent=2, ensure_ascii=False)
    return O.listing_text(group or None)


# --------------------------------------------------------------------------- registration

ASSET_HELP = ("the .asset recipe text itself, or a path to a .asset file (or an asset IR .json); text is saved "
              "under the server's out folder")
BASE_HELP = ("with recipe text: the folder relative paths in it (triplanar tiles, capture files) start from; "
             "default the server's recipes folder, so use this or absolute paths")


def register(mcp, ro, writes) -> None:
    """Add the asset tools to a FastMCP server (called by ``patina.mcp_server.build_server``)."""
    from patina.mcp_server import in_worker, safe

    @mcp.tool(annotations=ro, structured_output=False)
    async def list_ops(group: Annotated[str | None, Field(description=(
            "only one group: part, combiner, profile, part method, mesh, model, mesh method, map, texture"))] = None,
                       as_json: Annotated[bool, Field(description="JSON instead of text")] = False) -> str:
        """The asset language: every part, profile, combiner, method, mesh map and the 3D noise / triplanar
        functions, with signatures, units and one line each. Texture nodes: list_nodes."""
        return await in_worker(safe(tool_list_ops), group, as_json)

    @mcp.tool(annotations=writes, structured_output=False)
    async def check_asset(recipe: Annotated[str, Field(description=ASSET_HELP)],
                          base_dir: Annotated[str | None, Field(description=BASE_HELP)] = None) -> str:
        """Validate an asset recipe without Blender: every error with code, span and hint. JSON: ok, parts,
        materials, bake, atlas, mesh_builds (the mesh half is fine even if the texture half is not)."""
        return await in_worker(safe(tool_check_asset), recipe, base_dir)

    @mcp.tool(annotations=writes, structured_output=False)
    async def build_mesh(recipe: Annotated[str, Field(description=ASSET_HELP)],
                         base_dir: Annotated[str | None, Field(description=BASE_HELP)] = None,
                         no_cache: Annotated[bool, Field(description="rebuild even if cached")] = False,
                         save_npz: Annotated[bool, Field(description="also write the frozen mesh as .npz")]
                         = False) -> str:
        """Build the mesh in Blender and pack its UV atlas: triangles, parts, materials, bounds (metres),
        manifold, sharp edges, thin triangles, hidden surface, repeated pieces, UV utilisation, texel density and
        overlap, and warnings."""
        return await in_worker(safe(tool_build_mesh), recipe, base_dir, no_cache, save_npz)

    @mcp.tool(annotations=writes, structured_output=False)
    async def asset_sheet(recipe: Annotated[str, Field(description=ASSET_HELP)],
                          mode: Annotated[str | None, Field(description=(
                              "geometry: clay (default; a model: material), wire, normals, uv_checker, parts, uv_layout, ghost, "
                              "textured (a bake or image on the mesh), all (one view per mode); material: "
                              "material (the atlas material, lit), material_normals. A model has clay and material"))] = None,
                          texture: Annotated[str | None, Field(description=(
                              "mode='textured': ao (default), edge_convex, edge_concave, or a PNG path"))] = None,
                          figure: Annotated[bool, Field(description="stand a 1.8 m figure beside it for scale")]
                          = False,
                          size: Annotated[int | None, Field(description=(
                              "bake / material size, power of two 64 to 4096; default the atlas resolution; "
                              "512 or 1024 is faster while editing"))] = None,
                          width: Annotated[int, Field(description="sheet width in pixels, 512 to 4096")] = 1536,
                          base_dir: Annotated[str | None, Field(description=BASE_HELP)] = None,
                          no_cache: Annotated[bool, Field(description="rebuild and rebake")] = False,
                          focus: Annotated[str | list[float] | None, Field(description=(
                              "close-up: a part name (with all its .array/.radial copies), or a box "
                              "[x0, y0, z0, x1, y1, z1] in metres (cut open there, cut faces flat grey); only "
                              "those triangles are drawn, framed to fill every view"))] = None,
                          against: Annotated[str | None, Field(description=(
                              "A/B: the earlier recipe (text or a .asset path, not its PNG); the sheet shows "
                              "A, B and what changed side by side for four views, same mode, size and focus"))]
                          = None):
        """The 3D contact sheet of the asset (several views and a readout) as an image. The full PNG is
        also written to disk; its path is in the answer. focus= gives a close-up of one part or region;
        against= the previous recipe gives an A/B sheet."""
        return await in_worker(safe(tool_asset_sheet), recipe, mode, texture, figure, size, width, base_dir,
                               no_cache, focus, against)

    @mcp.tool(annotations=writes, structured_output=False)
    async def render_asset(recipe: Annotated[str, Field(description=ASSET_HELP)],
                           size: Annotated[int | None, Field(description=(
                               "atlas size, power of two 64 to 4096; default the atlas resolution"))] = None,
                           base_dir: Annotated[str | None, Field(description=BASE_HELP)] = None,
                           no_cache: Annotated[bool, Field(description="rebuild and rebake")] = False):
        """Render every channel of the asset's atlas material (albedo, normal, roughness, metallic, height,
        ao) to PNG, with the layer summary and the seam check (about 1 = seamless). Returns one image of
        all channels; each channel's PNG path is in the answer."""
        return await in_worker(safe(tool_render_asset), recipe, size, base_dir, no_cache)

    @mcp.tool(annotations=writes, structured_output=False)
    async def export_asset(recipe: Annotated[str, Field(description=ASSET_HELP)],
                           out_dir: Annotated[str, Field(description="folder for the files (created if missing)")],
                           format: Annotated[str | None, Field(description=(
                               "usda (Remix mod), glb, or usda+glb; default the recipe's export(...), else "
                               "both"))] = None,
                           profile: Annotated[str | None, Field(description=(
                               "remix:fallout4 (default, 70 units per metre, Z up) or remix:metres"))] = None,
                           replaces: Annotated[str | None, Field(description=(
                               "the captured mesh to replace, mesh_<16 hex digits>; default the recipe's"))]
                           = None,
                           size: Annotated[int | None, Field(description=(
                               "atlas texture size, power of two 64 to 4096; default the atlas resolution"))]
                           = None,
                           subsets: Annotated[str | None, Field(description="none, parts or materials")] = None,
                           double_sided: Annotated[bool | None, Field(description="author doubleSided = 1")]
                           = None,
                           interim_preset: Annotated[str | None, Field(description=(
                               "a tiling .pat laid on the atlas instead of the asset's material (W615)"))] = None,
                           name: Annotated[str | None, Field(description=(
                               "asset name for prims and files; default the recipe file's name ('asset' for "
                               "recipe text)"))] = None,
                           base_dir: Annotated[str | None, Field(description=BASE_HELP)] = None,
                           no_cache: Annotated[bool, Field(description="rebuild and rebake")] = False,
                           lods: Annotated[int, Field(description=(
                               "1 to 4: so many lighter GLBs beside the full one (levels of detail); 0 = none"))] = 0) -> str:
        """Export the finished asset: the Remix mod (mod.usda, asset.usda, material.usda, DDS) and/or a GLB.
        JSON: the file list with sizes, the settings used, timings and export warnings."""
        return await in_worker(safe(tool_export_asset), recipe, out_dir, format, profile, replaces, size,
                               subsets, double_sided, interim_preset, name, base_dir, no_cache, lods)


__all__ = ["register", "asset_file", "tool_check_asset", "tool_build_mesh", "tool_asset_sheet",
           "tool_render_asset", "tool_export_asset", "tool_list_ops", "RENDER_LOCK"]
