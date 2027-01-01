"""patina.shape: solids that are closed and look outwards, pressed and cut surfaces, sheets, the ready-made details, checks, files, commands."""

import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from patina import cli
from patina.shape import (
    along, area2, around, ball, bead, bellows, bolt, box, button, Cage, chain, circle, clamp, crest, cushion, curve, cut, dark_room, detail, fan, finer,
    fins, flange, frame, gauge, gear, grille, groove, ground, handle, hinge, knob, lamp, land, length, letters, lighter, loft, move, nut, place,
    plate, press, punch, read, rect, rims, ring, rings, rivet, rope, seam, ShapeError, sheet, slats, spring, step, stitches, sweep, switch, thick, thread,
    tube, turned, tyre, valve_wheel, washer, wheel,
)
from patina.shape import kit, Part, unit
from patina.shape.check import findings, open_borders
from patina.shape.compare import difference
from patina.shape.kept import RUNS
from patina.shape.run import ShapeFailed, load

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    detail()
    yield
    detail()


def volume(p):
    return float(sum((n.P[n.T[:, 0]] * np.cross(n.P[n.T[:, 1]], n.P[n.T[:, 2]])).sum() for n in p.nets) / 6)


def turned_share(p):
    """Triangles whose own direction and shading disagree."""
    bad = total = 0
    for n in p.nets:
        f = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
        bad += int((((f * n.N[n.T].sum(1)).sum(1) < 0) & (np.linalg.norm(f, axis=1) > 1e-9)).sum())
        total += len(f)
    return bad / total


def sound(p, closed=True):
    assert all(np.isfinite(n.P).all() and np.isfinite(n.N).all() for n in p.nets)
    assert turned_share(p) < 0.002
    if closed:
        assert open_borders(p) < 1e-6
        assert volume(p) > 0


# ------------------------------------------------------------------ solids

SOLIDS = {
    "plate": (lambda: plate(rect(.2, .1, .02), .01, .002, holes=[circle(.02)]), .2 * .1 * .01 - np.pi * .02**2 * .01, .03),
    "box": (lambda: box(.3, .2, .1, .01), .006, .02),
    "turned": (lambda: turned([(0, 0), (.1, 0), (.1, .3), (0, .3)]), np.pi * .003, .01),
    "ring": (lambda: turned([(.08, 0), (.1, 0), (.1, .02), (.08, .02), (.08, 0)]), np.pi * (.01 - .0064) * .02, .01),
    "ball": (lambda: ball(.1), 4 / 3 * np.pi * .001, .01),
    "tube": (lambda: tube([(0, 0, 0), (0, 0, .5), (.3, 0, .5)], .02, bend=.1), None, 0),
    "pipe": (lambda: tube([(0, 0, 0), (0, 0, .5)], .02, inner=.015), np.pi * (.0004 - .000225) * .5, .02),
    "closed_tube": (lambda: tube(np.c_[circle(.2), np.zeros(len(circle(.2)))], .01, closed=True), 2 * np.pi * .2 * np.pi * .0001, .03),
    "sweep": (lambda: sweep(rect(.02, .01), [(0, 0, 0), (.3, 0, 0), (.3, .2, 0)], up=(0, 0, 1)), None, 0),
    "loft": (lambda: loft([np.c_[circle(.1 * k, n=24), np.full(24, z)] for z, k in ((0, 1), (.1, 1.3), (.3, .6))]), None, 0),
    "spring": (lambda: spring(.02, .002, .006, 5), None, 0),
    "bellows": (lambda: bellows([(0, 0, 0), (0, 0, .2)], .03, .006, .01), None, 0),
    "rope": (lambda: rope([(0, 0, 0), (0, 0, .2)], .01), None, 0),
    "chain": (lambda: chain([(0, 0, 0), (0, 0, .2)], .03, .003), None, 0),
}


@pytest.mark.parametrize("name", SOLIDS)
def test_solids_are_closed_and_look_outwards(name):
    make, v, off = SOLIDS[name]
    p = make()
    sound(p)
    if v:
        assert volume(p) == pytest.approx(v, rel=off)


def test_a_block_between_flat_sides():
    """From its corners or from its sides the same body, as large as told, flat sides flat, each edge a piece of a cylinder and each corner of a ball."""
    from patina.shape import solids

    at = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    r, k = .1, 1 - 2 * .1
    a = solids.block(at, round=r)
    b = solids.block(sides=[(s * np.eye(3)[i], np.full(3, .5) + .5 * s * np.eye(3)[i]) for i in range(3) for s in (-1, 1)], round=r)
    for p in (a, b, solids.block([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (.5, .5, .8)], round=.03), solids.block(at)):
        sound(p)
    assert volume(a) == pytest.approx(volume(b), rel=1e-6) == pytest.approx(k ** 3 + 6 * r * k ** 2 + 3 * np.pi * r * r * k + 4 / 3 * np.pi * r ** 3, rel=.002)
    assert np.allclose(a.lo, 0) and np.allclose(a.hi, 1) and volume(solids.block(at, round=0)) == pytest.approx(1)
    for kw, says in ((dict(corners=[(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0)]), "flat"), (dict(sides=[((0, 0, 1), (0, 0, 1)), ((1, 0, 0), (1, 0, 0))]), "do not close"), ({}, "one of the two")):
        with pytest.raises(ShapeError, match=says):
            solids.block(**kw)


def test_parts_stay_as_they_are_and_move_as_told():
    a = box(.2, .2, .2)
    b = a.move(1, 0, 0).turn(90).scale(2)
    assert np.allclose(a.lo, (-.1, -.1, 0)) and np.allclose(b.middle, (0, 2, .2), atol=1e-9)
    for q in (a.mirror("x"), a.both("x", at=.5), a.round(3, first=20).move(z=1), a.flip().flip()):
        sound(q)
    assert a.row(4, (.3, 0, 0)).triangles == 4 * a.triangles
    assert set(n.stuff for n in (a.of("steel") + a.of("wood")).nets) == {"steel", "wood"}


def test_a_mirror_image_made_with_move_still_looks_outwards():
    sound(move(box(.2, .1, .1, .01), lambda P: P * [-1, 1, 1]))


# ------------------------------------------------------------------ on the surface


@pytest.fixture(scope="module")
def block():
    return box(.6, .3, .4, .01)


PROFILES = {"groove": groove(.01, .004), "bead": bead(.01, .004), "crest": crest(.01, .08, .05), "step": step(-.01, .004)}


@pytest.mark.parametrize("name", PROFILES)
def test_pressed_lines_leave_the_part_closed(block, name):
    g = ground(block)
    p = press(block, g.line([(-.2, -.02), (.2, .05)]) if name != "step" else g.line(rect(.2, .1, .02), closed=True), PROFILES[name])
    sound(p)
    assert 0 < abs(volume(p) - volume(block)) < (.003 if name == "step" else .0005)


