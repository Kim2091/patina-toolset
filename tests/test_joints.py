"""Joints as a list: matrices, the mirrored side, cylinders, and the angles that put a foot in its place."""
import numpy as np
import pytest

from patina.shape.joints import Joints, ram
from patina.shape.motion import at, shift, turn
from patina.shape.net import ShapeError


def leg(mirror=True):
    """Steering, roll, hip, knee, ankle, tilt: six joints for the six freedoms of a foot."""
    J = Joints()
    J.joint("pelvis")
    J.joint("yoke_l", "pelvis", at=(0.7, 0, 0), axis="z", range=(-15, 15))
    J.joint("carrier_l", "yoke_l", axis="-y", range=(-16, 14))
    J.joint("thigh_l", "carrier_l", at=(0.7, 0, 0), range=(-55, 10))
    J.joint("shin_l", "thigh_l", at=(0, 0, -1.85), range=(12, 74), parts=("knee_guard_l",))
    J.joint("ankle_l", "shin_l", at=(0, 0, -2.0), range=(-36, 24))
    J.joint("foot_l", "ankle_l", axis="y", range=(-16, 16))
    J.cylinder("lift_l", ("thigh_l", (0, 0.6, -0.05)), ("shin_l", (0, 0.46, -0.52)), room=0.5)
    if mirror:
        J.mirror()
    return J


def test_links_follow_each_other():
    J = Joints()
    J.joint("base", at=(0, 0, 1))
    J.joint("boom", "base", range=(-10, 90))
    J.joint("slide", "boom", at=(0, 0, 2), axis="-z", range=(0, 1), slide=True)
    M = J.frames({"boom": 90, "slide": 0.5})
    assert np.allclose(M["slide"], shift(z=1) @ turn(90) @ shift(z=2) @ shift(z=-0.5))
    assert np.allclose(J.frames({"root": shift(x=3)})["boom"][:3, 3], (3, 0, 1))


def test_the_other_side_is_a_mirror():
    J = leg()
    a = {"yoke": 9, "carrier": 5, "thigh": -30, "shin": 50, "ankle": -10, "foot": 4}
    M = J.frames({f"{k}_{s}": v for k, v in a.items() for s in "lr"})
    for k in ("foot", "lift_barrel", "lift_rod"):
        p = np.array([(0.1, 0.2, 0.3), (0, 0, 0)])
        assert np.allclose(at(M[f"{k}_l"], p) * (-1, 1, 1), at(M[f"{k}_r"], p))


@pytest.mark.parametrize("side", ["l", "r"])
def test_a_foot_is_put_in_its_place(side):
    J, rng = leg(), np.random.default_rng(3)
    for _ in range(25):
        goal = J.frames({k: rng.uniform(*J.range[k]) for k in J.all})[f"foot_{side}"]
        q = J.reach(f"foot_{side}", goal)
        assert np.abs(J.frames(q)[f"foot_{side}"] - goal).max() < 1e-4
        assert all(J.range[k][0] <= v <= J.range[k][1] for k, v in q.items())


def test_only_the_place_and_out_of_reach():
    J = leg()
    q = J.reach("foot_l", (1.5, 0.1, -3.5), {"yoke_l": 0, "ankle_l": 0, "foot_l": 0})
    assert np.allclose(J.frames(q)["foot_l"][:3, 3], (1.5, 0.1, -3.5), atol=1e-4)
    with pytest.raises(ShapeError, match="misses its place by"):
        J.reach("foot_l", (1.5, 0.1, -5.0))


def test_a_cylinder_gets_its_size_from_the_ranges():
    J = leg()
    c = J.cylinders["lift_l"]
    v = [J.values({"shin_l": a})["lift_l"] for a in np.linspace(12, 74, 30)]
    assert min(v) >= 0 and max(v) <= 1 and max(v) - min(v) > 0.9 and c.lever > 0.4 and J.cylinders["lift_r"].stroke == c.stroke
    with pytest.raises(ShapeError, match="crosses the axis"):
        J.cylinder("bad", ("thigh_l", (0, -0.1, -0.5)), ("shin_l", (0, -0.1, -0.6)), room=0.1)
    with pytest.raises(ShapeError, match="move the eyes"):
        J.cylinder("bad", ("thigh_l", (0, 0.6, -1.5)), ("shin_l", (0, 0.46, -0.52)), room=0.5)


