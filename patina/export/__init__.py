"""Material export: PNG, DDS (GPU mips + bc7enc_rdo) and Remix USD (docs/export.md).

Library entry points (the CLI ``patina export`` and the MCP server call these):

    export_material(recipe, out_dir, size=2048, profile="png", key=None, normal=None, *,
                    device=None, clamp_displace=False, normal16=False) -> list[ExportedFile]
    export_material_full(...same...) -> ExportResult   # files, warnings, timings, material record

``recipe`` is a path to a ``.pat`` / IR ``.json`` file, or the recipe text itself. Recipe errors
raise ``patina.cli.RecipeErrors`` (compile) or ``patina.core.evaluator.EvaluationError``
(render); bad export arguments and file problems raise ``ExportError`` (E6xx).
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic, write_error_hint
from patina.export import dds as D
from patina.export import usd as U
from patina.export.mips import (PACK_OCTA, PACK_SRGB, PACK_TANGENT, MapSpec, MipTimings,
                                build_mips)
from patina.export.png import write_png

log = logging.getLogger("patina.export")

PROFILES = ("png", "remix", "remix-png", "sbs", "package")
NORMALS = ("dx", "gl", "octa")
DEFAULT_NORMAL = {"png": "gl", "remix": "octa", "remix-png": "octa", "sbs": "gl", "package": "octa"}
MIN_SIZE, MAX_SIZE = 16, 8192

# ---------------------------------------------------------------------------------------------
# The ONE switch for the octahedral normal's Y direction. The evaluator's normal is DirectX style
# (+y down the image, internals 10.3). "down" writes it as it is, which is what the code reading of
# the runtime's octahedral path expects (internals 9 `normal_y`): Remix's genTangSpace uses the
# bitangent dP/dv as tangent-space +Y, and v runs down the image on the game meshes a replacement
# material lands on (docs/export.md). PATINA_OCTA_Y=up|down overrides it for one run.
OCTA_NORMAL_Y = "down"
# ---------------------------------------------------------------------------------------------

EMISSIVE_EPS = 1e-4
OPACITY_EPS = 1e-3

# Remix-ingest texture types (RTX Remix Toolkit names) for the remix-png profile
TOOLKIT_TYPES = {"albedo": "DIFFUSE", "roughness": "ROUGHNESS", "metallic": "METALLIC",
                 "height": "HEIGHT", "emissive": "EMISSIVE",
                 "normal": {"octa": "NORMAL_OTH", "gl": "NORMAL_OGL", "dx": "NORMAL_DX"}}


class ExportError(Exception):
    """A bad export argument or a file problem (E6xx)."""

    def __init__(self, code: str, message: str, hint: str | None = None, data: dict | None = None):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.hint, self.data = code, message, hint, dict(data or {})

    @property
    def diagnostic(self) -> Diagnostic:
        return Diagnostic(self.code, self.message, self.hint, data=self.data or None)


@dataclass(frozen=True)
class ExportedFile:
    path: Path                  # absolute
    bytes: int
    kind: str                   # "png" | "dds" | "usda" | "json"
    channel: str | None = None


@dataclass
class ExportResult:
    files: list[ExportedFile]
    warnings: list[dict] = field(default_factory=list)       # internals 8.2 dicts
    timings: dict[str, float] = field(default_factory=dict)  # milliseconds
    material: dict | None = None                            # EvalResult.material
    settings: dict = field(default_factory=dict)            # profile, size, normal, key, displace_in...


def default_supersample(size: int) -> int:
    """Exports are rendered at twice their size and shrunk, up to 4096. At 8192 twice the size does not fit a graphics card."""
    return 2 if size <= 4096 else 1


def octa_normal_y() -> str:
    v = os.environ.get("PATINA_OCTA_Y", "").strip().lower()
    return v if v in ("up", "down") else OCTA_NORMAL_Y


def _jobs() -> int:
    v = os.environ.get("PATINA_EXPORT_JOBS", "")
    if v.isdigit() and int(v) > 0:
        return int(v)
    return max(1, min(12, os.cpu_count() or 4))


def _warn(code: str, message: str, hint: str | None = None, data: dict | None = None) -> dict:
    d = {"code": code, "severity": "warning", "message": message}
    if hint:
        d["hint"] = hint
    if data:
        d["data"] = data
    return d


# --------------------------------------------------------------------------- arguments and loading


def check_args(size, profile, key, normal) -> tuple[int, str, str | None, str]:
    if isinstance(size, bool) or not isinstance(size, int) or size < MIN_SIZE or size > MAX_SIZE \
            or size & (size - 1):
        raise ExportError("E603", f"size {size!r} is not a power of two from {MIN_SIZE} to {MAX_SIZE}",
                          "use 512, 1024, 2048 or 4096", {"param": "size", "value": repr(size)})
    if profile not in PROFILES:
        raise ExportError("E603", f"unknown profile {profile!r}", "profiles: " + ", ".join(PROFILES),
                          {"param": "profile", "value": repr(profile)})
    if normal is None:
        normal = DEFAULT_NORMAL[profile]
    if normal not in NORMALS:
        raise ExportError("E603", f"unknown normal convention {normal!r}",
                          "dx (+y down), gl (+y up) or octa (Remix octahedral)",
                          {"param": "normal", "value": repr(normal)})
    if key is not None:
        k = str(key).strip()
        if k.lower().startswith("mat_"):
            k = k[4:]
        if not re.fullmatch(r"[0-9A-Fa-f]{16}", k):
            raise ExportError("E603", f"key {key!r} is not 16 hex digits",
                              "the Remix menu logs material keys as mat_<16 hex digits>; pass the digits",
                              {"param": "key", "value": repr(key)})
        key = k.upper()
    return size, profile, key, normal


def _load(recipe) -> tuple[dict, str, list, str]:
    """-> (IR doc, ir hash, compile warnings, display name). Raises RecipeErrors."""
    from patina.cli import RecipeErrors, load
    from patina.lang import compile_recipe

    if isinstance(recipe, os.PathLike) or (isinstance(recipe, str) and "\n" not in recipe
                                            and (recipe.endswith((".pat", ".json")) or Path(recipe).is_file())):
        p = Path(recipe)
        doc, h, warns = load(str(p), require_material=True)
        if not any(k in doc.get("outputs", {}) for k in ("albedo", "height", "normal")):
            raise RecipeErrors([Diagnostic("E209", f"{p.name}: the document has no material(...)",
                                           "export writes a material; add material(base=..., layers=[...])",
                                           str(p))], h)
        return doc, h, warns, p.stem
    res = compile_recipe(str(recipe), "<recipe>", require_material=True)
    if not res.ok:
        raise RecipeErrors(res.diagnostics)
    return res.ir, res.ir_hash, res.diagnostics, "material"


# --------------------------------------------------------------------------- export


def export_material(recipe, out_dir, size: int = 2048, profile: str = "png", key: str | None = None,
                    normal: str | None = None, *, device=None, clamp_displace: bool = False,
                    normal16: bool = False, name: str | None = None, supersample: int | None = None) -> list[ExportedFile]:
    """Evaluate ``recipe`` at ``size`` and write its maps to ``out_dir``. See the module docstring."""
    return export_material_full(recipe, out_dir, size, profile, key, normal, device=device,
                                clamp_displace=clamp_displace, normal16=normal16, name=name, supersample=supersample).files


def export_material_full(recipe, out_dir, size: int = 2048, profile: str = "png", key: str | None = None,
                         normal: str | None = None, *, device=None, clamp_displace: bool = False,
                         normal16: bool = False, name: str | None = None, supersample: int | None = None) -> ExportResult:
    from patina.core.evaluator import get_evaluator

    t_start = time.perf_counter()
    size, profile, key, normal = check_args(size, profile, key, normal)
    supersample = default_supersample(size) if supersample is None else supersample
    doc, ir_hash, compile_warns, stem = _load(recipe)
    name = U.prim_name(name or stem)
    out = Path(out_dir).resolve()
    try:
        out.mkdir(parents=True, exist_ok=True)
        probe = out / ".patina-write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        raise ExportError("E601", f"cannot write to {out}: {e.strerror or e}",
                          write_error_hint(out, e, "choose another output folder"), {"path": str(out)}) from None

    ev, dev_warns = get_evaluator(device)
    t0 = time.perf_counter()
    res = ev.evaluate(doc, size=(size, size), supersample=supersample)
    t_eval = (time.perf_counter() - t0) * 1e3
    warnings = [d.to_json() if isinstance(d, Diagnostic) else d for d in compile_warns]
    warnings += list(dev_warns) + list(res.warnings)
    mat = res.material or {}

    mo = write_maps(ev.device, res.fields, mat, size, out, name, profile, normal, normal16=normal16,
                    clamp_displace=clamp_displace, png_dir=("maps" if profile in ("sbs", "package") else "png"))
    warnings += mo.warnings
    files = mo.files
    displace_in, emissive_intensity, use_alpha, octa_y = (mo.displace_in, mo.emissive_intensity, mo.use_alpha,
                                                          mo.octa_y)
    t_mips, t_files, mt, enc, bc7enc = mo.mips_ms, mo.files_ms, mo.mip_timings, mo.encoder, mo.bc7enc

    # ---- USD / ingest / Substance / preview.png
    comment = f"patina export of {name} ({profile}, {size} px, ir {ir_hash[:12]})"
    textures = {f.channel: f"./textures/{f.path.name}" for f in files if f.kind == "dds"}
    rm = U.RemixMaterial(name, textures, U.ENCODING[normal], displace_in, emissive_intensity, comment)
    placeholder = None
    if profile in ("remix", "package"):
        files.append(_write_text(out / "material.usda", U.material_usda(rm), "usda"))
        use_key = key
        if use_key is None:
            use_key = placeholder = U.fnv1a64_key(f"patina|{name}")
            warnings.append(_warn("W613", f"no key given: mod.usda replaces mat_{use_key}, which matches "
                                          "no game material",
                                  "export again with --key <16 hex digits> of the material to replace",
                                  {"placeholder": use_key}))
        files.append(_write_text(out / "mod.usda", U.mod_usda(rm, use_key), "usda"))
    elif profile == "remix-png":
        ingest = {"material": U.material_prim(name), "shader": "AperturePBR_Opacity",
                  "textures": {f.channel: {"file": f"textures/{f.path.name}",
                                           "type": (TOOLKIT_TYPES["normal"][normal] if f.channel == "normal"
                                                    else TOOLKIT_TYPES[f.channel])}
                               for f in files if f.kind == "png"},
                  "inputs": {"encoding": U.ENCODING[normal]}}
        if displace_in is not None:
            ingest["inputs"].update({"displace_in": displace_in, "displace_out": 0.0})
        if emissive_intensity is not None:
            ingest["inputs"].update({"enable_emission": True, "emissive_intensity": emissive_intensity})
        if key:
            ingest["replaces"] = f"mat_{key}"
        files.append(_write_text(out / "ingest.json", json.dumps(ingest, indent=2) + "\n", "json"))

    if profile in ("sbs", "package"):
        from patina.export import sbs as SBS

        sbs_maps = {f.channel: str(f.path.relative_to(out)) for f in files if f.kind == "png" and f.channel}
        sbs_xml = SBS.build_sbs_xml(name, sbs_maps, description=comment)
        sbs_file = _write_text(out / f"{name}.sbs", sbs_xml, "sbs")
        files.append(sbs_file)
        cooker = SBS.find_sbscooker()
        if cooker is not None:
            try:
                sbsar_path = SBS.cook_sbsar(sbs_file.path, out, name, cooker=cooker)
                files.append(ExportedFile(sbsar_path, sbsar_path.stat().st_size, "sbsar", None))
            except RuntimeError as e:
                warnings.append(_warn("W616", str(e), "check sbscooker installation"))
        else:
            warnings.append(_warn("W616", "sbscooker not found: wrote .sbs source package without .sbsar",
                                  "open the .sbs in Substance Designer, or install Adobe sbscooker to cook .sbsar"))

    if profile == "package":
        from patina.preview import gpu as PG
        from patina.preview import material as PM

        pm = PM.from_eval(doc, res, name=name)
        r = PG.renderer(ev.device)
        ts = r.upload(*PG.material_layers(pm))
        try:
            prev_px = min(512, max(128, size))
            panel = PG.Panel(0, 0, prev_px, ts, mode=PG.MODE_SPHERE, light=PG.KEY,
                             intensity=PG.KEY_INTENSITY, ambient=PG.AMBIENT_KEY,
                             depth=pm.depth, shadows=True, ss=2)
            prev_rgb = r.render(prev_px, prev_px, [panel]).image[..., :3]
        finally:
            PG.SheetRenderer.release(ts)
        prev_path, prev_bytes = _write_png(out / "preview.png", prev_rgb, True)
        files.append(ExportedFile(prev_path, prev_bytes, "png", "preview"))

    timings = {"evaluate_ms": round(t_eval, 2), "mips_ms": round(t_mips, 2),
               "evaluate_and_mips_ms": round(t_eval + t_mips, 2),
               "mips_upload_ms": round(mt.upload_ms, 2), "mips_compute_ms": round(mt.compute_ms, 2),
               "mips_readback_ms": round(mt.readback_ms, 2),
               "files_ms": round(t_files, 2),
               "bc7enc_jobs": enc.jobs if enc is not None else 0,
               "bc7enc_busy_ms": round(enc.busy_ms, 2) if enc is not None else 0.0,
               "png_busy_ms": round(_PNG_BUSY[0], 2), "total_ms": 0.0}
    settings = {"profile": profile, "size": size, "supersample": supersample, "normal": normal, "octa_normal_y": octa_y,
                "key": key, "placeholder_key": placeholder, "displace_in": displace_in,
                "displace_out": 0.0 if displace_in is not None else None,
                "emissive_intensity": emissive_intensity, "alpha": use_alpha,
                "encoder": str(bc7enc) if bc7enc else None, "ir_hash": ir_hash, "name": name,
                "adapter": res.adapter, "jobs": _jobs()}
    timings["total_ms"] = round((time.perf_counter() - t_start) * 1e3, 2)
    manifest = {"patina_export": 1, "settings": settings, "timings": timings, "warnings": warnings,
                "material": mat,
                "files": [{"path": str(f.path.relative_to(out)), "bytes": f.bytes, "kind": f.kind,
                           "channel": f.channel} for f in files]}
    files.append(_write_text(out / "export.json", json.dumps(manifest, indent=2, default=str) + "\n", "json"))
    for w in warnings:
        log.debug("%s %s", w.get("code"), w.get("message"))
    return ExportResult(files, warnings, timings, mat, settings)


@dataclass
class MapsOut:
    files: list
    packed: dict
    warnings: list
    displace_in: float | None
    emissive_intensity: float | None
    use_alpha: bool
    octa_y: str
    mips_ms: float
    files_ms: float
    mip_timings: object
    encoder: object
    bc7enc: object


def write_maps(device, F: dict, mat: dict, size: int, out: Path, name: str, profile: str, normal: str, *,
               normal16: bool = False, clamp_displace: bool = False, height: bool = True,
               png_dir: str = "png", tex_dir: str = "textures", more: dict | None = None) -> MapsOut:
    """Mips, DDS and PNG files of evaluated material fields ``F`` (internals 10.3 shapes). Shared by the
    tiling export and the asset export (``patina.export.asset``). ``height=False`` leaves the height map out
    (atlas exports write no displacement by default). ``more``: further maps by name, (h, w) from 0 to 1, linear."""
    warnings: list[dict] = []
    # ---- level-0 floats of every map (internals 10.3 shapes)
    albedo = np.ascontiguousarray(F["albedo"], np.float32).copy()
    opacity = np.asarray(F.get("opacity", np.ones((size, size), np.float32)), np.float32)
    use_alpha = float(opacity.min()) < 1.0 - OPACITY_EPS
    albedo[..., 3] = np.clip(opacity, 0.0, 1.0) if use_alpha else 1.0
    emissive = np.asarray(F["emissive"], np.float32)
    e_max = float(np.max(emissive[..., :3]))
    use_emissive = e_max > EMISSIVE_EPS
    remix_dds = profile in ("remix", "package")
    want_ao = profile not in ("remix", "remix-png")
    octa_y = octa_normal_y()
    flip = (normal == "gl") or (normal == "octa" and octa_y == "up")
    normal_pack = PACK_OCTA if normal == "octa" else PACK_TANGENT

    specs = [MapSpec("albedo", albedo, PACK_SRGB),
             MapSpec("normal", np.asarray(F["normal"], np.float32), normal_pack, normal=True, flip_y=flip),
             MapSpec("roughness", np.asarray(F["roughness"], np.float32)),
             MapSpec("metallic", np.asarray(F["metallic"], np.float32))]
    if height:
        specs.append(MapSpec("height", np.asarray(F["height"], np.float32)))
    if want_ao:
        specs.append(MapSpec("ao", np.asarray(F["ao"], np.float32)))
    if use_emissive:
        e = np.zeros((size, size, 4), np.float32)
        e[..., :3] = emissive[..., :3] / max(e_max, 1.0)
        e[..., 3] = 1.0
        specs.append(MapSpec("emissive", e, PACK_SRGB))
    specs += [MapSpec(k, np.ascontiguousarray(a, np.float32)) for k, a in (more or {}).items()]
    want_mips = remix_dds
    for s in specs:
        s.mips = want_mips and s.name != "ao"

    mt = MipTimings()
    t0 = time.perf_counter()
    packed = build_mips(device, specs, mt)
    t_mips = (time.perf_counter() - t0) * 1e3

    # ---- displacement: displace_in = (H_max - H_min) * relief, displace_out = 0
    displace_in, dwarn = displacement(mat, clamp_displace) if height else (None, [])
    warnings += dwarn
    emissive_intensity = max(e_max, 1.0) if use_emissive else None

    # ---- files
    files: list[ExportedFile] = []
    t0 = time.perf_counter()
    _PNG_BUSY[0] = 0.0
    enc = None
    work = Path(tempfile.mkdtemp(prefix=".patina-work-", dir=out))
    bc7enc = D.find_bc7enc() if remix_dds else None
    if remix_dds and bc7enc is None:
        warnings.append(_warn("W611", "bc7enc not found: writing uncompressed DDS files",
                              "build it with scripts/fetch_toolchain.sh bc7enc"))
    try:
        with ThreadPoolExecutor(max_workers=_jobs(), thread_name_prefix="patina-export") as pool:
            pending = []          # (future, channel, kind)

            def png_job(path: Path, img: np.ndarray, channel: str, srgb: bool):
                pending.append((pool.submit(_write_png, path, img, srgb), channel, "png"))

            if remix_dds:
                tdir = out / tex_dir
                pdir = out / png_dir
                tdir.mkdir(exist_ok=True)
                pdir.mkdir(exist_ok=True)
                dds_jobs = []
                enc = D.LevelEncoder(pool, bc7enc, work)
                kinds = {"albedo": "bc7_srgb", "emissive": "bc7_srgb", "roughness": "bc4",
                         "metallic": "bc4", "height": "bc4",
                         "normal": "bc5" if normal == "octa" else "bc7", **dict.fromkeys(more or {}, "bc4")}
                for ch, pm in packed.items():
                    if ch in kinds:
                        kind = kinds[ch]
                        levels = [_bc_input(lv, ch, kind) for lv in pm.levels]
                        dds_jobs.append((ch, kind, [enc.submit(lv, kind) for lv in levels]))
                    # In `package` mode, write universal OpenGL tangent normals in maps/ for Substance/engines
                    if profile == "package" and ch == "normal":
                        img, srgb = _png_image(ch, pm.levels[0], F, "gl", normal16, True, use_alpha,
                                               force_float_normal=True)
                    else:
                        img, srgb = _png_image(ch, pm.levels[0], F, normal, normal16, flip, use_alpha)
                    png_job(pdir / f"{name}_{ch}.png", img, ch, srgb)
                if profile == "package" and use_alpha:
                    op_u8 = np.floor(np.clip(opacity, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
                    png_job(pdir / f"{name}_opacity.png", op_u8, "opacity", False)
                for ch, kind, levels in dds_jobs:
                    fmt = D.output_format(kind, bc7enc is not None)
                    try:
                        data = [D.collect(lv) for lv in levels]
                    except D.EncoderError as e:
                        raise ExportError("E602", f"{ch}: {e}", "check toolchain/bin/bc7enc",
                                          {"channel": ch}) from None
                    p = tdir / f"{name}_{ch}.dds"
                    n = _guard_write(lambda p=p, fmt=fmt, data=data: D.write_dds(p, fmt, size, size, data), p)
                    files.append(ExportedFile(p, n, "dds", ch))
            else:
                base = out / (tex_dir if profile == "remix-png" else (png_dir if profile == "sbs" else "."))
                base.mkdir(exist_ok=True)
                for ch, pm in packed.items():
                    img, srgb = _png_image(ch, pm.levels[0], F, normal, normal16, flip, use_alpha)
                    png_job(base / f"{name}_{ch}.png", img, ch, srgb)
                if profile in ("png", "sbs") and use_alpha:
                    op_u8 = np.floor(np.clip(opacity, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
                    png_job(base / f"{name}_opacity.png", op_u8, "opacity", False)
            for fut, ch, kind in pending:
                p, n = fut.result()
                files.append(ExportedFile(p, n, kind, ch))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    t_files = (time.perf_counter() - t0) * 1e3
    return MapsOut(files, packed, warnings, displace_in, emissive_intensity, use_alpha, octa_y, t_mips, t_files,
                   mt, enc, bc7enc)


def displacement(mat: dict, clamp: bool = False) -> tuple[float | None, list[dict]]:
    """Remix ``displace_in`` from the material record: ``(H_max - H_min) * relief``,
    which the stack reports as ``depth``. None for a flat height (no height inputs are written).
    Above 0.2 (the MDL's annotated range): W610, or with ``clamp`` 0.2 and W612."""
    lo, hi = (mat.get("height_range") or [0.0, 0.0])[:2]
    relief = float(mat.get("relief", 0.0) or 0.0)
    depth = (float(hi) - float(lo)) * relief
    if not depth > 0.0:
        return None, []
    depth = float(f"{depth:.6g}")
    if depth <= U.MDL_DISPLACE_MAX:
        return depth, []
    if clamp:
        return U.MDL_DISPLACE_MAX, [_warn("W612", f"displace_in {depth:.4g} clamped to {U.MDL_DISPLACE_MAX}",
                                          "lower the material's relief to keep its full depth",
                                          {"displace_in": depth})]
    return depth, [_warn("W610", f"displace_in {depth:.4g} is above {U.MDL_DISPLACE_MAX}",
                         "lower relief, or export with --clamp-displace",
                         {"displace_in": depth, "height_range": [lo, hi], "relief": relief})]


# --------------------------------------------------------------------------- helpers


def _guard_write(fn, path: Path):
    try:
        return fn()
    except OSError as e:
        raise ExportError("E601", f"cannot write {path}: {e.strerror or e}",
                          write_error_hint(path, e, "check the output folder"), {"path": str(path)}) from None


_PNG_BUSY = [0.0]


def _write_png(path: Path, img: np.ndarray, srgb: bool) -> tuple[Path, int]:
    t = time.perf_counter()
    try:
        return path, _guard_write(lambda: write_png(path, img, srgb=srgb), path)
    finally:
        _PNG_BUSY[0] += (time.perf_counter() - t) * 1e3


def _write_text(path: Path, text: str, kind: str) -> ExportedFile:
    data = text.encode("utf-8")
    _guard_write(lambda: path.write_bytes(data), path)
    return ExportedFile(path, len(data), kind, None)


def _bc_input(level: np.ndarray, ch: str, kind: str) -> np.ndarray:
    """The 8-bit image bc7enc gets: gray (h, w) for BC4, RGB(A) for BC5/BC7."""
    if kind == "bc4":
        return level
    if kind == "bc5":
        return np.ascontiguousarray(level[..., :3])
    if ch == "normal" or ch == "emissive":
        return np.ascontiguousarray(level[..., :3])
    return level   # albedo RGBA (alpha = opacity, 255 when unused)


def _png_image(ch: str, level0: np.ndarray, F: dict, normal: str, normal16: bool, flip: bool,
               use_alpha: bool, *, force_float_normal: bool = False) -> tuple[np.ndarray, bool]:
    """(image, srgb flag) of one map for PNG: 8-bit from the GPU packing, 16-bit height (and normal
    with ``normal16``) from the float field."""
    if ch == "height":
        h = np.asarray(F["height"], np.float64)
        return np.floor(np.clip(h, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16), False
    if ch == "normal":
        if normal16 or force_float_normal:
            from patina.export.mips import octa_encode

            n = np.asarray(F["normal"], np.float64)[..., :3].copy()
            n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)
            if flip:
                n[..., 1] = -n[..., 1]
            if normal == "octa":
                rg = octa_encode(n)
                v = np.concatenate([rg, np.zeros(rg.shape[:2] + (1,))], -1)
            else:
                v = n * 0.5 + 0.5
            if normal16:
                return np.floor(np.clip(v, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16), False
            return np.floor(np.clip(v, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), False
        return np.ascontiguousarray(level0[..., :3]), False
    if ch == "albedo":
        return (level0 if use_alpha else np.ascontiguousarray(level0[..., :3])), True
    if ch == "emissive":
        return np.ascontiguousarray(level0[..., :3]), True
    return level0, False


__all__ = ["ExportError", "ExportedFile", "ExportResult", "export_material", "export_material_full",
           "OCTA_NORMAL_Y", "PROFILES", "NORMALS"]
