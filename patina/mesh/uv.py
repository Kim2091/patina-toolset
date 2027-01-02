"""The atlas UV pack: xatlas in the main venv.

``pack(mesh, resolution, texel_density=None, padding=4)`` packs a frozen mesh once at the
``atlas(resolution=...)`` size and returns a ``UVLayout``: the mesh with ``uv``, ``xref`` and
``tri_island`` added (internals 6), the nominal texel density, and per-island statistics.

Rules
- **Charts respect part, material and sharp-edge boundaries.** Triangles are split into face
  groups before xatlas sees them: two triangles are in one group only when they share an edge by
  vertex index (split vertices already differ across a sharp edge), have the same part and the same
  material, and the shared edge is not on the sharp-edge list. Each group is added to xatlas as its
  own mesh, so no chart can cross a group boundary. xatlas may cut a group into more charts, and one that it
  leaves stretched is made anew; ``patina.mesh.charts`` then joins those that lie flat together and cuts hoops and what is longer than the picture.
- **Split normals and ids survive.** The pack only adds vertices at UV seams. ``xref`` maps every new
  vertex to the frozen vertex it came from; ``position`` and ``normal`` are re-indexed through it.
  Triangle count and order do not change, so ``tri_part`` and ``tri_material`` stay aligned.
- **Mirrored islands are allowed.** Packing runs in two stages. Stage 1 lets xatlas cut charts
  (once) and keeps their parametric UVs in metres; any chart whose signed UV area is negative is
  flipped in u. Stage 2 packs those charts as a UV mesh (one face material per chart) with
  ``rotate_charts`` on: xatlas's 90-degree turn is a transpose, so a turned chart ends up mirrored.
  The atlas normal path builds the runtime's per-triangle frame, whose bitangent sign follows the
  mirror (tests/test_atlas_dome.py), so mirrored islands texture correctly; the turn buys 4-8%
  texel density on box-like props.
- **Deterministic.** Every xatlas chart and pack option is set here explicitly (none is left to the
  binding's defaults), groups and vertices are added in a fixed order, and xatlas's packer uses a
  fixed-seed generator. The same mesh and settings give the same bytes (tested in a fresh process).
- **Padding** is in texels at ``resolution``. ``bilinear`` is on, so xatlas also keeps a half texel
  of margin for bilinear filtering.
- **Texel density** is texels per metre at ``resolution``. Given: xatlas scales every chart to it,
  and if the charts do not fit one ``resolution`` square the pack fails with E432 (the hint names the
  largest density that fits). Not given: the largest density that fits is searched by bisection over
  the stage 2 pack (charts are not recomputed).
  Each island's own density ``sqrt(uv_area_texels / area_m2)`` is reported against the nominal one;
  more than 20% off is W320 (islands under 64 texels are not checked: xatlas
  gives every chart a minimum size).

UV convention: ``uv`` follows USD (origin bottom-left, v up), as internals 6 says. Image texel
coordinates (internals 3.2, y down) are ``x = u * size``, ``y = (1 - v) * size``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from patina.core.diagnostics import Diagnostic
from patina.mesh.frozen import FrozenMesh, from_arrays

DENSITY_TOLERANCE = 0.20       # W320 when an island is more than 20% off nominal
MIN_CHECKED_TEXELS = 64.0      # islands below this UV area (texels) are not checked for W320
MIN_RESOLUTION, MAX_RESOLUTION = 64, 8192
XATLAS_UNITS = 1000.0          # xatlas gets millimetres: it ignores triangles under about 1.2e-7 square units, 0.12 mm2 in metres
MOST_SHARED = 0.002           # W324 when more of the used picture belongs to two places of the surface
STRETCHED = 0.05               # a chart of xatlas with more of its area stretched beyond charts.LIMIT is made anew
LEAST_FILLED = 0.35            # W322 when the islands cover less of the picture
JOIN = True                    # neighbouring charts are joined where the surface runs on
LONGEST = 0.9                  # of the side of the picture: no chart is longer
SEARCH_STEPS = 14              # bisection steps for the auto density (about 0.01% of the range)

# Every option, written out, so a change in the binding's defaults cannot change our output.
CHART_OPTIONS = {
    "max_chart_area": 0.0,
    "max_boundary_length": 0.0,
    "normal_deviation_weight": 2.0,
    "roundness_weight": 0.01,
    "straightness_weight": 6.0,
    "normal_seam_weight": 4.0,
    "texture_seam_weight": 0.5,
    "max_cost": 2.0,
    "max_iterations": 1,
    "use_input_mesh_uvs": False,
    "fix_winding": False,
}
PACK_OPTIONS = {
    "max_chart_size": 0,
    "bilinear": True,
    "blockAlign": False,
    "bruteForce": False,
    "create_image": False,
    "rotate_charts_to_axis": True,
    "rotate_charts": True,      # a transpose: turned charts are mirrored (handled by the normal path)
}


class UVPackError(ValueError):
    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = diagnostics
        super().__init__("; ".join(f"{d.code} {d.message}" for d in diagnostics))


@dataclass(frozen=True)
class AtlasSettings:
    resolution: int = 2048
    texel_density: float | None = None    # texels per metre at `resolution`; None = largest that fits
    padding: int = 4                      # texels at `resolution`

    def record(self) -> dict:
        """The settings part of a cache key (internals 7.2)."""
        return {"uv": "xatlas", "xatlas": xatlas_version(), "resolution": self.resolution,
                "texel_density": self.texel_density, "padding": self.padding, "units_per_metre": XATLAS_UNITS,
                "chart_options": CHART_OPTIONS, "pack_options": PACK_OPTIONS, "joined": JOIN and [1, LONGEST]}


@dataclass
class Island:
    id: int                  # 1-based, as in tri_island and the island_id map
    part: int
    material: int
    triangles: int
    area_m2: float
    uv_area_texels: float    # at the atlas resolution
    density: float           # texels per metre at the atlas resolution
    ratio: float             # density / nominal

@dataclass
class UVLayout:
    mesh: FrozenMesh             # with uv, xref, tri_island
    settings: AtlasSettings
    texel_density: float         # nominal texels per metre at settings.resolution
    islands: list[Island]
    groups: int                  # face groups handed to xatlas
    utilization: float
    warnings: list[Diagnostic] = field(default_factory=list)

    @property
    def resolution(self) -> int:
        return self.settings.resolution

    def density_at(self, size: int) -> float:
        """Nominal texels per metre when the atlas is rendered at ``size`` (Ctx.texel_density)."""
        return self.texel_density * size / self.settings.resolution

    def report(self) -> dict:
        r = [i.ratio for i in self.islands]
        return {"resolution": self.resolution, "padding": self.settings.padding,
                "texel_density": self.texel_density, "islands": len(self.islands),
                "groups": self.groups, "utilization": self.utilization,
                "density_ratio_min": min(r) if r else None, "density_ratio_max": max(r) if r else None,
                "warnings": [d.to_json() for d in self.warnings]}


def xatlas_version() -> str:
    from importlib.metadata import version

    return version("xatlas")


# ------------------------------------------------------------------ face groups


class _UnionFind:
    def __init__(self, n):
        self.p = np.arange(n)

    def find(self, a):
        p = self.p
        r = a
        while p[r] != r:
            r = p[r]
        while p[a] != r:
            p[a], a = r, p[a]
        return r

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # keep the smaller root, so roots are the first triangle of each group
            if ra < rb:
                self.p[rb] = ra
            else:
                self.p[ra] = rb


def _quant(p: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(p, np.float64) * 1e5).astype(np.int64)   # 10 micrometres


def face_groups(mesh: FrozenMesh) -> np.ndarray:
    """Group index per triangle (0-based, numbered by first triangle). See the module docstring."""
    tri = mesh.triangles.astype(np.int64)
    T = len(tri)
    sharp = set()
    if mesh.n_sharp:
        s = _quant(mesh.sharp_segments.reshape(-1, 2, 3))
        for a, b in s:
            ka, kb = tuple(a), tuple(b)
            sharp.add((min(ka, kb), max(ka, kb)))
    q = _quant(mesh.position)
    uf = _UnionFind(T)
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    t_of = np.concatenate([np.arange(T)] * 3)
    lo, hi = np.minimum(e[:, 0], e[:, 1]), np.maximum(e[:, 0], e[:, 1])
    order = np.lexsort((t_of, hi, lo))
    lo, hi, t_of = lo[order], hi[order], t_of[order]
    same = (lo[1:] == lo[:-1]) & (hi[1:] == hi[:-1])
    part, mat = mesh.tri_part, mesh.tri_material
    for k in np.nonzero(same)[0]:
        t1, t2 = int(t_of[k]), int(t_of[k + 1])
        if part[t1] != part[t2] or mat[t1] != mat[t2]:
            continue
        if sharp:
            ka, kb = tuple(q[lo[k]]), tuple(q[hi[k]])
            if (min(ka, kb), max(ka, kb)) in sharp:
                continue
        uf.union(t1, t2)
    roots = np.array([uf.find(t) for t in range(T)])
    _, first_idx, inv = np.unique(roots, return_index=True, return_inverse=True)
    # number groups by their first triangle
    rank = np.argsort(np.argsort(first_idx))
    return rank[inv].astype(np.int64)


# ------------------------------------------------------------------ xatlas


def _options(resolution, padding, tpu):
    import xatlas

    co = xatlas.ChartOptions()
    for k, v in CHART_OPTIONS.items():
        setattr(co, k, v)
    po = xatlas.PackOptions()
    for k, v in PACK_OPTIONS.items():
        setattr(po, k, v)
    po.padding = int(padding)
    po.resolution = int(resolution)
    po.texels_per_unit = float(tpu)
    return co, po


def _diag(code, message, hint=None, data=None):
    return Diagnostic(code=code, message=message, hint=hint, data=data)


@dataclass
class _Charts:
    """Stage 1 output: charts in metric parametric space (1 unit = 1 m, area-matched by xatlas)."""
    xref: np.ndarray        # V1: frozen vertex per chart vertex
    uv: np.ndarray          # V1 x 2 float32, metres, no chart mirrored
    triangles: np.ndarray   # T x 3 uint32 into the V1 vertices, original triangle order
    chart: np.ndarray       # T: chart per triangle (renumbered 1.. by first triangle; 0 = ignored)
    groups: int
    flipped: int            # charts un-mirrored


def compute_charts(mesh: FrozenMesh) -> _Charts:
    """Stage 1: xatlas charts per face group, then every mirrored chart flipped in u."""
    import xatlas

    groups = face_groups(mesh)
    n_groups = int(groups.max()) + 1
    total = float(mesh.triangle_areas().sum())
    tpu1 = 1024.0 / math.sqrt(max(total, 1e-12)) / XATLAS_UNITS   # any scale works; only the charts are kept
    atlas = xatlas.Atlas()
    tri_lists, vert_lists = [], []
    for g in range(n_groups):
        tris = np.nonzero(groups == g)[0]
        verts, local = np.unique(mesh.triangles[tris], return_inverse=True)
        tri_lists.append(tris)
        vert_lists.append(verts)
        atlas.add_mesh(np.ascontiguousarray(mesh.position[verts] * XATLAS_UNITS, np.float32),
                       np.ascontiguousarray(local.reshape(-1, 3), np.uint32),
                       np.ascontiguousarray(mesh.normal[verts], np.float32))
    co, po = _options(0, 0, tpu1)
    atlas.generate(co, po, False)
    tpu1 = float(atlas.texels_per_unit)
    T = mesh.n_triangles
    tri1 = np.zeros((T, 3), np.int64)
    xref, uvs, vchart = [], [], []
    off = 0
    for g in range(n_groups):
        vmap, idx, uv = atlas.get_mesh(g)
        _, chart = atlas.get_mesh_vertex_assignment(g)
        idx = np.asarray(idx, np.int64).reshape(-1, 3)
        if len(idx) != len(tri_lists[g]):
            raise RuntimeError(f"xatlas changed the triangle count of face group {g}")
        xref.append(vert_lists[g][np.asarray(vmap, np.int64)])
        uvs.append(np.asarray(uv, np.float64) * np.array([atlas.width, atlas.height]) / (tpu1 * XATLAS_UNITS))
        vchart.append(np.asarray(chart).astype(np.int32).astype(np.int64))   # uint32 from the binding: 0xFFFFFFFF is -1, ignored
        tri1[tri_lists[g]] = idx + off
        off += len(vmap)
    xref = np.concatenate(xref)
    uv = np.concatenate(uvs)
    vchart = np.concatenate(vchart)
    tchart = vchart[tri1]
    ok = (tchart >= 0).all(axis=1)
    if np.any(ok & (tchart.min(axis=1) != tchart.max(axis=1))):
        raise RuntimeError("xatlas put the corners of one triangle in different charts")
    tc = np.where(ok, tchart[:, 0], -1)
    # renumber charts 1..N by first triangle (0: triangles xatlas ignored, zero area)
    used = tc[tc >= 0]
    ids, first = np.unique(used, return_index=True)
    order = ids[np.argsort(first)]
    remap = np.zeros(int(tc.max()) + 2, np.int64)
    remap[order + 1] = np.arange(1, len(order) + 1)
    chart_id = remap[tc + 1]
    xref, uv, tri1, chart_id = _true(mesh, xref, uv, tri1, chart_id)
    # un-mirror: a chart whose signed area (u right, v up) is negative is flipped in u
    sa = _signed_area(uv, tri1)
    flipped = 0
    for c in range(1, int(chart_id.max()) + 1):
        sel = chart_id == c
        if sa[sel].sum() < 0:
            verts = np.unique(tri1[sel])
            uv[verts, 0] = -uv[verts, 0]
            flipped += 1
    if len(uv) and np.abs(uv).max() > 20 * math.sqrt(total):   # beside a sliver that came out a kilometre long the charts lie so far off that float32 rounds them by 0.1 mm, and then none fits: each to the origin
        at = np.zeros(len(uv), np.int64)
        at[tri1.ravel()] = np.repeat(chart_id, 3)
        low = np.full((int(at.max()) + 1, 2), np.inf)
        np.minimum.at(low, at, uv)
        uv = uv - low[at]
    ch = _Charts(xref=xref.astype(np.uint32), uv=uv.astype(np.float32), triangles=tri1.astype(np.uint32),
                 chart=chart_id.astype(np.uint32), groups=n_groups, flipped=flipped)
    return _joined(mesh, ch, groups) if JOIN else ch


def _true(mesh: FrozenMesh, xref, uv, tri, chart):
    """xatlas divides by the height of a triangle: one of 35 mm by 0.0001 mm came out 200 m long, and nothing else had room beside it. It also leaves some charts stretched by half. A chart with
    such a triangle, or with more than STRETCHED of its area beyond what a joined piece may have, is taken apart, and each of its triangles laid flat as it is; what belongs together is joined
    again afterwards."""
    from patina.mesh.charts import LIMIT, flat, lengths

    P, n = mesh.position.astype(np.float64), int(chart.max()) + 1
    q, area = flat(P, mesh.triangles.astype(np.int64))
    large, small = lengths(q, area, uv[tri])
    off = (large > LIMIT[1]) | (np.abs(small) < LIMIT[0])   # a mirrored chart is turned over later
    bad = np.bincount(chart, area * off, n) > STRETCHED * np.bincount(chart, area, n)
    bad[chart[_edge_lengths(uv, tri).max(1) > 4 * _edge_lengths(P, mesh.triangles).max(1)]] = True
    bad[0] = False
    t = np.flatnonzero(bad[chart])
    if not len(t):
        return xref, uv, tri, chart
    tri, n, last = tri.copy(), len(uv), int(chart.max())
    tri[t] = n + np.arange(3 * len(t)).reshape(-1, 3)
    chart = chart.copy()
    chart[t] = last + 1 + np.arange(len(t))
    ids = np.unique(chart[chart > 0])                        # without gaps
    chart = np.where(chart > 0, np.searchsorted(ids, chart) + 1, 0)
    return np.concatenate([xref, mesh.triangles[t].ravel().astype(xref.dtype)]), np.concatenate([uv, flat(P, mesh.triangles[t].astype(np.int64))[0].reshape(-1, 2)]), tri, chart


def _joined(mesh: FrozenMesh, ch: _Charts, groups: np.ndarray) -> _Charts:
    """The charts cut to the length of the picture, then neighbours joined where the surface runs on (patina.mesh.charts)."""
    from patina.mesh import charts as C

    T, piece, uv = mesh.triangles.astype(np.int64), ch.chart.astype(np.int64), ch.uv.astype(np.float64)[ch.triangles]
    longest = LONGEST * math.sqrt(float(np.abs(_signed_area(ch.uv, ch.triangles)).sum()) / 0.6)
    if not longest > 0:
        return ch
    own, S = np.unique(T.ravel() * (int(groups.max()) + 1) + np.repeat(groups, 3), return_inverse=True)                     # corners of each face group for itself: nothing is joined across its border
    S = S.reshape(-1, 3)
    piece, uv = C.join(mesh.position[own // (int(groups.max()) + 1)], S, C.shorten(S, piece, uv, longest), uv, longest)
    ids, first, inv = np.unique(piece, return_index=True, return_inverse=True)
    rank = np.zeros(len(ids), np.int64)
    real = np.flatnonzero(ids > 0)
    rank[real[np.argsort(first[real])]] = np.arange(1, len(real) + 1)
    piece = rank[inv.ravel()]
    key, first, tri = np.unique(T.ravel() * (len(ids) + 1) + np.repeat(piece, 3), return_index=True, return_inverse=True)   # one corner for each vertex of the mesh and piece
    return _Charts(xref=(key // (len(ids) + 1)).astype(np.uint32), uv=uv.reshape(-1, 2)[first].astype(np.float32), triangles=tri.reshape(-1, 3).astype(np.uint32),
                   chart=piece.astype(np.uint32), groups=ch.groups, flipped=ch.flipped)


def _signed_area(uv, tri):
    p = np.asarray(uv, np.float64)[np.asarray(tri, np.int64)]
    return 0.5 * ((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1])
                  - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0]))


def _pack_charts(ch: _Charts, resolution, padding, tpu):
    """Stage 2: pack the metric charts (a UV mesh; one face material per chart) at ``tpu``."""
    import xatlas

    atlas = xatlas.Atlas()
    atlas.add_uv_mesh(np.ascontiguousarray(ch.uv * XATLAS_UNITS, np.float32), ch.triangles, ch.chart.reshape(-1, 1))
    co, po = _options(resolution, padding, tpu / XATLAS_UNITS)
    atlas.generate(co, po, False)
    return atlas


def _edge_lengths(uv, tri) -> np.ndarray:
    p = np.asarray(uv, np.float64)[np.asarray(tri, np.int64).reshape(-1, 3)]
    return np.linalg.norm(p - np.roll(p, -1, axis=1), axis=2)


def _fits(atlas, resolution, ch: _Charts, tpu) -> bool:
    """Is everything on one square, at the density that was asked for?

    xatlas shrinks a chart that is larger than the square and still reports the density asked for, so
    the edges are measured. Otherwise it only ever enlarges a chart, to whole texels.
    """
    if atlas.atlas_count != 1 or atlas.width > resolution or atlas.height > resolution:
        return False
    _, idx, uv = atlas.get_mesh(0)
    got = _edge_lengths(np.asarray(uv, np.float64) * np.array([atlas.width, atlas.height]), idx)
    asked = _edge_lengths(ch.uv, ch.triangles) * tpu
    lost = ~_placed(atlas, idx)                             # triangles without area: they get no place, whatever the density (_tuck finds them one)
    if np.any(np.abs(_signed_area(ch.uv, ch.triangles))[lost & (ch.chart > 0)] * tpu * tpu > 0.25):
        return False
    placed = (ch.chart > 0) & ~lost
    return not np.any(got[placed] < asked[placed] * (1 - 1e-3) - 2e-3)      # texels; the slack is for float32


def _placed(atlas, idx) -> np.ndarray:
    """Which triangles xatlas gave a place. The others keep the numbers that went in, which would lay them across the picture."""
    chart = np.asarray(atlas.get_mesh_vertex_assignment(0)[1]).astype(np.int32)
    return (chart[np.asarray(idx, np.int64).reshape(-1, 3)] >= 0).all(axis=1)


def _tuck(uv, idx, position, chart, placed) -> np.ndarray:
    """Triangles without a place are laid onto an island they touch, where it has the same corners of the mesh; a corner that it does not have goes to the nearest one that it has. They have no area
    in space, so nothing is lost, and nothing lies across other islands."""
    if placed.all() or not placed.any():
        return uv
    uv, owner = uv.copy(), np.zeros(len(uv), np.int64)      # owner: the island of a vertex, 0 = none
    owner[idx[placed]] = np.asarray(chart, np.int64)[placed][:, None]
    at = np.unique(position, axis=0, return_inverse=True)[1].ravel()
    wanted = np.isin(at, at[idx[~placed]]) & (owner > 0)
    there: dict[int, dict[int, int]] = {}                   # place of the mesh: {island: vertex}
    for v in np.flatnonzero(wanted):
        there.setdefault(int(at[v]), {}).setdefault(int(owner[v]), int(v))
    for v in idx[~placed]:
        near = [there.get(int(at[c]), {}) for c in v]
        islands = [int(owner[c]) for c in v if owner[c]] or [i for n in near for i in n]      # a corner that already lies on an island decides: the others go there too, or the triangle would reach from one island to another
        if islands:
            i = max(sorted(set(islands)), key=islands.count)
            have = [n.get(i) for n in near]
        else:                                               # it touches nothing: any place will do, it cannot be seen
            have = [int(np.flatnonzero(owner)[0])] * 3
        known = [(position[v[k]], h) for k, h in enumerate(have) if h is not None]
        for k, c in enumerate(v):
            if not owner[c]:
                uv[c] = uv[have[k] if have[k] is not None else min(known, key=lambda q, k=k: float(np.linalg.norm(q[0] - position[v[k]])))[1]]
    return uv


def pack(mesh: FrozenMesh, resolution: int = 2048, texel_density: float | None = None,
         padding: int = 4) -> UVLayout:
    """Pack ``mesh`` into one ``resolution`` square. See the module docstring."""
    errs = []
    if not (isinstance(resolution, (int, np.integer)) and MIN_RESOLUTION <= resolution <= MAX_RESOLUTION
            and resolution & (resolution - 1) == 0):
        errs.append(_diag("E433", f"atlas resolution {resolution!r} is not a power of two from "
                          f"{MIN_RESOLUTION} to {MAX_RESOLUTION}"))
    if not (isinstance(padding, (int, np.integer)) and 0 <= padding <= 64):
        errs.append(_diag("E433", f"atlas padding {padding!r} is not a whole number of texels from 0 to 64"))
    if texel_density is not None and not (isinstance(texel_density, (int, float, np.number))
                                          and math.isfinite(texel_density) and texel_density > 0):
        errs.append(_diag("E433", f"atlas texel density {texel_density!r} is not a positive number "
                          "(texels per metre)"))
    if mesh.has_uv:
        errs.append(_diag("E433", "the mesh already has an atlas (uv); pack the frozen mesh from the build"))
    if errs:
        raise UVPackError(errs)
    settings = AtlasSettings(int(resolution), None if texel_density is None else float(texel_density),
                             int(padding))

    ch = compute_charts(mesh)
    if texel_density is not None:
        tpu = float(texel_density)
        atlas = _pack_charts(ch, resolution, padding, tpu)
        if not _fits(atlas, resolution, ch, tpu):
            best = _search_density(ch, resolution, padding)
            raise UVPackError([_diag(
                "E432", f"the UV islands do not fit one {resolution} x {resolution} atlas at "
                f"{texel_density:g} texels per metre (padding {padding})",
                hint=f"the largest density that fits is about {best:.4g} texels per metre; lower "
                     "texel_density, raise the resolution, or leave texel_density out",
                data={"texel_density": texel_density, "largest_fitting": best})])
    else:
        tpu = _search_density(ch, resolution, padding)
        atlas = _pack_charts(ch, resolution, padding, tpu)
    return _assemble(mesh, settings, atlas, tpu, ch)


def _search_density(ch: _Charts, resolution, padding) -> float:
    """Largest texels-per-metre that still fits one atlas, by bisection (deterministic)."""
    area = float(np.abs(_signed_area(ch.uv, ch.triangles)).sum())
    lo = hi = math.sqrt(resolution * resolution * 0.7 / max(area, 1e-12))
    while not _fits(_pack_charts(ch, resolution, padding, lo), resolution, ch, lo):
        hi, lo = lo, lo * 0.7
        if lo < 1e-6:
            raise UVPackError([_diag("E432", "the UV islands do not fit the atlas at any density",
                                     hint="raise the resolution or lower the padding")])
    if hi == lo:
        hi = lo * 1.3
        while _fits(_pack_charts(ch, resolution, padding, hi), resolution, ch, hi):
            lo, hi = hi, hi * 1.3
    for _ in range(SEARCH_STEPS):
        mid = float(np.float32(0.5 * (lo + hi)))
        if _fits(_pack_charts(ch, resolution, padding, mid), resolution, ch, mid):
            lo = mid
        else:
            hi = mid
    return float(np.float32(lo))


def _assemble(mesh, settings, atlas, tpu, ch: _Charts) -> UVLayout:
    R = settings.resolution
    vmap, idx, uv = atlas.get_mesh(0)
    vmap = np.asarray(vmap, np.int64)
    idx = np.asarray(idx, np.int64).reshape(-1, 3)
    xref = ch.xref[vmap]
    if idx.shape != ch.triangles.shape or not np.array_equal(xref[idx], ch.xref[ch.triangles]):
        raise RuntimeError("the xatlas pack changed the triangles")
    uv = _tuck(np.asarray(uv, np.float64), idx, mesh.position[xref], ch.chart, _placed(atlas, idx))
    uv_usd = (np.asarray(uv, np.float64) * np.array([atlas.width, atlas.height]) / R).astype(np.float32)
    arrays = mesh.arrays()
    arrays.update(position=mesh.position[xref], normal=mesh.normal[xref], triangles=idx.astype(np.uint32),
                  uv=uv_usd, xref=xref.astype(np.uint32), tri_island=ch.chart)
    out = from_arrays(arrays, dict(mesh.header))
    islands, warns = island_stats(out, tpu, R)
    full = float(np.abs(signed_uv_area(out)).sum())
    if full < LEAST_FILLED and settings.texel_density is None:
        warns.append(_diag("W322", f"the {len(islands)} UV islands cover only {full:.0%} of the picture: it is that much coarser than its size could give",
                           hint="many tiny pieces (screws, letters) need more room between them than they fill: give them a material of their own, or raise the resolution",
                           data={"filled": round(full, 4), "islands": len(islands)}))
    return UVLayout(mesh=out, settings=settings, texel_density=tpu, islands=islands, groups=ch.groups,
                    utilization=float(atlas.utilization), warnings=list(mesh.warnings) + warns)


def signed_uv_area(mesh: FrozenMesh, size: int = 1) -> np.ndarray:
    """Signed area per triangle in USD UV space (u right, v up) times size^2; > 0 = not mirrored."""
    uv = mesh.uv.astype(np.float64)[mesh.triangles] * size
    a, b, c = uv[:, 0], uv[:, 1], uv[:, 2]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def island_stats(mesh: FrozenMesh, nominal: float, resolution: int) -> tuple[list[Island], list[Diagnostic]]:
    area3 = mesh.triangle_areas()
    areauv = np.abs(signed_uv_area(mesh, resolution))
    islands, warns = [], []
    off = []
    for i in range(1, int(mesh.tri_island.max()) + 1):
        sel = mesh.tri_island == i
        a3, au = float(area3[sel].sum()), float(areauv[sel].sum())
        t0 = int(np.nonzero(sel)[0][0])
        dens = math.sqrt(au / a3) if a3 > 0 else 0.0
        isl = Island(id=i, part=int(mesh.tri_part[t0]), material=int(mesh.tri_material[t0]),
                     triangles=int(sel.sum()), area_m2=a3, uv_area_texels=au, density=dens,
                     ratio=dens / nominal if nominal > 0 else 0.0)
        islands.append(isl)
        if abs(isl.ratio - 1.0) > DENSITY_TOLERANCE and au >= MIN_CHECKED_TEXELS:
            off.append(isl)
    if off:
        worst = max(off, key=lambda s: abs(s.ratio - 1.0))
        warns.append(_diag(
            "W320", f"{len(off)} of {len(islands)} UV islands are more than 20% off the nominal texel "
            f"density {nominal:.4g}/m (worst: island {worst.id}, {worst.density:.4g}/m, "
            f"x{worst.ratio:.2f})",
            hint="texture detail will look larger or smaller there; usually a stretched chart",
            data={"islands": [s.id for s in off][:20], "nominal": nominal}))
    return islands, warns


def shared(mesh, size: int = 1024) -> tuple[float, list[int]]:
    """How much of the used picture lies in two UV islands at once (0 to 1), and which islands. Two places of the surface then get the same paint.

    Looks at the middle of each pixel, so islands that only touch do not count."""
    uv, isl = np.asarray(mesh.uv, float)[mesh.triangles] * size, np.asarray(mesh.tri_island)
    own, twice, who = np.zeros((size, size), np.int32), 0, set()
    lo = np.maximum(np.ceil(uv.min(1) - 0.5).astype(int), 0)
    hi = np.minimum(np.floor(uv.max(1) - 0.5).astype(int), size - 1)
    for t in np.flatnonzero((hi >= lo).all(1) & (isl > 0)):
        a, (x0, y0), (x1, y1) = uv[t], lo[t], hi[t]
        X, Y = np.arange(x0, x1 + 1) + 0.5, (np.arange(y0, y1 + 1) + 0.5)[:, None]
        e = [(a[(i + 1) % 3, 0] - a[i, 0]) * (Y - a[i, 1]) - (a[(i + 1) % 3, 1] - a[i, 1]) * (X - a[i, 0]) for i in range(3)]
        inside = (np.minimum(np.minimum(e[0], e[1]), e[2]) > 1e-6) | (np.maximum(np.maximum(e[0], e[1]), e[2]) < -1e-6)
        there = own[y0:y1 + 1, x0:x1 + 1]
        both = inside & (there > 0) & (there != isl[t])
        if both.any():
            twice += int(both.sum())
            who.update(int(k) for k in np.unique(there[both]))
            who.add(int(isl[t]))
        there[inside & (there == 0)] = isl[t]
    return twice / max(int((own > 0).sum()), 1), sorted(who)