def test_lines_are_pressed_across_two_colours(block):
    a, b = cut(block, around(block, (0, 0, .2)))
    two = a.of("red") + b.of("cream")
    p = press(two, ground(two).line([(.05, -.1), (.05, .1)]), groove(.01, .004))
    p = seam(p, ground(two).line(rect(.2, .2, .02, at=(-.1, 0)), closed=True), .004)
    sound(p)
    assert {n.stuff for n in p.nets} == {"red", "cream"}
    assert p.pick("red").hi[2] == pytest.approx(.2, abs=1e-5) or p.pick("red").lo[2] == pytest.approx(.2, abs=1e-5)


def test_a_mirrored_drawing_works_like_the_drawing(block):
    """A drawing times (-1, 1) runs the other way round; the board still knows what is inside."""
    g, d = ground(block), rect(.2, .1, .02, at=(.15, 0))
    a, b = press(block, g.line(d, closed=True), step(-.01, .004)), press(block, g.line(d * (-1, 1), closed=True), step(-.01, .004))
    sound(b)
    assert volume(b) == pytest.approx(volume(a), rel=1e-4) and volume(b) < volume(block)
    for f in (lambda q: punch(block, g, q)[0], lambda q: kit.dark_room(g, q), lambda q: kit.frame(q, .01, .005), lambda q: kit.slats(q, .02, .002, .015)):
        assert volume(f(d)) == pytest.approx(volume(f(d * (-1, 1))), rel=1e-3)


def test_a_line_may_run_out_over_the_borders(block):
    sound(press(block, ground(block).line([(-.5, 0), (.5, 0)]), bead(.01, .004)))


def test_a_sunk_panel_is_flat_and_the_wall_round_it_stays_flat(block):
    g = ground(block)
    p = press(block, g.line(rect(.3, .2, .03), closed=True), step(-.01, .003), inner="cloth")
    P, N = np.concatenate([n.P for n in p.nets]), np.concatenate([n.N for n in p.nets])
    wall = (abs(P[:, 1] + .15) < 1e-7)
    far = wall & ((abs(P[:, 0]) > .17) | (abs(P[:, 2] - .2) > .12))
    assert far.sum() >= 4 and np.degrees(np.arccos(np.clip(-N[far][:, 1], -1, 1))).max() < .2
    floor = p.pick("cloth")
    assert floor.lo[1] == pytest.approx(-.14, abs=1e-4) and floor.size[0] == pytest.approx(.3, abs=.012)


def test_seam_cut_and_thick(block):
    r = rect(.3, .2, .03)
    line = ground(block).line(r, closed=True)
    sound(seam(block, line, .004))
    out, piece = cut(block, line)
    assert volume(block) == pytest.approx(volume(out + piece), rel=1e-4)
    assert rims(out)[0].closed and rims(out)[0].length == pytest.approx(length(r, True), rel=1e-3)
    sound(thick(piece, .01))


@pytest.mark.parametrize("tool", ["cut", "punch"])
def test_a_cut_follows_its_drawing(block, tool):
    detail(.00015)
    r = rect(.09, .1, .02)
    g = ground(block)
    out, _ = cut(block, g.line(r, closed=True)) if tool == "cut" else punch(block, g, r)
    from patina.shape.lines import to_line

    q = g.flat(rims(out)[0].points)
    assert to_line(finer(r, .0005), q, True).max() < .0002


def test_punch_goes_over_steps(block):
    g = ground(block)
    p = press(block, g.line(rect(.2, .15, .02), closed=True), step(-.02, .004))
    out, piece = punch(p, g, circle(.05, at=(.1, .04)))
    assert len(rims(out)) == 1 and rims(out)[0].closed and piece.triangles
    with pytest.raises(ShapeError, match="does not go all the way"):
        punch(box(.2, .2, .2), ground(box(.2, .2, .2), (1, -1, 0)), rect(.2, .1), deep=.001)


def test_the_line_round_a_body(block):
    q = around(block, (0, 0, .2))
    assert np.allclose(q[0], q[-1]) and np.allclose(q[:, 2], .2)
    assert length(q) == pytest.approx(2 * (.6 + .3) - (8 - 2 * np.pi) * .01, rel=1e-3)
    assert area2(q[:-1, :2]) > 0                                         # counter-clockwise from above
    sound(press(block, q, groove(.006, .002)))
    two = box(.1, .1, .1) + box(.2, .2, .1).move(1)
    assert around(two, (0, 0, .05), near=(0, 0, 0))[:, 0].max() < .1 < around(two, (0, 0, .05))[:, 0].min()
    with pytest.raises(ShapeError, match="does not meet"):
        around(block, (0, 0, 3))


def test_things_land_on_curved_surfaces():
    c = tube([(0, 0, 0), (0, 0, .4)], .15)
    w = land(c, (.05, -1, .2), (0, 1, 0))
    assert np.hypot(w.at[0], w.at[1]) == pytest.approx(.15, abs=5e-4) and w.z @ (w.at * [1, 1, 0]) > .14
    q = plate(rect(.2, .1, .02), .01, .002).over(ground(c))
    sound(q)
    r = np.linalg.norm(q.corners.reshape(-1, 3)[:, :2], axis=1)
    assert r.min() > .1485 and r.max() < .1615
    b = bolt(.01).on(along(c, ground(c).line([(-.05, 0), (.05, 0)]), n=3))
    assert len([1 for _ in b.nets]) >= 3


def test_what_does_not_work_is_said_plainly(block):
    g = ground(block)
    with pytest.raises(ShapeError, match="does not divide"):
        cut(block, g.line([(-.1, 0), (.1, 0)]))
    with pytest.raises(ShapeError, match="mm off the surface"):
        press(block, g.line([(-.1, 0), (.1, 0)]) - [0, .3, 0], groove(.01, .003))
    with pytest.raises(ShapeError, match="no side of the part faces this way"):
        ground(plate(rect(.1, .1), .01, back="open"), look=(0, 0, -1))
    with pytest.raises(ShapeError, match="kind="):
        bolt(.01, "torx")


# ------------------------------------------------------------------ sheets


def cube(a=.5, b=.3, c=.4):
    k = Cage()
    r = [np.array([(-a, -b, z), (a, -b, z), (a, b, z), (-a, b, z)]) for z in (0, c)]
    return k.rows(r, closed=True).cap(r[0], flip=True).cap(r[1])


def test_a_box_sketch_gives_a_box_with_round_edges():
    s = sheet(cube(), round=.02)
    sound(s)
    assert volume(s) == pytest.approx(1. * .6 * .4, rel=.01) and np.allclose(s.size, (1, .6, .4), atol=1e-3)


def test_a_soft_sketch_gives_a_calm_body():
    t = np.radians(np.arange(16) * 22.5)
    ring = lambda z, r: np.c_[r * np.cos(t), r * np.sin(t), np.full(16, z)]  # noqa: E731
    s = sheet(Cage().rows([ring(z, .2 * np.sqrt(1 - (z / .4) ** 2)) for z in (-.2, -.1, 0, .1, .2)], closed=True), hem=0)
    r = np.linalg.norm(s.corners.reshape(-1, 3) * [1, 1, .5], axis=1)
    assert abs(r - .2).max() < .003                                      # through sixteen places it finds the ellipsoid
    n = s.one().nets[0]
    want = unit(n.P * [1, 1, .25])
    inner = abs(n.P[:, 2]) < .15
    assert np.degrees(np.arccos(np.clip((n.N * want).sum(1), -1, 1)))[inner].max() < 0.7                 # what polish shows


