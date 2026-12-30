"""Edge-distance bake: ``edge_convex`` and ``edge_concave`` (docs/mesh-bake.md).

    from patina.mesh import edges
    e = edges.edge_distance(layout.mesh, maps)            # EdgeMaps; e.convex, e.concave: float32 (h, w)

A wgpu compute pass over the UV-space raster maps. Each covered texel gets the 3D distance in metres from its
``position`` to the nearest sharp edge (the frozen mesh's sharp-edge list) that

- belongs to the texel's own part (``part_id``), and
- has **both** adjacent face normals within ``max_angle`` (default 100 degrees) of the texel's ``normal_ws``:
  ``dot(n, n1) >= cos(max_angle)`` and ``dot(n, n2) >= cos(max_angle)``, and
- runs across the texel's normal: the angle between the edge's direction and ``normal_ws`` is at least
  ``min_axis_angle`` (default 60 degrees), ``|dot(n, dir)| <= cos(min_axis_angle)``. An edge that runs along
  the normal pierces the texel's surface and can touch it only at an end point, where that surface's own
  edges are just as near; without this rule the outer edges of a thin shell reach its inner faces near the
  corners (the thin-lid test),

split by the edge's convex/concave flag and capped at ``max_distance`` (default 0.05 m). Gutter texels are 0.

The distance is the minimum over single segments; ``sharp_group`` is not used (internals 6: the parallel
rails of a bevel strip each count, so the strip reads as near-zero distance and the face distance starts at the
strip's outer rail; joining strips through corner patches changes nothing for a minimum).

``patina.mesh.edge_lines`` measures the same two maps on any triangles, with roundings and with pieces that touch.

``reference_edge_distance`` is a brute-force numpy version of the same rule for tests.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.core.diagnostics import Diagnostic
from patina.mesh.frozen import FrozenMesh

WGSL = Path(__file__).parent / "wgsl" / "edge_distance.wgsl"
MAX_CELLS_PER_AXIS = 64


@dataclass(frozen=True)
class EdgeSettings:
    max_distance: float = 0.05       # metres; values are capped here
    max_angle: float = 100.0         # degrees; both face normals of an edge must be within this of the texel
    min_axis_angle: float = 60.0     # degrees; the edge direction must make at least this with the texel normal

    def record(self, size: int) -> dict:
        return {"map": "edge", "size": int(size), "max_distance": float(self.max_distance),
                "max_angle": float(self.max_angle), "min_axis_angle": float(self.min_axis_angle)}


@dataclass
class EdgeMaps:
    convex: np.ndarray               # float32 (h, w), metres, capped; 0 in the gutter
    concave: np.ndarray
    settings: EdgeSettings
    segments: int
    grid: tuple
    ms: float = 0.0
    warnings: list[Diagnostic] = field(default_factory=list)

    def __getitem__(self, name: str) -> np.ndarray:
        return {"edge_convex": self.convex, "edge_concave": self.concave}[name]


def _check(settings: EdgeSettings) -> None:
    if not (0 < settings.max_distance <= 10):
        raise ValueError("edge max_distance must be above 0 and at most 10 m")
    if not (0 < settings.max_angle <= 180):
        raise ValueError("edge max_angle must be in (0, 180] degrees")
    if not (0 <= settings.min_axis_angle <= 90):
        raise ValueError("edge min_axis_angle must be in [0, 90] degrees")


def segment_records(mesh: FrozenMesh) -> np.ndarray:
    """(E, 4, 4) float32: endpoint a + (part + 1), endpoint b + convex flag, n1, n2."""
    E = mesh.n_sharp
    out = np.zeros((max(E, 1), 4, 4), np.float32)
    if E:
        s = mesh.sharp_segments.reshape(E, 2, 3)
        nn = mesh.sharp_normals.reshape(E, 2, 3)
        out[:E, 0, :3] = s[:, 0]
        out[:E, 0, 3] = mesh.sharp_part.astype(np.float32) + 1
        out[:E, 1, :3] = s[:, 1]
        out[:E, 1, 3] = mesh.sharp_convex.astype(np.float32)
        out[:E, 2, :3] = nn[:, 0]
        out[:E, 3, :3] = nn[:, 1]
    return out


def build_grid(mesh: FrozenMesh, max_distance: float):
    """Uniform grid over the mesh bounds. Every segment is listed in each cell that its bounding box grown by
    ``max_distance`` touches. Returns (origin, cell, dims, cell_start, cell_items)."""
    p = mesh.position.astype(np.float64)
    lo = p.min(axis=0) - 1e-4
    hi = p.max(axis=0) + 1e-4
    ext = hi - lo
    cell = max(float(max_distance), float(ext.max()) / MAX_CELLS_PER_AXIS, 1e-4)
    dims = np.maximum(np.ceil(ext / cell).astype(np.int64), 1)
    E = mesh.n_sharp
    lists: list[np.ndarray] = []
    owners: list[np.ndarray] = []
    if E:
        s = mesh.sharp_segments.astype(np.float64).reshape(E, 2, 3)
        smin = s.min(axis=1) - max_distance
        smax = s.max(axis=1) + max_distance
        c0 = np.clip(np.floor((smin - lo) / cell).astype(np.int64), 0, dims - 1)
        c1 = np.clip(np.floor((smax - lo) / cell).astype(np.int64), 0, dims - 1)
        for e in range(E):
            xs = np.arange(c0[e, 0], c1[e, 0] + 1)
            ys = np.arange(c0[e, 1], c1[e, 1] + 1)
            zs = np.arange(c0[e, 2], c1[e, 2] + 1)
            zz, yy, xx = np.meshgrid(zs, ys, xs, indexing="ij")
            ids = ((zz * dims[1] + yy) * dims[0] + xx).ravel()
            lists.append(ids)
            owners.append(np.full(ids.shape, e, np.int64))
    ncells = int(np.prod(dims))
    if lists:
        cells = np.concatenate(lists)
        segs = np.concatenate(owners)
        order = np.lexsort((segs, cells))
        cells, segs = cells[order], segs[order]
        counts = np.bincount(cells, minlength=ncells)
    else:
        segs = np.zeros(0, np.int64)
        counts = np.zeros(ncells, np.int64)
    start = np.zeros(ncells + 1, np.uint32)
    start[1:] = np.cumsum(counts)
    items = segs.astype(np.uint32) if len(segs) else np.zeros(1, np.uint32)
    return lo.astype(np.float32), float(cell), dims.astype(np.uint32), start, items


_PIPE: dict = {}


def _pipeline(device):
    hit = _PIPE.get(id(device))
    if hit is not None and hit[0] is device:
        return hit[1]
    mod = device.create_shader_module(label="edge_distance", code=WGSL.read_text())
    import wgpu

    pipe = device.create_compute_pipeline(label="edge_distance", layout=wgpu.AutoLayoutMode.auto,
                                          compute={"module": mod, "entry_point": "edge_main"})
    _PIPE[id(device)] = (device, pipe)
    return pipe


def edge_distance(mesh: FrozenMesh, maps, settings: EdgeSettings = EdgeSettings(), device=None) -> EdgeMaps:
    """``edge_convex`` and ``edge_concave`` for the packed ``mesh`` from its ``RasterMaps``."""
    import time

    import wgpu

    from patina.core.evaluator import read_texture, write_texture
    from patina.core.registry import field_type

    _check(settings)
    t0 = time.perf_counter()
    warnings: list[Diagnostic] = []
    if device is None:
        from patina.core.device import default_device

        _, device, _ = default_device()
    size = int(maps.size)
    origin, cell, dims, start, items = build_grid(mesh, settings.max_distance)
    segs = segment_records(mesh)
    params = np.zeros(16, np.uint32)
    pf = params.view(np.float32)
    pf[0:3] = origin
    pf[3] = cell
    params[4:7] = dims
    params[7] = mesh.n_sharp
    pf[8] = settings.max_distance
    pf[9] = math.cos(math.radians(settings.max_angle))
    pf[10] = math.cos(math.radians(settings.min_axis_angle))
    params[12] = size
    params[13] = size
    d = device
    BU = wgpu.BufferUsage
    U = wgpu.TextureUsage

    def buf(a, usage=BU.STORAGE):
        return d.create_buffer_with_data(data=np.ascontiguousarray(a).tobytes(), usage=usage)

    def tex(name, ftype):
        ft = field_type(ftype)
        t = d.create_texture(size=(size, size, 1), format=ft.format, usage=U.TEXTURE_BINDING | U.COPY_DST)
        write_texture(d, t, ft, maps[name])
        return t

    b_par = buf(params, BU.UNIFORM)
    b_seg = buf(segs)
    b_start = buf(start)
    b_items = buf(items)
    t_pos = tex("position", "Vec3")
    t_nrm = tex("normal_ws", "Vec3")
    t_part = tex("part_id", "Id")
    t_cov = tex("coverage", "Gray")
    outs = [d.create_texture(size=(size, size, 1), format="r32float", usage=U.STORAGE_BINDING | U.COPY_SRC)
            for _ in range(2)]
    pipe = _pipeline(d)

    def e(i, b):
        return {"binding": i, "resource": {"buffer": b, "offset": 0, "size": b.size}}

    bg = d.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=[
        e(0, b_par), e(1, b_seg), e(2, b_start), e(3, b_items),
        {"binding": 4, "resource": t_pos.create_view()}, {"binding": 5, "resource": t_nrm.create_view()},
        {"binding": 6, "resource": t_part.create_view()}, {"binding": 7, "resource": t_cov.create_view()},
        {"binding": 8, "resource": outs[0].create_view()}, {"binding": 9, "resource": outs[1].create_view()}])
    enc = d.create_command_encoder(label="edge_distance")
    cp = enc.begin_compute_pass(label="edge_distance")
    cp.set_pipeline(pipe)
    cp.set_bind_group(0, bg)
    cp.dispatch_workgroups((size + 7) // 8, (size + 7) // 8, 1)
    cp.end()
    d.queue.submit([enc.finish()])
    gray = field_type("Gray")
    convex = read_texture(d, outs[0], gray)
    concave = read_texture(d, outs[1], gray)
    for t in outs + [t_pos, t_nrm, t_part, t_cov]:
        t.destroy()
    for b in (b_par, b_seg, b_start, b_items):
        b.destroy()
    return EdgeMaps(convex=convex, concave=concave, settings=settings, segments=mesh.n_sharp,
                    grid=(tuple(int(x) for x in dims), cell, int(len(items))),
                    ms=(time.perf_counter() - t0) * 1000, warnings=warnings)


def reference_edge_distance(mesh: FrozenMesh, maps, settings: EdgeSettings = EdgeSettings(),
                            require_both: bool = True, axis_rule: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Brute-force float64 numpy version (all segments, no grid). ``require_both=False`` accepts an edge when
    either face normal passes (too loose) and ``axis_rule=False`` drops the direction rule; both
    are kept to show what the thin-lid test catches."""
    cov = maps["coverage"] > 0
    ys, xs = np.nonzero(cov)
    p = maps["position"][ys, xs, :3].astype(np.float64)
    n = maps["normal_ws"][ys, xs, :3].astype(np.float64)
    part = maps["part_id"][ys, xs].astype(np.int64)
    md = settings.max_distance
    cos_lim = math.cos(math.radians(settings.max_angle))
    cos_axis = math.cos(math.radians(settings.min_axis_angle))
    best = {1: np.full(len(p), md), 0: np.full(len(p), md)}
    E = mesh.n_sharp
    s = mesh.sharp_segments.astype(np.float64).reshape(E, 2, 3)
    nn = mesh.sharp_normals.astype(np.float64).reshape(E, 2, 3)
    for k in range(E):
        a, b = s[k]
        ok1 = n @ nn[k, 0] >= cos_lim
        ok2 = n @ nn[k, 1] >= cos_lim
        ok = (ok1 & ok2) if require_both else (ok1 | ok2)
        ok &= part == int(mesh.sharp_part[k]) + 1
        ab = b - a
        l2 = ab @ ab
        if axis_rule and l2 > 0:
            ok &= np.abs(n @ ab) <= cos_axis * math.sqrt(l2)
        if not ok.any():
            continue
        t = np.clip(((p - a) @ ab) / l2, 0, 1) if l2 > 0 else np.zeros(len(p))
        dist = np.linalg.norm(p - (a + t[:, None] * ab), axis=1)
        flag = int(mesh.sharp_convex[k])
        best[flag] = np.where(ok, np.minimum(best[flag], dist), best[flag])
    H, W = cov.shape
    convex = np.zeros((H, W), np.float32)
    concave = np.zeros((H, W), np.float32)
    convex[ys, xs] = best[1]
    concave[ys, xs] = best[0]
    return convex, concave


__all__ = ["EdgeSettings", "EdgeMaps", "edge_distance", "reference_edge_distance", "build_grid"]
