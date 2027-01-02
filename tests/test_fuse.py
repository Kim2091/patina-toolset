"""fuse and carve (patina/shape/fuse.py): closed results, exact fillets, materials that survive, plain words for what does not work."""

import numpy as np
import pytest

from patina.shape import ShapeError, ball, bead, box, carve, circle, curve, detail, fuse, plate, press, ring, sheet, thick, tube, turned, weld, Cage, around
from patina.shape.check import open_borders
from patina.shape.compare import scattered

R = 0.008


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    detail(0.0002)
    yield
    detail()


def volume(p):
    return float(sum((n.P[n.T[:, 0]] * np.cross(n.P[n.T[:, 1]], n.P[n.T[:, 2]])).sum() for n in p.nets) / 6)


def sound(p):
    bad = 0
    for n in p.nets:
        assert np.isfinite(n.P).all() and np.allclose(np.linalg.norm(n.N, axis=1), 1, atol=1e-6)
        f = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
        bad += int((((f * n.N[n.T].sum(1)).sum(1) < 0) & (np.linalg.norm(f, axis=1) > 1e-8)).sum())
    assert bad <= 0.002 * p.triangles
    assert open_borders(p) < 1e-9 and volume(p) > 0


def post(r=.04, h=.12):
    return turned([(0, 0), (r, 0), (r, h), (0, h)], round=0)


slab = lambda: box(.2, .2, .05, 0)  # noqa: E731

JOINTS = {
    "post": lambda r: fuse(slab(), post().move(z=.02), round=r),
    "box": lambda r: fuse(slab(), box(.08, .06, .12, 0).turn(20).move(z=.02), round=r),
    "leaning box": lambda r: fuse(slab(), box(.06, .06, .16, 0).turn(20).turn(35, "x").move(z=.01), round=r),
    "pipe on pipe": lambda r: fuse(post(.04, .2), post(.025).turn(90, "x").move(z=.1), round=r),
    "in a corner": lambda r: fuse(fuse(slab(), box(.03, .2, .15, 0).move(x=-.085)), box(.06, .06, .06, 0).move(x=-.05, z=.03), round=r),
    "side by side": lambda r: fuse(box(.1, .1, .05, 0), box(.1, .1, .08, 0).move(x=.08), round=r),
    "balls": lambda r: fuse(ball(.05), ball(.04).move(z=.05), tube([(0, 0, 0), (.12, 0, 0)], .012), round=r),
}


@pytest.mark.parametrize("name", JOINTS)
def test_a_joint_is_closed_and_a_fillet_adds_a_little(name):
    a, b = JOINTS[name](None), JOINTS[name](R)
    sound(a)
    sound(b)
    assert 1.0005 < volume(b) / volume(a) < 1.05


def test_the_fillet_is_an_exact_arc_and_the_rest_stays():
    p = fuse(slab(), post().move(z=.02), round=R)
    X = scattered(p, 60_000)
    q = np.hypot(X[:, 0], X[:, 1])
    top = (X[:, 2] > .0505) & (X[:, 2] < .0575) & (q > .0405) & (q < .0475)
    assert top.sum() > 300
    assert np.abs(np.hypot(q[top] - .048, X[top, 2] - .058) - R).max() < 0.0003, "a ball of 8 mm lies in it"
    n = p.nets[0]
    q = np.hypot(n.P[:, 0], n.P[:, 1])
    m = (n.P[:, 2] > .0505) & (n.P[:, 2] < .0575) & (q > .0405) & (q < .0475)
    want = np.stack([(.048 - q[m]) * n.P[m, 0] / q[m], (.048 - q[m]) * n.P[m, 1] / q[m], .058 - n.P[m, 2]], 1) / R
    assert (np.einsum("ij,ij->i", n.N[m], want) > np.cos(np.radians(4))).all(), "and is shaded like it"
    far = (X[:, 2] > .06) & (X[:, 2] < .13)
    assert np.abs(np.hypot(X[far, 0], X[far, 1]) - .04).max() < 0.0004 and np.isclose(p.hi[2], .14)
    assert volume(p) - volume(fuse(slab(), post().move(z=.02))) == pytest.approx(2 * np.pi * (.04 + .223 * R) * R**2 * (1 - np.pi / 4), rel=0.06)


