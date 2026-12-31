"""A model as files: a GLB (Blender, Unity, Unreal, Godot, web) and an RTX Remix mod. Several materials; pictures that repeat, or an atlas for a worn stuff.

In the GLB, pieces that repeat are stored once and placed by nodes; the USD holds every triangle. The tint of a corner (dirt, age) goes along as COLOR_0 and displayColor, its sway in the wind as ``primvars:sway`` (USD) and ``_SWAY`` (GLB).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from patina.core.diagnostics import write_error_hint
from patina.export import ExportedFile, ExportError, _warn, _write_text, write_maps
from patina.export import frames
from patina.export import glb as G
from patina.export import scene as S
from patina.export import usd as U
from patina.export.asset import AssetExportResult, check_lods, no_library, placeholder_hash, resolve_settings, write_levels
from patina.mesh import lean
from patina.mesh.baked import carried_on
from patina.model.build import brought, measured, Model, recipe
from patina.model.looks import Look
from patina.model.surface import PLACES, places as places_, to_gltf, to_remix
from patina.usd import mesh as M
from patina.usd.profiles import get_profile

SIZE = 2048
PLAIN = 16                                               # pixels of the picture of a plain colour
GLASS = 0.005                                            # metres of glass that a clear stuff's colour is meant for
COAT = 0.1                                               # how rough a clear coat mirrors, for formats without one


def _light_through(k: Look) -> tuple[float, float, float]:
    """The colour of the light behind a glass: clear glass leaves it as it is, coloured glass takes its own colour out of it."""
    c = np.array((k.plain or ((1.0, 1.0, 1.0),))[0], float)
    c = c / max(float(c.max()), 1e-6)
    return tuple(np.clip((c + (1 - c) * k.clear**2) * k.clear**0.5, 0.0, 1.0).round(4).tolist())


def _rows(a, fmt: str, per_line: int, indent: str) -> str:
    """Rows of numbers as USD tuples; in one go, a tree has millions of them."""
    a = np.asarray(a)
    one = "(" + ", ".join([fmt] * a.shape[1]) + ")" if a.ndim == 2 else fmt
    out, step = [], 4096 * per_line
    for i in range(0, len(a), step):
        b = a[i:i + step]
        lines = [", ".join([one] * min(per_line, len(b) - j)) for j in range(0, len(b), per_line)]
        out.append((",\n" + indent).join(lines) % tuple(b.ravel().tolist()))
    return "[\n" + indent + (",\n" + indent).join(out) + "]"


def _prim(name: str, m, prof, material: str) -> str:
    i = "        "
    P, N = prof.points(m.P), prof.vectors(m.N)
    st = np.stack([m.UV[:, 0], 1 - m.UV[:, 1]], 1)
    out = [f'    def Mesh "{name}" (\n        prepend apiSchemas = ["MaterialBindingAPI"]\n    )\n    {{\n',
           f"{i}uniform bool doubleSided = {int(m.about.two_sided)}\n", f"{i}float3[] extent = {_rows([P.min(0), P.max(0)], '%.7g', 2, i)}\n",
           f"{i}int[] faceVertexCounts = {_rows(np.full(len(m.T), 3), '%d', 64, i)}\n", f"{i}int[] faceVertexIndices = {_rows(m.T.ravel(), '%d', 24, i)}\n",
           f"{i}rel material:binding = <{material}>\n"]
    vertex = f' (\n{i}    interpolation = "vertex"\n{i})\n'
    out += [f"{i}normal3f[] normals = {_rows(N, '%.4g', 6, i)}{vertex}", f'{i}uniform token orientation = "{prof.orientation}"\n', f"{i}point3f[] points = {_rows(P, '%.7g', 6, i)}\n",
            f"{i}texCoord2f[] primvars:st = {_rows(st, '%.6g', 8, i)}{vertex}"]
    if np.any(m.C < 0.999):
        out.append(f"{i}color3f[] primvars:displayColor = {_rows(m.C, '%.3g', 8, i)}{vertex}")
    if np.any(m.W > 0.001):
        out.append(f"{i}float[] primvars:sway = {_rows(m.W, '%.3g', 24, i)}{vertex}")
    return "".join([*out, f'{i}uniform token subdivisionScheme = "none"\n    }}\n'])


def _asset_usda(name: str, prims: list[str], prof, comment: str) -> str:
    return (f'#usda 1.0\n(\n    defaultPrim = "{name}"\n{prof.stage_metadata()}    doc = "{comment}"\n)\n\ndef Xform "{name}" (\n    kind = "component"\n)\n{{\n'
            '    def Scope "Looks" (\n        prepend references = @./material.usda@</Looks>\n    )\n    {\n    }\n\n' + "\n".join(prims) + "}\n")


def _write_glb(path: Path, model: Model, pictures: list[dict], groups: list[S.Group], source: str, extras: dict | None = None) -> int:
    """pictures: per mesh {"albedo", "normal", "orm", "coat"} as PNG bytes, or as names of files beside this one, of a stuff with a Surface also its extensions as "surface"; "normal" is missing where it cannot be right."""
    g = G.Glb(extras={"source": source, **(extras or {})})
    for m, pic in zip(model.meshes, pictures):
        k, more, mat = m.about, {}, {"name": m.name, "doubleSided": m.about.two_sided}
        if "normal" in pic:
            mat["normalTexture"] = g.image(pic["normal"])
        pbr = mat["pbrMetallicRoughness"] = {"baseColorTexture": g.image(pic["albedo"]), "metallicRoughnessTexture": g.image(pic["orm"]), "metallicFactor": 1.0, "roughnessFactor": 1.0}
        if m.skin is not None:                           # red of the same picture: how open the shape is
            mat["occlusionTexture"] = dict(pbr["metallicRoughnessTexture"])
        if k.surface is not None:
            more |= {n: {a: g.image(pic[v]) if isinstance(v, str) else v for a, v in e.items()} for n, e in pic["surface"].items()}
        elif k.coat:
            more["KHR_materials_clearcoat"] = {"clearcoatFactor": k.coat, "clearcoatRoughnessFactor": 0.03, **({"clearcoatTexture": g.image(pic["coat"])} if "coat" in pic else {})}
        if k.clear:
            more = {"KHR_materials_transmission": {"transmissionFactor": 1.0}, "KHR_materials_ior": {"ior": 1.5}, **more}
            pbr |= {"baseColorFactor": [*_light_through(k), 1.0], "metallicFactor": 0.0}
            if k.plain:                                  # the colour is that of the light that comes through
                del pbr["baseColorTexture"]
        if k.glow:
            mat |= {"emissiveFactor": [min(k.glow, 1.0)] * 3, "emissiveTexture": g.image(pic["emissive"]) if "emissive" in pic else pbr.get("baseColorTexture") or g.image(pic["albedo"])}
            more["KHR_materials_emissive_strength"] = {"emissiveStrength": max(k.glow, 1.0)}
        if more:
            mat["extensions"] = more
            g.used.update(more)
        g.materials.append(mat)
    for x in groups:
        n = g.mesh(x.name, [g.primitive(p.P, p.N, p.UV, p.T, p.material, p.G, p.C, p.W) for p in x.prims])
        for name, M in x.places or [(x.name, None)]:
            g.node(name, n, M)
    return g.save(path)


def _evaluated(ev, m, px: int):
    ir = recipe(m)
    more = places_(ir["names"]) if m.about.surface is not None else []
    return ev.evaluate(ir, size=(px, px), outputs=[*ir["outputs"], *more] if more else None)


def _prims(model: Model) -> list[S.Prim]:
    """The meshes as they go into the GLB; those with an atlas get tangents when the library is there."""
    out = []
    for i, m in enumerate(model.meshes):
        P, N, UV, T, C, W, tangent = m.P, m.N, m.UV, m.T.astype(np.int64), m.C, m.W, None
        if m.skin is not None and lean.ready():
            old, T, tangent = frames.corners(P, N, np.stack([UV[:, 0], 1 - UV[:, 1]], 1), T)
            P, N, UV, C, W = (a[old] for a in (P, N, UV, C, W))
        out.append(S.Prim(i, P, N, UV, T, tangent, C, W, bool(m.about.plain) and m.skin is None))
    return out


def _parts(model: Model, names: list[str], groups: list[S.Group], left: list[np.ndarray]) -> list[dict]:
    """Which triangles are whose. first_triangle counts in the mesh as the USD has it; when the GLB has nodes for pieces that repeat, glb says what is left in its first node."""
    out = [{"name": n, "mesh": i, "material": own, "first_triangle": int(a), "triangles": int(b - a)} for i, (own, m) in enumerate(zip(names, model.meshes)) for n, a, b in m.parts]
    if len(groups) > 1:
        for r in out:
            a, b = np.searchsorted(left[r["mesh"]], [r["first_triangle"], r["first_triangle"] + r["triangles"]])
            r["glb"] = {"first_triangle": int(a), "triangles": int(b - a)}
    return out


def export_model(model: Model, ir: dict, name: str, out_dir, *, size: int | None = None, device=None, source: str = "", lods: int = 0, **settings) -> AssetExportResult:
    """lods: so many lighter GLBs beside the full one. settings: format, profile, replaces, displacement as in export(...); what is None comes from the recipe."""
    from patina.core.evaluator import get_evaluator

    t0 = time.perf_counter()
    st, size, name = resolve_settings(ir, **settings), size or SIZE, M.prim_name(name)
    if size & (size - 1) or not 16 <= size <= 8192:
        raise ExportError("E603", f"size {size} is not a power of two from 16 to 8192", None, {"param": "size"})
    check_lods(lods, st["format"])
    prof, out = get_profile(st["profile"]), Path(out_dir).resolve()
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / ".patina-write-test").write_bytes(b"")
        (out / ".patina-write-test").unlink()
    except OSError as e:
        raise ExportError("E601", f"cannot write to {out}: {e.strerror or e}", write_error_hint(out, e, "choose another output folder"), {"path": str(out)}) from None
    ev, warns = get_evaluator(device)
    files, warnings, mats, pictures, prims = [], list(warns), [], [], []
    glb = "glb" in st["format"]
    shape = _prims(model) if glb else []
    comment = f"patina model {name} ({prof.name}, {size} px textures)"
    measured(model, [size] * len(model.meshes), ev.device, pictures=False)
    for i, m in enumerate(model.meshes):
        own = f"{name}_{M.prim_name(m.name)}"
        if any(x.name.lower() == own.lower() for x in mats):                                     # the same look told something else, or a name that Windows takes for the same
            own += f"_{i}"
        k, px = m.about, size
        if m.skin is not None:
            px = min(size, m.skin.pixels)
        elif k.brought:                                  # the pictures of an imported mesh go out as they came
            F = brought(k, size)
            px = len(F["albedo"])
        elif k.plain:
            px = min(size, PLAIN)
        res = SimpleNamespace(fields={"emissive": np.zeros((px, px, 4)), **F}, warnings=[], material=None) if k.brought and m.skin is None else m.skin.evaluate(px, device) if m.skin is not None else _evaluated(ev, m, px)
        warnings += list(res.warnings)
        F, mat = {k_: np.asarray(v, np.float32) for k_, v in res.fields.items()}, dict(res.material or {})
        if m.skin is not None:
            F["emissive"] = np.zeros((px, px, 4), np.float32)
        places = {n: F.pop(n) for n in ("coat", *PLACES, "geometry_tangent") if n in F}
        coat, inputs, more, lost = k.coat * places.get("coat", np.float32(1)), None, {}, []
        if k.surface is not None and k.clear and (n := set(k.surface.changed()) - {"specular_ior"}):
            lost = [f"Remix's glass has no {', '.join(sorted(n))}"]
        if k.surface is not None and not k.clear:
            rough, inputs, more, lost = to_remix(k, F["roughness"].reshape(px, px), places)
        Q = {**F, "roughness": np.float32(rough)} if inputs is not None else F if not k.coat else {**F, "roughness": F["roughness"] * (1 - coat) + np.minimum(F["roughness"], COAT) * coat}                              # Remix has no clear coat: the paint itself is as glossy
        mo = write_maps(ev.device, Q, mat, px, out, own, "remix", "octa", height=st["displacement"] and not k.plain and not k.clear and m.skin is None, more=more)
        warnings += [_warn("W619", f"{own}: {x}", "the sheet and the GLB show it as it was asked for") for x in lost]
        warnings += mo.warnings
        files += mo.files
        textures = {f.channel: f"./textures/{f.path.name}" for f in mo.files if f.kind == "dds"}
        if k.glow and mo.emissive_intensity is None and "albedo" in textures:                    # a picture that shines, as in the sheet
            textures["emissive"] = textures["albedo"]
            mo.emissive_intensity = 1.0
        glow = mo.emissive_intensity if mo.emissive_intensity is None else mo.emissive_intensity * (k.glow or 1.0)
        mats.append(U.RemixMaterial(own, textures if not (k.clear and k.plain) else {}, U.ENCODING["octa"], mo.displace_in, glow, comment, k.through,
                                    (_light_through(k), k.surface.specular_ior if k.surface else 1.5, GLASS * prof.units_per_metre, k.two_sided) if k.clear else None, inputs))
        if glb:
            n = F["normal"].reshape(px, px, -1)[..., :3]
            if m.skin is None:                           # it repeats: its frame is that of the UVs in every program, only y points up in glTF
                n = n * np.float32([1, -1, 1])
            elif shape[i].G is not None:
                from patina.mesh.raster import rasterize

                p = shape[i]
                n = frames.to_mikk(n, rasterize(m.skin.layout.mesh, px, ev.device)["triangle_id"], p.P, p.N, np.stack([p.UV[:, 0], 1 - p.UV[:, 1]], 1), p.T, p.G)
            else:
                n = None
            rough, extra, pics = to_gltf(k, F["roughness"].reshape(px, px), places) if k.surface is not None else (F["roughness"].reshape(px, px), {}, {})
            eight = lambda a: np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)  # noqa: E731
            rough = eight(rough) if k.coat or k.surface is not None else mo.packed["roughness"].levels[0].reshape(px, px)
            open_ = np.full((px, px), 255, np.uint8)
            if m.skin is not None:
                shade = carried_on(m.skin.shade, m.skin.shade >= 0, max(2, px // 128))
                open_ = np.round(np.where(shade < 0, 1, shade) * 255).astype(np.uint8)
            orm = np.stack([open_, rough, mo.packed["metallic"].levels[0].reshape(px, px)], 2)
            pictures.append({"albedo": G.png_bytes(mo.packed["albedo"].levels[0][..., :3]), "orm": G.png_bytes(orm), **({} if n is None else {"normal": G.png_bytes(frames.eight(n))})})
            if k.brought and "emissive" in mo.packed:
                pictures[-1]["emissive"] = G.png_bytes(mo.packed["emissive"].levels[0][..., :3])
            if k.surface is not None:
                pictures[-1] |= {"surface": extra, **{n: G.png_bytes(eight(a)) for n, a in pics.items()}}
            elif k.coat and np.ndim(coat):
                pictures[-1]["coat"] = G.png_bytes(np.repeat(np.round(np.clip(coat.reshape(px, px, 1) / k.coat, 0, 1) * 255).astype(np.uint8), 3, 2))
        prims.append(own)
    placeholder = None
    if "usda" in st["format"]:
        files.append(_write_text(out / "material.usda", U.material_usda(*mats), "usda"))
        text = _asset_usda(name, [_prim(f"{n}_mesh", m, prof, f"/{name}/Looks/{U.material_prim(n)}") for n, m in zip(prims, model.meshes)], prof, comment)
        files.append(_write_text(out / "asset.usda", text, "usda"))
        h = st["replaces"]
        if h is None:
            h = placeholder = placeholder_hash(name)
            warnings.append(_warn("W614", f"no mesh hash to replace: mod.usda uses mesh_{h}, which matches no game mesh",
                                  'add export(replaces="mesh_<16 hex>") or --replaces with the captured mesh\'s hash', {"placeholder": h}))
        files.append(_write_text(out / "mod.usda", M.mod_usda(h, "asset.usda", name, stage_metadata=prof.stage_metadata(), comment=comment), "usda"))
    groups, left, far = [], [], []
    if glb:
        if (bare := [m.name for m, pic in zip(model.meshes, pictures) if "normal" not in pic]):
            warnings.append(no_library(f"the GLB has no normal map for {', '.join(bare)}: it was made for Remix and has to be turned over for other programs"))
        groups, left = S.repeated(name, shape, [i for i, m in enumerate(model.meshes) if m.skin is not None], [m.parts for m in model.meshes])
        p = out / f"{name}.glb"
        files.append(ExportedFile(p, _write_glb(p, model, pictures, groups, source), "glb", None))
        if lods:
            beside = []
            for own, pic in zip(prims, pictures):
                beside.append({k: f"png/{own}_{k if k != 'normal' else 'normal_gltf'}.png" for k in pic if k != "surface"})
                for k, f in beside[-1].items():
                    if k != "albedo":                    # that one is there already
                        files.append(ExportedFile(out / f, (out / f).write_bytes(pic[k]), "png", k))
                if "surface" in pic:
                    beside[-1]["surface"] = pic["surface"]
            far = write_levels(out, name, groups, lods, lambda p, l, x: _write_glb(p, model, beside, l.groups, source, x), files, warnings)
    parts = _parts(model, prims, groups, left)
    s = {**st, "size": size, "name": name, "mesh_hash": st["replaces"] or placeholder, "placeholder_hash": placeholder, "units_per_metre": prof.units_per_metre, "up_axis": prof.up_axis,
         "triangles": model.triangles, "materials": prims, "kind": "model"}
    if len(groups) > 1:
        s["glb_repeats"] = [{"mesh": g.name, "triangles": g.triangles, "nodes": [n for n, _ in g.places]} for g in groups[1:]]
        s["glb_triangles_stored"] = sum(g.triangles for g in groups)
    if lods:
        s["lods"] = far
    times = {"total_ms": round((time.perf_counter() - t0) * 1000, 1)}
    files.append(_write_text(out / "export.json", json.dumps({"patina_model_export": 1, "settings": s, "timings": times, "warnings": warnings, "model": model.summary(), "parts": parts,
                                                              "files": [{"path": str(f.path.relative_to(out)), "bytes": f.bytes, "kind": f.kind, "channel": f.channel} for f in files]},
                                                             indent=2, default=str) + "\n", "json"))
    return AssetExportResult(files, warnings, times, s)


__all__ = ["export_model"]
