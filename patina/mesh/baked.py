"""`patina bake FILE`: the standard maps of a mesh as pictures, for a Patina shape (.py), an .asset, or a mesh from elsewhere (.glb .gltf .obj .usd .npz).

    normal              the finished surface's own bumps, in the space of the picture (y up); flat where the texture has none
    world_normal        which way the surface looks: red, green, blue = x, y, z (z is up), 0.5 = square to it
    id                  a colour of its own for each part (or stuff, or loose piece)
    ambient_occlusion   white = open, black = shut in
    curvature           grey = flat, brighter = edges, darker = hollows; the same grey on every object
    position            red, green, blue = x, y, z over the box round the whole object
    thickness           black = thin, white = as thick as the given limit or thicker
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.mesh import maps as MM

SEVEN = ("normal", "world_normal", "id", "ambient_occlusion", "curvature", "position", "thickness")
MORE = ("convexity", "concavity", "runs", "part_id", "piece_id", "island_id", "coverage")
OWN = 1024                                               # pixels, unless one asks for others
PAD = 16                                                 # pixels that each piece is carried on over its border, at 1024


@dataclass
class Sheet:
    """One picture's worth of a mesh: its triangles laid out, and everything round them."""

    name: str
    mesh: object                                         # patina.mesh.frozen.FrozenMesh, with its layout
    density: object                                      # size -> pixels per metre
    whole: list
    shape: str                                           # which mesh and which layout, for what is remembered
    finish: object = None                                # size -> the tangent space normals of the finished texture (y down), or None
    ids: np.ndarray | None = None                        # (t,) number of the colour of each triangle
    maps: dict = field(default_factory=dict)

    def raster(self, size: int) -> dict:
        from patina.mesh import raster as R

        if not self.maps or len(self.maps["coverage"]) != size:
            self.maps = dict(R.rasterize(self.mesh, size).maps)
        return self.maps

    def measured(self, size: int, name: str, select: str | None) -> np.ndarray:
        m, k = self.raster(size), MM.key(name, select)
        if k not in m:
            m |= MM.kept(self.shape, m, MM.facing(self.mesh.position, self.mesh.triangles), self.whole, [k], float(self.density(size)))
        return MM.value(m, name, select)


def asked(text: str) -> tuple[str, str | None]:
    """"curvature", "curvature:0.004", "curvature:medium" -> (name, metres)."""
    name, _, by = text.strip().partition(":")
    if name not in SEVEN + MORE:
        raise ValueError(f'there is no map "{name}"; maps: ' + ", ".join(SEVEN) + "; also " + ", ".join(MORE))
    if name not in MM.MEASURED:
        if by:
            raise ValueError(f"{name} takes no radius")
        return name, None
    try:
        v = [float(by)] if by and by not in MM.SIZES else [by] if by else []
    except ValueError:
        v = [by]
    s = MM.asked(name, v)
    if s.startswith("!"):
        raise ValueError(s[1:])
    return name, s or None


def file_name(name: str, select: str | None) -> str:
    if select is None or float(select) == MM.MEASURED[name][1]:
        return name
    return f"{name}_{float(select) * 1000:g}mm"


COLOURS = np.array([[230, 60, 70], [60, 170, 75], [70, 110, 220], [245, 215, 50], [150, 70, 190], [245, 140, 50], [70, 215, 235], [240, 90, 200], [190, 230, 70], [160, 100, 50],
                    [250, 190, 200], [40, 130, 130], [215, 190, 250], [130, 30, 40], [170, 255, 195], [128, 128, 30], [255, 215, 180], [40, 50, 130], [235, 235, 235], [110, 110, 120]], np.uint8)


def colour_of(i: np.ndarray) -> np.ndarray:
    """A colour for each number from 1 up; after the twenty that anybody can tell apart they go on round the circle."""
    i = np.asarray(i, np.int64) - 1
    a = np.maximum(i - len(COLOURS), 0)
    h, v = (a * 0.61803398875 % 1.0) * 6, 0.55 + 0.45 * (a % 3) / 2
    f = np.stack([np.clip(np.abs((h + k) % 6 - 3) - 1, 0, 1) for k in (0, 4, 2)], -1)
    far = np.round(255 * v[..., None] * (0.25 + 0.75 * f)).astype(np.uint8)
    return np.where((i < len(COLOURS))[..., None], COLOURS[np.clip(i, 0, len(COLOURS) - 1)], far)