def test_a_bore_with_a_soft_rim():
    a, b = (carve(slab(), post().move(z=-.02), round=r) for r in (None, R / 2))
    sound(a)
    sound(b)
    assert volume(a) == pytest.approx((.04 - np.pi * .0016) * .05, rel=0.01)
    assert volume(a) - volume(b) == pytest.approx(2 * 2 * np.pi * .041 * (R / 2) ** 2 * (1 - np.pi / 4), rel=0.12), "rounded above and below"
    pocket = carve(slab(), box(.1, .06, .12, 0).move(z=.02), round=.004)
    sound(pocket)
    assert volume(pocket) < volume(slab()) - .1 * .06 * .03


def test_what_it_is_made_of_survives():
    a = slab().of("wood").picture(turn=30).tint((.5, .6, .7))
    p = fuse(a, post().move(z=.02).of("steel"), round=R)
    assert {n.stuff for n in p.nets} == {"wood", "steel"}
    wood = p.pick("wood").nets[0]
    assert wood.UV is not None and np.allclose(wood.C, (.5, .6, .7), atol=1e-6), "the fillet too"
    n = a.nets[0]
    top = lambda x: (x.N[:, 2] > .999) & (np.abs(x.P[:, 2] - .05) < 1e-9)  # noqa: E731
    M = np.linalg.lstsq(np.c_[n.P[top(n)][:, :2], np.ones(top(n).sum())], n.UV[top(n)], rcond=None)[0]
    assert np.allclose(np.c_[wood.P[top(wood)][:, :2], np.ones(top(wood).sum())] @ M, wood.UV[top(wood)], atol=2e-4), "the picture lies as before"
    assert {n.stuff for n in carve(a, post().move(z=.02)).nets} == {"wood"}, "a tool of no stuff"
    assert {n.stuff for n in carve(a, post().move(z=.02).of("brass")).nets} == {"wood", "brass"}


def test_hard_edges_stay_hard():
    p = fuse(slab(), box(.05, .05, .1, 0).move(z=.02))
    for n in p.nets:
        assert np.allclose(np.abs(n.N).max(1), 1, atol=1e-6)
    assert p.triangles < 60


def test_many_bodies_and_lists():
    p = fuse(slab(), [ball(.02).move(x, 0, .05) for x in (-.05, .05)], round=.004)
    sound(p)
    assert volume(p) > .002
    crossed = box(.1, .02, .02, 0) + box(.02, .1, .02, 0)        # two boxes in each other are one body
    assert volume(fuse(crossed, box(.01, .01, .05, 0))) == pytest.approx(.00004 * 2 - .000008 + .0001 * .03, rel=1e-3)


def test_a_fused_body_can_be_worked_on():
    lines = [ring(.3, .2, z, square=3.2, n=16) for z in (0, .02, .05, .1, .15, .18)]
    body = sheet(Cage().rows(lines, closed=True).cap(lines[-1]).cap(lines[0], flip=True), sharp=70)
    p = fuse(body, tube([(0, -.05, .1), (0, -.2, .1)], .03), round=.006)
    sound(p)
    sound(press(p, around(p, (0, 0, .03)), bead(.005, .0016)))


def test_what_does_not_work_is_said_plainly():
    a = slab()
    for f, words in (
        (lambda: fuse(a, plate(circle(.02), .01).where(lambda p: p[:, 2] > .001)), "not closed.*open border.*thick"),
        (lambda: fuse(a, post().flip()), "inside out"),
        (lambda: carve(a, box(1, 1, 1).move(z=-.5)), "nothing is left"),
        (lambda: fuse(a), "at least two"),
        (lambda: fuse(a, "post"), "not a part"),
        (lambda: fuse(a, post(), round=-1), "radius"),
        (lambda: fuse(a, tube([(0, 0, .04), (0, 0, .15)], .006, inner=.003), round=.004), "finds no room"),
    ):
        with pytest.raises(ShapeError, match=words):
            f()
    assert open_borders(thick(sheet(Cage().rows([np.c_[curve([(0, 0), (.1, 0)], n=5), np.full(5, z)] for z in (0, .05, .1)])), .002)) < 1e-6


