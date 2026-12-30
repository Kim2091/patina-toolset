"""An untidy mesh from a file (tests/untidy_mesh.py): read, cleaned, reduced, shown and written again, with its texture layout, borders, edges, materials and textures."""

import re

import numpy as np
import pytest
from untidy_mesh import textures, untidy, write

import patina.cli as cli
from patina.mesh import lean
from patina.model import build as B
from patina.model.export import export_model
from patina.shape import Net, Part, ShapeError, box, faults, mend, read, rims
from patina.shape.cli import load
from patina.shape.read import BROUGHT

SHAPE = 'from patina.shape import *\ndef build():\n    m = Model()\n    m.add("old", read("untidy.gltf", mend=True))\n    return m\n'


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture
def old(tmp_path):
    return tmp_path / "untidy.gltf"


def area(p) -> dict:
    out = {}
    for n in p.nets:
        X = n.P[n.T]
        out[n.stuff] = out.get(n.stuff, 0) + np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1).sum() / 2
    return out


def same_look(a: Part, b: Part, uv: float, turn: float, n: int = 3000):
    """At places all over b: the material, the place on the picture and the direction are those of a."""
    rng = np.random.default_rng(0)
    for m in b.nets:
        o = next(x for x in a.nets if x.stuff == m.stuff)
        X = m.P[m.T]
        s = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1)
        t, w = rng.choice(len(s), n, p=s / s.sum()), rng.dirichlet((1, 1, 1), n)
        at = lambda v, w=w, t=t, m=m: np.einsum("nk,nkd->nd", w, v[m.T[t]])  # noqa: E731
        P, UV, N = at(m.P), at(m.UV), at(m.N)
        F = np.cross(X[t, 1] - X[t, 0], X[t, 2] - X[t, 0])
        A, B_, C = (o.P[o.T[:, i]] for i in range(3))
        f = np.cross(B_ - A, C - A)
        f /= np.maximum(np.linalg.norm(f, axis=1), 1e-30)[:, None]
        off = np.full(n, np.inf)
        for i in range(n):                               # the triangle of a that lies there and looks the same way
            q = P[i] - A
            d = (q * f).sum(1)
            w2 = np.stack([(np.cross(C - B_, P[i] - B_) * f).sum(1), (np.cross(A - C, P[i] - C) * f).sum(1), (np.cross(B_ - A, q) * f).sum(1)], 1)
            w2 /= np.maximum(w2.sum(1), 1e-30)[:, None]
            ok = np.flatnonzero((np.abs(d) < 0.002) & (w2.min(1) > -0.02) & ((f @ F[i]) > 0.9 * np.linalg.norm(F[i])))
            if len(ok):
                u, v = np.einsum("kj,kjd->kd", w2[ok], o.UV[o.T[ok]]), np.einsum("kj,kjd->kd", w2[ok], o.N[o.T[ok]])
                bad = np.degrees(np.arccos(np.clip((v @ N[i]) / np.linalg.norm(v, axis=1) / np.linalg.norm(N[i]), -1, 1))) > turn
                off[i] = np.where(bad, np.inf, np.linalg.norm(u - UV[i], axis=1)).min()
        assert np.quantile(off, 0.995) < uv, f"{m.stuff}: the picture slips by {np.quantile(off, 0.995):.4f}"


def test_mend_cleans_and_changes_nothing_else(old):
    write(old, untidy())
    p = read(old)
    f = faults(p)
    assert len(f.holes) == 2 and f.thin == 2 and f.double == 1 and "without area" in str(f)
    q = mend(p)
    f = faults(q)
    assert (f.thin, f.double, len(f.crowded), len(f.turned), len(f.holes)) == (0, 0, 0, 0, 2), "the barrel is open at both ends; the splinter left no gap"
    assert sum(len(n.P) for n in q.nets) < 0.25 * sum(len(n.P) for n in p.nets)
    A, C = area(p), area(q)
    paint = next(k for k in A if ":paint" in k)
    A[paint] -= 0.3 * 2 * np.sin(np.pi / 48) * 0.8 / 24 / 2                                         # the double one is gone
    assert all(C[k] == pytest.approx(A[k], rel=1e-5) for k in A)
    same_look(p, q, 1e-4, 0.5, 600)
    assert mend(q).triangles == q.triangles and [len(n.P) for n in mend(q).nets] == [len(n.P) for n in q.nets], "a clean one stays as it is"
    assert read(old, mend=True).triangles == q.triangles


