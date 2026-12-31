"""Shapes that move: the example keeps its limits, a collision and a broken limit are found."""
import runpy
from pathlib import Path

import numpy as np
import pytest

from patina.shape import Model, box
from patina.shape.motion import Rig, ease, limits, shift, turn
from patina.shape.net import ShapeError
from patina.shape.run import load

ARM = Path(__file__).resolve().parents[1] / "examples" / "shapes" / "moving_arm.py"


def test_ease_rests_at_its_keys():
    assert ease(-1, (0, 2), (1, 5)) == 2 and ease(3, (0, 2), (1, 5), (2, 4)) == pytest.approx(4)
    assert abs(ease(1.001, (0, 2), (1, 5), (2, 4)) - 5) < 1e-6


def test_limits_name_the_worst_moment():
    r = limits(lambda t: {"knee": 10 * t, "rod": 0.5}, {"knee": (0, 25), "rod": (0, 1)}, [0, 1, 2, 3])
    assert r["knee"] == (0, 30, 1, 3) and r["rod"][2] == 0
    with pytest.raises(ShapeError, match="elbow"):
        limits(lambda t: {"elbow": 1}, {}, [0])


def test_the_arm_moves_without_a_collision():
    a = runpy.run_path(str(ARM), run_name="arm")
    rig = Rig(load(ARM), a["frames"], lambda name, stuff: None if name == "cylinder" else name, a["cylinder"])
    assert set(rig.links) == {"base", "boom", "stick"} and rig.sweep([0, 3]) == []
    at_rest, later = rig.model(0), rig.model(3)
    assert at_rest.triangles > 5000 and later.hi[2] < at_rest.hi[2] - 0.3                # the arm has come down
    assert np.allclose(at_rest.lo[2], later.lo[2], atol=1e-6)                            # its foot has not


def test_a_collision_is_found_where_it_is():
    m = Model()
    m.stuff("paint", colour="#888888")
    m.add("wall", box(0.1, 1, 1), "paint")
    m.add("bar", box(0.6, 0.1, 0.1).move(0.5, 0, 0.5), "paint")
    rig = Rig(m, lambda t: {"wall": np.eye(4), "bar": shift(x=-t) @ turn(0)}, lambda name, stuff: name)
    (a, b, n, hits, t, lo, hi), = rig.sweep([0, 0.1, 0.3])
    assert {a, b} == {"wall", "bar"} and n == 1 and t == pytest.approx(0.3) and hits > 0
    with pytest.raises(ShapeError, match="door"):
        Rig(m, lambda t: {"wall": np.eye(4)}, lambda name, stuff: "door")