# ------------------------------------------------------------------ pieces pushed into each other


def _ringed():
    return turned([(0, 0), (.04, 0), (.04, .1), (0, .1)], round=.004), turned([(.036, .045), (.043, .045), (.043, .055), (.036, .055), (.036, .045)], round=.001)


def _said(*parts):
    from patina.shape.check import through

    return [f.what for f in through([(f"p{i}", p) for i, p in enumerate(parts)])]


def test_parts_that_are_pushed_into_each_other_are_named_and_those_that_touch_are_not():
    from patina.shape import letters

    body, band = _ringed()
    assert len(_said(body, band)) == 1 and "p0 and p1 are pushed into each other" in _said(body, band)[0]
    assert "pieces of it" in _said(body + band)[0]
    assert _said(fuse(body, band, round=.0008)) == []
    slab = box(.12, .08, .02, .003)
    top = max(n.P[:, 2].max() for n in slab.nets)
    for back in ("open", "flat"):
        word = letters("MK 7", .012, .002, back=back)
        assert _said(slab, word.move(z=top)) == [], back                                 # it stands on the surface
        assert len(_said(slab, word.move(z=top - .0005))) == 1, back


def test_a_word_becomes_one_skin_with_its_plate():
    from patina.shape import letters

    slab = box(.12, .08, .02, .003).of("steel_dark")
    top = max(n.P[:, 2].max() for n in slab.nets)
    word = letters("MK 7", .012, .002, back="flat").of("brass").move(z=top - .0005)
    p = fuse(slab, word, round=.0003)
    sound(p)
    assert not open_borders(p) and {n.stuff for n in p.nets} == {"steel_dark", "brass"} and _said(p) == []
    with pytest.raises(ShapeError, match="not closed"):
        fuse(slab, letters("MK 7", .012, .002).move(z=top - .0005))


def test_the_closed_pieces_of_one_part_are_joined_at_the_end_by_themselves():
    from patina.shape import Model

    body, band = _ringed()
    bare = plate(circle(.02), .002, back="open").move(z=.2)                             # an open piece in the same part
    glass = ball(.01).of("clear").move(x=.04, z=.02)
    m = Model()
    m.stuff("clear", colour="#ddeeee", clear=.8)
    m.add("body", body.of("chrome") + band.of("brass") + bare.of("chrome") + glass)
    m.add("as_made", body.of("chrome") + band.of("brass"))
    m.keep("as_made")
    m.tidy()
    got, kept = m.parts[0].part, m.parts[1].part
    solid = type(got)([n for n in got.nets if n.stuff != "clear"])
    assert _said(solid) == [] and len(_said(kept)) == 1 and kept.triangles == body.triangles + band.triangles
    assert {n.stuff for n in got.nets} == {"chrome", "brass", "clear"}
    whole = volume(fuse(body, band)) + volume(bare)
    assert abs(volume(solid) - whole) < 2e-3 * abs(whole)                                # nothing lost, nothing twice


