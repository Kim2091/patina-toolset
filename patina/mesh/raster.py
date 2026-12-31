"""The wgpu UV-space raster of the exact maps (docs/mesh-uv.md).

``rasterize(mesh, size)`` samples a packed frozen mesh (one with ``uv``) at every texel centre of
a ``size x size`` atlas and returns ``RasterMaps``:

| Map           | Field type | Storage       | Value
|---------------|------------|---------------|--------------------------------------------------
| ``position``  | Vec3       | rgba32float   | metres, barycentric interpolation of the corners; W = 0
| ``normal_ws`` | Vec3       | rgba32float   | interpolated split corner normals, renormalised; W = 0
| ``part_id``   | Id         | r32uint       | ``tri_part + 1`` (0 = gutter)
| ``material_id`` | Id       | r32uint       | ``tri_material + 1`` (0 = gutter)
| ``island_id`` | Id         | r32uint       | ``tri_island`` (1-based; 0 = gutter)
| ``coverage``  | Gray       | r32float      | 1 inside a triangle, 0 in the gutter
| ``triangle_id`` | Id       | r32uint       | triangle index + 1 (0 = gutter)

Gutter texels are 0 in every map. Arrays follow internals 3.4 (row 0 = top, ``(h, w)`` or
``(h, w, 4)``), so they feed the evaluator directly (``RasterMaps.feeds()``).

How (two compute passes, no hardware rasteriser, so the rule is the same on every device):
1. One workgroup per triangle tests the texel centres in its bounding box with the top-left fill rule
   in exact integer arithmetic: vertices snapped to 1/256 texel, edge functions as exact 64-bit
   products (``patina/mesh/wgsl/uv_common.wgsl``), so no driver's floating-point contraction can
   cover a shared edge twice or not at all. Per covered centre it adds 1 to a count buffer and keeps
   the largest triangle number in an owner buffer (atomics in storage buffers: a bake pass, not a
   texture node, so the node rule against atomics does not apply).
2. One invocation per texel reads its owner and writes the maps from barycentric weights at the
   texel centre.

``overlap`` on the result is the count map: a texel with count > 1 is covered by more than one
triangle. At the pack resolution a correct atlas has none (``overlap_texels == 0``); W420 otherwise.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic
from patina.mesh.frozen import FrozenMesh

WGSL_DIR = Path(__file__).parent / "wgsl"
MAX_SIZE = 4096        # count + owner buffers: 4 bytes a texel each, under lavapipe's 128 MiB binding
MIN_SIZE = 16
GROUPS_X = 65535

MAP_TYPES = {
    "position": "Vec3",
    "normal_ws": "Vec3",
    "part_id": "Id",
    "material_id": "Id",
    "island_id": "Id",
    "coverage": "Gray",
    "triangle_id": "Id",
}
_ORDER = ("position", "normal_ws", "part_id", "material_id", "island_id", "coverage", "triangle_id")
_FORMATS = {"Vec3": "rgba32float", "Gray": "r32float", "Id": "r32uint"}


class RasterError(ValueError):
    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = diagnostics
        super().__init__("; ".join(f"{d.code} {d.message}" for d in diagnostics))


@dataclass
class RasterMaps:
    size: int
    maps: dict[str, np.ndarray]           # name -> array (internals 3.4 shapes and dtypes)
    overlap: np.ndarray                   # (h, w) uint32: triangles covering each texel centre
    adapter: str = ""
    warnings: list[Diagnostic] = field(default_factory=list)

    @property
    def types(self) -> dict[str, str]:
        return dict(MAP_TYPES)

    @property
    def overlap_texels(self) -> int:
        return int(np.count_nonzero(self.overlap > 1))

    @property
    def covered_texels(self) -> int:
        return int(np.count_nonzero(self.maps["coverage"]))

    def __getitem__(self, name: str) -> np.ndarray:
        return self.maps[name]

    def feeds(self, names=None) -> dict:
        """``{name: (array, field type)}`` for an evaluator ``__feed__`` node."""
        return {n: (self.maps[n], MAP_TYPES[n]) for n in (names or _ORDER)}

    def hashes(self) -> dict[str, str]:
        """sha256 of each map's bytes (dtype and shape included)."""
        out = {}
        for n in _ORDER:
            a = np.ascontiguousarray(self.maps[n])
            h = hashlib.sha256(f"{a.dtype}{a.shape}".encode())
            h.update(a.tobytes())
            out[n] = h.hexdigest()
        return out


