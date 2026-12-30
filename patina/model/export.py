"""A model as files: a GLB (Blender, Unity, Unreal, Godot, web) and an RTX Remix mod. Several materials, tiling pictures, no atlas.

The tint of a corner (dirt, age) goes along as COLOR_0 and displayColor, its sway in the wind as ``primvars:sway`` (USD) and ``_SWAY`` (GLB).
"""

from __future__ import annotations

import json
import struct
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from patina.core.diagnostics import write_error_hint
from patina.export import ExportedFile, ExportError, _warn, _write_text, write_maps
from patina.export import glb as G
from patina.export import usd as U
from patina.export.asset import AssetExportResult, placeholder_hash, resolve_settings
from patina.model.build import Model, brought, recipe
from patina.model.looks import Look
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


def _write_glb(path: Path, name: str, model: Model, pictures: list[dict], source: str) -> int:
    """pictures: per mesh {"albedo", "normal", "orm"} as PNG bytes."""
    blobs, views, accessors, images, prims, mats, used = [], [], [], [], [], [], set()
    at = 0

    def view(data: bytes, target: int | None = None) -> int:
        nonlocal at
        blobs.append(G._pad(data, b"\0"))
        views.append({"buffer": 0, "byteOffset": at, "byteLength": len(data), **({"target": target} if target else {})})
        at += len(blobs[-1])
        return len(views) - 1

    def numbers(a, kind: int, typ: str, target: int = 34962, **more) -> int:
        accessors.append({"bufferView": view(np.ascontiguousarray(a).tobytes(), target), "componentType": kind, "count": len(a), "type": typ, **more})
        return len(accessors) - 1

    def image(png: bytes) -> dict:
        images.append({"bufferView": view(png), "mimeType": "image/png"})
        return {"index": len(images) - 1}

    for m, pic in zip(model.meshes, pictures):
        p, n, _ = G.to_gltf_frame(m.P, m.N, m.UV)
        a = {"POSITION": numbers(p, 5126, "VEC3", min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": numbers(n, 5126, "VEC3"), "TEXCOORD_0": numbers(m.UV.astype(np.float32), 5126, "VEC2")}
        if np.any(m.C < 0.999):
            a["COLOR_0"] = numbers(np.concatenate([m.C, np.ones((len(m.C), 1), np.float32)], 1).astype(np.float32), 5126, "VEC4")
        if np.any(m.W > 0.001):
            a["_SWAY"] = numbers(m.W.astype(np.float32), 5126, "SCALAR")
        prims.append({"attributes": a, "indices": numbers(m.T.astype(np.uint32).ravel(), 5125, "SCALAR", 34963), "material": len(mats), "mode": 4})
        k, more = m.about, {}
        mats.append({"name": m.name, "doubleSided": k.two_sided, "normalTexture": image(pic["normal"]),
                     "pbrMetallicRoughness": {"baseColorTexture": image(pic["albedo"]), "metallicRoughnessTexture": image(pic["orm"]), "metallicFactor": 1.0, "roughnessFactor": 1.0}})
        if k.coat:
            more["KHR_materials_clearcoat"] = {"clearcoatFactor": k.coat, "clearcoatRoughnessFactor": 0.03, **({"clearcoatTexture": image(pic["coat"])} if "coat" in pic else {})}
        if k.clear:
            more |= {"KHR_materials_transmission": {"transmissionFactor": 1.0}, "KHR_materials_ior": {"ior": 1.5}}
            mats[-1]["pbrMetallicRoughness"] |= {"baseColorFactor": [*_light_through(k), 1.0], "metallicFactor": 0.0}
            if k.plain:                                  # the colour is that of the light that comes through
                del mats[-1]["pbrMetallicRoughness"]["baseColorTexture"]
        if k.glow:
            mats[-1] |= {"emissiveFactor": [min(k.glow, 1.0)] * 3, "emissiveTexture": image(pic["emissive"]) if "emissive" in pic else mats[-1]["pbrMetallicRoughness"].get("baseColorTexture") or image(pic["albedo"])}
            more["KHR_materials_emissive_strength"] = {"emissiveStrength": max(k.glow, 1.0)}
        if more:
            mats[-1]["extensions"] = more
            used.update(more)
    doc = {"asset": {"version": "2.0", "generator": "patina", "extras": {"source": source}}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": name, "mesh": 0}],
           "meshes": [{"name": name, "primitives": prims}], "materials": mats, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": at}],
           "images": images, "textures": [{"source": i, "sampler": 0} for i in range(len(images))], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]}
    if used:
        doc["extensionsUsed"] = sorted(used)
    js = G._pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")
    total = 28 + len(js) + at
    with open(path, "wb") as f:
        f.write(struct.pack("<III", G.GLB_MAGIC, 2, total) + struct.pack("<II", len(js), G.CHUNK_JSON) + js + struct.pack("<II", at, G.CHUNK_BIN))
        for b in blobs:
            f.write(b)
    return total


def export_model(model: Model, ir: dict, name: str, out_dir, *, size: int | None = None, device=None, source: str = "", **settings) -> AssetExportResult:
    """settings: format, profile, replaces, displacement as in export(...); what is None comes from the recipe."""
    from patina.core.evaluator import get_evaluator

    t0 = time.perf_counter()
    st, size, name = resolve_settings(ir, **settings), size or SIZE, M.prim_name(name)
    if size & (size - 1) or not 16 <= size <= 8192:
        raise ExportError("E603", f"size {size} is not a power of two from 16 to 8192", None, {"param": "size"})
    prof, out = get_profile(st["profile"]), Path(out_dir).resolve()
    try:
        out.mkdir(parents=True, exist_ok=True)
        (out / ".patina-write-test").write_bytes(b"")
        (out / ".patina-write-test").unlink()
    except OSError as e:
        raise ExportError("E601", f"cannot write to {out}: {e.strerror or e}", write_error_hint(out, e, "choose another output folder"), {"path": str(out)}) from None
    ev, warns = get_evaluator(device)
    files, warnings, mats, pictures, prims = [], list(warns), [], [], []
    comment = f"patina model {name} ({prof.name}, {size} px textures)"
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
        res = SimpleNamespace(fields={"emissive": np.zeros((px, px, 4)), **F}, warnings=[], material=None) if k.brought and m.skin is None else m.skin.evaluate(px, device) if m.skin is not None else ev.evaluate(recipe(m), size=(px, px))
        warnings += list(res.warnings)
        F, mat = {k_: np.asarray(v, np.float32) for k_, v in res.fields.items()}, dict(res.material or {})
        if m.skin is not None:
            F["emissive"] = np.zeros((px, px, 4), np.float32)
        coat = k.coat * F.pop("coat", np.float32(1))
        Q = F if not k.coat else {**F, "roughness": F["roughness"] * (1 - coat) + np.minimum(F["roughness"], COAT) * coat}                              # Remix has no clear coat: the paint itself is as glossy
        mo = write_maps(ev.device, Q, mat, px, out, own, "remix", "octa", height=st["displacement"] and not k.plain and not k.clear and m.skin is None)
        warnings += mo.warnings
        files += mo.files
        textures = {f.channel: f"./textures/{f.path.name}" for f in mo.files if f.kind == "dds"}
        if k.glow and mo.emissive_intensity is None and "albedo" in textures:                    # a picture that shines, as in the sheet
            textures["emissive"] = textures["albedo"]
            mo.emissive_intensity = 1.0
        glow = mo.emissive_intensity if mo.emissive_intensity is None else mo.emissive_intensity * (k.glow or 1.0)
        mats.append(U.RemixMaterial(own, textures if not (k.clear and k.plain) else {}, U.ENCODING["octa"], mo.displace_in, glow, comment, k.through,
                                    (_light_through(k), 1.5, GLASS * prof.units_per_metre, k.two_sided) if k.clear else None))
        if "glb" in st["format"]:
            n8 = np.round(np.clip(F["normal"].reshape(px, px, -1)[..., :3] * [0.5, -0.5, 0.5] + 0.5, 0, 1) * 255).astype(np.uint8)           # glTF: y up
            rough = np.round(np.clip(F["roughness"].reshape(px, px), 0, 1) * 255).astype(np.uint8) if k.coat else mo.packed["roughness"].levels[0].reshape(px, px)
            orm = np.stack([np.full((px, px), 255, np.uint8), rough, mo.packed["metallic"].levels[0].reshape(px, px)], 2)
            pictures.append({"albedo": G.png_bytes(mo.packed["albedo"].levels[0][..., :3]), "normal": G.png_bytes(n8), "orm": G.png_bytes(orm)})
            if k.brought and "emissive" in mo.packed:
                pictures[-1]["emissive"] = G.png_bytes(mo.packed["emissive"].levels[0][..., :3])
            if k.coat and np.ndim(coat):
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
    if "glb" in st["format"]:
        p = out / f"{name}.glb"
        files.append(ExportedFile(p, _write_glb(p, name, model, pictures, source), "glb", None))
    parts = [{"name": n, "mesh": i, "material": own, "first_triangle": int(a), "triangles": int(b - a)} for i, (own, m) in enumerate(zip(prims, model.meshes)) for n, a, b in m.parts]
    s = {**st, "size": size, "name": name, "mesh_hash": st["replaces"] or placeholder, "placeholder_hash": placeholder, "units_per_metre": prof.units_per_metre, "up_axis": prof.up_axis,
         "triangles": model.triangles, "materials": prims, "kind": "model"}
    times = {"total_ms": round((time.perf_counter() - t0) * 1000, 1)}
    files.append(_write_text(out / "export.json", json.dumps({"patina_model_export": 1, "settings": s, "timings": times, "warnings": warnings, "model": model.summary(), "parts": parts,
                                                              "files": [{"path": str(f.path.relative_to(out)), "bytes": f.bytes, "kind": f.kind, "channel": f.channel} for f in files]},
                                                             indent=2, default=str) + "\n", "json"))
    return AssetExportResult(files, warnings, times, s)


__all__ = ["export_model"]