def test_open_pieces_that_stand_in_another_are_joined_and_hollow_things_stay_open():
    from patina.shape import Model, bolt, rect

    slab, pad = box(.12, .08, .02, .003), plate(rect(.05, .05), .006, back="open")
    top = max(n.P[:, 2].max() for n in slab.nets)
    m = Model()
    m.add("a", slab.of("chrome") + pad.move(z=top - .001).of("brass") + bolt(.012).move(z=top + .004))         # a screw on a pad on a slab, neither with an underside
    m.add("hood", (plate(rect(.1, .1), .04, back="open").of("chrome") + bolt(.012).move(z=.039)).move(x=.2))                  # a sheet with its open side down, and a screw in its lid
    m.tidy()
    p = m.parts[0].part
    assert _said(p) == [] and not open_borders(p) and {n.stuff for n in p.nets} == {"chrome", "brass", "dark_steel"}
    p = m.parts[1].part                                                                                          # joined, and as open below as it was
    assert _said(p) == [] and abs(open_borders(p) - .4) < .02 and {n.stuff for n in p.nets} == {"chrome", "dark_steel"}
    cup = plate(rect(.1, .1), .04, back="open").of("chrome")
    m = Model()
    m.add("cup", cup + box(.12, .01, .01).move(z=.02))                                                           # a bar through a hollow thing: seen from below, so it stays whole, and the walls end at it
    m.tidy()
    P = np.concatenate([n.P for n in m.parts[0].part.nets])
    n = m.parts[0].part
    at = np.concatenate([x.P[x.T].mean(1) for x in n.nets])
    assert _said(n) == [] and (np.abs(P[:, 0]) > .059).sum() >= 8 and (np.abs(at[:, 0]) < .04).any()


def test_what_is_added_under_one_name_becomes_one_part():
    from patina.shape import Model

    body, band = _ringed()
    m = Model()
    for name, p in (("pump", body), ("lid", box(.02, .02, .02).move(z=.3)), ("pump", band)):
        m.add(name, p, "steel")
    m.tidy()
    assert [x.name for x in m.parts] == ["pump", "lid"] and _said(m.parts[0].part) == []
    assert abs(volume(m.parts[0].part) - volume(fuse(body, band))) < 2e-3 * volume(body)


def test_many_crossings_are_named_by_what_they_share():
    rod = [tube([(.01 * i, 0, -.1), (.01 * i, 0, .1)], .002) for i in range(-4, 5)]
    said = _said(box(.12, .08, .02, .003), *rod)
    assert len(said) == 7 and "3 more pairs" in said[-1] and "p0 (with p1, p2, p3, p4, p5, p6 and 3 more)" in said[-1]


def test_what_lies_on_a_curve_is_not_named_but_what_is_sunk_in_is():
    from patina.shape import bolt, chain, frame, ground, letters

    pipe = tube([(0, 0, 0), (0, 0, .2)], .05)
    front = ground(pipe, look=(0, -1, 0))
    assert _said(pipe, letters("MK 2", .012, .002).over(front)) == [] == _said(pipe, frame(circle(.02), .004, .003).over(front))
    slab = box(.1, .1, .02, .002)
    top = max(n.P[:, 2].max() for n in slab.nets)
    disc = turned([(0, 0), (.01, 0), (.01, .004), (0, .004)])
    assert _said(slab, disc.move(z=top)) == [] == _said(slab, disc.move(z=top - .0002)) and len(_said(slab, disc.move(z=top - .001))) == 1
    assert len(_said(slab, tube([(0, 0, -.1), (0, 0, .2)], .005))) == 1                       # right through, with no corner inside
    assert len(_said(slab, bolt(.01).move(z=top - .002))) == 1
    assert _said(chain([(0, 0, 0), (.1, 0, 0)], .02, .002)) == []                              # links hang in each other without cutting


def test_goes_into_names_what_ends_inside_on_purpose():
    from patina.shape import Model
    from patina.shape.check import everything

    m = Model()
    m.add("slab", box(.1, .1, .02, .002), "steel")
    m.add("cable", tube([(0, 0, .01), (0, 0, .2)], .005), "rubber")
    said = lambda: [k for k, *_ in ((f.kind,) for f in everything([(x.name, x.part) for x in m.parts], keep=False, into=m.into))]
    assert "through" in said()
    m.goes_into("cable")
    assert "through" not in said()
    with pytest.raises(ShapeError, match="no part is called"):
        m.goes_into("wire")


def _fitted(*parts, glass=(), into=(), keep=()):
    from patina.shape import Model

    m = Model()
    for name, p in parts:
        m.add(name, p, "glass" if name in glass else "steel")
    m.goes_into(*into)
    if keep:
        m.keep(*keep)
    m.tidy()
    return {x.name: x.part for x in m.parts}


