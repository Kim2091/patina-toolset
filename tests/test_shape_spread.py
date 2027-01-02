"""The layouts of many stuffs are worked out in helper processes: the same as alone, and only when their own surface has changed."""

from __future__ import annotations

import numpy as np
import pytest

from patina.shape import Model, ball, box, skin


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path))

    def build(wide=0.1):
        m = Model()
        m.stuff("red", colour="#a02010", worn=0.3, pixel=0.001)
        m.stuff("grey", colour="#808080", metal=1, worn=0.3, pixel=0.001)
        m.add("a", ball(0.1).of("red"))
        m.add("b", box(wide, 0.2, 0.3).move(0.5, 0, 0).of("grey"))
        return m.build()
    return build


def _skins(M):
    return {x.name: x.skin for x in M.meshes}


def test_helpers_give_what_one_process_gives(made, monkeypatch):
    monkeypatch.setattr(skin, "MANY", 0)
    monkeypatch.setattr("patina.core.lots.WORKERS", 2)
    alone = {n: s.spread() for n, s in _skins(made()).items()}
    for s in _skins(made()).values():
        s._file("layout").unlink()
    asked = []
    monkeypatch.setattr(skin.Skin, "spread", lambda s: asked.append(s.name))          # in this process nobody needs to
    got = _skins(made())
    assert not asked
    for n, d in alone.items():
        kept = got[n]._load("layout")
        assert set(kept) == set(d) and all(np.array_equal(kept[k], d[k]) for k in d)


def test_a_layout_stays_when_something_else_changes(made):
    one, two = _skins(made()), _skins(made(0.15))
    assert one["red"]._file("layout") == two["red"]._file("layout")
    assert one["red"].shape_key != two["red"].shape_key                                # what is measured of the shape has to be made anew
    assert one["grey"]._file("layout") != two["grey"]._file("layout")


def test_the_quick_way_to_relax_gives_the_same(monkeypatch):
    from patina.mesh import charts as C

    n = 9
    x, y = (a.ravel() for a in np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n), indexing="ij"))
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    T = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    q, _ = C.flat(np.stack([x, y, 0.3 * x * x], 1), T)
    out = []
    for few in (0, C.FEW):
        monkeypatch.setattr(C, "FEW", few)
        out.append(C.Relax(T, n * n, q)(np.stack([x, y], 1), 6))
    assert np.allclose(out[0] - out[0].mean(0), out[1] - out[1].mean(0), atol=1e-9)


def test_a_thin_triangle_that_welding_turns_over_keeps_its_corners(made):
    """Two corners 8 micrometres apart become one; the triangle between them and a long edge would then look the other way, and nothing got a layout (seen in examples/scenes/battle)."""
    s = _skins(made())["red"]
    s.P = np.array([(0, -.05, 0), (.1, -.05, 0), (.05, -4e-6, 0), (0, 0, 0), (.1, 0, 0), (.05, 4e-6, 0)], np.float32)
    s.N, s.T, s.parts, s.names = np.tile(np.float32((0, 0, 1)), (6, 1)), np.array([(0, 1, 2), (3, 4, 5)]), [("a", 0, 2)], None
    s.__dict__.pop("_corners", None)
    d = s.spread()
    assert len(d["triangles"]) == 2 and np.isfinite(d["uv"]).all()


def test_helpers_finish_parts_like_one_process(tmp_path, monkeypatch):
    from patina.shape import tidy
    from patina.shape.kept import name

    a, b = ball(0.1) + box(0.02, 0.02, 0.4), ball(0.08) + ball(0.06).move(0.07)
    out = []
    for i, workers in enumerate((1, 2)):
        monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / str(i)))
        monkeypatch.setattr("patina.core.lots.WORKERS", workers)
        monkeypatch.setattr(tidy, "LARGE", 1)
        monkeypatch.setattr(tidy, "MANY", 1)
        if workers > 1:
            monkeypatch.setattr(tidy, "_finished", type("Never", (), {"known": staticmethod(lambda *j: False)})())      # in this process nobody needs to
        out.append([name(p) for p in tidy.finished([(a, [], 0.0003), (b, [], None)])])
    assert out[0] == out[1]
