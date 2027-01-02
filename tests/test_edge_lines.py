"""Metres to the nearest outward edge and inward corner, on any mesh, and in the recipe of a worn stuff."""

import numpy as np
import pytest

from patina.mesh.edge_lines import EdgeLines
from patina.shape import bolt, box, carve, Model, remesh, turned
from patina.shape.bake import spread_out

UP, OUT = (0, 0, 1), (0, -1, 0)


def lines(*parts):
    return EdgeLines.of([(n.P, n.N, n.T) for p in parts for n in p.nets])


def ask(L, first, at):
    """Millimetres at places of the piece that the first corner of a part belongs to."""
    p, n = (np.array([a[i] for a in at], float) for i in (0, 1))
    a, b = L.distance(p, n, np.repeat(L.pieces(first.nets[0].P[:1]), len(p)))
    return a * 1000, b * 1000


@pytest.mark.parametrize("r", [0, .0003, .0006, .001])
def test_a_hard_edge_and_a_small_rounding_give_the_same_distance(r):
    b = box(.1, .1, .02, round=r)
    a, c = ask(lines(b), b, [((0, -.05 + r + d, .02), UP) for d in (.0005, .001, .002, .005)] + [((0, 0, .02), UP), ((0, -.05, .01), OUT)])
    assert np.allclose(a[:4], (.5, 1, 2, 5), atol=.07 + .05 * r * 1000) and a[4] > 48 and abs(a[5] - (10 - r * 1000)) < .1 and c.min() > 49
    q = b.nets[0]
    if r:                                                                   # the whole rounding is 0
        d = lines(b).distance(q.P, q.N)[0]
        assert d[np.abs(q.N).max(1) < .98].max() < 1e-5


def test_a_wide_rounding_and_the_side_of_a_pin_are_no_edges():
    b = box(.1, .1, .02, round=.004)
    assert ask(lines(b), b, [((0, -.045, .02), UP)])[0] > 49
    for r in (0, .0002):
        p = turned([(0, 0), (.001, 0), (.001, .02), (0, .02)], round=r)
        a, _ = ask(lines(p), p, [((0, -.001, .01), OUT), ((0, -.001, .018), OUT)])
        assert np.allclose(a, (10 - r * 1000, 2 - r * 1000), atol=.05)


def test_the_kind_of_net_does_not_matter():
    b = remesh(box(.06, .04, .02, round=.001), .0004)
    a, _ = ask(lines(b), b, [((0, -.019 + d, .02), UP) for d in (.0005, .001, .003, .007)])
    assert np.allclose(a, (.5, 1, 3, 7), atol=.2)


def test_corners_between_parts_and_what_lies_behind_them():
    plate_, block = box(.1, .1, .02, round=.0005), box(.03, .03, .01, round=0).move(0, 0, .02)
    L = lines(plate_, block)
    a, c = ask(L, plate_, [((0, -.017, .02), UP), ((0, -.0155, .02), UP), ((0, -.04, .02), UP)])
    assert np.allclose(c, (2, .5, 25), atol=.05) and np.allclose(a, (32.5, 34, 9.5), atol=.2)               # the block's own edges are not the plate's
    a, c = ask(L, block, [((0, -.015, .0205), OUT), ((0, -.015, .029), OUT)])
    assert np.allclose(c, (.5, 9), atol=.05) and np.allclose(a, (9.5, 1), atol=.05)                         # the foot is no edge
    s = carve(box(.1, .1, .02, round=.0005), box(.02, .02, .002).move(0, 0, .019), round=.0005)
    a, c = ask(lines(s), s, [((0, -.0095, .019), UP), ((0, -.011, .02), UP)])
    assert a[0] > 5 and c[0] < .3 and abs(a[1] - .5) < .1                                                   # from the pocket's floor its rim stands above


def test_screws_on_a_plate():
    p, b = box(.1, .1, .005, round=.0005), bolt(.008, "hex").move(0, 0, .005)
    a, c = ask(lines(p, b), p, [((0, -.0085, .005), UP), ((0, -.012, .005), UP)])
    assert .5 < c[1] - c[0] < 4 and c[0] < 5 and a.min() > 30