def test_a_part_ends_at_the_surface_of_the_one_it_was_pushed_into():
    slab = box(.1, .1, .02, .002)
    top, low = (f(f(n.P[:, 2]) for n in slab.nets) for f in (max, min))
    for pin in (tube([(0, 0, top - .008), (0, 0, .2)], .005), tube([(0, 0, top - .008), (0, 0, .2)], .005, ends="open")):      # with a lid and without one
        got = _fitted(("slab", slab), ("pin", pin))
        z = np.concatenate([n.P[:, 2] for n in got["pin"].nets])
        assert abs(z.min() - top) < 1e-4 and abs(z.max() - .2) < 1e-6
        assert _said(*got.values()) == [] and abs(volume(got["slab"]) - volume(slab)) < 1e-3 * volume(slab)               # the large one stays whole
        assert {n.stuff for n in got["pin"].nets} == {"steel"}                                   # no lid of the cut is left
    through = _fitted(("slab", slab), ("pin", tube([(0, 0, -.1), (0, 0, .2)], .005)))["pin"]
    z = np.concatenate([n.P[n.T].mean(1)[:, 2] for n in through.nets])
    assert not ((z > low + 1e-3) & (z < top - 1e-3)).any() and z.min() < low < top < z.max()     # nothing hidden, both ends there


def test_what_is_meant_to_be_inside_and_what_has_no_inside_is_not_cut():
    from patina.shape import net

    slab, pin = box(.1, .1, .02, .002), tube([(0, 0, .01), (0, 0, .2)], .005)
    deep = lambda got: min(n.P[:, 2].min() for n in got["pin"].nets)
    assert deep(_fitted(("slab", slab), ("pin", pin))) > .015
    for how in ({"into": ["pin"]}, {"keep": ["pin"]}, {"glass": ["slab"]}):
        assert abs(deep(_fitted(("slab", slab), ("pin", pin), **how)) - .01) < 1e-6, how
    P = np.array([[0, 0, .01], [.02, 0, .01], [.02, 0, .06], [0, 0, .06]])
    leaf = net.Part([net.Net(P, np.tile([0., -1, 0], (4, 1)), np.array([[0, 1, 2], [0, 2, 3]]), None, "")])
    assert deep(_fitted(("slab", slab), ("pin", leaf))) == pytest.approx(.01)


def test_cooling_fins_are_not_cut_round_every_pipe():
    """Many triangles for what nobody sees."""
    fins = [(box(.2, .04, .0006, 0).move(z=.01 * i)) for i in range(4)]
    pipes = [tube([(.015 * i, 0, -.02), (.015 * i, 0, .06)], .003) for i in range(-6, 7)]
    from patina.shape import join
    from patina.shape.fuse import cut_back

    p = join(*fins, *pipes)
    assert cut_back([p], [], [])[0].triangles < 1.5 * p.triangles


def test_a_kept_tuple_of_one_comes_back_as_a_tuple(tmp_path, monkeypatch):
    import importlib

    K = importlib.import_module("patina.shape.kept")
    monkeypatch.setattr(K, "SLOW", -1.0)

    @K.kept
    def one(p):
        return (p,)

    slab = box(.1, .1, .0213, .002)
    assert isinstance(one(slab), tuple) and isinstance(one(slab), tuple)


def test_slats_stay_inside_round_corners_and_a_lamp_glass_inside_its_rim():
    from patina.shape import lamp, rect, slats

    hole = rect(.24, .075, .012)
    wall = plate(rect(.4, .2), .02, holes=[hole])
    p = slats(hole, .013, .0015, .015, lean=40)
    assert _said(wall, p.move(z=.002)) == [] and p.size[0] > .2395
    assert _said(lamp(.088, ribs=9)) == []


