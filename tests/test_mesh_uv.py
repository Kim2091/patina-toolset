"""The xatlas atlas pack (patina/mesh/uv.py): boundaries, remap, determinism, density, errors."""

from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest

from mesh_helpers import ROOT, edge_neighbours, sharp_keys, worker_sample
from patina.mesh import uv
from patina.testing import mesh_samples

RES = 512


def _meshes():
    return {n: f() for n, f in mesh_samples.SAMPLES.items()}


@pytest.fixture(scope="module")
def packed():
    return {n: (m, uv.pack(m, RES, padding=4)) for n, m in _meshes().items()}


@pytest.fixture(params=list(mesh_samples.SAMPLES))
def pair(request, packed):
    return packed[request.param]


def test_xatlas_is_the_pinned_mit_package():
    from importlib.metadata import metadata

    md = metadata("xatlas")
    assert md["Version"] == "0.0.11"
    assert "MIT" in (md.get("License") or "") or any("MIT" in c for c in md.get_all("Classifier") or [])


def test_triangles_order_ids_and_normals_survive(pair):
    m, L = pair
    p = L.mesh
    assert p.n_triangles == m.n_triangles
    # same corners, same order: positions and split normals through the remap
    assert np.array_equal(p.position[p.triangles], m.position[m.triangles])
    assert np.array_equal(p.normal[p.triangles], m.normal[m.triangles])
    assert np.array_equal(p.position, m.position[p.xref]) and np.array_equal(p.normal, m.normal[p.xref])
    assert np.array_equal(p.tri_part, m.tri_part) and np.array_equal(p.tri_material, m.tri_material)
    assert np.array_equal(p.sharp_segments, m.sharp_segments)
    assert p.n_vertices >= m.n_vertices


def test_uvs_are_inside_the_atlas_and_islands_keep_one_orientation(pair):
    """Every UV triangle has area; an island is mirrored (turned by the pack) or not as a whole,
    never partly (the atlas normal path takes the mirror per triangle, tests/test_atlas_dome.py)."""
    _, L = pair
    p = L.mesh
    assert p.uv.dtype == np.float32
    assert p.uv.min() >= 0.0 and p.uv.max() <= 1.0
    a = uv.signed_uv_area(p, RES)
    assert (a != 0).all(), f"{int((a == 0).sum())} empty UV triangles"
    for i in np.unique(p.tri_island):
        s = np.sign(a[p.tri_island == i])
        assert (s == s[0]).all(), f"island {i} is partly mirrored"


def test_islands_are_numbered_and_single_part_material(pair):
    _, L = pair
    p = L.mesh
    ids = np.unique(p.tri_island)
    assert ids[0] == 1 and np.array_equal(ids, np.arange(1, len(ids) + 1))
    assert len(L.islands) == len(ids)
    for i in ids:
        sel = p.tri_island == i
        assert len(set(p.tri_part[sel].tolist())) == 1
        assert len(set(p.tri_material[sel].tolist())) == 1
    # a vertex never belongs to two islands (islands are cut apart in UV)
    vi = np.zeros(p.n_vertices, np.int64)
    for t, tri in enumerate(p.triangles):
        for v in tri:
            assert vi[v] in (0, p.tri_island[t])
            vi[v] = p.tri_island[t]


def _check_boundaries(m, layout):
    p = layout.mesh
    sharp = sharp_keys(m)
    crossings = 0
    for t1, t2, key in edge_neighbours(m):
        boundary = (m.tri_part[t1] != m.tri_part[t2] or m.tri_material[t1] != m.tri_material[t2]
                    or key in sharp)
        if boundary:
            crossings += 1
            assert p.tri_island[t1] != p.tri_island[t2], f"island crosses the boundary {t1}/{t2}"
    return crossings


def test_charts_respect_part_material_and_sharp_edges(pair):
    m, L = pair
    assert _check_boundaries(m, L) > 0


def test_charts_respect_boundaries_on_the_worker_sample():
    m = worker_sample()
    L = uv.pack(m, RES, padding=4)
    assert _check_boundaries(m, L) > 0