def test_rings_make_calm_flat_walls_and_a_lid_that_shades_flat():
    r = ring(.5, .4, 1.0, square=5)
    assert r.shape == (20, 3) and np.allclose(r[0], (0, -.2, 1)) and np.allclose(r[5], (.25, 0, 1)) and (np.ptp(r, axis=0) == pytest.approx((.5, .4, 0)))
    lines = [ring(.5, .4, z, square=5) for z in (0, .3, .6, .9)] + [ring(.44, .34, .98, square=5), ring(.36, .26, 1., square=5)]
    s = sheet(Cage().rows(lines, closed=True).cap(lines[-1]), sharp=80, hem=0)
    n = s.one().nets[0]
    wall = (abs(n.P[:, 1] + .2) < .02) & (abs(n.P[:, 0]) < .08) & (abs(n.P[:, 2] - .45) < .2)
    assert wall.sum() > 20 and np.degrees(np.arccos(-n.N[wall][:, 1])).max() < 4
    lid = (n.P[n.T][:, :, 2] > 1 - 1e-6).all(1)
    assert lid.any() and n.N[n.T[lid]][:, :, 2].min() > .999


def test_rings_along_a_bent_line():
    way = curve([(0, 0, 0), (0, .1, .2), (0, .3, .3)], n=9)
    r = rings(way, .05, lambda s: .08 - .03 * s, square=2, n=12, up=(0, 0, 1))
    assert r.shape == (9, 12, 3) and np.allclose(r.mean(1), way, atol=1e-9)
    assert np.allclose(np.ptp(r[:, :, 0], axis=1), .05) and np.linalg.norm(r[-1][0] - r[-1][6]) == pytest.approx(.05)
    s = sheet(Cage().rows(r, closed=True).cap(r[0], flip=True).cap(r[-1]), sharp=50)
    sound(s)
    assert volume(s) == pytest.approx(np.pi / 4 * .05 * .065 * length(way), rel=.03)
    with pytest.raises(ShapeError, match="3 numbers, but the path has 9"):
        rings(way, [1, 2, 3], .1)


def test_the_fast_solver_solves():
    from scipy.sparse import coo_matrix, diags

    from patina.shape import sheet as _  # noqa: F401
    solver = sys.modules["patina.shape.sheet"]._solver
    X = np.random.default_rng(3).random((1500, 3)) * [3, 1, .1]
    d = np.linalg.norm(X[:, None] - X[None], axis=2)
    i, j = np.nonzero((d < .12) & (d > 0))
    M = coo_matrix((-1 / d[i, j], (i, j)), shape=(1500, 1500)).tocsr()
    M = (diags(.1 - np.asarray(M.sum(1)).ravel()) + M).tocsr()
    b = X * 2 + 1
    solve = solver(X)
    assert np.allclose(M @ solve(M, b), b, atol=1e-8) and np.allclose((M * 2) @ solve(M * 2, b), b, atol=1e-8)


def test_a_half_sketch_is_mirrored_without_a_seam():
    rows = [[(x * w, y, z) for x, z in ((0, 0), (.4, .05), (.8, .3), (1, .7))] for y, w in ((-2, .05), (-1.5, .5), (-.5, .9), (.5, 1), (1.5, .9), (2, .8))]
    half = Cage().rows([list(r) for r in zip(*rows)])
    s = sheet(half.mirrored())
    X = s.corners.reshape(-1, 3)
    assert np.allclose(X[:, 0].min(), -X[:, 0].max(), atol=1e-3)
    n = s.one().nets[0]
    keel = (abs(n.P[:, 0]) < 1e-5) & (abs(n.P[:, 1]) < 1.8) & (n.P[:, 2] < .05)
    assert keel.sum() > 5 and abs(n.N[keel][:, 0]).max() < .03


# ------------------------------------------------------------------ ready-made details

KIT = {
    "bolt": lambda: [bolt(.02, k) for k in ("hex", "socket", "cross", "slot", "dome", "square")] + [bolt(.02, washer=True)], "button": lambda: button(circle(.01)), "clamp": lambda: clamp(.015, .02),
    "cushion": lambda: cushion(rect(.12, .1, .02), .03, .002, seams=[[(-.06, 0), (.06, 0)]]), "fan": lambda: fan(.05), "fins": lambda: fins(.1, .08, .04, 9),
    "flange": lambda: flange(.045, .008, 6, .015), "frame": lambda: frame(rect(.1, .07, .01), .006, .012), "gauge": lambda: gauge(.05, numbers=(0, 5, 10)), "gear": lambda: gear(18, .045, .012, spokes=5),
    "grille": lambda: [grille(rect(.1, .07, .01), .014, .003, .004, k) for k in ("hex", "square", "diamond", "round", "bricks")], "handle": lambda: handle(.12, .03, .006),
    "hinge": lambda: hinge(.1, .006, leaf=.03), "knob": lambda: knob(.025, .02, ribs=18, pointer=True, skirt=.008), "lamp": lambda: lamp(.05, shell="paint"), "letters": lambda: letters("PATINA 42", .03, .004),
    "nut": lambda: nut(.02), "rivet": lambda: rivet(.01), "slats": lambda: slats(rect(.1, .07, .01), .012, .002, .014), "stitches": lambda: stitches([place((0, 0, 0)), place((.01, 0, 0))], .005),
    "switch": lambda: switch(), "thread": lambda: thread(.01, .03), "tyre": lambda: [tyre(.3, .2, .2, t) for t in ("road", "blocks", "slick")], "valve_wheel": lambda: valve_wheel(.05),
    "washer": lambda: washer(.02, .01), "wheel": lambda: [wheel(.3, .2, kind=k) for k in ("cast", "steel", "wire", "wood")],
}


def test_every_kis_tried_here():
    assert set(KIT) == set(kit.__all__) - {"boss", "cells", "dark_room"}                         # boss: tests/test_fuse.py


@pytest.mark.parametrize("name", KIT)
def test_details_look_outwards(name):
    made, table = KIT[name](), plate(rect(1, 1), .1, step=.1).move(z=-.1)
    for p in made if isinstance(made, list) else [made]:
        assert p.triangles > 0
        sound(p, closed=False)
        if name != "tyre":                                              # a tyre alone is open where its wheel sits
            lies = name not in ("fan", "wheel", "lamp")
            f = [x for x in findings([(name, p)] + [("table", table)] * lies, res=900 if lies else 300) if x.kind in ("behind", "twice", "turned")]
            assert not f, f


def test_dark_rooms_close_an_opening(block):
    r = rect(.1, .1, .01)
    g = ground(block)
    out, _ = cut(block, g.line(r, closed=True))
    assert [f.kind for f in findings([("box", out)])] == ["behind"]
    assert not findings([("box", out), ("room", dark_room(g, r, .05))])


# ------------------------------------------------------------------ checks, comparing, files


