"""What goes into a GLB beside the plain triangles: normal maps in glTF's own frame, pieces that repeat, levels of detail."""

from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest

from patina import cli
from patina.export import frames
from patina.export import glb as G
from patina.export import scene as S
from patina.mesh import lean, uv
from patina.mesh.raster import rasterize
from patina.shape import read
from patina.shape.run import load
from patina.testing import mesh_samples
from patina.usd import runtime_model as RT

needs = pytest.mark.skipif(not lean.ready(), reason="meshoptimizer is not there (scripts/fetch_toolchain.sh meshoptimizer)")
unit = lambda a: a / np.linalg.norm(a, axis=-1, keepdims=True)  # noqa: E731
IN_GLTF = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
SHAPE = '''from patina.shape import *
def build():
    m = Model()
    m.stuff("old", colour="#804020", worn=0.5)
    m.add("body", box(.4, .3, .2, .01), "rubber")
    m.add("bolt", [bolt(.02, "hex").turn(50 * i).move(-.15 + .06 * i, 0, .1) for i in range(6)], "steel")
    m.keep("bolt")
    for i in range(6):
        m.add("knob", ball(.02).move(-.15 + .06 * i, .1, .12), "old")
    return m
'''


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))


def odd_islands(mesh):
    """Each island turned, sheared, and every other one mirrored, inside the box it had."""
    U = mesh.uv.astype(float).copy()
    for k in np.unique(mesh.tri_island[mesh.tri_island > 0]):
        v = np.unique(mesh.triangles[mesh.tri_island == k])
        lo, hi = U[v].min(0), U[v].max(0)
        a = 0.7 * k
        A = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]) @ [[1, 0.35], [0, 1]] @ np.diag([-1 if k % 2 else 1, 1])
        q = (U[v] - (lo + hi) / 2) @ A.T
        q *= ((hi - lo) / np.maximum(np.ptp(q, axis=0), 1e-9)).min()
        U[v] = q - (q.min(0) + q.max(0)) / 2 + (lo + hi) / 2
    return dataclasses.replace(mesh, uv=U.astype(np.float32))