def test_material_boundary_on_a_smooth_edge_is_cut():
    """A material change across a smooth (shared-vertex) edge still splits the charts."""
    m = mesh_samples.cylinder()
    a = m.arrays()
    side = np.nonzero(np.abs(m.normal[m.triangles][:, 0, 2]) < 0.5)[0]
    a["tri_material"] = a["tri_material"].copy()
    a["tri_material"][side[: len(side) // 2]] = 1
    from patina.mesh.frozen import from_arrays

    m2 = from_arrays(a, {**m.header, "materials": ["steel", "paint"]})
    L = uv.pack(m2, RES, padding=4)
    assert _check_boundaries(m2, L) > 0
    for i in np.unique(L.mesh.tri_island):
        assert len(set(L.mesh.tri_material[L.mesh.tri_island == i].tolist())) == 1


def test_face_groups_split_on_sharp_list_even_with_shared_vertices():
    """An edge on the sharp list is a cut even when both triangles share its vertex indices."""
    from patina.mesh.frozen import from_arrays

    pos = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], np.float32)
    nrm = np.tile(np.array([[0, 0, 1]], np.float32), (4, 1))
    tri = np.array([[0, 1, 2], [0, 2, 3]], np.uint32)
    base = {"position": pos, "normal": nrm, "triangles": tri,
            "tri_part": np.zeros(2, np.uint32), "tri_material": np.zeros(2, np.uint32)}
    assert uv.face_groups(from_arrays(base)).tolist() == [0, 0]
    sharp = dict(base, sharp_segments=np.array([[0, 0, 0, 1, 1, 0]], np.float32),
                 sharp_convex=np.array([1], np.uint32), sharp_part=np.array([0], np.uint32),
                 sharp_normals=np.array([[0, 0, 1, 0, 0, 1]], np.float32))
    assert uv.face_groups(from_arrays(sharp)).tolist() == [0, 1]


def test_pack_is_deterministic(pair):
    m, L = pair
    L2 = uv.pack(m, RES, padding=4)
    assert L2.mesh.content_hash() == L.mesh.content_hash()
    assert L2.texel_density == L.texel_density


def test_pack_is_deterministic_in_a_fresh_process(packed):
    code = ("from patina.testing import mesh_samples as s; from patina.mesh import uv; "
            "print(uv.pack(s.beveled_box_pair(), 512, padding=4).mesh.content_hash())")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.strip()
    assert out == packed["beveled_box_pair"][1].mesh.content_hash()


def test_explicit_density_is_used(packed):
    m = packed["cylinder"][0]
    L = uv.pack(m, RES, texel_density=300.0, padding=4)
    assert L.texel_density == 300.0 and L.warnings == []
    ratios = np.array([i.ratio for i in L.islands])
    assert np.all(np.abs(ratios - 1) < 0.05), ratios
    assert L.density_at(2048) == pytest.approx(1200.0)


def test_auto_density_is_the_largest_that_fits(packed):
    m, L = packed["cylinder"]
    with pytest.raises(uv.UVPackError) as e:
        uv.pack(m, RES, texel_density=L.texel_density * 1.02, padding=4)
    d = e.value.diagnostics[0]
    assert d.code == "E432" and "largest density" in d.hint
    assert d.data["largest_fitting"] == pytest.approx(L.texel_density, rel=1e-6)


def test_density_report(pair):
    _, L = pair
    rep = L.report()
    assert rep["islands"] == len(L.islands) and rep["texel_density"] > 0
    big = [i for i in L.islands if i.uv_area_texels >= uv.MIN_CHECKED_TEXELS]
    assert big and all(abs(i.ratio - 1) <= uv.DENSITY_TOLERANCE for i in big)
    for i in L.islands:
        assert i.density == pytest.approx((i.uv_area_texels / i.area_m2) ** 0.5)


def test_w320_names_a_stretched_island(packed):
    _, L = packed["beveled_box_pair"]
    p = L.mesh
    big = max(L.islands, key=lambda i: i.uv_area_texels)
    verts = np.unique(p.triangles[p.tri_island == big.id])
    uvs = p.uv.copy()
    c = uvs[verts].mean(axis=0)
    uvs[verts] = c + (uvs[verts] - c) * 0.5      # half the density on that island
    from dataclasses import replace

    islands, warns = uv.island_stats(replace(p, uv=uvs), L.texel_density, RES)
    assert [w.code for w in warns] == ["W320"]
    assert big.id in warns[0].data["islands"]
    assert islands[big.id - 1].ratio == pytest.approx(0.5 * big.ratio, rel=1e-3)


