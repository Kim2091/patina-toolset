"""Asset export: an ``.asset`` recipe -> a Remix mod (mesh replacement) and a GLB (docs/asset-export.md).

    from patina.export.asset import export_asset
    r = export_asset("tests/recipes_assets/ammo_crate.asset", "/abs/out/ammo_crate")
    r.files, r.warnings, r.settings

Pipeline: compile -> build, pack, align, raster and bakes (``patina.mesh.pipeline``) -> the atlas material
(``patina.tex.atlas.evaluate_asset``; gutter filled, DirectX normal) -> mips, DDS and PNG (the same code as
``patina export``) -> ``material.usda``, ``asset.usda``, ``mod.usda`` (``patina.usd``) -> ``<name>.glb``.

Files (all in ``out_dir``)::

    mod.usda                 /RootNode/meshes/mesh_<HASH> (preserveOriginalDrawCall = 0) /replacement -> asset
    asset.usda               /<name>: Looks (references material.usda) and the mesh, points in profile units
    material.usda            /Looks/mat_<name>: AperturePBR_Opacity, DDS textures
    textures/<name>_*.dds    albedo (BC7 sRGB), normal (BC5 octahedral), roughness, metallic (BC4)
    png/<name>_*.png         the same maps as PNG, plus ao
    <name>.glb               geometry, base colour, roughness/metallic (+ AO), normal map in glTF's own frame
    <name>_lod1.glb ...      with lods=: lighter ones, which use pictures in png/
    export.json
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic, write_error_hint
from patina.export import ExportError, ExportedFile, _warn, _write_text, write_maps
from patina.export import usd as U
from patina.usd import mesh as M
from patina.usd.profiles import PROFILES, get_profile

FORMATS = ("usda", "glb", "usda+glb")
SUBSETS = ("none", "parts", "materials")
DEFAULTS = {"format": "usda+glb", "profile": "remix:fallout4", "replaces": None, "textures": "dds",
            "double_sided": False, "subsets": "none", "displacement": False}
PLACEHOLDER_PREFIX = "patina-mesh|"


@dataclass
class AssetExportResult:
    files: list[ExportedFile]
    warnings: list[dict] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)
    settings: dict = field(default_factory=dict)
    material: dict | None = None
    state: object = None                  # patina.mesh.pipeline.AssetState


def placeholder_hash(name: str) -> str:
    return U.fnv1a64_key(PLACEHOLDER_PREFIX + name)


def resolve_settings(ir: dict, **override) -> dict:
    """The recipe's ``export(...)`` record, then explicit arguments (not None) over it. Raises ExportError E603."""
    s = dict(DEFAULTS)
    s.update({k: v for k, v in (ir.get("export") or {}).items() if k in DEFAULTS})
    s.update({k: v for k, v in override.items() if v is not None and k in DEFAULTS})
    if s["format"] not in FORMATS:
        raise ExportError("E603", f"unknown asset format {s['format']!r}", "formats: " + ", ".join(FORMATS),
                          {"param": "format"})
    if s["profile"] not in PROFILES:
        raise ExportError("E603", f"unknown asset profile {s['profile']!r}", "profiles: " + ", ".join(PROFILES),
                          {"param": "profile"})
    if s["textures"] != "dds":
        raise ExportError("E603", f"textures={s['textures']!r}: the Remix runtime loads only DDS textures",
                          "use textures=\"dds\"; PNG copies are written to png/ anyway", {"param": "textures"})
    if s["subsets"] not in SUBSETS:
        raise ExportError("E603", f"unknown subsets {s['subsets']!r}", "subsets: " + ", ".join(SUBSETS),
                          {"param": "subsets"})
    if s["replaces"] is not None:
        try:
            s["replaces"] = M.mesh_hash(s["replaces"])
        except ValueError:
            raise ExportError("E603", f"replaces={s['replaces']!r} is not a mesh hash",
                              "mesh_ and 16 hex digits, as in the capture: mesh_683E86E4F49FBCCE",
                              {"param": "replaces"}) from None
    return s


