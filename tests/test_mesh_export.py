"""What goes into a GLB beside the plain triangles: normal maps in glTF's own frame."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from patina import cli
from patina.export import frames
from patina.export import glb as G
from patina.mesh import lean, uv
from patina.mesh.raster import rasterize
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
        assert off(frames.eight(baked[..., :3] * [1, -1, 1])).max() > 3 * got.max()
    assert off(frames.eight(baked[..., :3])).mean() > 10                                               # and with y the wrong way
    out = np.argwhere(owner == 0)[::97]                  # outside of the islands: what the nearest place inside has
    d = ((out[:, None] - np.stack([y, x], 1)[None]) ** 2).sum(2)
    near = [picture[y, x][r == r.min()] for r in d]
    assert all((picture[i, j] == c).all(1).any() for (i, j), c in zip(out, near))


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


@pytest.mark.gpu
def test_without_the_library_there_is_no_wrong_normal_map(made, monkeypatch, capsys):
    monkeypatch.setenv("PATINA_MESHOPT", "none")
    _, export = made
    out = export()
    said = capsys.readouterr()
    assert (said.out + said.err).count("W617") == 1
    mats = {m["name"]: m for m in G.read_glb(out / "thing.glb")[0]["materials"]}
    assert "normalTexture" not in mats["old"] and "normalTexture" in mats["rubber"]
