"""A mesh as old games have them, made here and not taken from one: a barrel with a lid beside it. Loose triangles with a corner of their own each, mirrored islands of texture, open borders, hard edges, two
materials on one surface, triangles without area, the same triangle twice; and four textures for each material that say where one is on them."""

import base64
import io
import json

import numpy as np
from PIL import Image


def png(a) -> str:
    b = io.BytesIO()
    Image.fromarray(a).save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def textures(n: int = 64, seed: int = 0) -> dict[str, np.ndarray]:
    """colour (sRGB), roughness and metal (g, b), normal (green up), light: each different at every place."""
    v, u = np.mgrid[0:n, 0:n] / (n - 1)
    b8 = lambda *c: np.round(np.stack([np.broadcast_to(x, u.shape) for x in c], 2) * 255).astype(np.uint8)  # noqa: E731
    x, y = 0.4 * np.sin(6 * u + seed), 0.3 * np.cos(5 * v)
    return {"colour": b8(0.2 + 0.7 * u, 0.2 + 0.7 * v, 0.3 + 0.1 * seed), "orm": b8(1.0, 0.2 + 0.6 * u, (v > 0.5) * 1.0), "normal": b8(x / 2 + 0.5, y / 2 + 0.5, np.sqrt(1 - x * x - y * y) / 2 + 0.5),
            "light": b8((u > 0.7) * 1.0, (u > 0.7) * 0.5, 0.0)}


def barrel(around: int = 48, rows: int = 24) -> dict[str, list]:
    """material: rows of corners (place, normal, uv), three to a triangle. A wall without floor and lid; the picture runs round half of it and back again; from half way up it is of another material."""
    out = {"paint": [], "band": []}

    def corner(i, j, mirrored):
        t, z = 2 * np.pi * i / around, 0.8 * j / rows
        u = i / (around / 2) if not mirrored else 2 - i / (around / 2)
        return [0.3 * np.cos(t), 0.3 * np.sin(t), z, np.cos(t), np.sin(t), 0, u, 1 - j / rows]

    for j in range(rows):
        for i in range(around):
            m = i >= around // 2
            a, b, c, d = corner(i, j, m), corner(i + 1, j, m), corner(i + 1, j + 1, m), corner(i, j + 1, m)
            out["paint" if j < rows // 2 else "band"] += [a, b, c, a, c, d]
    return out


def lid(n: int = 10) -> list:
    """A box with hard edges, each side an island of its own, every other one mirrored."""
    out = []
    for k, (o, a, b) in enumerate([((-1, -1, 1), (2, 0, 0), (0, 2, 0)), ((-1, 1, -1), (2, 0, 0), (0, -2, 0)), ((-1, -1, -1), (2, 0, 0), (0, 0, 2)), ((1, 1, -1), (-2, 0, 0), (0, 0, 2)),
                                   ((1, -1, -1), (0, 2, 0), (0, 0, 2)), ((-1, 1, -1), (0, -2, 0), (0, 0, 2))]):
        o, a, b, N = *(np.array(x, float) for x in (o, a, b)), np.cross(a, b) / 4
        p = lambda i, j: [*((o + a * i / n + b * j / n) * [0.2, 0.2, 0.05] + [0.9, 0, 0.05]), *N, (k % 3 + (1 - i / n if k % 2 else i / n)) / 3, (k // 3 + 1 - j / n) / 2]  # noqa: E731, B023
        for i in range(n):
            for j in range(n):
                out += [p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j), p(i + 1, j + 1), p(i, j + 1)]
    return out


def untidy() -> dict[str, np.ndarray]:
    """material: (t, 3, 8)"""
    out = {**barrel(), "wood": lid()}
    w = out["wood"]
    a, b, c = w[0], w[1], w[2]                           # a splinter between two neighbours: the corner on the side of one is missing on the other
    mid = (0.5 * (np.array(a) + np.array(c))).tolist()
    w[0:3] = [a, b, mid, mid, b, c, a, mid, c]
    out["paint"] += out["paint"][30:33]                  # twice the same
    e = out["band"][0]
    out["band"] += [e, e, out["band"][1]]                # a triangle that is only a line
    return {k: np.array(v, float).reshape(-1, 3, 8) for k, v in out.items()}


def write(file, soup: dict[str, np.ndarray]) -> dict[str, dict]:
    """As .gltf (y up) with its textures in it; the third material has only numbers. Gives back the textures of each material."""
    blob, views, acc, prims, images, mats, tex = b"", [], [], [], [], [], {}

    def numbers(a, typ):
        nonlocal blob
        a = np.asarray(a, "<f4")
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes})
        acc.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(a), "type": typ})
        blob += a.tobytes()
        return len(acc) - 1

    def image(a):
        images.append({"uri": png(a)})
        return {"index": len(images) - 1}

    for k, (name, X) in enumerate(soup.items()):
        X = X.reshape(-1, 8)
        turn = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)  # noqa: E731
        prims.append({"attributes": {"POSITION": numbers(turn(X[:, :3]), "VEC3"), "NORMAL": numbers(turn(X[:, 3:6]), "VEC3"), "TEXCOORD_0": numbers(X[:, 6:8], "VEC2")}, "material": k})
        if name == "wood":
            mats.append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.25, 0.1, 1], "roughnessFactor": 0.7, "metallicFactor": 0.0}})
            continue
        t = tex[name] = textures(seed=k)
        mats.append({"name": name, "pbrMetallicRoughness": {"baseColorTexture": image(t["colour"]), "metallicRoughnessTexture": image(t["orm"]), "roughnessFactor": 0.5 if name == "band" else 1.0},
                     "normalTexture": image(t["normal"])})
        if name == "band":
            mats[-1] |= {"emissiveTexture": image(t["light"]), "emissiveFactor": [1, 1, 1], "extensions": {"KHR_materials_emissive_strength": {"emissiveStrength": 3.0}}}
    file.write_text(json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": prims}], "materials": mats, "accessors": acc,
                                "bufferViews": views, "images": images, "textures": [{"source": i} for i in range(len(images))],
                                "buffers": [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode()}]}))
    return tex