def no_library(what: str) -> dict:
    return _warn("W617", f"{what}. That needs meshoptimizer", "bash scripts/fetch_toolchain.sh meshoptimizer, then export again")


def check_lods(lods: int, format: str) -> None:
    from patina.export.scene import MOST_LEVELS

    if not 0 <= lods <= MOST_LEVELS:
        raise ExportError("E603", f"lods={lods}: from 1 to {MOST_LEVELS} levels", None, {"param": "lods"})
    if lods and "glb" not in format:
        raise ExportError("E603", "levels of detail are GLB files, and no GLB is asked for", "add --format usda+glb, or leave --lods out", {"param": "lods"})


def write_levels(out: Path, name: str, groups: list, lods: int, write, files: list, warnings: list) -> list[dict]:
    """NAME_lod1.glb and so on for a scene (patina.export.scene). write(path, level, extras) -> bytes. Returns what export.json says of each."""
    from patina.export import scene as S
    from patina.mesh import lean

    if not lean.ready():
        warnings.append(no_library("no levels of detail were written"))
        return []
    said = []
    for i, x in enumerate(S.levels(groups, lods), 1):
        p = out / f"{name}_lod{i}.glb"
        said.append({"level": i, "file": p.name, **x.about()})
        files.append(ExportedFile(p, write(p, x, {"lod": said[-1]}), "glb", None))
    if len(said) < lods:
        warnings.append(_warn("W618", f"{len(said)} of {lods} levels of detail written: a further one would have nearly as many triangles as the one before",
                              "its parts are plain or thin already; a game can fade it out or draw a picture of it further away", {"written": len(said), "asked": lods}))
    return said


def lod_lines(settings: dict) -> list[str]:
    """The levels in words, for the end of `patina export`."""
    n = max(settings["triangles"], 1)
    return [f"  level {x['level']}: {x['triangles']:,} triangles ({x['triangles'] / n:.0%}), off by about {x['error_m'] * 1000:.3g} mm: "
            f"from {x['from_m']:g} m away, or when the thing is smaller than {x['below_pixels']:,} pixels on the screen" for x in settings.get("lods", [])]


def _fallback_material(state, size: int, preset: str, device):
    """Interim atlas material (before atlas texturing exists, or for tests): a tiling preset evaluated at
    ``size`` and laid on the atlas as one image, albedo darkened by the AO bake. Not world-aligned (seams at UV
    cuts); W615 says so."""
    from patina.cli import load
    from patina.core.evaluator import get_evaluator

    doc, _h, _w = load(str(preset), require_material=True)
    ev, _dw = get_evaluator(device)
    res = ev.evaluate(doc, size=(size, size))
    F = {k: np.array(v, copy=True) for k, v in res.fields.items()}
    if state.ao is not None:
        ao = np.clip(np.asarray(state.ao.ao, np.float32), 0.0, 1.0)
        cov = np.asarray(state.maps["coverage"], np.float32) > 0.5
        ao = np.where(cov, ao, 1.0)
        F["albedo"][..., :3] *= ao[..., None]
        F["ao"] = ao
    mat = dict(res.material or {})
    mat["wrap"] = False
    mat["interim_preset"] = str(preset)
    warn = _warn("W615", f"interim material: the tiling preset {Path(preset).name} is laid on the atlas as one "
                         "image (not world-aligned, seams at UV cuts)",
                 "give the asset its own material(...) once atlas texturing is available")
    return F, mat, [warn], res.adapter


def _subsets(mesh, mode: str, mat_path: str) -> list[M.Subset]:
    if mode == "none":
        return []
    ids, names = ((mesh.tri_part, mesh.parts) if mode == "parts" else (mesh.tri_material, mesh.materials))
    out = []
    for i, n in enumerate(names):
        f = np.nonzero(np.asarray(ids) == i)[0]
        if len(f):
            out.append(M.Subset(f"{'part' if mode == 'parts' else 'material'}_{n}", f, mat_path))
    return out