def picture(s: Sheet, size: int, name: str, select: str | None) -> np.ndarray:
    """One map as numbers of 0 to 1 (h, w) or (h, w, 3), the background as it was."""
    m = s.raster(size)
    on = np.asarray(m["coverage"]) > 0
    if name == "normal":
        got = s.finish(size) if s.finish else None
        n = np.zeros((size, size, 3), np.float32) + np.array([0, 0, 1], np.float32) if got is None else np.asarray(got, np.float32)[..., :3] * np.array([1, -1, 1], np.float32)
        return 0.5 + 0.5 * n
    if name == "world_normal":
        return np.where(on[..., None], 0.5 + 0.5 * np.asarray(m["normal_ws"], np.float32)[..., :3], 0.5)
    if name == "position":
        return s.measured(size, "position_normalized", None)[..., :3]
    if name == "id" and s.ids is not None:
        t = np.asarray(m["triangle_id"]).astype(np.int64)
        return np.where((t > 0)[..., None], colour_of(s.ids[np.maximum(t - 1, 0)]), 0) / 255
    if name in ("id", "part_id", "island_id", "piece_id"):
        if name == "piece_id":
            from patina.tex.atlas import piece_ids

            t = np.asarray(m["triangle_id"]).astype(np.int64)
            i = np.where(t > 0, piece_ids(s.mesh)[np.maximum(t - 1, 0)], 0)
        else:
            i = np.asarray(m["part_id" if name == "id" else name]).astype(np.int64)
        return np.where((i > 0)[..., None], colour_of(np.maximum(i, 1)), 0) / 255
    if name == "coverage":
        return on.astype(np.float32)
    a = s.measured(size, name, select)
    a = a / float(select or MM.MEASURED[name][1]) if name == "thickness" else a
    return np.where(on, a, {"curvature": 0.5, "ambient_occlusion": 1.0}.get(name, 0.0)).astype(np.float32)


def carried_on(a: np.ndarray, on: np.ndarray, pad: int) -> np.ndarray:
    """Each piece goes on over its border, so that no background shows at a seam when the picture gets smaller."""
    from scipy.ndimage import distance_transform_edt

    far, (y, x) = distance_transform_edt(~on, return_indices=True)
    near = (far > 0) & (far <= pad)
    out = a.copy()
    out[near] = a[y[near], x[near]]
    return out


def as_picture(name: str, a: np.ndarray) -> np.ndarray:
    """16 bits a channel for what is a measure, 8 for colours that only tell parts apart."""
    if name in ("id", "part_id", "island_id", "piece_id", "coverage", "normal"):
        return np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
    return np.round(np.clip(a, 0, 1) * 65535).astype(np.uint16)


# ------------------------------------------------------------------ where the mesh comes from


def of_model(M, own_uv: bool = True) -> list[Sheet]:
    """The sheets of a shape or of a mesh from elsewhere, one for each stuff. A stuff that has aged keeps the layout of its texture, a mesh from elsewhere its own one if that is fit for it."""
    from patina.shape.skin import Skin

    solid = [m for m in M.meshes if not m.about.clear]
    whole, shaded = [(np.asarray(m.P), np.asarray(m.T)) for m in solid], [np.asarray(m.N) for m in solid]
    big = float(np.linalg.norm(np.ptp(np.concatenate([p for p, _ in whole or [(m.P, 0) for m in M.meshes]]), axis=0)))
    names = list(dict.fromkeys(n for m in M.meshes for n, _, _ in m.parts))
    out = []
    for m in M.meshes:
        if m.about.clear:
            continue
        ids = np.zeros(len(m.T), np.int64)
        for n, a, b in m.parts:
            ids[a:b] = names.index(n) + 1
        s, finish = m.skin, None
        if s is None:
            s = Skin(m.name, "", Path("."), np.asarray(m.P), np.asarray(m.N), np.asarray(m.T).astype(np.int64), m.parts, whole, shaded, 0.004, float(np.clip(0.0003 * big, 0.0001, 0.001)))
            brought = own_layout(m, s) if own_uv and m.about.brought else None
            if brought is not None:
                s.__dict__["layout"] = brought
        else:
            finish = lambda size, s=s: s.evaluate(size).fields["normal"]  # noqa: E731
        lay = s.layout
        out.append(Sheet(m.name, lay.mesh, lay.density_at, s.whole, s.shape_key + ("o" if getattr(lay, "own", False) else ""), finish, ids))
    return out