def test_faults_in_words():
    b = box(1, 1, 1, 0)
    assert not faults(b) and str(faults(b)) == "closed and sound"
    n = b.one().nets[0]
    fin = Net(np.array([[-0.5, -0.5, 1], [0.5, -0.5, 1], [0, -1, 1.5]], float), np.array([[0, 0, 1.0]] * 3), np.array([[0, 1, 2]]), None, n.stuff)
    f = faults(Part([*b.nets, fin]))
    assert len(f.crowded) == 1 and "more than two faces" in str(f)
    T = n.T.copy()
    T[0] = T[0, ::-1]
    f = faults(Part([Net(n.P, n.N, T, n.UV, n.stuff)]))
    assert len(f.turned) == 3 and "different sides" in str(f)
    back = Part([n, Net(n.P, -n.N, n.T[:, ::-1], n.UV, n.stuff)])
    assert mend(back).triangles == 2 * b.triangles, "a second face that looks the other way is meant"
    with pytest.raises(ShapeError, match="give it a part"):
        mend("old.glb")


@pytest.mark.skipif(not lean.ready(), reason="needs meshoptimizer")
def test_an_untidy_mesh_goes_through_load(old):
    write(old, untidy())
    (old.parent / "a.py").write_text(SHAPE)
    p, q = read(old, mend=True), load(old.parent / "a.py").whole()
    assert q.triangles < 0.5 * p.triangles
    same_look(p, q, 0.01, 6)
    A, C = area(p), area(q)
    assert all(C[k] == pytest.approx(A[k], rel=2e-3) for k in A)
    f, g = faults(p), faults(q)
    assert len(f.holes) == len(g.holes) == 2 and not len(g.crowded) and not len(g.turned)
    assert [r.length for r in g.holes] == pytest.approx([r.length for r in f.holes], rel=1e-3)
    edge = lambda x: np.sort(np.concatenate([n.P[(np.abs(n.P[:, 2] - 0.4) < 1e-6)] for n in x.nets if ":wood" not in n.stuff]), 0)  # noqa: E731
    assert len(edge(q)) > 40, "the border between two materials stays where it is"
    wood = next(n for n in q.nets if ":wood" in n.stuff)
    assert (np.abs(wood.N).max(1) > 0.999).all(), "hard edges stay hard"


def test_all_textures_come_along(old):
    tex = write(old, untidy())
    p = read(old)
    k = {n.stuff.split(":")[1]: BROUGHT[n.stuff] for n in p.nets}
    lin = lambda a: np.where(a / 255 <= 0.04045, a / 255 / 12.92, ((a / 255 + 0.055) / 1.055) ** 2.4)  # noqa: E731
    f, t = B.brought(k["band"], 1024), tex["band"]
    assert f["albedo"].shape == (64, 64, 4) and np.allclose(f["albedo"][..., :3], lin(t["colour"]), atol=1e-4)
    assert np.allclose(f["roughness"], 0.5 * t["orm"][..., 1] / 255, atol=1e-4) and np.allclose(f["metallic"], t["orm"][..., 2] / 255, atol=1e-4)
    want = (t["normal"] / 127.5 - 1) * [1, -1, 1]
    assert np.allclose(f["normal"][..., :3], want, atol=0.02), "y runs down in Patina, up in the file"
    assert np.allclose(f["emissive"][..., :3], lin(t["light"]), atol=1e-4) and k["band"].glow == 3
    assert "emissive" not in B.brought(k["paint"], 1024) and k["paint"].glow == 0
    assert B.brought(k["band"], 32)["normal"].shape == (32, 32, 4)
    assert not k["wood"].brought and k["wood"].plain == (pytest.approx((0.5, 0.25, 0.1)), 0.7, 0.0)


