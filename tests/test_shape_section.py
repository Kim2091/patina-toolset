"""A model cut open (patina/shape/section.py)."""

import numpy as np
import pytest

from patina.shape import box, carve, plate, rect, turned, ShapeError
from patina.shape.section import asked, cut_open


def area(part, stuff):
    X = np.concatenate([n.P[n.T] for n in part.nets if n.stuff == stuff] or [np.zeros((0, 3, 3))])
    return np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]).sum(0) / 2


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_a_hollow_box_shows_its_walls_and_the_far_half_stays(axis):
    b = carve(box(0.1, 0.1, 0.1, 0).move(z=-0.05), box(0.08, 0.08, 0.08, 0).move(z=-0.04))
    (_, p), = cut_open([("b", b)], axis, 0.0)[0]
    a = area(p, "cut_0")
    sign = 1 if axis == 1 else -1
    assert a[axis] == pytest.approx(-sign * (0.1**2 - 0.08**2), rel=1e-3)                          # it looks at the one who looks in
    rest = np.concatenate([n.P[n.T] for n in p.nets if n.stuff == "cut_rest"])[..., axis] * sign
    assert rest.min() > -1e-9 and rest.max() == pytest.approx(0.05)


def test_two_parts_in_the_same_place_are_named_and_touching_ones_are_not():
    a = box(0.1, 0.1, 0.1, 0)
    assert cut_open([("a", a), ("b", a.move(x=0.08))], 1, 0.0)[1] == ["a and b"]
    parts, both = cut_open([("a", a), ("b", a.move(x=0.1))], 1, 0.0)
    assert not both and [k for k, _ in parts] == ["a", "b"]


def test_a_skin_without_thickness_is_a_line_not_a_face():
    (_, p), = cut_open([("s", turned([(0.05, 0), (0.05, 0.1)]))], 1, 0.0)[0]
    assert {n.stuff for n in p.nets} == {"cut_rest", "cut_skin"} and 0 < np.abs(area(p, "cut_skin")).max() < 2e-4


def test_where_to_cut():
    lo, hi = np.zeros(3), np.array([1.0, 2.0, 4.0])
    assert asked("z", lo, hi) == (2, 2.0) and asked("x=0.25", lo, hi) == (0, 0.25)
    for bad in ("q=1", "x=5", "0.1"):
        with pytest.raises(ShapeError):
            asked(bad, lo, hi)


def test_a_cut_beside_a_part_leaves_it_whole_or_takes_it_away():
    near, far = plate(rect(0.1, 0.1), 0.01).move(z=0.5), plate(rect(0.1, 0.1), 0.01)
    parts, _ = cut_open([("near", near), ("far", far)], 2, 0.25)
    assert [k for k, _ in parts] == ["far"] and parts[0][1].triangles == far.triangles