def test_a_bolt_on_a_pipe_sits_on_its_skin():
    """Neither in the air at its sides nor pushed in: every corner of the underside lies on the pipe."""
    from patina.shape import bolt, land
    from patina.shape.ground import Surface

    pipe = tube([(0, 0, 0), (0, 0, 0.2)], 0.02)
    at = [land(pipe, (0, -1, z), (0, 1, 0)) for z in (0.05, 0.1)]
    flat, own = bolt(0.012, turn=0), bolt(0.012, turn=0).on(at, pipe)
    low = np.concatenate([a.P[np.abs(b.P[:, 2]) < 1e-9] for a, b in zip(own.nets, flat.nets * 2)])
    assert len(low) >= 24 and Surface.of(pipe).near(low)[2].max() < 1e-6
    assert Surface.of(pipe).near(flat.on(at[0]).nets[0].P)[2].max() > 5e-4                       # what it would have been
    assert _said(pipe, own) == [] and own.triangles == 2 * flat.triangles
    with pytest.raises(ShapeError, match="edge of the body"):
        bolt(0.012).on(land(pipe, (0, -1, 0.198), (0, 1, 0)), pipe)


def test_real_measures_are_compared():
    from types import SimpleNamespace

    from patina.shape import Model
    from patina.shape.cli import about_sizes

    m, a = Model(), SimpleNamespace(file="x.py")
    m.add("lid", box(0.2, 0.1, 0.02))
    m.add("lid_knob", box(0.02, 0.02, 0.02).move(z=0.02))
    m.measures({"whole": (0.2, 0.1, None), "lid": (0.2, 0.1, 0.05)}, source="data sheet")
    said = about_sizes(m, a)
    assert [d.code for d in said] == ["W448"] and "high 0.04 m instead of 0.05 (-20%), by data sheet" in said[0].message
    m.measures({"lid": (None, None, 0.041), "leg": (1, None, None)})
    assert ['"leg"' in d.message for d in about_sizes(m, a)] == [True]
    with pytest.raises(ShapeError, match="three numbers"):
        m.measures({"whole": (1, 2)})


def test_no_ready_made_detail_has_pieces_pushed_into_each_other():
    from patina.shape import chain, cushion, fan, gear, handle, hinge, knob, nut, rect, switch, valve_wheel, wheel
    from patina.shape.check import through
    from patina.shape.fuse import one_skin

    o = rect(0.2, 0.1, 0.02)
    kit = {"nut": nut(0.01), "switch": switch(), "cushion": cushion(o, 0.04, piping=0.004), "handle": handle(0.12, 0.04, 0.006), "knob": knob(0.02, 0.02, ribs=12, pointer=True, skirt=0.004),
           "hinge": hinge(0.08, 0.005, leaf=0.02), "fan": fan(0.1), "gear": gear(20, 0.04, 0.01, bore=0.008), "valve_wheel": valve_wheel(0.06), "chain": chain([(0, 0, 0), (0, 0, 0.06)], 0.03, 0.005),
           "wheel": wheel(0.3, 0.2), "blocks": wheel(0.3, 0.12, rim=0.24, spokes=7, tread="blocks"), "wire": wheel(0.3, 0.05, kind="wire")}
    bad = {n: [f.what for f in through([(n, one_skin(p, []))])] for n, p in kit.items()}
    assert not {n: b for n, b in bad.items() if b}


def test_turned_breaks_its_outward_corners_by_itself():
    can = [(0, 0), (0.05, 0), (0.05, 0.05), (0.03, 0.05), (0.03, 0.1), (0, 0.1)]
    for q in (can, can[::-1]):
        sharp, soft = turned(q, 0), turned(q)
        assert 0.998 < volume(soft) / volume(sharp) < 1 and soft.triangles > sharp.triangles     # three corners broken; the inner one would add
        sound(soft)
        assert not open_borders(soft)
    P = np.concatenate([n.P for n in turned(can).nets])
    at = lambda r, z: np.hypot(np.hypot(P[:, 0], P[:, 1]) - r, P[:, 2] - z).min()  # noqa: E731
    assert at(0.03, 0.05) < 1e-6 < 1e-4 < at(0.05, 0.05)
    skin = turned([(0.05, 0), (0.05, 0.05), (0.06, 0.05), (0.06, 0.1)])                          # drawn upwards: it looks outwards, and only (0.06, 0.05) sticks out
    P = np.concatenate([n.P for n in skin.nets])
    assert at(0.05, 0.05) < 1e-6 < 1e-4 < at(0.06, 0.05)