@pytest.mark.parametrize("kw, text", [
    ({"resolution": 500}, "power of two"),
    ({"resolution": 32}, "power of two"),
    ({"padding": -1}, "padding"),
    ({"padding": 2.5}, "padding"),
    ({"texel_density": 0.0}, "texel density"),
    ({"texel_density": float("nan")}, "texel density"),
])
def test_bad_settings_are_e433(packed, kw, text):
    m = packed["cylinder"][0]
    args = {"resolution": RES, "padding": 4} | kw
    with pytest.raises(uv.UVPackError) as e:
        uv.pack(m, **args)
    assert e.value.diagnostics[0].code == "E433" and text in e.value.diagnostics[0].message


def test_packing_a_packed_mesh_is_refused(packed):
    with pytest.raises(uv.UVPackError) as e:
        uv.pack(packed["cylinder"][1].mesh, RES)
    assert e.value.diagnostics[0].code == "E433"


def test_settings_record_is_a_full_cache_key(packed):
    rec = packed["cylinder"][1].settings.record()
    assert rec["xatlas"] == "0.0.11" and rec["pack_options"]["rotate_charts"] is True
    assert rec["resolution"] == RES and rec["padding"] == 4


def test_packed_mesh_round_trips_through_npz(packed, tmp_path):
    from patina.mesh import frozen

    p = packed["beveled_box_pair"][1].mesh
    p.save(tmp_path / "packed.npz")
    assert frozen.load(tmp_path / "packed.npz").content_hash() == p.content_hash()


# ------------------------------------------------------------------ small triangles and lone charts


def _flat(position, normal, triangles):
    from patina.mesh.frozen import from_arrays

    z = np.zeros(len(triangles), np.uint32)
    return from_arrays({
        "position": np.float32(position), "normal": np.float32(normal), "triangles": np.uint32(triangles),
        "tri_part": z, "tri_material": z, "sharp_segments": np.zeros((0, 6), np.float32),
        "sharp_convex": np.zeros(0, np.uint32), "sharp_part": np.zeros(0, np.uint32),
        "sharp_normals": np.zeros((0, 6), np.float32)}, {"parts": ["a"], "materials": ["m"]})


def _quad(w, h):
    return _flat([[0, 0, 0], [w, 0, 0], [0, h, 0], [w, h, 0]], [[0, 0, 1]] * 4, [[0, 1, 2], [1, 3, 2]])


@pytest.mark.parametrize("height", [0.0, 1e-14])
def test_triangles_xatlas_ignores_get_island_0(height):
    quads = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 0, 0], [2, 1, 0], [2, 1, 1], [2, 0, 1]]
    m = _flat([*quads, [4, 0, 0], [5, 0, 0], [4.5, height, 0]], [[0, 0, 1]] * 4 + [[1, 0, 0]] * 4 + [[0, 0, 1]] * 3,
              [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7], [8, 9, 10]])
    L = uv.pack(m, 256)
    assert L.mesh.tri_island.tolist() == [1, 1, 2, 2, 0]
    assert len(L.islands) == 2


@pytest.mark.parametrize("side", [1e-3, 4e-4, 5e-5])
def test_tiny_triangles_get_a_place(side):
    L = uv.pack(_quad(side, side), 256, texel_density=100 / side)
    assert L.mesh.tri_island.tolist() == [1, 1]
    assert np.abs(uv.signed_uv_area(L.mesh, 256)) == pytest.approx([5000, 5000], rel=0.03)


@pytest.mark.parametrize("w, h", [(1, 1), (1, 0.05)])
def test_a_lone_chart_is_not_shrunk_unnoticed(w, h):
    m = _quad(w, h)
    L = uv.pack(m, 256)                                 # never returned: every density seemed to fit
    assert 240 < L.texel_density <= 256
    assert L.islands[0].density >= L.texel_density * 0.99
    with pytest.raises(uv.UVPackError) as e:
        uv.pack(m, 256, texel_density=1000)
    assert [d.code for d in e.value.diagnostics] == ["E432"]
    assert e.value.diagnostics[0].data["largest_fitting"] == pytest.approx(L.texel_density)