def own_layout(m, s):
    """The layout that a mesh brought along, when each place has a place of its own on it; else None."""
    from types import SimpleNamespace

    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    from patina.mesh import raster as R
    from patina.mesh.frozen import FrozenMeshError, from_arrays

    uv, T, P = np.asarray(m.UV, np.float32), np.asarray(m.T).astype(np.int64), np.asarray(m.P, np.float32)
    if not len(uv) or uv.min() < -1e-4 or uv.max() > 1 + 1e-4 or np.ptp(uv, axis=0).min() < 1e-3:
        return None
    n = len(P)
    _, piece = connected_components(coo_matrix((np.ones(2 * len(T)), (np.concatenate([T[:, 0], T[:, 1]]), np.concatenate([T[:, 1], T[:, 2]]))), (n, n)), directed=False)
    isle = np.unique(piece[T[:, 0]], return_inverse=True)[1].astype(np.uint32) + 1
    up = np.clip(np.stack([uv[:, 0], 1 - uv[:, 1]], 1), 0, 1)
    e, f = up[T[:, 1]] - up[T[:, 0]], up[T[:, 2]] - up[T[:, 0]]
    flat = float(np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum() / 2)
    real = float(np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1).sum() / 2)
    none = {"sharp_segments": np.zeros((0, 6), np.float32), "sharp_convex": np.zeros(0, np.uint32), "sharp_part": np.zeros(0, np.uint32), "sharp_normals": np.zeros((0, 6), np.float32)}
    try:
        mesh = from_arrays({"position": P, "normal": np.asarray(m.N, np.float32), "xref": np.arange(n, dtype=np.uint32), "uv": up, "triangles": T.astype(np.uint32), "tri_island": isle,
                            "tri_part": np.ones(len(T), np.uint32) * 0, "tri_material": np.zeros(len(T), np.uint32), **none}, {"parts": [m.name], "materials": [m.name]})
        r = R.rasterize(mesh, 512)
    except (FrozenMeshError, R.RasterError):
        return None
    if flat <= 0 or real <= 0 or r.overlap_texels > 0.02 * max(r.covered_texels, 1):
        return None
    per = math.sqrt(flat / real)
    return SimpleNamespace(mesh=mesh, density_at=lambda size: per * size, own=True)


def of_asset(st) -> list[Sheet]:
    """The sheet of an .asset (patina.mesh.pipeline.AssetState)."""
    import hashlib

    h = hashlib.sha256()
    for a in (st.mesh.position, st.mesh.normal, st.mesh.triangles, st.mesh.uv):
        h.update(np.ascontiguousarray(a).tobytes())

    def finish(size):
        from patina.tex.atlas import evaluate_asset

        return None if not st.ir.get("nodes") else evaluate_asset(st, size, outputs=["normal"]).fields["normal"]

    return [Sheet("", st.mesh, st.layout.density_at, [(st.mesh.position, st.mesh.triangles)], h.hexdigest()[:32], finish, np.asarray(st.mesh.tri_part).astype(np.int64) + 1)]


# ------------------------------------------------------------------ on the object


