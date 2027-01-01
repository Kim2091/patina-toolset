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


def test_a_hose_keeps_its_length():
    J = leg(False)
    long = J.hose("pipe_l", ("thigh_l", (-0.3, 0.4, -0.5), (0, 1, 0)), ("shin_l", (-0.3, 0.3, -0.6), (0, 1, 0)))
    J.hose("feed_l", ("pelvis", (0.2, 0.3, 0.2), (0, 1, 0)), ("thigh_l", (-0.2, 0.3, -0.4), (0, 1, 0)))
    J.mirror()
    for a in (12, 40, 74):
        q = {"shin_l": a, "shin_r": a, "thigh_l": -a / 2, "thigh_r": -a / 2}
        F = J.frames(q)
        M, line = F["pipe_l"]
        assert np.linalg.norm(np.diff(line, axis=0), axis=1).sum() == pytest.approx(long, rel=2e-3)
        assert np.allclose(at(M, line[0]), at(F["thigh_l"], (-0.3, 0.4, -0.5))) and np.allclose(at(M, line[-1]), at(F["shin_l"], (-0.3, 0.3, -0.6)))
        assert line[1, 1] - line[0, 1] > 3 * abs(line[1, 2] - line[0, 2])                 # it leaves its fitting straight
        for k in ("pipe", "feed"):
            assert np.allclose(at(*F[f"{k}_l"]) * (-1, 1, 1), at(*F[f"{k}_r"]), atol=1e-6)
    assert J.check(lambda t: {"shin_l": 12 + t}, range(60)) == {} and J.link("pipe_r") == "pipe_r"
    J.hose("short", ("thigh_l", (0, 0.4, -0.5), (0, 1, 0)), ("shin_l", (0, 0.3, -0.6), (0, 1, 0)), length=1.5)
    assert "short" in J.check(lambda t: {"shin_l": 12}, [0])


def test_a_gear_follows():
    J = Joints()
    J.joint("torso", axis="z", range=(-60, 60))
    J.joint("pinion", "torso", at=(0.5, 0, 0), axis="z", follows=("torso", -5))
    assert np.allclose(J.frames({"torso": 10})["pinion"], turn(10, "z") @ shift(x=0.5) @ turn(-50, "z")) and J.range["pinion"] == (-300, 300)


def test_a_hose_moves_with_the_machine():
    from patina.shape import tube
    from patina.shape.model import Model
    from patina.shape.motion import Rig

    J = leg(False)
    J.hose("pipe_l", ("thigh_l", (-0.3, 0.4, -0.5), (0, 1, 0)), ("shin_l", (-0.3, 0.3, -0.6), (0, 1, 0)))
    J.mirror()
    m, rest = Model(), {"shin_l": 50, "shin_r": 50}
    for s in "lr":
        M, line = J.frames(rest)[f"pipe_{s}"]
        m.add(f"pipe_{s}", tube(line, 0.03).put(M))
    rig = Rig(m, lambda t: {"shin_l": 50 - 30 * t, "shin_r": 50 - 30 * t, "root": turn(90 * t, "z")}, joints=J)
    for t in (0, 1):
        q = rig.model(t).meshes[0]
        line = np.concatenate([np.stack([np.interp(np.linspace(0, 47, 4000), np.arange(48), at(M, l)[:, i]) for i in range(3)], 1) for M, l in (J.frames({"shin_l": 50 - 30 * t, "shin_r": 50 - 30 * t, "root": turn(90 * t, "z")})[f"pipe_{s}"] for s in "lr")])
        away = np.array([np.linalg.norm(line - p, axis=1).min() for p in q.P[::7]])
        assert 0.02 < np.percentile(away, 5) and away.max() < 0.032                       # as thick as it was
        a, b, c = (q.P[q.T[:, i]].astype(float) for i in range(3))
        assert (np.einsum("ij,ij->i", np.cross(b - a, c - a), q.N[q.T[:, 0]]) > 0).mean() > 0.99                   # both sides look outwards


def test_a_hose_ends_on_a_cylinder():
    J = leg(False)
    J.hose("oil_l", ("thigh_l", (0.2, 0.4, -0.7), (0, 1, 0)), ("lift_barrel_l", (0.12, 0, 0.2), (1, 0, 0)))
    J.mirror()
    F = J.frames({"shin_l": 60, "shin_r": 60})
    for s in "lr":
        M, line = F[f"oil_{s}"]
        assert np.allclose(at(M, line[-1]), at(F[f"lift_barrel_{s}"], (0.12, 0, 0.2)))
    assert np.allclose(at(*F["oil_l"]) * (-1, 1, 1), at(*F["oil_r"]), atol=1e-6)
    assert J.check(lambda t: {"shin_l": 12 + t}, range(60)) == {}
    with pytest.raises(ShapeError, match="no link is called"):
        J.hose("lost", ("thigh_l", (0, 0, 0), (0, 1, 0)), ("lift_piston_l", (0, 0, 0), (0, 1, 0)))


def test_a_hose_stays_straight_in_its_sleeves():
    J = Joints()
    J.joint("base")
    J.joint("arm", "base", (0, 0, 1), range=(-40, 40))
    long = J.hose("line", ("base", (0, 0.2, 0), (0, 1, 0)), ("arm", (0, 0.2, 0.5), (0, 1, 0)), sleeve=0.1)
    for v in (-40, 0, 40):
        M, line = J.frames({"arm": v})["line"]
        assert np.allclose(line[0], (0, 0.2, 0)) and np.allclose(line[1], (0, 0.3, 0))
        assert np.linalg.norm(np.diff(line, axis=0), axis=1).sum() == pytest.approx(long, abs=1e-3)
    assert not J.check(lambda t: {"arm": t}, np.linspace(-40, 40, 9))


def test_a_pose_in_the_mirror():
    J = Joints()
    J.joint("hull")
    J.joint("head", "hull", axis="z", range=(-50, 50))
    J.joint("leg_l", "hull", (0.5, 0, 0), range=(-50, 50))
    J.mirror()
    q = {"head": 20, "leg_l": 30, "leg_r": -10, "hull": 0}
    assert J.mirrored(q) == {"head": -20, "leg_r": 30, "leg_l": -10, "hull": 0}
    a, b, S = J.frames(q), J.frames(J.mirrored(q)), np.diag([-1.0, 1, 1, 1])
    assert np.allclose(S @ a["leg_l"], b["leg_r"]) and np.allclose(S @ a["head"] @ S, b["head"])