def test_the_checks_find_planted_faults(block):
    assert not findings([("a", block)])
    kinds = lambda *p: {f.kind for f in findings([(f"p{i}", x) for i, x in enumerate(p)])}  # noqa: E731
    assert "behind" in kinds(block.flip())
    assert "twice" in kinds(block, plate(rect(.1, .1), .01).on(ground(block).place()).move(0, .01, 0))
    assert kinds(box(.1, .1, .1, back="open")) == {"below"}


def test_glass_that_lies_on_what_one_sees_through_it_flickers():
    pane, wall = box(.2, .004, .2, round=0).of("glass"), box(.3, .02, .3, round=0).of("steel")

    def said(gap, clear=("glass",)):
        return [f.what for f in findings([("wall", wall), ("pane", pane.move(0, -.012 - gap, .05))], clear=clear) if f.kind == "twice"]

    assert any("pane" in w and "wall" in w for w in said(0))
    assert not said(.0002) and not said(0, clear=())                      # behind steel nobody sees it


def test_parts_that_cross_do_not_count_as_flickering():
    a = box(.1, .02, .02, round=0).move(z=-.01)
    assert not findings([("a", a), ("b", a.turn(20).move(z=.001))])


def named(*parts, clear=()):
    from patina.shape.check import loose

    return [f.what for f in loose([(f"p{i}", p) for i, p in enumerate(parts)], clear)]


def test_pieces_in_the_air_are_found():
    table = box(.4, .3, .02)
    f, = named(table, ball(.03).move(0, 0, .12))
    assert f.startswith("p1: a piece hangs in the air") and "70.0 mm from the nearest part, p0" in f
    f, = named(table, box(.05, .05, .05).move(z=.023))                    # flat above flat, no corner near another
    assert "3.0 mm" in f
    assert not named(table, box(.05, .05, .05).move(z=.02)), "it stands on the table"
    assert not named(table, box(.1, .1, .1).move(.5, 0, 0)), "both stand on the ground"
    assert not named(table, table.move(z=1), tube([(0, 0, -.1), (0, 0, 1.1)], .004)), "the rod goes through both, far from all their corners"
    a, b = tube([(-1, 0, .1), (1, 0, .1)], .01), tube([(0, -1, .1202), (0, 1, .1202)], .01)
    assert not named(a, b) and len(named(a, b.move(z=.004))) == 1, "crossing bars touch in one place only"
    assert not named(box(.2, .2, .2), ball(.02).move(z=.1)), "nobody sees what is closed in"
    glass = box(.2, .2, .2).of("glass")
    assert len(named(glass, ball(.02).move(z=.1), clear={"glass"})) == 1
    f, = named(table, box(.02, .02, .02).move(-.1, 0, .05) + box(.02, .02, .02).move(.1, 0, .05))
    assert f.startswith("p1: 2 pieces hang")


def test_check_names_a_loose_piece(tmp_path, capsys):
    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model()\n    m.add('table', box(.4, .3, .02))\n    m.add('cup', box(.05, .05, .05).move(z=.024))\n    return m\n")
    assert cli.main(["check", str(f)]) == 0
    said = capsys.readouterr().out
    assert "W445" in said and "cup: a piece hangs in the air" in said and "4.0 mm from the nearest part, table" in said


GAP = """from patina.shape import *
def build():
    m = Model()
    for name, x in [("left", -0.0253), ("right", 0.0253)]:
        m.add(name, box(0.0494, 0.010, 0.120, round=0).move(x=x))
    for name, z in [("lower", 0.012), ("upper", 0.096)]:
        m.add(name, box(0.086, 0.004, 0.012, round=0).move(y=0.005, z=z))
    %s
    return m
"""


@pytest.mark.parametrize("more, seen", [
    ("", True),
    ("m.see_through('left')", False),                                                              # meant, as in a vent
    ("m.add('strip', box(.01, .002, .12, round=0).move(y=.006))", False),                          # something lies behind it
    ("m.add('cable', box(.0012, .002, .12, round=0))", False),                                     # filled
    ("m.add('pane', box(.01, .002, .12, round=0).move(y=.006), 'glass')", False),
])
def test_a_slit_that_one_sees_through(tmp_path, capsys, more, seen):
    f = tmp_path / "a.py"
    f.write_text(GAP % (more or "pass"))
    assert cli.main(["check", str(f)]) == 0
    said = capsys.readouterr().out
    assert ("W446" in said) == seen, said
    if seen:
        assert "left and right" in said and "looking from the front" in said
        long, wide = (float(said.split(k)[0].split()[-1]) for k in (" mm long", " mm wide"))
        assert long == pytest.approx(72, abs=1.5) and wide == pytest.approx(1.2, abs=.4)
        assert cli.main(["check", str(f), "--json"]) == 0 and '"W446"' in capsys.readouterr().out
        assert cli.main(["mesh", str(f), "--only", "left,right"]) == 0 and "W446" not in capsys.readouterr().out


def test_wide_openings_and_touching_parts_are_no_slits(tmp_path, capsys):
    from patina.shape.check import gaps

    assert not gaps([("a", box(.05, .01, .1, round=0).move(x=-.025)), ("b", box(.05, .01, .1, round=0).move(x=.025))]), "they touch"
    bars = [("post", box(.01, .01, .1, round=0).move(x=x)) for x in (-.02, .02)]
    assert not gaps([*bars, ("rail", box(.05, .01, .01, round=0) + box(.05, .01, .01, round=0).move(z=.09))]), "30 mm wide: a frame"
    f = tmp_path / "a.py"
    f.write_text(GAP % "m.see_through('lift')")
    assert cli.main(["check", str(f)]) == 1 and "no part is called that" in capsys.readouterr().err


def test_the_checks_of_the_same_shape_are_remembered(tmp_path, monkeypatch):
    from patina.shape import check, kept

    monkeypatch.setattr(kept, "SLOW", 0)
    parts = [("table", box(.4, .3, .02)), ("cup", box(.05, .05, .05).move(z=.024))]
    a, n = check.everything(parts), RUNS["kept"]
    assert [f.kind for f in a] == ["loose"]
    assert [(f.kind, f.what, f.hint) for f in check.everything(parts)] == [(f.kind, f.what, f.hint) for f in a] and RUNS["kept"] == n + 1
    check.everything(parts, keep=False)
    assert RUNS["kept"] == n + 1
    assert not check.everything([parts[0], ("cup", parts[1][1].move(z=-.004))]) and RUNS["kept"] == n + 1, "another place, another answer"
    assert "p" in check.everything([parts[0], ("p", parts[1][1])])[0].what, "another name too"


def test_the_check_looks_through_glass(tmp_path, capsys):
    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model()\n    b, r = box(.2, .1, .2, round=.004), rect(.12, .1, .01)\n    g = ground(b)\n    b, _ = punch(b, g, r)\n"
                 "    m.add('body', b)\n    m.add('pane', plate(grown(r, .002), .003).over(g), 'glass')\n    return m\n")
    assert cli.main(["check", str(f)]) == 0
    assert "W440" in capsys.readouterr().out
    p = gauge(.05)
    assert not findings([("dial", Part([n for n in p.nets if n.stuff != "glass"])), ("table", box(1, 1, .1).move(z=-.1))])


