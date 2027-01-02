"""Atlas materials: the texture half of an asset recipe, evaluated on the mesh's atlas.

    from patina.mesh.pipeline import prepare_asset        # build, pack, raster, bakes
    from patina.tex.atlas import evaluate_asset
    res = evaluate_asset(state)                            # EvalResult, internals 10.3 shapes
    res.fields["albedo"], res.fields["normal"], res.material["height_range"]   # metres

What happens:

1. The asset IR's ``mesh_map`` nodes become uploads of the raster maps and bakes (``position``,
   ``normal_ws``, ids, ``coverage``, ``ao``, ``edge_convex``, ``edge_concave``, part and material masks).
2. ``triplanar_source`` nodes render their tiling recipe (``.pat``) once at the next power of two at
   or above ``scale * texel_density`` (capped at 2048) and upload its albedo, roughness, metallic and
   projected height (``H_tile * relief_tile * scale`` metres).
3. The evaluator runs the document with ``wrap=False``: lengths are metres times the atlas's texel
   density at the render size, neighbourhood filters use their island-aware forms, and the stack's
   finalize computes the normal in the runtime's per-triangle tangent frame (``atlas_normal``,
   fed by ``mesh:frame_t`` / ``mesh:frame_b`` / ``mesh:normal_ws``) and fills the gutter of every
   channel (``atlas_fill``).

The tangent frame maps are exact per triangle (from the packed mesh's UVs and positions, through the
``triangle_id`` raster map), not finite differences of the position map: that is what
``genTangSpace`` uses, so the encoded normal decodes to the intended world normal in game.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.mesh import maps as MM

F32 = np.float32
MESH_FEED_PREFIX = "mesh:"
TILE_MAX = 2048
TILE_MIN = 64
# what an atlas material's normal and gutter fill read (always uploaded when the stack needs them)
FRAME_MAPS = ("frame_t", "frame_b", "normal_ws")


@dataclass
class AtlasContext:
    """What the evaluator needs for ``wrap=False`` (``Evaluator.evaluate(atlas=...)``)."""

    texel_density: float              # texels per metre at the render size
    coverage: np.ndarray              # float32 (h, w), 1 inside an island
    island_id: np.ndarray             # uint32 (h, w), 0 in the gutter
    _eroded: list = field(default_factory=list, repr=False)

    @property
    def n_islands(self) -> int:
        return int(np.unique(self.island_id[self.island_id > 0]).size)

    @property
    def covered(self) -> int:
        return int((self.island_id > 0).sum())

    def narrow_islands(self, radius: float) -> list[int]:
        """Islands narrower than ``radius`` texels: gone after ceil(radius / 2) erosions (4-neighbour,
        each island eroded at its own border). Cached per erosion depth."""
        k = max(1, int(math.ceil(radius / 2.0)))
        isl = self.island_id
        if not self._eroded:
            self._eroded.append(isl.copy())
        while len(self._eroded) <= k:
            a = self._eroded[-1]
            keep = a.copy()
            pad = np.pad(a, 1, constant_values=0)
            for dy, dx in ((0, 1), (2, 1), (1, 0), (1, 2)):
                keep[pad[dy:dy + a.shape[0], dx:dx + a.shape[1]] != a] = 0
            self._eroded.append(keep)
        alive = set(np.unique(self._eroded[k]).tolist()) - {0}
        all_ = np.unique(isl[isl > 0]).tolist()
        return [i for i in all_ if i not in alive]


# --------------------------------------------------------------------------- tangent frame maps


def triangle_frames(mesh, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Per triangle dP/dx and dP/dy in metres per texel at ``size`` (x right, y down the image),
    float64 (T, 3) each. Degenerate UV triangles get zeros (the normal kernel then writes flat)."""
    tri = mesh.triangles.astype(np.int64)
    p = mesh.position.astype(np.float64)[tri]          # (T, 3, 3)
    uv = mesh.uv.astype(np.float64)[tri]                # (T, 3, 2) USD st (v up)
    # texel coordinates, y down: x = u * size, y = (1 - v) * size
    tx = uv[..., 0] * size
    ty = (1.0 - uv[..., 1]) * size
    du02, dv02 = tx[:, 0] - tx[:, 2], ty[:, 0] - ty[:, 2]
    du12, dv12 = tx[:, 1] - tx[:, 2], ty[:, 1] - ty[:, 2]
    dp02, dp12 = p[:, 0] - p[:, 2], p[:, 1] - p[:, 2]
    det = du02 * dv12 - dv02 * du12
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)[:, None]
    t = (dv12[:, None] * dp02 - dv02[:, None] * dp12) * inv
    b = (-du12[:, None] * dp02 + du02[:, None] * dp12) * inv
    return t, b