def write_asset_files(device, out: Path, name: str, mesh, F: dict, mat: dict, size: int, st: dict, prof,
                      source: str = "", owner=None, lods: int = 0):
    """Textures, USD and GLB of an atlas material ``F`` on the packed frozen ``mesh`` (metres, patina frame).
    ``st`` are resolved settings (``resolve_settings``), ``prof`` a ``patina.usd.profiles.Profile``.
    ``owner``: the raster's triangle_id at ``size``, if it is there already. ``lods``: so many lighter GLBs.
    What was written of them comes as ``st["lods"]``.
    Returns (files, warnings, MapsOut, placeholder hash or None, timings)."""
    warnings: list[dict] = []
    timings: dict[str, float] = {}
    mo = write_maps(device, F, mat, size, out, name, "remix", "octa", height=st["displacement"])
    warnings += mo.warnings
    files = list(mo.files)
    timings["mips_ms"], timings["files_ms"] = mo.mips_ms, mo.files_ms
    if "ao" in F:      # AperturePBR_Opacity has no AO input; a PNG copy for other tools and the GLB
        ao8 = np.floor(np.clip(np.asarray(F["ao"], np.float64), 0, 1) * 255 + 0.5).astype(np.uint8)
        from patina.export.png import write_png

        p = out / "png" / f"{name}_ao.png"
        files.append(ExportedFile(p, write_png(p, ao8, srgb=False), "png", "ao"))

    # ---- USD
    t0 = time.perf_counter()
    comment = f"patina asset export of {name} ({prof.name}, {size} px atlas)"
    mat_prim = U.material_prim(name)
    mat_path = f"/{name}/Looks/{mat_prim}"
    textures = {f.channel: f"./textures/{f.path.name}" for f in files if f.kind == "dds"}
    rm = U.RemixMaterial(name, textures, U.ENCODING["octa"], mo.displace_in, mo.emissive_intensity, comment)
    md = M.MeshData(name=f"{name}_mesh", points=prof.points(mesh.position), normals=prof.vectors(mesh.normal),
                    st=np.asarray(mesh.uv, np.float64), triangles=np.asarray(mesh.triangles, np.int64),
                    material=mat_path, subsets=_subsets(mesh, st["subsets"], mat_path),
                    double_sided=bool(st["double_sided"]), orientation=prof.orientation)
    placeholder = None
    if "usda" in st["format"]:
        files.append(_write_text(out / "material.usda", U.material_usda(rm), "usda"))
        files.append(_write_text(out / "asset.usda", M.asset_usda(name, [md], stage_metadata=prof.stage_metadata(),
                                                                  material_file="material.usda", comment=comment),
                                 "usda"))
        h = st["replaces"]
        if h is None:
            h = placeholder = placeholder_hash(name)
            warnings.append(_warn("W614", f"no mesh hash to replace: mod.usda uses mesh_{h}, which matches no game "
                                          "mesh",
                                  "add export(replaces=\"mesh_<16 hex>\") or --replaces with the captured mesh's hash",
                                  {"placeholder": h}))
        files.append(_write_text(out / "mod.usda", M.mod_usda(h, "asset.usda", name,
                                                               stage_metadata=prof.stage_metadata(),
                                                               comment=comment), "usda"))
    timings["usd_ms"] = (time.perf_counter() - t0) * 1e3

    # ---- GLB
    if "glb" in st["format"]:
        from patina.export import frames
        from patina.export import glb as G
        from patina.export import scene as S
        from patina.mesh import lean
        from patina.mesh.raster import rasterize

        t0 = time.perf_counter()
        alb = mo.packed["albedo"].levels[0]
        alb = alb if mo.use_alpha else np.ascontiguousarray(alb[..., :3])
        orm = np.zeros((size, size, 3), np.uint8)
        orm[..., 0] = (np.floor(np.clip(np.asarray(F["ao"], np.float64), 0, 1) * 255 + 0.5).astype(np.uint8)
                       if "ao" in F else 255)
        orm[..., 1] = mo.packed["roughness"].levels[0]
        orm[..., 2] = mo.packed["metallic"].levels[0]
        pics = {"albedo": G.png_bytes(alb), "orm": G.png_bytes(orm)}
        P, N, UV, T, tangents = mesh.position, mesh.normal, mesh.uv, mesh.triangles, None
        if lean.ready():
            old, T, tangents = frames.corners(P, N, UV, T)
            P, N, UV = P[old], N[old], UV[old]
            if owner is None:
                owner = rasterize(mesh, size, device)["triangle_id"]
            pics["normal"] = G.png_bytes(frames.eight(frames.to_mikk(np.asarray(F["normal"]), owner, P, N, UV, T, tangents)))
        else:
            warnings.append(no_library("the GLB has no normal map: it was made for Remix and has to be turned over for other programs"))

        def write(path, prim, pics, extras):
            return G.write_glb(path, name, prim.P, prim.N, prim.UV, prim.T, base_color_png=pics["albedo"], metallic_roughness_png=pics["orm"],
                               occlusion_png=pics["orm"] if "ao" in F else None, normal_png=pics.get("normal"), tangents=prim.G,
                               extras={"source": source, **extras})

        p, full = out / f"{name}.glb", S.Prim(0, P, N, UV, np.asarray(T, np.int64), tangents)
        files.append(ExportedFile(p, write(p, full, pics, {}), "glb", None))
        if lods:
            beside = {"albedo": f"png/{name}_albedo.png", "orm": f"png/{name}_orm.png", "normal": f"png/{name}_normal_gltf.png"}
            for k in ("orm", "normal"):
                if k in pics:
                    files.append(ExportedFile(out / beside[k], (out / beside[k]).write_bytes(pics[k]), "png", k))
            st["lods"] = write_levels(out, name, [S.Group(name, [full])], lods, lambda p, l, x: write(p, l.groups[0].prims[0], beside, x), files, warnings)
        timings["glb_ms"] = (time.perf_counter() - t0) * 1e3

    return files, warnings, mo, placeholder, timings