@pytest.mark.parametrize("holes, words", [
    ([rect(.04, .04, at=(.03, 0))], "hole 1 touches or leaves the outline"),
    ([rect(.04, .04, at=(.04, 0))], "hole 1 touches or leaves the outline"),
    ([circle(.01, at=(.2, 0))], "hole 1 touches or leaves the outline"),
    ([circle(.01, at=(.03, 0)), circle(.02, at=(-.01, 0)), circle(.02, at=(.01, 0))], "hole 3 touches or crosses hole 1"),
    ([rect(.06, .01), rect(.01, .06)], "hole 2 touches or crosses hole 1"),                 # a cross: no corner lies in the other one
    ([circle(.03), circle(.01)], "hole 2 touches or crosses hole 1"),
])
def test_holes_that_meet_are_named(holes, words):
    with pytest.raises(ShapeError, match=words):
        plate(rect(.1, .1), .01, 0, holes=holes)


@pytest.mark.parametrize("rounding", [0, .002])
def test_holes_close_to_each_other_are_fine(rounding):
    holes = [rect(.04, .09, at=(-.0205, 0)), rect(.04, .09, at=(.0205, 0))]              # one millimetre stays between them
    for p, area in ((plate(rect(.1, .1), .01, rounding, holes=holes), .1 ** 2 - 2 * .04 * .09), (KIT["grille"]()[2], None)):
        sound(p)
        f = np.cross(p.corners[:, 1] - p.corners[:, 0], p.corners[:, 2] - p.corners[:, 0])[:, 2] / 2
        assert f[f > 0].sum() == pytest.approx(area or -f[f < 0].sum(), rel=1e-3), "seen from above nothing lies double"


def test_the_distance_of_a_thing_to_itself_is_nothing():
    thing = box(.4, .3, .2)
    assert difference(thing, thing).away[2] < 1e-6
    long = frame(rect(.6, .4), .004, .004) + box(.8, .002, .002)          # long thin triangles: near enough
    assert difference(long, long).away[2] < 2e-3


def test_a_damaged_file_in_the_cache_does_no_harm(thing, tmp_path, monkeypatch):
    from patina.shape import kept

    monkeypatch.setattr(kept, "SLOW", 0.0)
    a = load(thing).whole()
    files = list((tmp_path / "cache").rglob("shape/*.npz"))
    assert files
    for i, f in enumerate(files):
        f.write_bytes(b"" if i % 3 == 0 else f.read_bytes()[:400] if i % 3 == 1 else b"x" * 900)
    assert load(thing).whole().triangles == a.triangles


def test_files_from_windows(tmp_path, capsys):
    f = tmp_path / "a.py"
    text = "from patina.shape import *\ndef build():\n    return box(1, 1, 1)      # Größe\n"
    f.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    assert load(f).triangles > 0
    f.write_bytes(text.encode("cp1252"))
    assert cli.main(["check", str(f)]) == 1
    err = capsys.readouterr().err
    assert "E100" in err and "not UTF-8" in err and "internal error" not in err