def _with_a_sliver(m, wide=0.0):
    """The mesh and one loose triangle without area across one of its sides, as cuts and joints leave them."""
    from patina.mesh.frozen import from_arrays

    a = {k: np.array(v) for k, v in m.arrays().items()}
    p, q = a["position"][a["triangles"][0, 0]], a["position"][a["triangles"][0, 1]]
    n = len(a["position"])
    a["position"] = np.concatenate([a["position"], np.float32([p, q, (p + q) / 2 + wide])])
    a["normal"] = np.concatenate([a["normal"], np.repeat(a["normal"][a["triangles"][0, :1]], 3, 0)])
    a["triangles"] = np.concatenate([a["triangles"], np.uint32([[n, n + 1, n + 2]])])
    for k in ("tri_part", "tri_material"):
        a[k] = np.concatenate([a[k], a[k][:1]])
    return from_arrays(a, {k: v for k, v in m.header.items() if k != "counts"})


@pytest.mark.parametrize("sample", ["cylinder", "beveled_box_pair"])
def test_a_triangle_without_area_does_not_shrink_the_others(sample):
    m = mesh_samples.SAMPLES[sample]()
    a, b = uv.pack(m, RES, padding=4), uv.pack(_with_a_sliver(m), RES, padding=4)
    assert b.texel_density > 0.9 * a.texel_density
    p = b.mesh
    t = p.uv[p.triangles[-1]]
    assert np.abs(uv.signed_uv_area(p, RES))[-1] < 0.5 and t.min() >= 0 and t.max() <= 1
    near = p.uv[p.triangles[:-1]].reshape(-1, 2)
    assert all(np.linalg.norm(near - c, axis=1).min() < 1.5 / RES for c in t), "it lies on an island"


def test_a_dome_is_not_left_stretched():
    """xatlas laid a fifth of it down at half its size in one direction."""
    from patina.mesh.charts import LIMIT, flat, lengths

    n, x = 24, np.linspace(-0.5, 0.5, 24)
    u, v = (a.ravel() for a in np.meshgrid(x, x, indexing="ij"))
    z = 0.48 * np.exp(-9 * (u * u + v * v))
    N = np.stack([18 * u * z, 18 * v * z, np.ones(n * n)], 1)
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    m = _flat(np.stack([u, v, z], 1), N / np.linalg.norm(N, axis=1, keepdims=True), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]))
    ch = uv.compute_charts(m)
    q, area = flat(m.position.astype(float), m.triangles.astype(int))
    large, small = lengths(q, area, ch.uv.astype(float)[ch.triangles])
    assert area[(large > LIMIT[1]) | (small < LIMIT[0])].sum() < 0.01 * area.sum()
    assert ch.chart.max() <= 6                          # and it does not fall to pieces for that


def test_an_empty_picture_is_reported(monkeypatch):
    m = mesh_samples.SAMPLES["cylinder"]()
    assert not [w for w in uv.pack(m, RES).warnings if w.code == "W322"]
    monkeypatch.setattr(uv, "LEAST_FILLED", 0.99)
    assert [w.code for w in uv.pack(m, RES).warnings if w.code == "W322"] == ["W322"]


def test_islands_on_top_of_each_other_are_found():
    from dataclasses import replace

    m = uv.pack(mesh_samples.SAMPLES["cylinder"](), RES).mesh
    assert uv.shared(m) == (0.0, [])
    T, isl = np.asarray(m.triangles), np.asarray(m.tri_island)
    a, b = np.argsort(-np.bincount(isl))[:2]
    c = [np.asarray(m.uv)[np.unique(T[isl == k])] for k in (a, b)]
    moved = np.array(m.uv, copy=True)
    moved[np.unique(T[isl == b])] += c[0].mean(0) - c[1].mean(0)
    much, who = uv.shared(replace(m, uv=moved))
    assert much > 0.02 and {int(a), int(b)} <= set(who)
