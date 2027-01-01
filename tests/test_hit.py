"""A plate that was hit: dented, torn open, still one closed body that nowhere runs through itself."""
import numpy as np
import pytest

from patina.shape import hit, plate, rect, rounded, ShapeError
from patina.shape.cross import closed, crossings


def armour(thick):
    return plate(rounded(rect(1.1, 1.1), 0.1), thick, 0.004, back="round").turn(90, "x").of("paint")


def faces(p):
    return np.concatenate([n.P[n.T] for n in p.nets])


def test_a_dent_goes_as_deep_as_it_says_and_leaves_the_rest():
    p = armour(0.05)
    f = float(p.lo[1])
    d = faces(hit(p, (0, f, 0), (0, 1, 0), 0.4, 0.1)).reshape(-1, 3)
    r = np.hypot(d[:, 0], d[:, 2])
    assert d[r < 0.02, 1].min() == pytest.approx(f + 0.1, abs=0.004) and d[r > 0.41, 1].min() == pytest.approx(f, abs=1e-4)


@pytest.mark.parametrize("thick, hole", [(0.07, 0.2), (0.02, 0.3)])
@pytest.mark.parametrize("seed", [3, 8, 11])
def test_a_hole_is_open_closed_all_round_and_does_not_run_through_itself(thick, hole, seed):
    p = armour(thick)
    h = hit(p, (0, float(p.lo[1]), 0.05), (0.5, 1, -0.2), 0.45, 0.07, hole=hole, stuff="torn", seed=seed)
    X = faces(h)
    assert closed(X.reshape(-1, 3), np.arange(3 * len(X)).reshape(-1, 3), np.zeros(len(X), int)).all()
    assert {n.stuff for n in h.nets} == {"paint", "torn"} and X[..., 1].max() > p.hi[1] + 0.3 * hole          # the tongues stand out behind
    mid = X.mean(1)
    assert not len(crossings(X, ((np.arctan2(mid[:, 2] - 0.05, mid[:, 0]) + np.pi) // (np.pi / 12)).astype(int)))


def test_what_cannot_be_is_said():
    p = armour(0.05)
    with pytest.raises(ShapeError, match="looks away"):
        hit(p, (0, float(p.lo[1]), 0), (0, -1, 0), 0.4, 0.1)
    with pytest.raises(ShapeError, match="three tongues"):
        hit(p, (0, float(p.lo[1]), 0), (0, 1, 0), 0.4, 0.1, hole=0.2, tongues=2)
