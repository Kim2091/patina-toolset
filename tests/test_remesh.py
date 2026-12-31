"""remesh (patina/shape/remesh.py): one closed net, close to the old surface both ways, with its edges, materials and lines."""

import numpy as np
import pytest

from patina.mesh import lean
from patina.shape import Cage, Part, ShapeError, ball, box, detail, fuse, groove, ground, press, remesh, ring, sheet, Surface, tube, turned
from patina.shape.check import open_borders
from patina.shape.compare import scattered

pytestmark = pytest.mark.skipif(not lean.ready(), reason="needs meshoptimizer")
ERROR = 0.0003


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    detail(0.0003)
    yield
    detail()


def off(a, b, n=8000):
    """How far a lies from b: (99 of 100 places, the worst), metres."""
    d = Surface.of(b).near(scattered(a, n))[2]
    return float(np.quantile(d, 0.99)), float(d.max())


def turned_over(p):
    return sum(int(((np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]]) * n.N[n.T].sum(1)).sum(1) < -1e-10).sum()) for n in p.nets)


def lump():
    c = [ring(0.10 * k, 0.08 * k, z, square=2.2, n=12) for z, k in ((0, 0.7), (0.03, 1), (0.07, 1.15), (0.11, 0.8), (0.14, 0.75), (0.18, 1), (0.2, 0.6))]
    return sheet(Cage().rows(c, closed=True).cap(c[-1]).cap(c[0], flip=True), sharp=80).of("cast")


def close_both_ways(old, new):
    for a, b in ((old, new), (new, old)):
        most, worst = off(a, b)
        assert most < ERROR and worst < 2 * ERROR
    assert open_borders(new) == 0 and turned_over(new) == 0


def test_hard_edges_and_materials_stay():
    old = fuse(box(0.2, 0.2, 0.05, 0).turn(20).of("cast"), turned([(0, 0), (0.04, 0), (0.04, 0.12), (0, 0.12)], round=0).move(z=0.02).of("steel"))
    new = remesh(old, size=0.004)
    close_both_ways(old, new)
    assert {n.stuff for n in new.nets} == {"cast", "steel"} and new.triangles < 600
    for n in new.nets:                                                                   # at the end of the cylinder a direction points up or outwards, nothing between
        X = n.P[n.T]
        big = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1) > 1e-7  # splinters of a tenth of a square millimetre do not count
        up = n.N[n.T[big]][X[big][:, :, 2] > 0.1399][:, 2]
        assert (np.abs(up - np.round(up)) < 0.05).all()


def test_a_grown_form():
    old = lump()
    close_both_ways(old, remesh(old, size=0.004))


def test_a_tangle_becomes_one_skin():
    old = ball(0.05).of("cast") + ball(0.04).move(x=0.05).of("steel") + tube([(0, 0, 0), (0, 0, 0.12)], 0.012).of("steel")
    new = remesh(old, size=0.004)
    assert open_borders(new) == 0 and off(new, old)[1] < 2 * ERROR
    d = np.linalg.norm(scattered(new, 4000), axis=1)
    assert d.min() > 0.049                                                             # nothing is left inside


def test_a_pressed_line_survives():
    old = box(0.2, 0.15, 0.1, 0).of("cast")
    g = ground(old, look=(0, -1, 0), at=(0, 0, 0.05))
    old = press(old, g.line([(-0.06, 0), (0.06, 0.01)]), groove(0.008, 0.003), ends=0.01)
    new = remesh(old, size=0.0032)                                                      # two and a half cells wide
    close_both_ways(old, new)


def test_an_open_sheet_becomes_a_plate():
    rows = [[(0.15 * np.cos(t), y, 0.15 * np.sin(t)) for t in np.linspace(0, np.pi, 9)] for y in np.linspace(-0.1, 0.1, 5)]
    old = sheet(Cage().rows(rows)).of("cast")
    assert open_borders(old) > 0
    new = remesh(old, size=0.005)
    assert open_borders(new) == 0 and turned_over(new) == 0 and off(old, new)[0] < ERROR
    r = np.hypot(*scattered(new, 2000)[:, [0, 2]].T)
    assert 0.011 < np.ptp(r) < 0.0165                                                   # two and a half cells


def test_tint_stays():
    old = lump().tint((0.5, 0.25, 1.0))
    C = np.concatenate([n.C for n in remesh(old, size=0.006).nets])
    assert np.allclose(C, (0.5, 0.25, 1.0), atol=0.01)


def test_plain_words():
    with pytest.raises(ShapeError, match="surface"):
        remesh(Part())
    with pytest.raises(ShapeError, match="too fine"):
        remesh(box(0.2, 0.2, 0.2), size=0.0001)
    with pytest.raises(ShapeError, match="metres of a cell"):
        remesh(box(0.2, 0.2, 0.2), size=-1)


def test_lighter_keeps_to_a_number_of_triangles():
    from patina.shape import box, detail, fuse, lighter, turned

    detail(.0002)
    try:
        p = fuse(box(.2, .2, .05, .006), turned([(0, 0), (.03, 0), (.03, .08), (0, .08)], round=.003).move(0, 0, .04), round=.008)
        assert lighter(p, to=10 ** 6) is p
        for to in (1200, 500):
            q = lighter(p, to=to)
            assert .85 * to < q.triangles <= to and np.allclose(q.size, p.size, atol=.004)
        with pytest.raises(ShapeError, match="is not enough"):
            lighter(p, to=20)
    finally:
        detail()


def test_check_names_an_inner_wall_and_a_turned_neighbour():
    from patina.shape import plate, rect
    from patina.shape.check import nets
    from patina.shape.net import Soup

    b = box(.1, .1, .1, 0)
    wall = Soup().tris(np.array([(-.05, -.05, 0), (.05, -.05, 0), (.05, .05, .1), (-.05, .05, .1)]), [(0, 1, 2), (0, 2, 3)]).part()
    assert not nets([("box", b), ("plate", plate(rect(.1, .1), .01))])
    assert [f.kind for f in nets([("walled", b + wall)])] == ["net"] and "three faces" in nets([("walled", b + wall)])[0].what
    grid = np.array([(0, 0, 0), (.1, 0, 0), (.1, .1, 0), (0, .1, 0)])
    assert "different sides" in nets([("sheet", Soup().tris(grid, [(0, 1, 2), (0, 3, 2)]).part())])[0].what


def test_mend_ends_where_splinters_lie_on_each_other():
    """Four faces of a fan along the wall of a bore, three of them splinters: they split each other for ever."""
    from patina.shape.mend import mend
    from patina.shape.net import Net, Part

    P = 1e-6 * np.array([(-42.861, -74.344, 5142.871), (-42.861, -74.344, -5049.74), (-42.861, -74.344, -5336.975), (-42.861, -74.343, 5161.242), (-44.512, -76.585, 5419.577), (215.958, 373.96, -5336.975)])
    T = np.array([(2, 5, 4), (2, 4, 1), (1, 4, 0), (0, 4, 3)])
    assert 1 <= mend(Part([Net(P, np.tile([0., 0, 1], (6, 1)), T, None, None, None)])).triangles <= 8
