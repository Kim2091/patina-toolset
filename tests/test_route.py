import numpy as np
import pytest

from patina.shape import box, Model
from patina.shape.joints import Joints
from patina.shape.motion import Rig
from patina.shape.net import ShapeError
from patina.shape.route import route


def _arm():
    """Two blocks with a knob between them, right where the hose wants to go."""
    J = Joints()
    J.joint("base")
    J.joint("arm", "base", (0, 0, 1), range=(-30, 30))
    J.hose("line", ("base", (0, 0.1, 0.6), (0, 1, 0)), ("arm", (0, 0.1, 0.4), (0, 1, 0)), sleeve=0.05)
    m = Model()
    m.add("base", lambda: box(0.2, 0.2, 0.7) + box(0.1, 0.34, 0.08).move(0, 0.1, 0.62))
    m.add("arm", lambda: box(0.2, 0.2, 0.5).move(0, 0, 1.2))
    return J, Rig(m, lambda t: {"arm": t}, joints=J)


def _air(J, rig, times):
    """The least distance of the hose's middle line from the knob, in front of its surface."""
    out = []
    for t in times:
        M, q = J.frames({"arm": t})["line"]
        d = np.maximum(np.abs(q[3:-3] - (0, 0.1, 0.66)) - (0.05, 0.17, 0.04), 0)
        out.append(np.linalg.norm(d, axis=1).min())
    return min(out)


def test_a_hose_finds_its_way_round():
    J, rig = _arm()
    times = np.linspace(-30, 30, 7)
    assert _air(J, rig, times) < 0.01                                                      # straight up it runs through the knob
    way = route(rig, {"line": 0.01}, times, gap=0.01, lean=60, tries=200)["line"]
    assert _air(J, rig, times) > 0.015 and way[3] > 0.005 and way[4] > 4
    assert J.hoses["line"].length + 0.1 == pytest.approx(way[2], abs=1e-3)
    assert not J.check(lambda t: {"arm": t}, times)


def test_two_hoses_that_cross_get_out_of_each_others_way():
    J = Joints()
    J.joint("base")
    J.joint("top", "base", (0, 0, 1), range=(-10, 10))
    for name, s in (("one", 1), ("two", -1)):
        J.hose(name, ("base", (0.3 * s, 0, 0), (0, 0, 1)), ("top", (-0.3 * s, 0, 0.2), (0, 0, -1)))
    m = Model()
    m.add("base", lambda: box(1, 0.1, 0.05).move(z=-0.3))
    m.add("top", lambda: box(1, 0.1, 0.05).move(z=1.5))
    times = np.linspace(-10, 10, 5)

    def near():
        fine = lambda q: np.stack([np.interp(np.linspace(0, 1, 800), np.linspace(0, 1, len(q)), c) for c in q.T], 1)  # noqa: E731
        return min(np.linalg.norm(fine(a[1])[:, None] - fine(b[1])[None], axis=2).min() for a, b in ((J.frames({"top": t})["one"], J.frames({"top": t})["two"]) for t in times))

    assert near() < 0.005
    way = route(Rig(m, lambda t: {"top": t}, joints=J), {"one": 0.02, "two": 0.02}, times, gap=0.015, tries=200)
    assert near() > 0.05 and way["two"][3] > 0.01


def test_it_says_what_it_needs():
    J, rig = _arm()
    with pytest.raises(ShapeError, match="no hose called"):
        route(rig, {"pipe": 0.01}, [0])
    rig.joints = None
    with pytest.raises(ShapeError, match="joints="):
        route(rig, {"line": 0.01}, [0])