def test_export_writes_them_again(old):
    tex = write(old, untidy())
    (old.parent / "a.py").write_text(SHAPE)
    m, out = load(old.parent / "a.py"), old.parent / "out"
    export_model(m.build(), {}, "old", out, size=256, format="usda+glb", profile="remix:metres")
    p = read(out / "old.glb")
    assert p.triangles == m.triangles
    k = next(BROUGHT[n.stuff] for n in p.nets if "band" in n.stuff)
    f, t = B.brought(k, 1024), tex["band"]
    assert k.glow == 3 and f["albedo"].shape == (64, 64, 4), "no larger than it came"
    assert np.abs(k.image[..., :3].astype(int) - t["colour"]).max() <= 1
    assert np.abs(k.maps["normal"].astype(int) - t["normal"]).max() <= 2 and np.abs(k.maps["metallic"].astype(int) - t["orm"][..., 2]).max() <= 1
    assert np.abs(k.maps["roughness"].astype(int) - t["orm"][..., 1] / 2).max() <= 1.01 and np.abs(k.maps["emissive"].astype(int) - t["light"]).max() <= 1
    usd = (out / "material.usda").read_text()
    assert usd.count("emissive_mask_texture") == 1 and re.search(r"emissive_intensity = 3\b", usd)
    assert len(list((out / "textures").glob("*normal*"))) == 3


def test_the_sheet_shows_them(old):
    """The light of the band has a colour of its own, where its picture says so."""
    from patina.model.view import Shot, picture

    write(old, untidy())
    (old.parent / "a.py").write_text(SHAPE)
    assert cli.main(["check", str(old.parent / "a.py")]) == 0
    M = load(old.parent / "a.py").build()
    lit = picture(M, Shot(yaw=0, pitch=10), 320, 240, frames=8)
    for x in M.meshes:
        x.kind = B.looks_.Look(**{**x.kind.__dict__, "maps": {k: v for k, v in (x.kind.maps or {}).items() if k != "emissive"} or None, "glow": 0.0})
    dark = picture(M, Shot(yaw=0, pitch=10), 320, 240, frames=8)
    more = np.asarray(lit)[..., :3].astype(int) - np.asarray(dark)[..., :3]
    on = more[..., 0] > 40
    assert 0.002 < on.mean() < 0.2 and (more[on][:, 0] > more[on][:, 2]).mean() > 0.95, "orange, on a part of the band only"


def test_a_wavefront_file_with_its_textures(tmp_path):
    from PIL import Image

    t = textures()
    for n, a in (("my colour.png", t["colour"]), ("n.png", t["normal"]), ("r.png", t["orm"][..., 1]), ("grey.png", t["orm"][..., 1]), ("e.png", t["light"])):
        Image.fromarray(a).save(tmp_path / n)
    (tmp_path / "a.mtl").write_text("newmtl one\nKd 0.8 0.8 0.8\nmap_Kd -clamp on my colour.png\nmap_Pr r.png\nPm 0.25\nmap_Bump -bm 1.0 n.png\nKe 0 0 0\nmap_Ke e.png\nnewmtl two\nKd 0.1 0.2 0.3\nNs 250\nmap_Bump grey.png\n")
    (tmp_path / "a.obj").write_text("mtllib a.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvt 0 0\nvt 1 0\nvt 0 1\nusemtl one\nf 1/1 2/2 3/3\nusemtl two\nf 1/1 2/2 4/3\n")
    k = {n.stuff.split(":")[1]: BROUGHT[n.stuff] for n in read(tmp_path / "a.obj").nets}
    one, two = k["one"], k["two"]
    f = B.brought(one, 1024)
    assert one.plain == ((1, 1, 1), 1, 0.25) and np.array_equal(one.image[..., :3], t["colour"]) and one.glow == 1
    assert np.allclose(f["roughness"], t["orm"][..., 1] / 255, atol=1e-4) and np.allclose(f["metallic"], 0.25) and f["normal"][..., 1].std() > 0.05 and f["emissive"][..., 0].max() == 1
    assert not two.brought and two.plain == (pytest.approx((0.1, 0.2, 0.3)), pytest.approx(0.5), 0), "a grey bump picture is not a normal map"


def test_the_tint_of_the_corners_comes_along(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model()\n    m.add('a', box(.1, .1, .1).tint((.5, .25, 1)), 'steel')\n    return m\n")
    export_model(load(f).build(), {}, "a", tmp_path / "out", size=16, format="glb")
    C = np.concatenate([n.C for n in read(tmp_path / "out" / "a.glb").nets])
    assert np.allclose(C, (0.5, 0.25, 1), atol=1e-3)
    assert rims(read(tmp_path / "out" / "a.glb", mend=True)) == []
