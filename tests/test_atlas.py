"""Atlas mode (wrap=False): island-aware filters, 3D noise, gutter fill, atlas normals.

Synthetic atlases (no mesh, no Blender): a few islands, one of them a ring with another island in
its hole, on a 64 px atlas. Every atlas kernel is compared with its numpy
reference (patina/tex/reference/atlas.py), and every neighbourhood node with an atlas form is
checked for island isolation: changing the values on other islands and in the gutter must not move
a single output texel of an island.
"""

from __future__ import annotations

import numpy as np
import pytest

from patina.core.evaluator import EvaluationError, get_evaluator
from patina.core.registry import get_registry
from patina.tex import atlas_modes
from patina.tex.atlas import AtlasContext
from patina.tex.reference import atlas as RA

N = 64
DENSITY = 100.0   # texels per metre: 0.01 m = 1 texel


def islands() -> np.ndarray:
    isl = np.zeros((N, N), np.uint32)
    isl[4:30, 4:40] = 1                 # a rectangle
    isl[34:62, 6:34] = 2                # a ring ...
    isl[40:56, 12:28] = 0
    isl[43:53, 15:25] = 3               # ... with an island in its hole
    isl[6:28, 44:50] = 4                # a narrow strip
    isl[36:60, 40:60] = 5
    isl[40:44, 44:56] = 0               # a notch: island 5 is not convex
    return isl


ISL = islands()
CTX = AtlasContext(texel_density=DENSITY, coverage=(ISL > 0).astype(np.float32), island_id=ISL)


@pytest.fixture(scope="module")
def ev():
    return get_evaluator()[0]


def run(ev, typ, params, inputs, feeds, out="out", ctx=CTX, internal=False):
    nodes = [{"id": k, "type": "__feed__"} for k in feeds]
    nodes.append({"id": "n1", "type": typ, "params": params, "inputs": inputs})
    doc = {"patina_ir": 1, "wrap": False, "seed": 3, "nodes": nodes, "outputs": {"o": f"n1.{out}"}}
    return ev.evaluate(doc, size=(N, N), feeds={k: {"out": v} for k, v in feeds.items()}, atlas=ctx,
                       allow_internal=internal).fields["o"]


def rnd(seed, ch=None):
    r = np.random.default_rng(seed)
    if ch is None:
        return r.random((N, N), dtype=np.float32)
    a = r.random((N, N, 4), dtype=np.float32)
    a[..., 3] = 1.0
    return a


# --------------------------------------------------------------------------- references


@pytest.mark.parametrize("color", [False, True])
@pytest.mark.parametrize("sigma", [0.005, 0.03, 0.08])
def test_blur_matches_reference(ev, sigma, color):
    x = rnd(1, 4 if color else None)
    g = run(ev, "blur", {"sigma": sigma}, {"x": "x.out"}, {"x": x})
    r = RA.atlas_blur(x, ISL, sigma * DENSITY)
    assert np.abs(g - r).max() < 2e-5


@pytest.mark.parametrize("typ, op", [("dilate", "max"), ("erode", "min")])
@pytest.mark.parametrize("radius", [0.015, 0.04])
def test_morph_matches_reference(ev, typ, op, radius):
    x = rnd(2)
    g = run(ev, typ, {"radius": radius}, {"x": "x.out"}, {"x": x})
    assert np.array_equal(g, RA.atlas_morph(x, ISL, radius * DENSITY, op))


@pytest.mark.parametrize("target", ["on", "off"])
def test_distance_matches_reference(ev, target):
    m = (rnd(3) > 0.93).astype(np.float32)
    g = run(ev, "distance", {"target": target}, {"mask": "m.out"}, {"m": m})
    r = RA.atlas_distance(m, ISL, target, DENSITY)
    assert np.abs(g - r).max() < 1e-6
    # metres, never across islands: a single seed on island 1 leaves island 5 with no seed
    m = np.zeros((N, N), np.float32)
    m[10, 10] = 1
    g = run(ev, "distance", {"target": "on"}, {"mask": "m.out"}, {"m": m})
    assert g[10, 10] == 0 and abs(g[10, 30] - 0.20) < 1e-6
    assert np.all(g[ISL == 5] == atlas_modes.NO_SEED_METRES) and np.all(g[ISL == 0] == 0)


def test_distance_jfa_close_to_brute_force():
    """The atlas jump flood finds the true nearest same-island seed (within 1 texel)."""
    m = rnd(4) > 0.97
    s = RA.atlas_jfa(ISL, (ISL > 0) & m, True)
    yy, xx = np.mgrid[0:N, 0:N]
    worst = 0.0
    for y in range(N):
        for x in range(N):
            i = ISL[y, x]
            if i == 0:
                continue
            cand = np.argwhere((ISL == i) & m)
            if not len(cand):
                assert s[y, x, 0] < 0
                continue
            d = np.sqrt(((cand - [y, x]) ** 2).sum(1)).min()
            got = np.hypot(s[y, x, 0] - x, s[y, x, 1] - y)
            worst = max(worst, got - d)
    assert worst <= 1.0