def test_a_place_beside_the_kept_pieces_of_a_large_face_still_gets_an_answer():
    from patina.shape.fuse import Field

    b = box(1, 1, 1, 0).move(z=-0.5).one().nets[0]
    near = np.array([[0.5, 0.5, 0.5]])
    f = Field(b.P, b.T, near, 0.03, 0.01)                 # keeps only what lies round one corner of the cube
    P = np.random.default_rng(1).uniform(-0.7, 0.7, (400, 3))
    d, away, *_ = f.ask(P)
    assert np.isfinite(d).all() and np.allclose(np.linalg.norm(away, axis=1), 1)
    close = near + np.random.default_rng(2).uniform(-0.01, 0.01, (200, 3))
    q = np.abs(close) - 0.5
    real = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0)
    assert np.allclose(f.ask(close)[0], real, atol=1e-9)


def test_a_boss_makes_a_flat_seat_on_a_round_body():
    from patina.shape import bolt, boss, land
    from patina.shape.check import through

    pipe = turned([(0, 0), (.03, 0), (.03, .3), (0, .3)], round=0)
    spots = [land(pipe, (0, -1, z)) for z in (.08, .2)]
    body, tops = boss(pipe, spots, circle(.009), .002)
    sound(body)
    assert len(tops) == 2 and np.allclose(tops[0].at, (0, -.032, .08), atol=2e-4) and volume(body) > volume(pipe)
    P = np.concatenate([n.P for n in body.nets])
    flat = np.abs(P[:, 1] + tops[0].at[1] * -1) < 1e-6
    assert flat.sum() > 20                                # its top is one plane
    screws = [bolt(.012).on(t) for t in tops]
    assert not through([("body", body), ("screws", screws[0] + screws[1])])
    q = np.concatenate([n.P for n in screws[0].nets])
    q = q[np.abs(q[:, 1] - tops[0].at[1]) < 1e-6]
    assert np.hypot(q[:, 0], q[:, 2] - .08).max() < .009 - .0004                                     # all of its underside lies on the pad
    one, top = boss(pipe, spots[0], circle(.009))
    assert top.at[1] < -.0329
    with pytest.raises(ShapeError, match="hangs over the edge"):
        boss(pipe, land(pipe, (0, -1, .297)), circle(.009))


def test_edges_like_a_knife_and_corners_in_the_outline_are_named():
    from patina.shape.check import edges

    said = lambda *p: [(f.kind, f.what) for f in edges([(f"p{i}", x) for i, x in enumerate(p)])]  # noqa: E731
    assert not said(box(.2, .1, .05, .003)), "rounded"
    got = said(box(.2, .1, .05, 0))
    assert [k for k, _ in got] == ["sharp"] and "all of them" in got[0][1]
    assert not said(box(.2, .1, .001, 0)), "the edge of a thin sheet is as it is"
    sharp = box(.2, .1, .05, 0)
    assert not edges([("glass", sharp.of("glass"))], clear={"glass"})
    pole = lambda n: turned([(0, 0), (.05, 0), (.05, .3), (0, .3)], round=.004, n=n)  # noqa: E731
    assert [k for k, _ in said(pole(12))] == ["coarse"] and not said(pole(32))
    assert "same rounding" in said(*[box(.2, .1, .05, .003).move(.3 * i, 0, 0) for i in range(6)])[0][1]
    assert not said(*[box(.2, .1, .05, r).move(.3 * i, 0, 0) for i, r in enumerate((.001, .002, .003, .005, .008, .012))])