def share_of(q, x):
    """Where the points x lie in the triangles q (n, 3, 2)."""
    e, f, d = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0], x - q[:, 0]
    det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    b, c = (d[:, 0] * f[:, 1] - d[:, 1] * f[:, 0]) / det, (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / det
    return np.stack([1 - b - c, b, c], 1)


@needs
@pytest.mark.gpu
@pytest.mark.parametrize("sample", ["cylinder", "beveled_box_pair"])
def test_a_normal_map_shows_the_same_in_remix_and_in_gltf(tmp_path, gpu_device, sample):
    size = 256
    mesh = odd_islands(uv.pack(mesh_samples.SAMPLES[sample](), size, padding=4).mesh)
    owner = rasterize(mesh, size, gpu_device)["triangle_id"]
    y, x = np.nonzero(owner)
    wave = np.stack([0.5 * np.sin(x / 9), 0.5 * np.cos(y / 7), np.ones(len(x))], 1)                   # slopes up to 35 degrees, as patina bakes them: y down
    baked = np.zeros((size, size, 4), np.float32) + np.float32([0, 0, 1, 0])
    baked[y, x, :3] = unit(wave)

    t, X = mesh.triangles[owner[y, x].astype(int) - 1].astype(int), np.stack([(x + 0.5) / size, (y + 0.5) / size], 1)
    q = RT.runtime_uv(mesh.uv)[t]
    n = unit(np.einsum("ni,nij->nj", share_of(q, X), mesh.normal.astype(float)[t]))
    T, B, bad = RT.gen_tang_space(q, mesh.position.astype(float)[t], n)
    remix = RT.shade_normal(T, B, n, baked[y, x, :3].astype(float)) @ IN_GLTF.T

    old, tri, tangent = frames.corners(mesh.position, mesh.normal, mesh.uv, mesh.triangles)
    P, N, U = mesh.position[old], mesh.normal[old], mesh.uv[old]
    assert np.array_equal(old[tri], mesh.triangles) and {-1.0, 1.0} == set(tangent[:, 3].tolist())
    picture = frames.eight(frames.to_mikk(baked, owner, P, N, U, tri, tangent))
    G.write_glb(tmp_path / "a.glb", "a", P, N, U, tri, normal_png=G.png_bytes(picture), tangents=tangent)
    doc, data = G.read_glb(tmp_path / "a.glb")
    p = doc["meshes"][0]["primitives"][0]
    a = {k: G.accessor_array(doc, data, i).astype(float) for k, i in p["attributes"].items()}
    assert "normalTexture" in doc["materials"][0] and "normal_map" not in doc["asset"]["extras"]
    assert np.allclose(np.linalg.norm(a["TANGENT"][:, :3], axis=1), 1, atol=1e-5)

    def gltf(pic):
        """As the MikkTSpace shader does it: nothing is made to length one before the end."""
        c = G.accessor_array(doc, data, p["indices"]).reshape(-1, 3)[owner[y, x].astype(int) - 1].astype(int)
        s = share_of(a["TEXCOORD_0"][c], X)
        n, t = (np.einsum("ni,nij->nj", s, a[k][c][..., :3]) for k in ("NORMAL", "TANGENT"))
        v = pic[y, x] / 255 * 2 - 1
        return unit(t * v[:, :1] + a["TANGENT"][c[:, 0], 3:] * np.cross(n, t) * v[:, 1:2] + n * v[:, 2:])

    off = lambda pic: np.degrees(np.arccos(np.clip((gltf(pic) * remix).sum(1), -1, 1)))[~bad]  # noqa: E731
    got = off(picture)
    print(sample, "degrees:", got.mean(), np.percentile(got, 99), got.max(), len(got), "texels, as it was:", off(frames.eight(baked[..., :3] * [1, -1, 1])).mean())
    assert (~bad).mean() > 0.99 and got.mean() < 0.5 and got.max() < 2
    if sample == "cylinder":                             # what would be wrong without it: the frame of a triangle is not that of its corners
        assert off(frames.eight(baked[..., :3] * [1, -1, 1])).max() > 2 * got.max()
    assert off(frames.eight(baked[..., :3])).mean() > 10                                               # and with y the wrong way
    out = np.argwhere(owner == 0)[::97]                  # outside of the islands: what the nearest place inside has
    d = ((out[:, None] - np.stack([y, x], 1)[None]) ** 2).sum(2)
    near = [picture[y, x][r == r.min()] for r in d]
    assert all((np.abs(picture[i, j].astype(int) - c) <= 1).all(1).any() for (i, j), c in zip(out, near))   # each pixel is rounded by its own grain


@needs
def test_corners_without_a_place_on_the_picture_get_a_tangent():
    P, N = np.eye(3), np.tile([0, 0, 1.0], (3, 1))
    _, _, t = frames.corners(P, N, np.zeros((3, 2)), [[0, 1, 2]])
    assert np.allclose(np.linalg.norm(t[:, :3], axis=1), 1) and np.abs((t[:, :3] * N).sum(1)).max() < 1e-5


@pytest.fixture
def made(tmp_path):
    f = tmp_path / "thing.py"
    f.write_text(SHAPE)

    def export(*more, out="x"):
        assert cli.main(["export", str(f), "-o", str(tmp_path / out), "--size", "64", *more]) == 0
        return tmp_path / out

    return f, export


@needs
@pytest.mark.gpu
def test_pieces_that_repeat_are_stored_once(made):
    f, export = made
    out = export()
    doc, data = G.read_glb(out / "thing.glb")
    whole = load(f).whole()
    bolt = next(x.part for x in load(f).parts if x.name == "bolt").triangles // 6
    names = [n["name"] for n in doc["nodes"]]
    assert names == ["thing", "bolt", "bolt_2", "bolt_3", "bolt_4", "bolt_5", "bolt_6"] and doc["nodes"][0]["children"] == [1, 2, 3, 4, 5, 6]
    assert len({n["mesh"] for n in doc["nodes"][1:]}) == 1 and len(doc["meshes"]) == 2
    stored = sum(len(G.accessor_array(doc, data, p["indices"])) // 3 for m in doc["meshes"] for p in m["primitives"])
    assert stored == whole.triangles - 5 * bolt                                                        # the worn knobs have an atlas: all stay
    back = read(out / "thing.glb")
    a, b = (np.sort(np.concatenate([n.P[n.T].mean(1) for n in p.nets]).sum(1)) for p in (back, whole))
    assert back.triangles == whole.triangles and np.abs(a - b).max() < 1e-5 and np.allclose(back.lo, whole.lo, atol=1e-5) and np.allclose(back.hi, whole.hi, atol=1e-5)
    said = json.loads((out / "export.json").read_text())
    assert said["settings"]["glb_repeats"] == [{"mesh": "bolt", "triangles": bolt, "nodes": names[1:]}] and said["settings"]["glb_triangles_stored"] == stored
    row = {r["name"]: r for r in said["parts"]}
    assert row["bolt"]["glb"]["triangles"] == 0 and row["body"]["glb"]["triangles"] == row["body"]["triangles"]
    assert (out / "asset.usda").read_text().count("def Mesh") == 3 and "Instancer" not in (out / "asset.usda").read_text()
    mats = {m["name"]: m for m in doc["materials"]}
    of = {mats_["name"]: p for m in doc["meshes"] for p in m["primitives"] for mats_ in [doc["materials"][p["material"]]]}
    assert "TANGENT" in of["old"]["attributes"] and "normalTexture" in mats["old"] and "TANGENT" not in of["rubber"]["attributes"]


def _balls(n, copies):
    """A ball of about n triangles, so many times."""
    a = int(np.sqrt(n / 2))
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, a, endpoint=False), np.linspace(0, np.pi, a + 1))
    N = np.stack([np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), np.cos(v)], 2).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(a), np.arange(a))
    c = lambda i, j: (j * a + i % a).ravel()  # noqa: E731
    T = np.concatenate([np.stack([c(i, j), c(i, j + 1), c(i + 1, j + 1)], 1), np.stack([c(i, j), c(i + 1, j + 1), c(i + 1, j)], 1)])
    T = T[np.linalg.norm(np.cross(N[T[:, 1]] - N[T[:, 0]], N[T[:, 2]] - N[T[:, 0]]), axis=1) > 1e-9]
    k = np.arange(copies)
    P = np.concatenate([N * 0.1 + [0.3 * x, 0, 0] for x in k])
    return S.Prim(0, P, np.tile(N, (copies, 1)), np.tile(N[:, :2], (copies, 1)), np.concatenate([T + len(N) * x for x in k]))