# ------------------------------------------------------------------ host side


def _wgsl(name: str) -> str:
    return (WGSL_DIR / name).read_text()


FRAC_BITS = 8
FRAC = 1 << FRAC_BITS      # fixed-point steps per texel


def vertex_texels(mesh: FrozenMesh, size: int) -> np.ndarray:
    """Per-vertex image texel coordinates (x right, y down), float64, before snapping."""
    uv = mesh.uv.astype(np.float64)
    return np.stack([uv[:, 0] * size, (1.0 - uv[:, 1]) * size], axis=1)


def vertex_fixed(mesh: FrozenMesh, size: int) -> np.ndarray:
    """The raster's exact input: texel coordinates snapped to 1/256 texel, int32. A cut-out of a picture
    has triangles that reach far beyond it (at most 2^29 steps, so that differences fit). A texel centre (x + 0.5, y + 0.5) is (256 x + 128, 256 y + 128) on this grid."""
    f = np.rint(vertex_texels(mesh, size) * FRAC)
    return np.clip(f, -(1 << 29), 1 << 29).astype(np.int32)


def _check(mesh: FrozenMesh, size) -> None:
    errs = []
    if mesh.uv is None or mesh.tri_island is None:
        errs.append(Diagnostic("E435", "the mesh has no atlas yet (no uv); pack it with "
                               "patina.mesh.uv.pack first"))
    if not (isinstance(size, (int, np.integer)) and MIN_SIZE <= size <= MAX_SIZE):
        errs.append(Diagnostic("E434", f"raster size {size!r} is outside {MIN_SIZE}..{MAX_SIZE} texels",
                               hint="the UV-space raster keeps two 4-byte buffers per texel; render "
                                    "larger atlases from a 4096 raster"))
    if errs:
        raise RasterError(errs)


_PIPELINES: dict = {}


def _pipelines(device):
    key = id(device)
    hit = _PIPELINES.get(key)
    if hit is not None and hit[0] is device:
        return hit[1]
    import wgpu

    common = _wgsl("uv_common.wgsl")
    S = wgpu.ShaderStage.COMPUTE
    B = wgpu.BufferBindingType
    base = [
        {"binding": 0, "visibility": S, "buffer": {"type": B.uniform}},
        {"binding": 1, "visibility": S, "buffer": {"type": B.read_only_storage}},
        {"binding": 2, "visibility": S, "buffer": {"type": B.read_only_storage}},
    ]
    count_bgl = device.create_bind_group_layout(entries=base + [
        {"binding": 3, "visibility": S, "buffer": {"type": B.storage}},
        {"binding": 4, "visibility": S, "buffer": {"type": B.storage}},
    ])
    resolve_bgl0 = device.create_bind_group_layout(entries=base + [
        {"binding": 3, "visibility": S, "buffer": {"type": B.read_only_storage}},
        {"binding": 4, "visibility": S, "buffer": {"type": B.read_only_storage}},
        {"binding": 5, "visibility": S, "buffer": {"type": B.read_only_storage}},
    ])
    fmts = [_FORMATS[MAP_TYPES[n]] for n in _ORDER] + ["r32uint"]
    resolve_bgl1 = device.create_bind_group_layout(entries=[
        {"binding": i, "visibility": S,
         "storage_texture": {"access": wgpu.StorageTextureAccess.write_only, "format": f,
                             "view_dimension": wgpu.TextureViewDimension.d2}}
        for i, f in enumerate(fmts)])
    count_mod = device.create_shader_module(label="uv_count", code=common + "\n" + _wgsl("uv_count.wgsl"))
    resolve_mod = device.create_shader_module(label="uv_resolve",
                                              code=common + "\n" + _wgsl("uv_resolve.wgsl"))
    count_pipe = device.create_compute_pipeline(
        label="uv_count", layout=device.create_pipeline_layout(bind_group_layouts=[count_bgl]),
        compute={"module": count_mod, "entry_point": "count_main"})
    resolve_pipe = device.create_compute_pipeline(
        label="uv_resolve",
        layout=device.create_pipeline_layout(bind_group_layouts=[resolve_bgl0, resolve_bgl1]),
        compute={"module": resolve_mod, "entry_point": "resolve_main"})
    out = (count_pipe, count_bgl, resolve_pipe, resolve_bgl0, resolve_bgl1, fmts)
    _PIPELINES[key] = (device, out)
    return out


