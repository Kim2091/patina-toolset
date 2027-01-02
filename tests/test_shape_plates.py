"""Plates on a body with flat sides (patina/shape/extras/plates.py), and how the extras are found."""

import numpy as np
import pytest

from patina.shape import ShapeError, area2, circle, detail, rect
from patina.shape.check import findings
from patina.shape.extras.plates import Planes, armour, clad, cutcorners, folded, rib, shrink


def body(k=1.0, **more):
    sides = {"top": ((0, 0, 1), (0, 0, 1.3)), "front": ((0, -1, 0.35), (0, -1, 0.6)), "side": ((1, 0, 0.15), (0.8, 0, 0.5)), "corner": ((1, -1, 0.2), (0.6, -0.8, 0.5)), "back": ((0, 1, 0), (0, 0.9, 0)),
             "low": ((0, 0, -1), (0, 0, 0))} | more
    return Planes({n: (d, np.multiply(p, k)) for n, (d, p) in sides.items()}, mirror=True)


def borders(p):
    """Edges that have a face on one side only."""
    q = p.one()
    _, w = np.unique(np.round(np.concatenate([n.P for n in q.nets]) / 2e-6), axis=0, return_inverse=True)
    i, T = 0, []
    for n in q.nets:
        T.append(w.ravel()[n.T + i])
        i += len(n.P)
    T = np.concatenate(T)
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    return int((np.unique(e, axis=0, return_counts=True)[1] == 1).sum())


def test_sides_have_partners_and_fit_the_solid():
    B = body()
    assert set(B.sides) == {"top", "front", "side", "side_r", "corner", "corner_r", "back", "low"}
    P, L = B.body(round=0.0).one().nets[0].P, [B.poly(k) for k in B.sides]
    assert np.allclose(np.ptp(np.concatenate(L), axis=0), np.ptp(P, axis=0), atol=1e-6)
    g, F = B.on("side"), B.flat("side")
    assert np.allclose(g.at + F[:, :1] * g.x + F[:, 1:] * g.y, B.poly("side")) and area2(F) > 0


@pytest.mark.parametrize("k", [1.0, 0.05])
def test_plates_stand_off_and_do_not_touch_each_other(k):
    detail(0.0003 * k)
    try:
        B, size = body(k), dict(stand=.05 * k, thick=.05 * k, gap=.03 * k, corner=.1 * k, edge=.012 * k, bolt=.055 * k)
        parts = [("body", B.body(round=0.03 * k)), ("nose", folded(B, ["front", "corner", "corner_r"], ribs=(0.9 * k,), **size))] + [(n, clad(B, n, **size)) for n in ("side", "side_r", "back", "top")]
        assert not [f for f in findings(parts) if f.kind in ("twice", "turned")]
        for _, p in parts[1:]:                           # every place of a plate stands clear of the body, and no further out than its bosses
            P = np.concatenate([q.P for q in p.nets if q.stuff == "paint"])
            off = np.max([P @ n - d for n, d in B.sides.values()], axis=0) / k
            assert 0.049 < off.min() and off.max() < 0.11
    finally:
        detail()


def test_a_folded_plate_is_closed():
    assert borders(folded(body(), ["front", "corner", "corner_r"], weld=0)) == 0
    assert borders(armour(rect(1, 0.6), bolts=None, stand=0.05)) == 0


def test_rib_trim_and_back():
    B = body()
    r = rib(B, 0.5, hole=circle(0.2))
    assert abs(r.size[2] - 0.035) < 1e-9 and abs((r.lo[2] + r.hi[2]) / 2 - 0.5) < 1e-9
    cut = folded(B, ["front"], trim=[((1, 0, 0), (0, 0, 0))], back="behind")
    assert cut.hi[0] < 1e-6 and "behind" in {n.stuff for n in cut.nets}
    assert folded(B, ["front"], trim=[((0, 0, 1), (0, 0, -1))]).triangles == 0           # all of it cut away


def test_outlines():
    assert np.allclose(np.ptp(shrink(rect(1, 0.6), 0.1), axis=0), (0.8, 0.4)) and not len(shrink(rect(1, 0.6), 0.4))
    assert len(cutcorners(rect(1, 0.6), 0.1)) == 8 and len(cutcorners(rect(1, 0.6), 0.1, only=(0,))) == 5


def test_what_is_wrong_is_said():
    B = body()
    with pytest.raises(ShapeError, match="no side 'left'.*top, front"):
        clad(B, "left")
    with pytest.raises(ShapeError, match="no side 'left'"):
        folded(B, ["left"])
    with pytest.raises(ShapeError, match="nothing ends the side 'a'"):
        Planes({"a": ((0, 0, 1), (0, 0, 1))}).poly("a")
    with pytest.raises(ShapeError, match="bolts='all'"):
        armour(rect(1, 1), bolts="all")
    with pytest.raises(ShapeError, match="nothing of the body"):
        rib(B, 3.0)


def test_extras_are_listed_shown_and_kept_out_of_the_main_set(capsys):
    import patina.shape as S
    from patina.cli import main
    from patina.shape.cli import catalogue
    from patina.shape.extras import extras

    usual = {x[0] for l in catalogue().values() for x in l} | set(S.__all__)
    for n, m in extras().items():
        assert not set(m.__all__) & usual and m.__doc__.strip() and all(getattr(m, k).__doc__ for k in m.__all__)
        for what in ([], [n], [m.__all__[0]]):
            assert main(["shape", *what]) == 0
            assert f"from patina.shape.extras.{n} import *" in capsys.readouterr().out