def test_copies_with_their_triangles_in_another_order_are_found():
    ball, turn = _balls(400, 1), np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0], [0.48, 0.64, 0.6]])
    P = ball.P * [1, 1.3, 0.7] + [0, 0.02, 0] * (ball.P[:, :1] > 0)
    mixed = np.random.default_rng(1).permutation(len(ball.T))
    T = np.stack([np.roll(t, i % 3) for i, t in enumerate(ball.T[mixed])]) + len(P)
    p = S.Prim(0, np.concatenate([P, P @ turn.T + 1]), np.concatenate([ball.N, ball.N @ turn.T]), np.tile(ball.UV, (2, 1)), np.concatenate([ball.T, T]))
    big = dataclasses.replace(p, P=np.concatenate([p.P, p.P + [3, 0, 0]]), N=np.tile(p.N, (2, 1)), UV=np.tile(p.UV, (2, 1)), T=np.concatenate([p.T, p.T + len(p.P)]))
    g, _ = S.repeated("a", [big])
    assert g[0].triangles == g[1].triangles == len(ball.T) and len(g[1].places) == 3
    M = g[1].places[0][1]
    assert np.allclose(np.linalg.det(M[:3, :3]), 1)


def test_a_node_has_to_be_worth_it():
    small, few, many = _balls(60, 40), _balls(400, 2), _balls(400, 5)
    assert len(S.repeated("a", [small])[0]) == 1 and len(S.repeated("a", [few])[0]) == 1
    g, left = S.repeated("a", [many])
    assert len(g) == 2 and len(g[1].places) == 4 and len(left[0]) == g[0].triangles and S.drawn(g) == len(many.T)    # all of it repeats: the first is the root
    assert len(S.repeated("a", [many], keep=[0])[0]) == 1
    turned = dataclasses.replace(many, UV=many.UV + np.repeat(np.arange(5), len(many.P) // 5)[:, None] * 0.1)
    assert len(S.repeated("a", [turned])[0]) == 1 and len(S.repeated("a", [dataclasses.replace(turned, plain=True)])[0]) == 2


@needs
def test_levels_get_lighter_and_stay_whole():
    ball = _balls(6000, 3)
    got = S.levels([S.Group("a", [ball])], 4)
    n = [x.triangles / len(ball.T) for x in got]
    assert len(got) == 4 and np.allclose(n, [0.5, 0.25, 0.125, 0.0625], rtol=0.15) and [x.error for x in got] == sorted(x.error for x in got)
    corners = {tuple(p) for p in ball.P.round(6)}
    for x in got:
        p = x.groups[0].prims[0]
        assert {tuple(q) for q in p.P.round(6)} <= corners and lean.pieces(p.P, p.T).max() == 2 and p.surface > 0.6 * ball.surface
        assert np.abs(np.linalg.norm(p.P - [[0.3 * round(q / 0.3), 0, 0] for q in p.P[:, 0]], axis=1) - 0.1).max() < 1e-6
    leaves = np.random.default_rng(1).uniform(-3, 3, (500, 1, 3)) + np.array([[0, 0, 0], [0.03, 0, 0], [0.03, 0.03, 0], [0, 0.03, 0]])
    T = (np.array([[0, 1, 2], [0, 2, 3]]) + 4 * np.arange(500)[:, None, None]).reshape(-1, 3)
    tree = S.Prim(0, leaves.reshape(-1, 3), np.tile([0, 0, 1.0], (2000, 1)), np.zeros((2000, 2)), T)
    assert all(x.groups[0].prims[0].surface > 0.6 * tree.surface for x in S.levels([S.Group("t", [tree])], 4))                             # a tree does not lose its leaves


def test_a_level_that_saves_too_little_takes_the_next_error():
    n, r = 40, np.random.default_rng(1)
    x, y = np.meshgrid(np.arange(n + 1) / n, np.arange(n + 1) / n)
    P = np.stack([x, y, 0.02 * r.uniform(-1, 1, x.shape)], -1).reshape(-1, 3)                       # bumps of 2 % of its size: too much for the first error, not for a later one
    q = (np.arange(n)[:, None] * (n + 1) + np.arange(n)).ravel()
    T = np.concatenate([np.stack([q, q + 1, q + n + 2], 1), np.stack([q, q + n + 2, q + n + 1], 1)])
    rough = S.Prim(0, P, np.tile([0, 0, 1.0], (len(P), 1)), P[:, :2], T)
    got = S.levels([S.Group("a", [rough])], 1)
    assert len(got) == 1 and got[0].triangles <= 0.8 * len(T) and got[0].error > S.ERROR[0]


@needs
@pytest.mark.gpu
def test_levels_as_files(made, capsys):
    f, export = made
    out = export("--lods", "2")
    said, text = json.loads((out / "export.json").read_text())["settings"]["lods"], capsys.readouterr().out
    full = load(f).triangles
    assert [x["file"] for x in said] == ["thing_lod1.glb", "thing_lod2.glb"] and "level 2:" in text and "pixels on the screen" in text
    before = full
    for x in said:
        doc, data = G.read_glb(out / x["file"])
        assert read(out / x["file"]).triangles == x["triangles"] < 0.7 * before and doc["asset"]["extras"]["lod"] == x
        before = x["triangles"]
        assert doc["images"] and all("bufferView" not in i and (out / i["uri"]).is_file() for i in doc["images"])
        assert [m["name"] for m in doc["materials"]] == [m["name"] for m in G.read_glb(out / "thing.glb")[0]["materials"]] and len(doc["nodes"]) == 7
    full_ = {p.name: p.read_bytes() for p in export(out="y").rglob("*") if p.suffix in (".dds", ".usda")}
    assert full_ and all((next(out.rglob(k))).read_bytes() == v for k, v in full_.items())             # the Remix files know nothing of it


def test_levels_that_cannot_be(made, tmp_path, capsys):
    f, _ = made
    for more, what in ((["--lods", "9"], "from 1 to 4"), (["--lods", "2", "--format", "usda"], "GLB")):
        assert cli.main(["export", str(f), "-o", str(tmp_path / "z"), "--size", "64", *more]) == 1
        said = capsys.readouterr()
        assert what in said.out + said.err
    (tmp_path / "a.pat").write_text('material(base=surface(albedo="#808080"))\n')
    assert cli.main(["export", str(tmp_path / "a.pat"), "-o", str(tmp_path / "z"), "--lods", "2"]) == 1


@pytest.mark.gpu
def test_without_the_library_there_is_no_wrong_normal_map(made, monkeypatch, capsys):
    monkeypatch.setenv("PATINA_MESHOPT", "none")
    _, export = made
    out = export("--lods", "2")
    said = capsys.readouterr()
    assert (said.out + said.err).count("W617") == 2 and not list(out.glob("*_lod*"))
    mats = {m["name"]: m for m in G.read_glb(out / "thing.glb")[0]["materials"]}
    assert "normalTexture" not in mats["old"] and "normalTexture" in mats["rubber"]