def frame_maps(mesh, maps, size: int) -> dict:
    """frame_t / frame_b Vec3 maps (h, w, 4) float32 through the raster's triangle_id."""
    t, b = triangle_frames(mesh, size)
    tid = np.asarray(maps["triangle_id"]).astype(np.int64)
    out = {}
    for name, arr in (("frame_t", t), ("frame_b", b)):
        m = np.zeros(tid.shape + (4,), F32)
        cov = tid > 0
        m[cov, :3] = arr[tid[cov] - 1].astype(F32)
        out[name] = m
    return out


# --------------------------------------------------------------------------- mesh feeds


FILM = {f"film_{k}": "Gray" for k in ("front", "crack", "open", "bare", "primer", "lift", "rim")}      # what has become of a film of paint (patina.mesh.pieces)
MAP_TYPES = {"position": "Vec3", "normal_ws": "Vec3", "coverage": "Gray", "part_id": "Id", "material_id": "Id",
             "island_id": "Id", "piece_id": "Id", "triangle_id": "Id", "ao": "Gray", "edge_convex": "Gray",
             "edge_concave": "Gray", "edge_touch": "Gray", "frame_t": "Vec3", "frame_b": "Vec3", "part_mask": "Gray",
             "material_mask": "Gray", "angle": "Gray", "radius": "Gray",
             "edges": "Gray", "hollows": "Gray", "corners": "Gray", "sky": "Gray", "drips": "Gray", "grain": "Vec3", "grain_end": "Gray", "lay": "Vec3", "turned": "Vec3", "pixel": "Gray", **FILM, **MM.TYPES}         # the last ones: of a shape (patina.shape.skin)


def piece_ids(mesh) -> np.ndarray:
    """One id per triangle (uint32, 1-based): the connected piece of geometry it belongs to, within its part.
    Vertices are welded by position (the frozen mesh splits them at sharp edges), so a bevelled box is one
    piece and every .array / .radial / .mirror copy that touches no other copy is a piece of its own. The
    ids follow the triangle order, so they are stable for one mesh."""
    tri = np.asarray(mesh.triangles, np.int64)
    if len(tri) == 0:
        return np.zeros(0, np.uint32)
    q = np.round(np.asarray(mesh.position, np.float64) * 1e6).astype(np.int64)
    _, weld = np.unique(q, axis=0, return_inverse=True)
    tv = weld.reshape(-1)[tri]
    parent = np.arange(int(tv.max()) + 1)

    def find(x):
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    for a, b in np.concatenate([tv[:, [0, 1]], tv[:, [1, 2]]]).tolist():
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    roots = np.array([find(v) for v in tv[:, 0].tolist()], np.int64)
    part = np.asarray(mesh.tri_part, np.int64) if getattr(mesh, "tri_part", None) is not None else 0 * roots
    _, first, inv = np.unique(np.stack([part, roots], 1), axis=0, return_index=True, return_inverse=True)
    order = np.argsort(np.argsort(first))          # number the pieces in the order they first appear
    return (order[inv.reshape(-1)] + 1).astype(np.uint32)


def axis_map(position: np.ndarray, select: str, kind: str) -> np.ndarray:
    """prop.angle / prop.radius: degrees around an axis (0 to 360, counter-clockwise looking down the axis,
    0 on +x for "z", +y for "x", +z for "y") or metres from it, per texel, from the position map."""
    axis, _, c = (select or "z;0,0,0").partition(";")
    centre = np.array([float(x) for x in c.split(",")] if c else [0.0, 0.0, 0.0], np.float64)
    p = np.asarray(position, np.float64)[..., :3] - centre
    i = "xyz".index(axis)
    u, v = p[..., (i + 1) % 3], p[..., (i + 2) % 3]
    if kind == "radius":
        return np.sqrt(u * u + v * v).astype(F32)
    return np.mod(np.degrees(np.arctan2(v, u)), 360.0).astype(F32)