@pytest.mark.parametrize("profile", ["linear", "smooth", "round"])
def test_bevel_matches_reference(ev, profile):
    m = np.zeros((N, N), np.float32)
    m[8:26, 8:36] = 1
    m[38:58, 8:32] = 1
    g = run(ev, "bevel", {"width": 0.05, "profile": profile}, {"mask": "m.out"}, {"m": m})
    r = RA.atlas_bevel(m, ISL, 5.0, profile)
    assert np.abs(g - r).max() < 1e-6
    # an island edge is no mask edge: island 1 is all mask inside rows 8..25, so its middle is 1
    assert g[15, 20] == 1.0


def test_directional_blur_matches_reference(ev):
    from patina.tex.reference.directional_blur import dblur_table

    x = rnd(5, 4)
    g = run(ev, "directional_blur", {"angle": 30.0, "length": 0.09}, {"x": "x.out"}, {"x": x})
    r = RA.atlas_directional_blur(x, ISL, dblur_table(30.0, 9.0))
    assert np.abs(g - r).max() < 2e-5


def test_ao_matches_reference(ev):
    h = rnd(6) * 0.01      # metres
    g = run(ev, "ao", {"radius": 0.05}, {"height": "h.out"}, {"h": h})
    r = RA.atlas_ao(h, ISL, 5.0, DENSITY)
    assert np.abs(g - r).max() < 1e-4
    assert np.all(g[ISL == 0] == 1.0)


def test_fill_matches_reference(ev):
    x = rnd(7, 4)
    g = run(ev, "atlas_fill", {}, {"x": "x.out"}, {"x": x}, internal=True)
    r = RA.atlas_fill(x, ISL)
    assert np.array_equal(g[ISL > 0], x[ISL > 0])          # covered texels keep their value
    assert np.array_equal(g, r)
    # every gutter texel took the value of a covered texel at most a few texels away
    cov_vals = {tuple(v) for v in x[ISL > 0].reshape(-1, 4).tolist()}
    assert all(tuple(v) in cov_vals for v in g[ISL == 0].reshape(-1, 4).tolist())


# --------------------------------------------------------------------------- isolation


def _cases():
    """(node, params, input names, output) for every atlas form; Gray inputs."""
    return [
        ("blur", {"sigma": 0.04}, ["x"], "out"),
        ("sharpen", {"radius": 0.02, "amount": 1.0}, ["x"], "out"),
        ("cavity", {"radius": 0.03}, ["height"], "out"),
        ("curvature", {"radius": 0.03}, ["height"], "signed"),
        ("dilate", {"radius": 0.03}, ["x"], "out"),
        ("erode", {"radius": 0.03}, ["x"], "out"),
        ("edge_detect", {"width": 0.04}, ["x"], "out"),
        ("distance", {"target": "on"}, ["mask"], "out"),
        ("bevel", {"width": 0.05}, ["mask"], "out"),
        ("directional_blur", {"angle": 45.0, "length": 0.1}, ["x"], "out"),
        ("slope_blur", {"intensity": 0.08, "samples": 8}, ["x", "slope"], "out"),
        ("smear", {"length": 0.1, "angle": 20.0}, ["x"], "out"),
        ("warp", {"amount": 0.08}, ["x"], "out"),
        ("warp", {"amount": 0.08}, ["x", "by_slope"], "out"),
        ("ao", {"radius": 0.08}, ["height"], "out"),
    ]


def test_every_atlas_form_is_covered():
    names = {c[0] for c in _cases()}
    assert names == set(atlas_modes.ATLAS)
    reg = get_registry()
    for d in reg.all_nodes():
        if d.neighbourhood:
            assert d.atlas is not None or d.atlas_note, f"{d.name}: neither an atlas form nor a refusal"


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c[0]}-{'-'.join(c[2])}")
def test_islands_do_not_bleed(ev, case):
    typ, params, ins, out = case
    target = 2                                  # the ring: neighbours all round, an island in its hole
    a = {n: rnd(10 + i) for i, n in enumerate(ins)}
    b = {}
    for i, n in enumerate(ins):
        v = rnd(50 + i) * 4.0 - 1.0             # other islands and the gutter change wildly
        v[ISL == target] = a[n][ISL == target]
        b[n] = v
    ga = run(ev, typ, params, {n: f"{n}.out" for n in ins}, a, out=out)
    gb = run(ev, typ, params, {n: f"{n}.out" for n in ins}, b, out=out)
    assert np.array_equal(ga[ISL == target], gb[ISL == target]), typ
    # and the filter did something on the island (not a pass-through that trivially isolates)
    if typ not in ("distance", "bevel"):
        assert not np.array_equal(ga[ISL == target], a[ins[0]][ISL == target]), typ