@pytest.mark.parametrize("gap", [.001, .002, .003])
def test_a_rounding_beside_a_narrow_gap_ends_and_is_not_inside_out(gap):
    """At 3 mm the ball came from a side branch into a round and rolled on there until the memory was full; at 2 mm its skin folded over itself."""
    p = fuse(slab(), post(.03, .08).move(0, 0, .04), box(.05, .05, .07, .006).move(.055 + gap, 0, .04), round=.004)
    sound(p)
    assert p.triangles < 8000
    n = p.nets[0]                                        # seen from outside, no skin shows its back: every triangle lies the way its corners look
    f = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
    size = np.linalg.norm(f, axis=1) / 2
    assert size[(f * n.N[n.T].sum(1)).sum(1) < 0].sum() < 4e-6


def test_a_weld_lies_along_the_whole_joint_and_is_as_broad_as_asked():
    detail(.0002)
    base, wall = box(.12, .08, .01, .001).of("paint"), box(.008, .05, .05, .001).of("paint")
    plain, p = fuse(base, wall.move(z=.005)), weld(base, wall.move(z=.005), wide=.006, stuff="steel")
    sound(p)
    assert volume(p) > volume(plain)
    n = next(n for n in p.nets if n.stuff == "steel")
    assert len({n.stuff for n in p.nets}) == 2
    leg = .006 / 2 ** .5                                 # it reaches as far up the wall as out over the base, on all four sides
    lo, hi = n.P.min(0), n.P.max(0)
    assert np.allclose(hi[:2], [.004 + leg, .025 + leg], atol=.0008) and np.allclose(lo[:2], -hi[:2], atol=.0008) and abs(hi[2] - .01 - leg) < .0008
    out = n.P[(np.abs(n.P[:, 1]) < .02) & (n.P[:, 0] > 0)]
    out = np.abs((out[:, 0] - .004) + (out[:, 2] - .01)) / 2 ** .5 - leg / 2 ** .5
    assert .0005 < out.max() < .0025                     # an arch that stands out over the straight line between the walls
    with pytest.raises(ShapeError, match="weld: wide"):
        weld(base, wall.move(z=.005), wide=0)


def test_the_flat_end_of_a_rounded_joint_is_shaded_flat():
    p = fuse(box(.1, .05, .01, 0), box(.1, .008, .04, 0).move(z=.005), round=.005)
    for n in p.nets:
        f = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
        end = (np.abs(f[:, 0]) > .99 * np.linalg.norm(f, axis=1)) & (np.linalg.norm(f, axis=1) > 1e-9)
        assert (np.abs(n.N[n.T[end]][:, :, 0]) > .99).all()


def test_a_weld_leaves_a_gap_open():
    pipe = lambda r, h: turned([(0, 0), (r, 0), (r, h), (0, h)], round=.0006)  # noqa: E731
    p = weld(box(.12, .08, .02, .003), pipe(.025, .08).move(-.02, 0, .01), pipe(.012, .05).move(.0195, 0, .01), wide=.006)
    sound(p)
    P = np.concatenate([n.P for n in p.nets])
    between = P[(P[:, 0] > .0053) & (P[:, 0] < .0072) & (np.abs(P[:, 1]) < .004)]
    assert between[:, 2].max() < .032                    # 2.5 mm wide: the bead of the foot, nothing climbs up the pipes


def test_a_fillet_does_not_run_on_into_the_air():
    """A web ends a millimetre before the two cylinders it stands between, less than the radius: the ball comes to a corner behind which all walls bend away. The fillet stood 3.5 mm out as splinters."""
    detail(0.0001)
    big = turned([(0, 0), (.013, 0), (.013, .028), (0, .028)], round=.001).turn(90, "x").move(y=-.318)
    top = turned([(0, 0), (.007, 0), (.007, .028), (0, .028)], round=.0008).turn(90, "x").move(0, -.316, .019)
    web = box(.012, .026, .019, round=.001).move(0, -.332, 0)
    got, of = fuse(big, top, web, round=.003), (big, top, web)
    assert (got.lo > np.min([x.lo for x in of], 0) - 1e-5).all() and (got.hi < np.max([x.hi for x in of], 0) + 1e-5).all()