def test_a_ram_slides_without_a_collision():
    from patina.shape.model import Model
    from patina.shape.motion import Rig

    barrel, rod = ram(0.03, 0.60, 0.25)
    assert barrel.hi[2] < 0.60 < 0.60 + rod.hi[2] and rod.lo[2] + 0.60 > 0.03             # both eyes free, the piston above the bottom
    m = Model()
    m.add("lift_barrel", barrel)
    m.add("lift_rod", rod.move(0, 0, 0.60))
    m.goes_into("lift")
    rig = Rig(m, lambda t: {"b": np.eye(4), "r": shift(z=0.60 + 0.25 * t)}, lambda name, stuff: "b" if "barrel" in name else "r")
    assert rig.sweep([0, 0.5, 1]) == []
    with pytest.raises(ShapeError, match="does not fit"):
        ram(0.03, 0.40, 0.25)


def test_parts_find_their_links():
    J = leg()
    for part, link in (("thigh_l", "thigh_l"), ("thigh_plate_r", "thigh_r"), ("knee_guard_l", "shin_l"), ("knee_guard_bolts_r", "shin_r"), ("snow_foot_l", "foot_l"), ("lift_rod_r", "lift_rod_r"), ("pelvis_bolts", "pelvis")):
        assert J.link(part) == link
    with pytest.raises(ShapeError, match="turret"):
        J.link("turret")


def test_what_leaves_its_range_is_named():
    J = leg()
    assert J.check(lambda t: {"thigh_l": -10 * t}, [0, 1, 2]) == {}
    bad = J.check(lambda t: {"shin_r": 12 + 40 * t}, [0, 1, 2])
    assert bad["shin_r"][2:] == (1, 2) and "lift_r" in bad


def test_mistakes_are_named():
    J = leg(False)
    with pytest.raises(ShapeError, match="comes later"):
        J.joint("arm", "shoulder")
    with pytest.raises(ShapeError, match="two called"):
        J.joint("pelvis")
    with pytest.raises(ShapeError, match="no joint called knee"):
        J.frames({"knee": 3})


def test_a_walk_keeps_its_feet_on_the_ground():
    from patina.shape.gait import Walk

    J = leg()
    W = Walk(J, "foot_l", (1.5, -0.24, 1.05), (0.88, -1.05), (-0.92, -1.05), 4.54, [(0.9, 0), (1.5, 0), (1.5, 15), (1.5, 15), (1.5, 0), (0.9, 0)])
    times = np.arange(0, W.end, 0.05)
    F = [J.frames(W.pose(t)) for t in times]
    sole = np.array([(0, 0.88, -1.05), (0, -0.92, -1.05)])                                # heel and toe
    for s in "lr":
        p = np.array([at(f[f"foot_{s}"], sole) for f in F])
        assert p[..., 2].min() > -2e-3                                                    # never below the ground
        still = np.linalg.norm(np.diff(p, axis=0), axis=2).min(1) < 1e-3                  # one of its edges stands still
        low = np.maximum(p[1:, :, 2].min(1), p[:-1, :, 2].min(1)) < 1e-3
        assert (still | ~low).mean() > 0.97
    a, b = F[0]["foot_l"], F[-1]["foot_l"]
    assert b[1, 3] < a[1, 3] - 5 and W.turned[-1] == pytest.approx(30, abs=0.1)            # it got somewhere, and turned to its left
    assert np.allclose(J.frames(W.pose(W.end + 5))["foot_l"], b, atol=1e-3)               # and stands there
    with pytest.raises(ShapeError, match="another height of the body"):
        Walk(J, "foot_l", (1.5, -0.24, 1.05), (0.88, -1.05), (-0.92, -1.05), 4.54, [(6, 0)]).pose(1.5)


def test_recoil_is_quick_out_and_slow_home():
    from patina.shape.gait import recoil

    f = recoil([1.0, 2.0], back=0.3)
    assert f(0.9) == 0 and f(1.05) == pytest.approx(0.3) and 0 < f(1.5) < 0.1 and f(2.05) == pytest.approx(0.3)