@pytest.mark.parametrize("typ", sorted(atlas_modes.REFUSED))
def test_tile_nodes_are_refused(ev, typ):
    d = get_registry().lookup(typ)
    ins = {n: "x.out" for n in d.inputs}
    with pytest.raises(EvaluationError) as e:
        run(ev, typ, {}, ins, {"x": rnd(1)})
    dg = e.value.diagnostics[0]
    assert dg["code"] == "E303" and dg["node"] == "n1" and dg.get("hint")


def test_narrow_island_warning(ev):
    g = ev.evaluate({"patina_ir": 1, "wrap": False, "seed": 0,
                     "nodes": [{"id": "x", "type": "__feed__"},
                               {"id": "n1", "type": "blur", "params": {"sigma": 0.04}, "inputs": {"x": "x.out"}}],
                     "outputs": {"o": "n1.out"}}, size=(N, N), feeds={"x": {"out": rnd(1)}}, atlas=CTX)
    w = [x for x in g.warnings if x["code"] == "W330"]
    assert len(w) == 1 and 4 in w[0]["data"]["first"] and w[0]["node"] == "n1"
    assert CTX.narrow_islands(7.0) == [2, 4]        # the 6-texel ring and strip
    assert CTX.narrow_islands(12.0) == [2, 3, 4]    # and the 10-texel square in the ring's hole
    assert CTX.narrow_islands(4.0) == []


def test_radius_is_clipped(ev):
    big = AtlasContext(texel_density=10000.0, coverage=CTX.coverage, island_id=ISL)
    g = ev.evaluate({"patina_ir": 1, "wrap": False, "seed": 0,
                     "nodes": [{"id": "x", "type": "__feed__"},
                               {"id": "n1", "type": "dilate", "params": {"radius": 0.05}, "inputs": {"x": "x.out"}}],
                     "outputs": {"o": "n1.out"}}, size=(N, N), feeds={"x": {"out": rnd(1)}}, atlas=big)
    assert any(w["code"] == "W331" for w in g.warnings)


def test_atlas_needs_its_maps(ev):
    d = {"patina_ir": 1, "wrap": False, "seed": 0,
         "nodes": [{"id": "n1", "type": "const_gray", "params": {"value": 0.5}}], "outputs": {"o": "n1.out"}}
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(d, size=(N, N))
    assert e.value.diagnostics[0]["code"] == "E302"
    bad = AtlasContext(texel_density=DENSITY, coverage=np.zeros((8, 8), np.float32),
                       island_id=np.zeros((8, 8), np.uint32))
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(d, size=(N, N), atlas=bad)
    assert e.value.diagnostics[0]["code"] == "E205"


def test_point_nodes_run_unchanged_in_atlas(ev):
    x = rnd(9)
    g = run(ev, "levels", {"in_lo": 0.2, "in_hi": 0.8}, {"x": "x.out"}, {"x": x})
    nodes = [{"id": "x", "type": "__feed__"},
             {"id": "n1", "type": "levels", "params": {"in_lo": 0.2, "in_hi": 0.8}, "inputs": {"x": "x.out"}}]
    t = ev.evaluate({"patina_ir": 1, "seed": 3, "nodes": nodes, "outputs": {"o": "n1.out"}}, size=(N, N),
                    feeds={"x": {"out": x}}).fields["o"]
    assert np.array_equal(g, t)


# --------------------------------------------------------------------------- 3D noise


def plane_positions(n, extent=1.0, tilt=0.3):
    """Positions of a tilted 1 m plane over the atlas square (texel centres)."""
    u = (np.arange(n) + 0.5) / n * extent
    U, V = np.meshgrid(u, u)
    p = np.zeros((n, n, 4), np.float32)
    p[..., 0] = U
    p[..., 1] = V * np.cos(tilt)
    p[..., 2] = V * np.sin(tilt) + 0.25
    return p