def test_reading_old_meshes(tmp_path):
    quad = lambda x: f"v {x} 0 0\nv {x + 1} 0 0\nv {x + 1} 1 0\nv {x} 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n"  # noqa: E731
    f = tmp_path / "old.obj"
    f.write_text("".join(quad(x) + "f -4/-4 -3/-3 -2/-2 -1/-1\n" for x in (0, 5, 10)))
    p = read(f)
    assert p.triangles == 6 and p.size[0] == pytest.approx(11), "numbers that count from the end"

    P, I = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], "<f4").tobytes(), np.arange(4, dtype="<u2").tobytes()  # noqa: E741
    (tmp_path / "my part.bin").write_bytes(P + I)
    g = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "mode": 5}]}],
         "buffers": [{"uri": "my%20part.bin", "byteLength": 56}], "bufferViews": [{"buffer": 0, "byteLength": 48}, {"buffer": 0, "byteOffset": 48, "byteLength": 8}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"}, {"bufferView": 1, "componentType": 5123, "count": 4, "type": "SCALAR"}]}
    f = tmp_path / "strip.gltf"
    f.write_text(json.dumps(g))
    p = read(f)
    n = np.cross(p.corners[:, 1] - p.corners[:, 0], p.corners[:, 2] - p.corners[:, 0])
    assert p.triangles == 2 and np.allclose(n / np.linalg.norm(n, axis=1)[:, None], [0, -1, 0]), "a strip: both look the same way"
    (tmp_path / "my part.bin").unlink()
    with pytest.raises(ShapeError, match="needs the file my part.bin"):
        read(f)


def test_reading_a_usd_with_several_meshes(tmp_path):
    from mesh_helpers import blender_or_skip

    blender_or_skip()
    mesh = 'def Mesh "%s"\n{\nint[] faceVertexCounts = [3]\nint[] faceVertexIndices = [0, 1, 2]\npoint3f[] points = [(0,0,0), (100,0,0), (0,0,100)]\n%s}\n'
    moved = 'double3 xformOp:translate = (300, 0, 0)\nuniform token[] xformOpOrder = ["xformOp:translate"]\n'
    f = tmp_path / "old.usda"
    f.write_text('#usda 1.0\n(\ndefaultPrim = "a"\nmetersPerUnit = 0.01\nupAxis = "Z"\n)\ndef Xform "a"\n{\n' + mesh % ("m", "") + mesh % ("n", moved) + "}\n")
    p = read(f)
    assert p.triangles == 2 and p.size[0] == pytest.approx(4), "both, each where it stands"
    assert read(f, prim="/a/m").triangles == 1


def test_export_says_for_which_game(tmp_path, capsys):
    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\ndef build():\n    return box(1, 1, 1)\n")
    assert cli.main(["export", str(f), "-o", str(tmp_path / "x"), "--size", "16"]) == 0
    assert "made for Fallout 4 (70 units per metre)" in capsys.readouterr().out
    assert cli.main(["export", str(f), "-o", str(tmp_path / "y"), "--size", "16", "--profile", "remix:metres"]) == 0
    assert "Fallout" not in capsys.readouterr().out


def test_small_print_is_light():
    detail(.0004)
    try:
        small, large = letters("PUMP 8", .008, .0006).triangles, letters("PUMP 8", .08, .006).triangles
    finally:
        detail(.0003)
    assert small < 110 * 5 < large


def test_the_distance_to_an_original_in_millimetres(block):
    d = difference(block, box(.62, .3, .4, .01))
    text = " ".join(d.lines())
    assert "10 mm" in text or "10.0 mm" in text
    assert "0 mm" in " ".join(difference(block, block).lines())


def test_lighter_keeps_the_form(block):
    p = press(block, ground(block).line([(-.5, .05), (.5, .05)]), crest(.01, .08, .05))
    q = lighter(p)
    sound(q)
    assert q.triangles < p.triangles and volume(q) == pytest.approx(volume(p), rel=1e-4)


FILE = '''
from patina.shape import *
def build():
    m = Model()
    m.stuff("mine", colour="#336699", rough=0.4, coat=1)
    b = box(.2, .1, .1, round=.01)
    b = press(b, ground(b).line([(-.05, 0), (.05, 0)]), groove(.006, .002))
    m.add("body", b, "mine")
    m.add("lamp_rim", lambda: plate(circle(.02), .005).on(ground(b).place(0, .03)), "chrome")
    m.add("lamp_glass", ball(.01).move(0, -.06, .08), "glass")
    m.add("lamp_light", ball(.004).move(0, -.06, .08), "lit")
    m.original(box(.2, .1, .1))
    return m
'''


@pytest.fixture
def thing(tmp_path):
    f = tmp_path / "thing.py"
    f.write_text(FILE)
    return f


def test_only_builds_what_is_asked_for(thing):
    assert [x.name for x in load(thing).parts] == ["body", "lamp_rim", "lamp_glass", "lamp_light"]
    assert [x.name for x in load(thing, ("lamp",)).parts] == ["lamp_rim", "lamp_glass", "lamp_light"]
    with pytest.raises(ShapeFailed, match="no part is called door"):
        load(thing, ("door",))


def test_slow_steps_are_kept(thing, monkeypatch):
    from patina.shape import kept

    monkeypatch.setattr(kept, "SLOW", 0.0)
    load(thing)
    before = dict(RUNS)
    a = load(thing).whole()
    assert RUNS["kept"] > before["kept"] and RUNS["made"] == before["made"]
    monkeypatch.setitem(kept.ON, 0, False) if isinstance(kept.ON, dict) else kept.ON.__setitem__(0, False)
    try:
        b = load(thing).whole()
    finally:
        kept.ON[0] = True
    assert a.triangles == b.triangles and np.allclose(a.corners, b.corners)


def test_long_steps_name_their_line(thing, monkeypatch, capsys):
    from patina.shape import kept

    monkeypatch.setattr(kept, "LONG", 0.0)
    assert cli.main(["check", str(thing), "--json"]) == 0
    r = capsys.readouterr()
    assert "thing.py line 7: press took" in r.err and "took" not in r.out
    json.loads(r.out)
    assert kept.TELL[0] is None


@pytest.mark.parametrize("text, code, words", [
    ("def build(:\n", "E100", "line 1"),
    ("x = 1\n", "E440", "no build()"),
    ("def build():\n    return 3\n", "E440", "not a Model"),
    ("from patina.shape import *\ndef build():\n    m = Model()\n    m.add('a', plate(rect(1, 1), -1))\n    return m\n", "E441", "line 4: plate: thick is -1"),
    ("from patina.shape import *\ndef build():\n    m = Model()\n    m.add('a', ball(1), 'gold_leaf')\n    return m\n", "E441", 'no stuff "gold_leaf"'),
    ("def build():\n    return 1 / 0\n", "E442", "line 2: ZeroDivisionError"),
])
def test_mistakes_are_named_with_their_line(tmp_path, capsys, text, code, words):
    f = tmp_path / "wrong.py"
    f.write_text(text)
    assert cli.main(["check", str(f)]) == 1
    err = capsys.readouterr().err
    assert code in err and words in err


def test_helper_files_beside_it_are_read_anew(tmp_path):
    (tmp_path / "numbers_of_mine.py").write_text("W = 1.0\n")
    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\nfrom numbers_of_mine import W\ndef build():\n    return box(W, 1, 1)\n")
    assert load(f).whole().size[0] == pytest.approx(1)
    (tmp_path / "numbers_of_mine.py").write_text("W = 2.00\n")
    assert load(f).whole().size[0] == pytest.approx(2)
    assert "numbers_of_mine" not in sys.modules


def test_check_and_mesh_commands(thing, tmp_path, capsys):
    assert cli.main(["check", str(thing)]) == 0
    assert "4 parts" in capsys.readouterr().out
    assert cli.main(["mesh", str(thing), "--json", "-o", str(tmp_path / "a.npz")]) == 0
    d = json.loads(capsys.readouterr().out)
    assert set(d["parts"]) == {"body", "lamp_rim", "lamp_glass", "lamp_light"} and (tmp_path / "a.npz").is_file()


def test_pictures(thing, tmp_path, capsys):
    from PIL import Image

    out = tmp_path / "a.png"
    args = ["sheet", str(thing), "-o", str(out), "--width", "640", "--quick", "--size", "128"]
    assert cli.main([*args, "--mode", "all", "--each"]) == 0
    assert len(list((tmp_path / "a").glob("*.png"))) == 4 and Image.open(out).width == 640
    assert cli.main([*args, "--focus", "lamp", "--view", "front"]) == 0
    assert cli.main([*args, "--against", "original"]) == 0
    assert "outline" in capsys.readouterr().out.lower()
    assert cli.main([*args, "--view", "sideways"]) == 1
    assert "sides: front" in capsys.readouterr().err


def test_seen_from_behind_is_pink_in_grey_mode(tmp_path):
    from PIL import Image

    f = tmp_path / "inside_out.py"
    pink = []
    for flip in ("", ".flip()"):
        f.write_text(f"from patina.shape import *\ndef build():\n    return box(1, 1, 1){flip}\n")
        assert cli.main(["sheet", str(f), "-o", str(tmp_path / "p.png"), "--mode", "clay", "--view", "20,20", "--width", "512", "--quick"]) == 0
        a = np.asarray(Image.open(tmp_path / "p.png").convert("RGB")).astype(int)[180:220, 236:276]
        pink.append(float((a[..., 0] - a[..., 1]).mean()))
    assert pink[0] < 10 < 40 < pink[1]


def test_export_and_reading_it_back(thing, tmp_path, capsys):
    out = tmp_path / "files"
    assert cli.main(["export", str(thing), "-o", str(out), "--format", "usda+glb", "--size", "64"]) == 0
    glb = next(out.rglob("*.glb"))
    raw = glb.read_bytes()
    j = json.loads(raw[20:20 + int.from_bytes(raw[12:16], "little")])
    ext = {k for m in j["materials"] for k in m.get("extensions", {})}
    assert {"KHR_materials_clearcoat", "KHR_materials_transmission", "KHR_materials_emissive_strength"} <= ext
    text = " ".join(f.read_text() for f in out.rglob("*.usda"))
    assert "AperturePBR_Translucent" in text and "ior_constant" in text and "AperturePBR_Opacity" in text
    a, b = load(thing).whole(), read(glb)
    assert b.triangles == a.triangles and np.allclose(a.lo, b.lo, atol=1e-5) and np.allclose(a.hi, b.hi, atol=1e-5)
    sound(b, closed=False)


def test_the_export_says_which_part_a_triangle_is_from(tmp_path):
    f, out = tmp_path / "a.py", tmp_path / "x"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff('old', colour='#884422', worn=.5)\n    m.add('one', box(.1, .1, .1), 'steel')\n    m.add('two', box(.1, .1, .1).move(x=.3), 'old')\n"
                 "    m.add('three', box(.1, .1, .1).move(x=.6), 'steel')\n    m.add('four', box(.1, .1, .1).move(x=.9), 'old')\n    return m\n")
    assert cli.main(["export", str(f), "-o", str(out), "--format", "usda+glb", "--size", "64"]) == 0
    raw = (out / "a.glb").read_bytes()
    n = int.from_bytes(raw[12:16], "little")
    j, data, rows = json.loads(raw[20:20 + n]), raw[28 + n:], json.loads((out / "export.json").read_text())["parts"]

    def numbers(i, kind, wide):
        a = j["accessors"][i]
        return np.frombuffer(data, kind, a["count"] * wide, j["bufferViews"][a["bufferView"]]["byteOffset"])

    seen = {}
    for r in rows:
        p = j["meshes"][0]["primitives"][r["mesh"]]
        P, T = numbers(p["attributes"]["POSITION"], "<f4", 3).reshape(-1, 3), numbers(p["indices"], "<u4", 1).reshape(-1, 3)
        x = P[T[r["first_triangle"]:r["first_triangle"] + r["triangles"]]][..., 0]
        seen[r["name"]] = (round(float(x.min() + x.max()) / 2, 3), f"a_{j['materials'][p['material']]['name']}" == r["material"])
    assert seen == {"one": (0, True), "two": (.3, True), "three": (.6, True), "four": (.9, True)}
    assert sum(r["triangles"] for r in rows) == load(f).triangles