class MeshFeeds:
    """Lazy numpy arrays of an AssetState at its raster size, by map name."""

    def __init__(self, state):
        self.state = state
        self.size = int(state.size)
        self._cache: dict = {}

    def get(self, name: str, select: str | None = None) -> np.ndarray:
        key = (name, select)
        if key in self._cache:
            return self._cache[key]
        st = self.state
        if name in ("frame_t", "frame_b"):
            fm = frame_maps(st.mesh, st.maps, self.size)
            self._cache[("frame_t", None)] = fm["frame_t"]
            self._cache[("frame_b", None)] = fm["frame_b"]
            return self._cache[key]
        if name == "piece_id":
            tid = np.asarray(st.maps["triangle_id"]).astype(np.int64)
            pid = piece_ids(st.mesh)
            a = np.zeros(tid.shape, np.uint32)
            cov = tid > 0
            a[cov] = pid[tid[cov] - 1]
        elif name in ("angle", "radius"):
            a = axis_map(st.maps["position"], select, name)
            a = np.where(np.asarray(st.maps["coverage"]) > 0, a, F32(0)).astype(F32)
        elif name == "part_mask":
            idx = list(st.mesh.parts).index(select) + 1
            a = (np.asarray(st.maps["part_id"]) == idx).astype(F32)
        elif name == "material_mask":
            idx = list(st.mesh.materials).index(select) + 1
            a = (np.asarray(st.maps["material_id"]) == idx).astype(F32)
        elif name == "pixel":
            a = np.full(np.asarray(st.maps["coverage"]).shape, 1 / st.layout.density_at(self.size), F32)
        elif name == "ao":
            if st.ao is None:
                raise KeyError("ao")
            a = np.asarray(st.ao.ao, F32)
        elif name in ("edge_convex", "edge_concave"):
            if st.edges is None:
                raise KeyError(name)
            a = np.asarray(st.edges[name], F32)
        elif name in MM.MEASURED:
            k = MM.key(name, select)
            maps = st.maps if k in getattr(st.maps, "maps", st.maps) else MM.of_state(st, [k])
            a = MM.value(getattr(maps, "maps", maps), name, select)
        else:
            a = np.asarray(st.maps[name])
            if MAP_TYPES[name] == "Vec3" and a.shape[-1] == 3:
                a = np.concatenate([a, np.zeros(a.shape[:2] + (1,), a.dtype)], -1)
            a = a.astype(np.uint32 if MAP_TYPES[name] == "Id" else F32)
        self._cache[key] = a
        return a

    def feed(self, name: str, select: str | None = None):
        return {"out": (self.get(name, select), MAP_TYPES[name])}


# --------------------------------------------------------------------------- triplanar tiles


def tile_size(scale: float, density: float) -> int:
    """Next power of two at or above scale * density, in [TILE_MIN, TILE_MAX]."""
    n = max(1.0, float(scale) * float(density))
    p = 1 << int(math.ceil(math.log2(n)))
    return int(min(TILE_MAX, max(TILE_MIN, p)))


_TILE_CACHE: dict = {}


def render_tile(path: Path, size: int, scale: float, device=None) -> dict:
    """The tiling material's albedo, roughness, metallic and projected height (metres) at size."""
    from patina.core.evaluator import EvaluationError, evaluate
    from patina.lang.interp import compile_file

    data = Path(path).read_bytes()
    import hashlib

    key = (hashlib.sha256(data).hexdigest(), int(size), float(scale))
    hit = _TILE_CACHE.get(key)
    if hit is not None:
        return hit
    res = compile_file(path, require_material=True)
    if not res.ok:
        bad = [d for d in res.diagnostics if d.code.startswith("E")]
        raise EvaluationError([{"code": "E304", "severity": "error",
                                "message": f"triplanar source {path} does not compile: "
                                           + "; ".join(f"{d.code} {d.message}" for d in bad[:3]),
                                "hint": "check the tiling recipe with patina check"}])
    r = evaluate(res.ir, size=(size, size), outputs=["albedo", "roughness", "metallic", "height"], device=device)
    m = r.material or {}
    lo, hi = (m.get("height_range") or [0.0, 0.0])
    relief = float(m.get("relief", 0.0) or 0.0)
    raw = F32(lo) + r.fields["height"].astype(F32) * F32(hi - lo)
    out = {"albedo": r.fields["albedo"].astype(F32), "roughness": r.fields["roughness"].astype(F32),
           "metallic": r.fields["metallic"].astype(F32),
           "height": (raw * F32(relief * float(scale))).astype(F32)}
    if len(_TILE_CACHE) > 16:
        _TILE_CACHE.clear()
    _TILE_CACHE[key] = out
    return out


# --------------------------------------------------------------------------- the runner


def atlas_context(state, size: int) -> AtlasContext:
    lay = state.layout
    return AtlasContext(texel_density=float(lay.density_at(size)),
                        coverage=np.asarray(state.maps["coverage"], F32),
                        island_id=np.asarray(state.maps["island_id"]).astype(np.uint32))