def on_object(sheets: list[Sheet], pictures: list[list[np.ndarray]], yaw: float = 28, pitch: float = 24, width: int = 1280, height: int = 960) -> list[np.ndarray]:
    """The maps as they lie on the thing, without any light: each pixel shows the value itself. pictures: for each map one per sheet, 0 to 1."""
    from patina.mesh.rays import Scene

    meshes = [s.mesh for s in sheets]
    sc = Scene([(m.position, m.triangles) for m in meshes])
    a, b = math.radians(yaw), math.radians(pitch)
    to = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])
    right = np.cross([0, 0, 1.0], to)
    right /= np.linalg.norm(right)
    up = np.cross(to, right)
    lo, hi = sc.lo, sc.hi
    c = np.array([[(lo, hi)[i & 1][0], (lo, hi)[i >> 1 & 1][1], (lo, hi)[i >> 2 & 1][2]] for i in range(8)]) - sc.mid
    half = 1.06 * max(np.abs(c @ up).max(), np.abs(c @ right).max() * height / width)
    far = float(np.linalg.norm(hi - lo)) * 1.2 + 0.01
    first = np.cumsum([0] + [len(m.triangles) for m in meshes])
    totals = [np.zeros((height * width, 3), np.float32) for _ in pictures]
    ground = np.array([0.10, 0.11, 0.13], np.float32)
    for k in range(4):
        dx, dy = ((0.125, 0.375), (0.375, -0.125), (-0.125, -0.375), (-0.375, 0.125))[k]
        x, y = np.meshgrid((np.arange(width) + 0.5 + dx - width / 2) * 2 * half / height, (height / 2 - np.arange(height) - 0.5 - dy) * 2 * half / height)
        start = sc.mid + to * far / 2 + x.reshape(-1, 1) * right + y.reshape(-1, 1) * up
        _, tri, w = sc.hits(start, np.broadcast_to(-to, start.shape), 2 * far)
        there = []
        for i, m in enumerate(meshes):
            j = np.flatnonzero((tri >= first[i]) & (tri < first[i + 1]))
            there.append((j, np.einsum("nc,ncd->nd", w[j], np.asarray(m.uv, np.float64)[np.asarray(m.triangles, np.int64)[tri[j] - first[i]]])))
        for total, pics in zip(totals, pictures, strict=True):
            got = np.tile(ground, (len(tri), 1))
            for (j, uv), pic in zip(there, pics, strict=True):
                n = pic.shape[0]
                v = pic[np.clip(((1 - uv[:, 1]) * n).astype(int), 0, n - 1), np.clip((uv[:, 0] * n).astype(int), 0, n - 1)]
                got[j] = v[:, None] if v.ndim == 1 else v
            total += got / 4
    sc.close()
    return [np.round(np.clip(total.reshape(height, width, 3), 0, 1) * 255).astype(np.uint8) for total in totals]


# ------------------------------------------------------------------ all of it


def write(sheets: list[Sheet], out: Path, wanted: list[tuple[str, str | None]], size: int, *, raw: bool = False, look: bool = True, names: list[str] | None = None, view=(28, 24)) -> tuple[list[Path], dict]:
    """The pictures of all sheets: OUT/curvature.png, with several stuffs OUT/STUFF/curvature.png, and OUT/on_object/curvature.png as it looks on the thing."""
    from patina.export.png import write_png

    out.mkdir(parents=True, exist_ok=True)
    files, shown = [], {}
    for s in sheets:
        folder = out if len(sheets) == 1 else out / (re.sub(r"[^A-Za-z0-9_\-]+", "_", s.name) or "stuff")
        folder.mkdir(exist_ok=True)
        on = np.asarray(s.raster(size)["coverage"]) > 0
        for name, select in wanted:
            a = carried_on(picture(s, size, name, select), on, max(2, PAD * size // 1024))
            f = folder / f"{file_name(name, select)}.png"
            write_png(f, as_picture(name, a))
            files.append(f)
            if raw:
                v = s.measured(size, name, select) if name in MM.MEASURED else np.asarray(s.raster(size)["position"])[..., :3] if name == "position" else a
                np.save(f.with_suffix(".npy"), v, allow_pickle=False)
                files.append(f.with_suffix(".npy"))
            if look:
                shown.setdefault(file_name(name, select), []).append(a)
        s.maps = {}                                      # a gigabyte at the largest size
    if shown:
        (out / "on_object").mkdir(exist_ok=True)
        for k, im in zip(shown, on_object(sheets, list(shown.values()), *view), strict=True):
            f = out / "on_object" / f"{k}.png"
            write_png(f, im)
            files.append(f)
    legend = {n: "#%02x%02x%02x" % tuple(int(x) for x in colour_of(np.array([i + 1]))[0]) for i, n in enumerate(names or [])}
    if any(n == "id" for n, _ in wanted) and legend:
        f = out / "id.json"
        f.write_text(json.dumps(legend, indent=1) + "\n", encoding="utf-8")
        files.append(f)
    return files, legend


__all__ = ["MORE", "SEVEN", "Sheet", "asked", "file_name", "of_asset", "of_model", "on_object", "picture", "write"]