def test_a_texture_recipe_as_a_stuff(tmp_path):
    (tmp_path / "t.pat").write_text('material(albedo="#884422", roughness=0.7, metallic=0.0, height=0.0)\n')
    f = tmp_path / "a.py"
    f.write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("wall", picture="t.pat", size=0.5)\n    m.add("a", box(1, 1, 1), "wall")\n    return m\n')
    M = load(f).build()
    assert M.meshes[0].file.name == "t.pat"
    x = M.meshes[0]
    a, b = (np.linalg.norm(x.P[x.T[:, 1]] - x.P[x.T[:, 0]], axis=1), np.linalg.norm(x.UV[x.T[:, 1]] - x.UV[x.T[:, 0]], axis=1))
    assert np.median(b / a) == pytest.approx(2, abs=.01)                # one metre is two pictures long
    assert cli.main(["check", str(f)]) == 0
    assert cli.main(["sheet", str(f), "-o", str(tmp_path / "a.png"), "--width", "512", "--quick", "--size", "64"]) == 0


# ------------------------------------------------------------------ help and docs


def test_the_list_of_tools_is_complete(capsys):
    import patina.shape as S
    from patina.shape.cli import catalogue

    names = {x[0] for l in catalogue().values() for x in l}
    shown = {n for n in S.__all__ if n not in ("np", "math", "mm", "cm", "ShapeError", "Ground", "Place", "Rim", "Sheet")}
    assert shown <= names, shown - names
    assert all(doc for l in catalogue().values() for _, _, doc in l), "a tool without a word about it"
    assert cli.main(["shape"]) == 0 and "press(" in capsys.readouterr().out
    assert cli.main(["shape", "lamp"]) == 0 and "bulb" in capsys.readouterr().out
    assert cli.main(["shape", "gril"]) == 1 and "grille" in capsys.readouterr().err


def test_the_starter_builds_without_a_complaint(tmp_path, capsys):
    f = tmp_path / "new.py"
    assert cli.main(["shape", "--new", str(f)]) == 0
    assert cli.main(["shape", "--new", str(f)]) == 1                    # never writes over a file
    capsys.readouterr()
    assert cli.main(["check", str(f)]) == 0
    assert "W4" not in capsys.readouterr().out


def test_the_reference_page_is_up_to_date():
    from patina.shape import docs

    assert docs.DOC.read_text(encoding="utf-8") == docs.markdown(), "run python -m patina.shape.docs"


def test_the_guide_names_only_what_there_is():
    import re

    import patina.shape as S

    text = cli.guide_text("shape")
    for block_ in re.findall(r"```python\n(.*?)```", text, re.S):
        compile(block_, "guide", "exec")
        for name in re.findall(r"(?<![.\w])([a-z_]\w+)\(", block_):
            assert hasattr(S, name) or name in ("build", "ring", "abs", "enumerate"), name
    for line in re.findall(r"^`bolt nut.*$", text, re.M):
        for name in re.findall(r"[a-z_]+", line):
            assert hasattr(S, name), name


def test_the_worked_example():
    m = load(ROOT / "examples" / "shapes" / "ray_gun.py")
    w = m.whole()
    assert 20_000 < w.triangles < 80_000 and 0.25 < w.size[1] < 0.32
    sound(w, closed=False)
    assert not [x for x in findings([(x.name, x.part) for x in m.parts]) if x.kind != "below"]


def test_places_with_a_minus_on_the_command_line():
    from patina.cli import _signed, build_parser

    a = build_parser().parse_args(_signed(["sheet", "x.py", "--focus", "-0.2,0,1,0,1,2", "--view", "-30,8", "--quick"]))
    assert (a.focus, a.view, a.quick) == ("-0.2,0,1,0,1,2", "-30,8", True)