@pytest.mark.parametrize("typ, out, params", [
    ("fbm3d", "out", {"scale": 4.0, "octaves": 5}),
    ("fbm3d", "out", {"scale": 8.0, "octaves": 6, "mode": "ridged"}),
    ("worley3d", "f1", {"scale": 6.0}),
    ("worley3d", "edge", {"scale": 6.0}),
])
def test_noise3d_resolution_stable(ev, typ, out, params):
    """512 and 2048 (box-downsampled) agree on a plane, the same check the harness does for 2D."""
    from patina.testing.properties import box_down

    res = {}
    for n in (512, 2048):
        isl = np.ones((n, n), np.uint32)
        ctx = AtlasContext(texel_density=float(n), coverage=np.ones((n, n), np.float32), island_id=isl)
        doc = {"patina_ir": 1, "wrap": False, "seed": 1,
               "nodes": [{"id": "p", "type": "__feed__"},
                         {"id": "n1", "type": typ, "params": params, "inputs": {"position": "p.out"}}],
               "outputs": {"o": f"n1.{out}"}}
        res[n] = ev.evaluate(doc, size=(n, n), feeds={"p": {"out": (plane_positions(n), "Vec3")}},
                             atlas=ctx).fields["o"]
    d = np.abs(box_down(res[2048], 4) - res[512]).mean()
    assert d < 0.01, d


def test_cracks3d_tells_the_distance_along_the_surface(ev):
    """Going straight ahead, the distance to a crack falls by as much as one has gone, never faster; worley3d has the same pieces."""
    n, scale = 256, 6.0
    p = plane_positions(n)
    a, b = np.zeros((n, n, 4), np.float32), np.zeros((n, n, 4), np.float32)
    a[..., 0] = 1
    b[..., :3] = p[2, 1, :3] - p[1, 1, :3]
    up = np.zeros((n, n, 4), np.float32)
    up[..., :3] = np.cross(a[0, 0, :3], b[0, 0, :3] / np.linalg.norm(b[0, 0, :3]))
    ctx = AtlasContext(texel_density=float(n), coverage=np.ones((n, n), np.float32), island_id=np.ones((n, n), np.uint32))
    doc = {"patina_ir": 1, "wrap": False, "seed": 1,
           "nodes": [{"id": "p", "type": "__feed__"}, {"id": "n", "type": "__feed__"},
                     {"id": "c", "type": "cracks3d", "params": {"scale": scale}, "inputs": {"position": "p.out", "normal": "n.out"}},
                     {"id": "w", "type": "worley3d", "params": {"scale": scale}, "inputs": {"position": "p.out"}}],
           "outputs": {"far": "c.far", "id": "c.id", "same": "w.id"}}
    f = ev.evaluate(doc, size=(n, n), feeds={"p": {"out": (p, "Vec3")}, "n": {"out": (up, "Vec3")}}, atlas=ctx).fields
    far, cell = f["far"] / scale, f["id"]
    assert np.array_equal(cell, f["same"])
    gy, gx = np.gradient(far, 1 / n)
    steep = np.hypot(gx, gy)
    same = np.ones_like(cell, bool)
    same[1:-1, 1:-1] = (cell[1:-1, 1:-1] == cell[:-2, 1:-1]) & (cell[1:-1, 1:-1] == cell[2:, 1:-1]) & (cell[1:-1, 1:-1] == cell[1:-1, :-2]) & (cell[1:-1, 1:-1] == cell[1:-1, 2:])
    assert np.quantile(steep[same], 0.99) < 1.03 and np.median(steep[same]) > 0.97
    other = cell[:, 1:] != cell[:, :-1]
    assert far[:, 1:][other].max() < 1.01 / n                                              # beside a border it is nearly nothing


def test_noise3d_is_continuous_across_uv_cuts(ev):
    """Two islands that meet in 3D (one edge of a box) get the same noise along the shared edge, even
    though they are far apart in the atlas: that is what a 2D generator cannot do (W310)."""
    p = np.zeros((N, N, 4), np.float32)
    isl = np.zeros((N, N), np.uint32)
    # island 1: the top face z = 0.3, x in [0, 0.3], y in [0, 0.3]; its row 31 runs along y = 0.3
    # island 2 (far away in the atlas): the side face y = 0.3, x in [0, 0.3], z in [0, 0.3]; its row
    # 33 runs along z = 0.3 (the same 3D edge)
    t = (np.arange(32) + 0.5) / 32 * 0.3
    isl[0:32, 0:32] = 1
    p[0:32, 0:32, 0] = t[None, :]
    p[0:32, 0:32, 1] = t[:, None]
    p[0:32, 0:32, 2] = 0.3
    isl[33:64, 32:64] = 2
    p[33:64, 32:64, 0] = t[None, :]
    p[33:64, 32:64, 1] = 0.3
    p[33:64, 32:64, 2] = 0.3 - (np.arange(31) + 0.5)[:, None] / 32 * 0.3
    p[31, 0:32, 1] = 0.3
    p[33, 32:64, 2] = 0.3
    ctx = AtlasContext(texel_density=32 / 0.3, coverage=(isl > 0).astype(np.float32), island_id=isl)
    g = run(ev, "fbm3d", {"scale": 5.0}, {"position": "p.out"}, {"p": (p, "Vec3")}, ctx=ctx)
    assert np.abs(g[31, 0:32] - g[33, 32:64]).max() < 1e-6
