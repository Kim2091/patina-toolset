"""Binary glTF 2.0 (``.glb``) of an exported asset (docs/asset-export.md).

Geometry, base colour, roughness and metallic (plus occlusion when an AO map is given), and the normal map with its
tangents: patina's atlas normals are in Remix's per-triangle ``genTangSpace`` frame, glTF viewers use MikkTSpace, so
``patina.export.frames`` turns them over first. Without that (no meshoptimizer) there is no normal map, and the file
says so in ``asset.extras``.

glTF conventions: metres, +Y up, counter-clockwise front faces, UV origin top-left (v down). From patina's
frame (metres, right-handed, +Z up, USD ``st`` with v up): ``(x, y, z) -> (x, z, -y)`` (a rotation, so the
winding is kept) and ``v_gltf = 1 - v``.
"""

from __future__ import annotations

import io
import json
import struct
from urllib.parse import quote

import numpy as np

GLB_MAGIC = 0x46546C67
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942
NORMAL_MAP_NOTE = ("no normal map: patina's atlas normals are in the Remix genTangSpace basis; glTF uses MikkTSpace "
                   "tangents, so the map would shade wrongly in glTF viewers; turning it over needs meshoptimizer")
TURNED = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)                # patina's frame -> glTF's
FLOAT, UINT, ARRAY, ELEMENT = 5126, 5125, 34962, 34963
REPEAT, CLAMP = 10497, 33071


def _pad(b: bytes, fill: bytes) -> bytes:
    return b + fill * ((4 - len(b) % 4) % 4)


def png_bytes(img: np.ndarray) -> bytes:
    """An 8-bit PNG in memory (gray, RGB or RGBA). glTF fixes the colour space per slot (base colour sRGB,
    the others linear), so no sRGB chunk is needed."""
    from PIL import Image

    a = np.ascontiguousarray(img, np.uint8)
    m = "L" if a.ndim == 2 else {3: "RGB", 4: "RGBA"}[a.shape[2]]
    buf = io.BytesIO()
    Image.fromarray(a, m).save(buf, "PNG")
    return buf.getvalue()


def to_gltf_frame(points_m: np.ndarray, normals: np.ndarray, uv: np.ndarray):
    p = np.asarray(points_m, np.float64)
    n = np.asarray(normals, np.float64)
    pg = np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1).astype(np.float32)
    ng = np.stack([n[:, 0], n[:, 2], -n[:, 1]], axis=1)
    ng = (ng / np.maximum(np.linalg.norm(ng, axis=1, keepdims=True), 1e-12)).astype(np.float32)
    uvg = np.stack([uv[:, 0], 1.0 - np.asarray(uv[:, 1], np.float64)], axis=1).astype(np.float32)
    return pg, ng, uvg


class Glb:
    """A file in the making. Places, directions and moves go in in patina's frame (metres, +Z up), UVs with v down."""

    def __init__(self, wrap: int = REPEAT, generator: str = "patina", extras: dict | None = None):
        self.blobs, self.at, self.views, self.accessors, self.images, self.materials, self.meshes, self.nodes = [], 0, [], [], [], [], [], []
        self.wrap, self.used, self.asset = wrap, set(), {"version": "2.0", "generator": generator, "extras": extras or {}}

    def view(self, data: bytes, target: int | None = None) -> int:
        self.blobs.append(_pad(data, b"\0"))
        self.views.append({"buffer": 0, "byteOffset": self.at, "byteLength": len(data), **({"target": target} if target else {})})
        self.at += len(self.blobs[-1])
        return len(self.views) - 1

    def numbers(self, a, kind: int, typ: str, target: int = ARRAY, **more) -> int:
        self.accessors.append({"bufferView": self.view(np.ascontiguousarray(a).tobytes(), target), "componentType": kind, "count": len(a), "type": typ, **more})
        return len(self.accessors) - 1

    def image(self, png: bytes | str) -> dict:
        """A texture. png: the picture itself, or the name of a file beside this one."""
        self.images.append({"uri": quote(png)} if isinstance(png, str) else {"bufferView": self.view(png), "mimeType": "image/png"})
        return {"index": len(self.images) - 1}

    def primitive(self, P, N, UV, T, material: int, tangent=None, C=None, W=None) -> dict:
        """tangent: (v, 4) direction and side; C: tint; W: sway."""
        p, n, _ = to_gltf_frame(P, N, UV)
        a = {"POSITION": self.numbers(p, FLOAT, "VEC3", min=p.min(0).tolist(), max=p.max(0).tolist()), "NORMAL": self.numbers(n, FLOAT, "VEC3"),
             "TEXCOORD_0": self.numbers(np.asarray(UV, np.float32), FLOAT, "VEC2")}
        if tangent is not None:
            a["TANGENT"] = self.numbers(np.stack([tangent[:, 0], tangent[:, 2], -tangent[:, 1], tangent[:, 3]], 1).astype(np.float32), FLOAT, "VEC4")
        if C is not None and np.any(C < 0.999):
            a["COLOR_0"] = self.numbers(np.concatenate([C, np.ones((len(C), 1), np.float32)], 1).astype(np.float32), FLOAT, "VEC4")
        if W is not None and np.any(W > 0.001):
            a["_SWAY"] = self.numbers(np.asarray(W, np.float32), FLOAT, "SCALAR")
        return {"attributes": a, "indices": self.numbers(np.asarray(T, np.uint32).ravel(), UINT, "SCALAR", ELEMENT), "material": material, "mode": 4}

    def mesh(self, name: str, primitives: list[dict]) -> int:
        self.meshes.append({"name": name, "primitives": primitives})
        return len(self.meshes) - 1

    def node(self, name: str, mesh: int, move=None) -> int:
        """move: (4, 4), how the mesh is placed; its last column is the shift."""
        n = {"name": name, "mesh": mesh}
        if move is not None:
            n["matrix"] = [round(float(x), 9) + 0.0 for x in (TURNED @ np.asarray(move, float) @ TURNED.T).T.ravel()]             # glTF: column by column
        self.nodes.append(n)
        return len(self.nodes) - 1

    def save(self, path) -> int:
        """The first node is the root, all others hang on it. Returns the file size."""
        nodes = [dict(n) for n in self.nodes]
        if len(nodes) > 1:
            nodes[0]["children"] = list(range(1, len(nodes)))
        doc = {"asset": self.asset, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": nodes, "meshes": self.meshes, "materials": self.materials,
               "accessors": self.accessors, "bufferViews": self.views, "buffers": [{"byteLength": self.at}]}
        if self.images:                                  # linear, with mips
            doc |= {"images": self.images, "textures": [{"source": i, "sampler": 0} for i in range(len(self.images))],
                    "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": self.wrap, "wrapT": self.wrap}]}
        if self.used:
            doc["extensionsUsed"] = sorted(self.used)
        js = _pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")
        total = 28 + len(js) + self.at
        with open(path, "wb") as f:
            f.write(struct.pack("<III", GLB_MAGIC, 2, total) + struct.pack("<II", len(js), CHUNK_JSON) + js + struct.pack("<II", self.at, CHUNK_BIN))
            for b in self.blobs:
                f.write(b)
        return total