def test_nothing_to_report_of_the_example(capsys):
    """Sound, and nothing to report of their nets, which are made lighter at the end."""
    from patina.mesh import lean

    if not lean.ready():
        pytest.skip("meshoptimizer is not there")
    from patina.cli import main

    assert main(["check", str(ROOT / "examples" / "shapes" / "ray_gun.py"), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert {d["code"] for d in out.get("diagnostics", [])} - {"W444"} == set(), out


def test_a_large_flat_face_keeps_its_own_direction():
    """The narrow strips of a rounding do the bending; the facets of a round bar stay smooth."""
    from patina.shape.tidy import level

    def lean(p):
        got = []
        for n in p.nets:
            c = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
            a = np.linalg.norm(c, axis=1)
            big = a > 0.2 * a.max()
            got.append(np.degrees(np.arccos(np.clip(np.einsum("tci,ti->tc", n.N[n.T][big], c[big] / a[big, None]), -1, 1))).max())
        return max(got)

    b = Part([dataclasses.replace(n, N=unit(n.N + .2 * unit(n.P - [0, 0, .025]))) for n in box(.2, .1, .05, .004).smooth(60).nets])
    assert lean(b) > 5 and lean(level(b)) < 0.1 and level(b).triangles == b.triangles
    bar = tube([(0, 0, 0), (0, 0, .3)], .02, n=16).smooth(40)
    q = level(bar)
    side = lambda p: np.concatenate([n.N[np.abs(n.N[:, 2]) < .5] for n in p.nets])  # noqa: E731
    assert np.allclose(side(bar), side(q))


def test_small_parts_stay_light_and_a_ray_may_miss():
    from patina.shape.tidy import tidied

    detail(.0002)
    try:
        assert tidied(washer(.02, .01)).triangles < 300 and tidied(bolt(.013, washer=True)).triangles < 350 and tidied(nut(.013)).triangles < 350
    finally:
        detail()
    assert land(box(.1, .1, .1), (5, -1, .05), miss=None) is None
    with pytest.raises(ShapeError, match="misses the part"):
        land(box(.1, .1, .1), (5, -1, .05))


def test_one_view_has_the_size_that_was_asked_for(tmp_path):
    from PIL import Image

    f = tmp_path / "a.py"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model(); m.add('a', box(.1, .1, .1), 'steel'); return m\n")
    assert cli.main(["sheet", str(f), "--mode", "clay", "--quick", "--view", "20,30", "--width", "1920", "--height", "1080", "--each", "-o", str(tmp_path / "a.png")]) == 0
    assert Image.open(next((tmp_path / "a").glob("*.png"))).size == (1920, 1080)


def test_a_bend_costs_only_the_triangles_that_it_needs():
    r = .05

    def bend(P):
        a, h = P[:, 0] / r, r + P[:, 2]
        return np.stack([h * np.sin(a), P[:, 1], h * np.cos(a) - r], 1)

    for d, most in ((.0002, 160), (.0006, 80), (.002, 50)):
        detail(d)
        try:
            p = move(box(.08, .04, .002, round=0), bend)
        finally:
            detail()
        sound(p)
        assert p.triangles <= most
        X = np.concatenate([n.P[n.T].mean(1) for n in p.nets])
        h = np.hypot(X[:, 0], X[:, 2] + r) - r - .001                                     # from the middle of the plate
        assert np.abs(h).max() < .001 + d


def test_a_ring_is_closed_when_asked():
    band = [(.02, 0), (.03, 0), (.03, .01), (.02, .01)]
    assert rims(turned(band)) and not rims(turned(band, closed=True))
    sound(turned(band, closed=True))
    assert turned(band, closed=True).triangles == turned([*band, band[0]]).triangles


def test_a_tyre_gets_lighter_with_detail():
    fine = tyre(.3, .2, .2)
    detail(.0006)
    try:
        far = tyre(.3, .2, .2)
    finally:
        detail()
    sound(far)
    assert far.triangles < .65 * fine.triangles
    assert np.allclose(far.lo, fine.lo, atol=.001) and np.allclose(far.hi, fine.hi, atol=.001)


def test_smooth_leaves_no_slit():
    """A corner on the edge of a neighbour is closed by a triangle without area. Thrown away, the body is open and cannot be fused any more."""
    from patina.shape.cross import closed, pieces_of
    from patina.shape.net import finish, one_net

    V = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (.4, 0, 1)], float) * .1
    F = [(0, 2, 1), (0, 3, 2), (0, 1, 4), (1, 5, 8), (1, 8, 4), (4, 8, 5), (4, 5, 6), (4, 6, 7), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    n = finish(V[np.array(F)], 40)
    assert closed(n.P, n.T, pieces_of(n.P, n.T)).all() and len(n.T) == len(F)
    m = one_net(Part([n]).smooth(40).nets)
    assert closed(m.P, m.T, pieces_of(m.P, m.T)).all()
    assert np.allclose(np.abs(n.N).max(1), 1)                             # and the flat faces stay flat


def test_turning_a_part_leaves_it_closed():
    """Rings of points closer together than the weld are one ring for good, however the part is turned afterwards."""
    from patina.shape.cross import closed, pieces_of

    p = turned([(0, 0), (.1, 0), (.1, .05), (.1, .0500014), (.08, .07), (0, .07)], round=0, n=28)
    for i in range(12):
        for n in p.turn(7.3 * i, "x").turn(3.1 * i).move(.013 * i, 0, .0071 * i).nets:
            assert closed(n.P, n.T, pieces_of(n.P, n.T)).all()


def test_snow_below_a_high_cover_ends_softly():
    """Flakes drift: the higher the cover, the wider the strip at its edge that gets less. Under it nothing falls, and its own top has all of it."""
    from patina.shape import Model, plate, rect

    def deep_at(high, a, b):                                                       # metres of snow between these two distances from the edge
        m = Model()
        m.add("floor", plate(rect(3, 1), .05))                                     # its top at .05
        m.add("cover", plate(rect(1.5, 1), .05).move(-.75, 0, high))               # over the left half
        m.snow(.06, melt=0, wind=0)
        P = {x.name: np.concatenate([n.P for n in x.part.nets]) for x in m.parts if x.name.startswith("snow_")}
        F = P["snow_floor"]
        assert F[:, 0].min() > -.03 and abs(P["snow_cover"][:, 2].max() - high - .11) < .01
        return F[(F[:, 0] > a) & (F[:, 0] < b) & (np.abs(F[:, 1]) < .4)][:, 2].mean() - .05
    assert deep_at(4, .1, .2) < .03 < .05 < deep_at(4, .4, .6)
    assert deep_at(.8, .1, .2) > .05


def test_snow_falls_from_above():
    from patina.shape import box, Model, plate, rect
    from patina.shape.net import area_of
    """A layer with a thickness on what is topmost; none under a lid, on a wall or a steep roof; a bolt disappears below it, and it gets thin towards an edge."""
    m = Model()
    m.add("table", plate(rect(1, 1), .05).move(z=1))                       # its top at 1.05
    m.add("under", plate(rect(.6, .6), .05).move(z=.3))                    # all of it below the table
    m.add("bolt", box(.03, .03, .03, round=0).move(.2, .2, 1.065))
    m.add("wall", box(.05, 1, 1.5, round=0).move(.6, 0, .75))
    m.add("roof", box(.8, .8, .02, round=0).turn(65, "y").move(3, 0, 1))
    m.add("slope", box(.8, .8, .02, round=0).turn(25, "y").move(5, 0, 1))
    m.snow(.06, melt=0, wind=0)
    got = {x.name: x.part for x in m.parts if x.name.startswith("snow_")}
    assert "snow_under" not in got and "snow_roof" not in got and "snow_table" in got and "snow_slope" in got
    P = np.concatenate([n.P for n in got["snow_table"].nets])
    N = np.concatenate([n.N for n in got["snow_table"].nets])
    r = np.abs(P[:, :2]).max(1)
    assert np.abs(P[r < .3][:, 2] - 1.05 - .06).max() < .03 and P[(P[:, 0] < -.485)][:, 2].max() < 1.05 + .045            # thick in the middle, round at the edge
    assert P[:, 2].min() > 1.04 and r.max() < .52 and N[:, 2].min() > 0
    b = np.hypot(P[:, 0] - .2, P[:, 1] - .2) < .02
    assert P[b][:, 2].min() > 1.08 + .005                                  # the bolt lies below it
    area = lambda m: sum(float(area_of(n.P, n.T).sum()) for x in m.parts if x.name == "snow_table" for n in x.part.nets)  # noqa: E731
    left = Model()
    left.parts = [x for x in m.parts if not x.name.startswith("snow_")]
    left.snow(.06, melt=.8, wind=0)
    assert 0 < area(left) < .85 * area(m)                                  # it goes from the borders inwards
    left.parts = [x for x in left.parts if not x.name.startswith("snow_")]
    left.snow(.06, melt=0, warm=("table",))
    assert {x.name for x in left.parts if x.name.startswith("snow_")} >= {"snow_slope"} and area(left) == 0