def export_asset(recipe, out_dir, *, size: int | None = None, format: str | None = None,
                 profile: str | None = None, replaces: str | None = None, double_sided: bool | None = None,
                 subsets: str | None = None, device=None, worker=None, use_cache: bool = True,
                 material_fn=None, fallback_preset: str | None = None, name: str | None = None,
                 allow_blender_version: bool = False, lods: int = 0) -> AssetExportResult:
    """Export an asset recipe (path) to ``out_dir``. ``material_fn(state, size) -> (fields, material record,
    warnings, adapter)`` replaces the atlas evaluation (tests); ``fallback_preset`` (a ``.pat``) is used when
    the build has no atlas texturing. ``lods``: 1 to 4 lighter GLBs beside the full one. Raises ExportError (E6xx), PipelineError (recipe/mesh errors) and
    EvaluationError (render errors)."""
    from patina.core.evaluator import get_evaluator
    from patina.mesh import pipeline as PL
    from patina.mesh.cli_mesh import compile_any

    t_start = time.perf_counter()
    path = Path(recipe)
    r = compile_any(str(path))
    if r.ir is None:
        raise PL.PipelineError([d for d in r.diagnostics if d.is_error] or r.diagnostics)
    st = resolve_settings(r.ir, format=format, profile=profile, replaces=replaces, double_sided=double_sided,
                          subsets=subsets)
    check_lods(lods, st["format"])
    prof = get_profile(st["profile"])
    if st["displacement"]:
        # Atlases export normal maps only. Remix's displace_in is a depth in UV units (parallax marches
        # through UV space), so an atlas needs metres -> UV through its texel density; not written yet.
        raise ExportError("E609", "displacement=True is not available for asset (atlas) exports yet",
                          "leave displacement out: the normal map carries the relief",
                          {"param": "displacement"})
    name = M.prim_name(name or path.stem)
    out = Path(out_dir).resolve()
    try:
        out.mkdir(parents=True, exist_ok=True)
        probe = out / ".patina-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise ExportError("E601", f"cannot write to {out}: {e.strerror or e}",
                          write_error_hint(out, e, "choose another output folder"), {"path": str(out)}) from None

    timings: dict[str, float] = {}
    warnings: list[dict] = []
    bakes = tuple(b for b in (r.ir.get("mesh") or {}).get("bake", []) if b in PL.BAKE_MAPS)
    t0 = time.perf_counter()
    state = PL.prepare(r, size=size, bakes=bakes, worker=worker, use_cache=use_cache,
                       allow_blender_version=allow_blender_version)
    timings["prepare_ms"] = (time.perf_counter() - t0) * 1e3
    warnings += [d.to_json() for d in state.warnings]
    size = state.size
    if size & (size - 1) or not 16 <= size <= 8192:
        raise ExportError("E603", f"size {size} is not a power of two from 16 to 8192", None, {"param": "size"})

    # ---- the atlas material
    t0 = time.perf_counter()
    if material_fn is not None:
        F, mat, mw, adapter = material_fn(state, size)
    else:
        try:
            from patina.tex.atlas import evaluate_asset
        except ImportError:
            evaluate_asset = None
        if evaluate_asset is not None and fallback_preset is None:
            res = evaluate_asset(state, size, device=device)
            F, mat, mw, adapter = res.fields, dict(res.material or {}), list(res.warnings), res.adapter
        elif fallback_preset is not None:
            F, mat, mw, adapter = _fallback_material(state, size, fallback_preset, device)
        else:
            raise ExportError("E609", "atlas texturing (patina.tex.atlas) is not in this build",
                              "update patina, or pass a tiling preset as the interim material "
                              "(--interim-preset presets/olive_painted_steel.pat)")
    warnings += [d.to_json() if isinstance(d, Diagnostic) else d for d in mw]
    timings["material_ms"] = (time.perf_counter() - t0) * 1e3

    ev, dev_warns = get_evaluator(device)
    warnings += list(dev_warns)
    files, w2, mo, placeholder, t2 = write_asset_files(ev.device, out, name, state.mesh, F, mat, size, st, prof,
                                                       source=path.name, owner=state.maps["triangle_id"], lods=lods)
    warnings += w2
    timings.update(t2)
    mesh = state.mesh
    mat_prim = U.material_prim(name)
    settings = dict(st, size=size, name=name, material_prim=mat_prim, mesh_hash=st["replaces"] or placeholder,
                    placeholder_hash=placeholder, units_per_metre=prof.units_per_metre, up_axis=prof.up_axis,
                    octa_normal_y=mo.octa_y, displace_in=mo.displace_in, adapter=adapter,
                    triangles=mesh.n_triangles, vertices=mesh.n_vertices,
                    align_offset=[round(float(x), 6) for x in state.offset])
    timings["total_ms"] = (time.perf_counter() - t_start) * 1e3
    timings = {k: round(v, 2) for k, v in timings.items()}
    manifest = {"patina_asset_export": 1, "settings": settings, "timings": timings, "warnings": warnings,
                "material": mat, "mesh": state.report(),
                "files": [{"path": str(f.path.relative_to(out)), "bytes": f.bytes, "kind": f.kind,
                           "channel": f.channel} for f in files]}
    files.append(_write_text(out / "export.json", json.dumps(manifest, indent=2, default=str) + "\n", "json"))
    return AssetExportResult(files, warnings, timings, settings, mat, state)


__all__ = ["check_lods", "export_asset", "lod_lines", "no_library", "write_levels", "write_asset_files", "AssetExportResult", "resolve_settings", "placeholder_hash", "FORMATS", "SUBSETS"]