def write_glb(path, name: str, points_m: np.ndarray, normals: np.ndarray, uv: np.ndarray, triangles: np.ndarray, *, base_color_png: bytes | str | None = None,
              metallic_roughness_png: bytes | str | None = None, occlusion_png: bytes | str | None = None, normal_png: bytes | str | None = None,
              tangents: np.ndarray | None = None, generator: str = "patina", extras: dict | None = None) -> int:
    """Write one mesh with one primitive and one material; uv with v up. A picture is PNG bytes, or the name of a file beside this one. ``metallic_roughness_png``
    follows glTF: G = roughness, B = metallic (linear); with ``occlusion_png`` given as the same image, R = AO (ORM packing). ``normal_png``: +y up, in the
    MikkTSpace frame, with its ``tangents`` (patina.export.frames). Returns the file size."""
    g = Glb(CLAMP, generator, {**({"normal_map": NORMAL_MAP_NOTE} if normal_png is None else {}), **(extras or {})})             # atlas UVs stay inside 0..1
    pbr: dict = {}
    mat: dict = {"name": name, "pbrMetallicRoughness": pbr, "doubleSided": False}
    prim = g.primitive(points_m, normals, np.stack([uv[:, 0], 1.0 - np.asarray(uv[:, 1], np.float64)], 1), triangles, 0, tangents)
    if base_color_png is not None:
        pbr["baseColorTexture"] = g.image(base_color_png)
    if metallic_roughness_png is not None:
        pbr |= {"metallicRoughnessTexture": g.image(metallic_roughness_png), "metallicFactor": 1.0, "roughnessFactor": 1.0}
    if occlusion_png is not None:
        mat["occlusionTexture"] = dict(pbr["metallicRoughnessTexture"]) if occlusion_png is metallic_roughness_png else g.image(occlusion_png)
    if normal_png is not None:
        mat["normalTexture"] = g.image(normal_png)
    g.materials.append(mat)
    g.node(name, g.mesh(name, [prim]))
    return g.save(path)


def read_glb(path) -> tuple[dict, bytes]:
    """(JSON document, binary chunk) of a .glb; raises ValueError on a malformed file. For tests and checks."""
    data = open(path, "rb").read()
    magic, version, total = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != 2 or total != len(data):
        raise ValueError("not a glTF 2.0 binary")
    jl, jt = struct.unpack_from("<II", data, 12)
    if jt != CHUNK_JSON:
        raise ValueError("first chunk is not JSON")
    doc = json.loads(data[20:20 + jl])
    off = 20 + jl
    bl, bt = struct.unpack_from("<II", data, off)
    if bt != CHUNK_BIN:
        raise ValueError("second chunk is not BIN")
    return doc, data[off + 8:off + 8 + bl]


def accessor_array(doc: dict, binary: bytes, i: int) -> np.ndarray:
    a = doc["accessors"][i]
    v = doc["bufferViews"][a["bufferView"]]
    dt = {5126: np.float32, 5125: np.uint32}[a["componentType"]]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    arr = np.frombuffer(binary, dt, a["count"] * n, v.get("byteOffset", 0) + a.get("byteOffset", 0))
    return arr.reshape(a["count"], n) if n > 1 else arr


__all__ = ["Glb", "write_glb", "read_glb", "accessor_array", "png_bytes", "to_gltf_frame", "NORMAL_MAP_NOTE"]
