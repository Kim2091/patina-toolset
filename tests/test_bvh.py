"""patina.mesh.bvh: the tree finds what a look at every triangle finds, also after things have moved."""

import numpy as np
import pytest

from patina.mesh.bvh import LEAF, Tree, triangles
from patina.mesh.rays import Scene


def soup(n=3000, seed=1, size=0.15):
    g = np.random.default_rng(seed)
    return g.uniform(-1, 1, (n, 1, 3)) * (3, 1, 1) + g.normal(0, size, (n, 3, 3))


def nearest(C, o, d):
    """Every ray against every triangle."""
    e1, e2 = C[:, 1] - C[:, 0], C[:, 2] - C[:, 0]
    q = np.cross(d[:, None], e2[None])
    det = (e1 * q).sum(2)
    s = o[:, None] - C[None, :, 0]
    u, r = (s * q).sum(2) / det, np.cross(s, e1[None])
    v, t = (d[:, None] * r).sum(2) / det, (e2 * r).sum(2) / det
    t = np.where((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0), t, np.inf)
    return t.min(1), t.argmin(1)


def boxes_of(tree):
    """The lowest and highest corner of each child as the shader reads them."""
    N = tree.nodes
    p = N[:, :3].copy().view(np.float32).astype(np.float64)
    step = np.exp2(np.stack([N[:, 3] >> k & 255 for k in (0, 8, 16)], 1).astype(np.int64) - 127.0)
    b = N[:, 8:20].copy().view(np.uint8).reshape(-1, 2, 3, 8).transpose(1, 0, 3, 2)
    return p[:, None] + b[0] * step[:, None], p[:, None] + b[1] * step[:, None]


def holds(tree, C):
    lo, hi = boxes_of(tree)
    leaf, c = tree.leaf_of, C[tree.order]
    return (lo.reshape(-1, 3)[leaf] <= c.min(1)).all() and (hi.reshape(-1, 3)[leaf] >= c.max(1)).all()


@pytest.mark.parametrize("n", [1, 2, 3, 4, 9, 500, 3000])
def test_every_triangle_is_in_the_tree_once_and_in_its_box(n):
    C = soup(n)
    t = Tree(C.min(1), C.max(1))
    assert np.array_equal(np.sort(t.order), np.arange(n)) and t.num.max() <= LEAF and t.num.sum() == n
    assert holds(t, C)
    assert triangles(C[t.order]).shape == (n, 3, 4)


def test_triangles_in_one_place_are_cut_by_number():
    C = np.repeat(soup(1), 100, 0)
    t = Tree(C.min(1), C.max(1))
    assert np.array_equal(np.sort(t.order), np.arange(100)) and len(t.level) < 8


def test_fit_changes_only_what_moved():
    C = soup()
    t, moved = Tree(C.min(1), C.max(1)), np.arange(40)
    C[:40] += 0.3
    was = t.nodes.copy()
    new = t.fit(C.min(1), C.max(1), moved)
    assert 0 < len(new) < len(was) / 2 and holds(t, C)
    assert np.array_equal(np.flatnonzero((was != t.nodes).any(1)), np.intersect1d(new, np.flatnonzero((was != t.nodes).any(1))))
    assert len(t.fit(C.min(1), C.max(1), np.arange(0))) == 0


@pytest.mark.parametrize("moved", [False, True])
def test_hits_are_those_of_a_look_at_every_triangle(moved):
    C, g = soup(), np.random.default_rng(3)
    own = np.arange(len(C)) < 300
    s = Scene.of([(C.reshape(-1, 3), np.arange(3 * len(C)).reshape(-1, 3))], apart=np.where(own, 50.0, 0.0) if moved else None)
    if moved:
        C[own] += (0.5, 0.2, 1.0)
        s.move(C[own], np.flatnonzero(own))
    o, d = g.uniform(-3, 3, (400, 3)), g.normal(0, 1, (400, 3))
    d[:30, 0] = 0                                        # along the sides of the boxes too
    d[:20, 1] = 0
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    want, which = nearest(C, o, d)
    t, tri, _ = s.hits(o, d, 100.0)
    s.close()
    met = np.isfinite(want)
    assert 50 < met.sum() < 400 and np.array_equal(t >= 0, met)
    assert np.allclose(t[met], want[met], atol=1e-4) and (tri[met] == which[met]).mean() > 0.99 and (tri[~met] == -1).all()