def test_where_another_part_touches_is_not_any_inward_corner():
    """A casting is cut flat round its bolts, and was cut in the corner of a rib too, where nothing is bolted on."""
    p, b = carve(box(.1, .1, .02, round=.0005), box(.02, .02, .01).move(-.03, 0, .015), round=.0005), bolt(.008, "hex").move(.02, 0, .02)
    L = lines(p, b)
    at, look = np.array([(-.03, -.0092, .015), (.02, -.0085, .02)]), np.array([UP, UP], float)
    of = L.pieces(np.repeat(p.nets[0].P[:1], 2, 0))
    assert (L.distance(at, look, of)[1] < .005).all()
    t = L.touched(at, look, of)
    assert t[0] > .03 and t[1] < .005
    alone = lines(p)
    assert (alone.touched(at, look, alone.pieces(np.repeat(p.nets[0].P[:1], 2, 0))) == .05).all()


def test_a_skin_can_ask_for_it(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    r = tmp_path / "a.pat"
    r.write_text('rub = 1 - thing.edge_convex.smoothstep(0.0009, 0.0011)\nfoot = 1 - thing.edge_concave.smoothstep(0.0009, 0.0011)\nmaterial(base=surface(albedo=color(rub, foot, 0), roughness=0.5))\n')
    m = Model()
    m.stuff("a", skin=r, pixel=.0002)
    m.add("plate", box(.05, .05, .01, round=.0005), "a")
    m.add("knob", box(.01, .01, .01, round=.0005).move(0, 0, .01), "a")
    x = m.build().meshes[0]
    g, F = x.skin.measured(512), x.skin.evaluate(512).fields["albedo"]
    p, n, on = g["position"], g["normal_ws"], g["coverage"] > 0
    top = on & (n[..., 2] > .999) & (np.abs(p[..., 2] - .01) < 1e-5)
    far = .0245 - np.abs(p[..., :2]).max(-1)                                # metres to where the plate's rounding begins
    assert F[top & (far < .0007)][:, 0].min() > .95 and F[top & (far > .0014)][:, 0].max() < .05
    side = np.abs(p[..., :2]).min(-1) < .0045                               # beside the knob, not off its rounded corners, which are further away
    assert F[top & side & (np.abs(p[..., :2]).max(-1) < .0056) & (np.abs(p[..., :2]).max(-1) > .0051)][:, 1].min() > .95 and F[top & (np.abs(p[..., :2]).max(-1) > .0065)][:, 1].max() < .05
    assert "edge_convex" not in Model_without(r).measured(256)


def Model_without(r):
    r.write_text('material(base=surface(albedo=color(thing.edges, 0, 0), roughness=0.5))\n')
    m = Model()
    m.stuff("a", skin=r)
    m.add("plate", box(.05, .05, .01), "a")
    return m.build().meshes[0].skin


def test_it_is_quick_enough():
    import time

    parts = [box(.5, .3, .02, round=.0006), *[bolt(.008, "hex").move((i % 20 - 9.5) * .024, (i // 20 - 4.5) * .028, .02) for i in range(200)]]
    P, N = spread_out([(n.P, n.T) for p in parts[:1] for n in p.nets], .0015)
    t = time.perf_counter()
    L = lines(*parts)
    a, c = L.distance(P, N, np.repeat(L.pieces(parts[0].nets[0].P[:1]), len(P)))
    assert time.perf_counter() - t < 60 and np.isfinite(a).all() and np.isfinite(c).all()


def test_every_map_of_a_skin_is_known_where_it_is_drawn():
    """Two tables name the maps: a new one that is missing in the second stops the recipe with "the mesh has no map"."""
    from patina.shape.skin import MAPS
    from patina.tex.atlas import MAP_TYPES

    assert {k: MAP_TYPES.get(k) for k in MAPS} == MAPS