def rasterize(mesh: FrozenMesh, size: int, device=None) -> RasterMaps:
    """Rasterise the packed ``mesh`` at ``size x size`` texels. See the module docstring."""
    _check(mesh, size)
    import wgpu

    from patina.core.evaluator import read_texture
    from patina.core.registry import field_type

    adapter = ""
    warnings: list[Diagnostic] = []
    if device is None:
        from patina.core.device import default_device

        rec, device, w = default_device()
        adapter = rec.device
        warnings += [Diagnostic(d["code"], d["message"], d.get("hint"), data=d.get("data")) for d in w]
    count_pipe, count_bgl, resolve_pipe, bgl0, bgl1, fmts = _pipelines(device)

    T = mesh.n_triangles
    texels = vertex_fixed(mesh, size)
    tris = np.zeros((T, 2, 4), np.uint32)
    tris[:, 0, :3] = mesh.triangles
    tris[:, 1, 0] = mesh.tri_part + 1
    tris[:, 1, 1] = mesh.tri_material + 1
    tris[:, 1, 2] = mesh.tri_island
    verts = np.zeros((mesh.n_vertices, 2, 4), np.float32)
    verts[:, 0, :3] = mesh.position
    verts[:, 1, :3] = mesh.normal
    groups_x = min(T, GROUPS_X)
    groups_y = (T + GROUPS_X - 1) // GROUPS_X
    params = np.array([size, size, T, groups_x], np.uint32)

    BU = wgpu.BufferUsage
    d = device

    def buf(data, usage=BU.STORAGE):
        return d.create_buffer_with_data(data=np.ascontiguousarray(data).tobytes(), usage=usage)

    u_params = buf(params, BU.UNIFORM)
    b_uv = buf(texels)
    b_tris = buf(tris)
    b_verts = buf(verts)
    n = size * size * 4
    b_counts = d.create_buffer(size=n, usage=BU.STORAGE)   # created zeroed (WebGPU)
    b_owner = d.create_buffer(size=n, usage=BU.STORAGE)

    U = wgpu.TextureUsage
    texs = [d.create_texture(size=(size, size, 1), format=f,
                             usage=U.STORAGE_BINDING | U.TEXTURE_BINDING | U.COPY_SRC | U.COPY_DST)
            for f in fmts]

    def e(binding, b):
        return {"binding": binding, "resource": {"buffer": b, "offset": 0, "size": b.size}}

    bg_count = d.create_bind_group(layout=count_bgl, entries=[
        e(0, u_params), e(1, b_uv), e(2, b_tris), e(3, b_counts), e(4, b_owner)])
    bg0 = d.create_bind_group(layout=bgl0, entries=[
        e(0, u_params), e(1, b_uv), e(2, b_tris), e(3, b_owner), e(4, b_counts), e(5, b_verts)])
    bg1 = d.create_bind_group(layout=bgl1, entries=[
        {"binding": i, "resource": t.create_view()} for i, t in enumerate(texs)])

    enc = d.create_command_encoder(label="uv_raster")
    cp = enc.begin_compute_pass(label="uv_count")
    cp.set_pipeline(count_pipe)
    cp.set_bind_group(0, bg_count)
    cp.dispatch_workgroups(groups_x, groups_y, 1)
    cp.end()
    rp = enc.begin_compute_pass(label="uv_resolve")
    rp.set_pipeline(resolve_pipe)
    rp.set_bind_group(0, bg0)
    rp.set_bind_group(1, bg1)
    rp.dispatch_workgroups((size + 7) // 8, (size + 7) // 8, 1)
    rp.end()
    d.queue.submit([enc.finish()])

    maps = {}
    for name, tex in zip(_ORDER, texs):
        maps[name] = read_texture(d, tex, field_type(MAP_TYPES[name]))
    overlap = read_texture(d, texs[-1], field_type("Id"))
    # destroy after the submit that used them (internals 3.5)
    for t in texs:
        t.destroy()
    for b in (u_params, b_uv, b_tris, b_verts, b_counts, b_owner):
        b.destroy()

    res = RasterMaps(size=size, maps=maps, overlap=overlap, adapter=adapter, warnings=warnings)
    if res.overlap_texels:
        ys, xs = np.nonzero(overlap > 1)
        res.warnings.append(Diagnostic(
            "W420", f"UV overlap: {res.overlap_texels} texel centres are covered by more than one "
            f"triangle at {size} x {size} (first at x={int(xs[0])}, y={int(ys[0])})",
            hint="the atlas is packed at its own resolution; below it islands may share texels. At "
                 "the pack resolution this is a patina bug",
            data={"texels": res.overlap_texels, "size": size}))
    return res


# ------------------------------------------------------------------ numpy reference


def _edge(a, b, p):
    """Exact int64 edge function (b - a) x (p - a) (mirrors uv_common.wgsl)."""
    return (b[0] - a[0]) * (p[..., 1] - a[1]) - (b[1] - a[1]) * (p[..., 0] - a[0])


def _top_left(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (dy == 0 and dx > 0) or dy < 0


def reference_owner(mesh: FrozenMesh, size: int) -> tuple[np.ndarray, np.ndarray]:
    """CPU reference of pass 1, exact (int64 on the same snapped grid): (owner, count).

    ``owner`` is triangle + 1 (largest wins), ``count`` the triangles per texel centre. The GPU
    result must equal it bit for bit on every device.
    """
    tx = vertex_fixed(mesh, size).astype(np.int64)
    owner = np.zeros((size, size), np.uint32)
    count = np.zeros((size, size), np.uint32)
    for t, (i0, i1, i2) in enumerate(mesh.triangles):
        a, b, c = tx[i0], tx[i1], tx[i2]
        area = _edge(a, b, c[None])[0]
        if area == 0:
            continue
        if area < 0:
            b, c = c, b
        lo = np.minimum(np.minimum(a, b), c)
        hi = np.maximum(np.maximum(a, b), c)
        x0 = max(-((-(lo[0] - FRAC // 2)) // FRAC), 0)
        x1 = min((hi[0] - FRAC // 2) // FRAC, size - 1)
        y0 = max(-((-(lo[1] - FRAC // 2)) // FRAC), 0)
        y1 = min((hi[1] - FRAC // 2) // FRAC, size - 1)
        if x1 < x0 or y1 < y0:
            continue
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        p = np.stack([xs * FRAC + FRAC // 2, ys * FRAC + FRAC // 2], axis=-1).astype(np.int64)
        ok = np.ones(xs.shape, bool)
        for u, v in ((a, b), (b, c), (c, a)):
            ev = _edge(u, v, p)
            ok &= (ev > 0) | ((ev == 0) & _top_left(u, v))
        yy, xx = ys[ok], xs[ok]
        count[yy, xx] += 1
        owner[yy, xx] = np.maximum(owner[yy, xx], t + 1)
    return owner, count


def reference_maps(mesh: FrozenMesh, owner: np.ndarray) -> dict[str, np.ndarray]:
    """Float64 reference of pass 2 for a given owner map (position and normal_ws as (h, w, 3))."""
    size = owner.shape[0]
    tx = vertex_fixed(mesh, size).astype(np.float64) / FRAC
    ys, xs = np.nonzero(owner)
    t = owner[ys, xs].astype(np.int64) - 1
    tri = mesh.triangles[t].astype(np.int64)
    a, b, c = tx[tri[:, 0]], tx[tri[:, 1]], tx[tri[:, 2]]
    p = np.stack([xs + 0.5, ys + 0.5], axis=1)

    def ef(u, v):
        return (v[:, 0] - u[:, 0]) * (p[:, 1] - u[:, 1]) - (v[:, 1] - u[:, 1]) * (p[:, 0] - u[:, 0])

    w = np.stack([ef(b, c), ef(c, a), ef(a, b)], axis=1)
    lam = w / w.sum(axis=1, keepdims=True)
    P = mesh.position.astype(np.float64)
    N = mesh.normal.astype(np.float64)
    pos = np.einsum("ik,ikj->ij", lam, P[tri])
    nrm = np.einsum("ik,ikj->ij", lam, N[tri])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    out = {"position": np.zeros((size, size, 3)), "normal_ws": np.zeros((size, size, 3)),
           "part_id": np.zeros((size, size), np.uint32), "material_id": np.zeros((size, size), np.uint32),
           "island_id": np.zeros((size, size), np.uint32), "coverage": np.zeros((size, size), np.float32),
           "triangle_id": owner.copy()}
    out["position"][ys, xs] = pos
    out["normal_ws"][ys, xs] = nrm
    out["part_id"][ys, xs] = mesh.tri_part[t] + 1
    out["material_id"][ys, xs] = mesh.tri_material[t] + 1
    out["island_id"][ys, xs] = mesh.tri_island[t]
    out["coverage"][ys, xs] = 1.0
    return out


# ------------------------------------------------------------------ previews


def preview_image(name: str, arr: np.ndarray, bounds: tuple[np.ndarray, np.ndarray] | None = None,
                  coverage: np.ndarray | None = None):
    """An 8-bit PIL preview of one map. ``position`` is shown as RGB over the mesh bounds,
    ``normal_ws`` as n * 0.5 + 0.5, ids as a stable colour per id (0 black), coverage as gray."""
    from PIL import Image

    from patina.cli import to_image

    if name == "position":
        lo, hi = bounds if bounds is not None else (arr[..., :3].min((0, 1)), arr[..., :3].max((0, 1)))
        span = np.maximum(np.asarray(hi) - np.asarray(lo), 1e-9)
        rgb = np.clip((arr[..., :3] - lo) / span, 0, 1)
        rgb[(coverage == 0) if coverage is not None else ~arr[..., :3].any(axis=-1)] = 0  # gutter black
        return Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")
    if name == "normal_ws":
        rgb = np.clip(arr[..., :3] * 0.5 + 0.5, 0, 1)
        rgb[(coverage == 0) if coverage is not None else np.linalg.norm(arr[..., :3], axis=-1) == 0] = 0
        return Image.fromarray(np.round(rgb * 255).astype(np.uint8), "RGB")
    return to_image(arr, MAP_TYPES.get(name))


def save_previews(maps: RasterMaps, folder: str | Path, mesh: FrozenMesh | None = None) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    bounds = None
    if mesh is not None:
        bounds = (mesh.position.min(axis=0), mesh.position.max(axis=0))
    out = []
    for n in _ORDER:
        p = folder / f"{n}.png"
        preview_image(n, maps.maps[n], bounds, maps.maps["coverage"]).save(p, format="PNG")
        out.append(p)
    return out