def prepare_document(doc: dict, state, base_dir: Path | None, device=None) -> tuple[dict, dict, list]:
    """The asset IR -> (evaluable document, feeds, warnings): mesh maps and triplanar tiles become
    uploads, the stack's frame maps are added."""
    from patina.core.evaluator import EvaluationError

    feeds_src = MeshFeeds(state)
    size = feeds_src.size
    density = float(state.layout.density_at(size))
    out = copy.deepcopy(doc)
    feeds: dict = {}
    warns: list = []
    nodes = []
    for name in FRAME_MAPS + ("coverage", "ao"):
        try:
            feeds[MESH_FEED_PREFIX + name] = feeds_src.feed(name)
        except KeyError:
            continue
        nodes.append({"id": MESH_FEED_PREFIX + name, "type": "__feed__", "params": {}, "inputs": {}})
    for rec in out.get("nodes", []):
        t = rec.get("type")
        if t == "mesh_map":
            p = rec.get("params") or {}
            try:
                feeds[rec["id"]] = feeds_src.feed(p["map"], p.get("select"))
            except (KeyError, ValueError):
                raise EvaluationError([{"code": "E410", "severity": "error", "node": rec["id"],
                                        "message": f"the mesh has no map {p.get('map')!r}"
                                                   + (f" ({p.get('select')!r})" if p.get("select") else ""),
                                        "hint": "bake it: mesh(bake=[...])"}]) from None
            rec["type"] = "__feed__"
        elif t == "triplanar_source":
            p = rec.get("params") or {}
            src = Path(p["path"])
            if not src.is_absolute() and base_dir is not None:
                src = base_dir / src
            if not src.is_file():
                raise EvaluationError([{"code": "E304", "severity": "error", "node": rec["id"],
                                        "message": f"triplanar source {p['path']!r} not found ({src})",
                                        "hint": "paths are relative to the asset recipe's folder"}])
            n = tile_size(p["scale"], density)
            tile = render_tile(src, n, p["scale"], device=device)
            feeds[rec["id"]] = {"albedo": (tile["albedo"], "Color"), "roughness": (tile["roughness"], "Gray"),
                                "metallic": (tile["metallic"], "Gray"), "height": (tile["height"], "Gray")}
            rec["type"] = "__feed__"
        nodes.append(rec)
    out["nodes"] = nodes
    out["atlas_feeds"] = sorted(k for k in feeds if k.startswith(MESH_FEED_PREFIX))
    return out, feeds, warns


def evaluate_asset(state, size: int | None = None, *, device=None, outputs=None, fill_gutter: bool = True,
                   profile: bool = False):
    """Evaluate the asset's atlas material on its mesh. ``state``: an AssetState
    (``patina.mesh.pipeline``) whose maps were rasterised at ``size`` (default: state.size).

    Returns an EvalResult: ``fields`` in the internals 10.3 shapes (normal: unit tangent XYZ,
    DirectX, +y down the image), every channel gutter-filled; ``material`` with
    ``height_range`` and ``depth`` in metres and ``wrap: False``."""
    from patina.core.evaluator import EvaluationError, get_evaluator

    if state.maps is None:
        raise ValueError("the asset state has no raster maps")
    size = int(size or state.size)
    if size != int(state.size):
        raise ValueError(f"the asset state is rasterised at {state.size}, not {size}")
    doc = state.ir
    if not any(r.get("type") == "material" for r in doc.get("nodes", [])) and outputs is None:
        raise EvaluationError([{"code": "E209", "severity": "error",
                                "message": "the asset has no material(...)",
                                "hint": "add material(wrap=False, base=..., layers=[...])"}])
    base_dir = Path(state.file).parent if state.file else None
    flat, feeds, warns = prepare_document(doc, state, base_dir, device=device)
    if not fill_gutter:
        flat["atlas_fill"] = False
    ctx = atlas_context(state, size)
    ev, dwarn = get_evaluator(device)
    res = ev.evaluate(flat, size=(size, size), outputs=outputs, feeds=feeds, atlas=ctx, profile=profile)
    res.warnings = dwarn + warns + res.warnings
    # marks and noise finer than the texels at this size: W311, W210 causes, octave notes
    from patina.tex import atlas_notes

    notes = atlas_notes.apply(doc, res.material, res.warnings, float(state.layout.density_at(size)), size,
                              int(state.layout.resolution))
    res.stats = dict(res.stats or {}, subtexel_notes=notes)
    return res


def fits_up_to(step_bytes: int, size: int, budget_at) -> int:
    """The largest power-of-two size at which a step that needs ``step_bytes`` at ``size`` (it grows with the
    texel count) fits ``budget_at(size)``; at least 64."""
    n = 64
    for k in range(6, 14):
        s2 = 1 << k
        if step_bytes * (s2 / size) ** 2 <= budget_at(s2):
            n = s2
    return n
