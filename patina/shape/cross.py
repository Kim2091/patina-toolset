"""Where the pieces of a shape run into each other: for the check that names it (check.py) and for the step that joins them (fuse.one_skin)."""

from __future__ import annotations

from itertools import chain

import numpy as np

from patina.core.lots import lots
from patina.shape import lines as L
from patina.shape.ground import _closest
from patina.shape.net import dot, unit, welded

DEEP = 1e-4                                              # metres: so far the ends of an edge have to stand from the face that it goes through
RIM = 2e-5


def pieces_of(P, T) -> np.ndarray:
    """A number for each triangle, the same for those that hang together."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    w = welded(P)
    t, n = w[T], int(w.max()) + 1
    a, b = np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]]
    lab = connected_components(coo_matrix((np.ones(len(a), bool), (a, b)), shape=(n, n)), directed=False)[1]
    return np.unique(lab[t[:, 0]], return_inverse=True)[1].ravel()


def closed(P, T, lab) -> np.ndarray:
    """Which pieces have no open border."""
    t = welded(P)[T]
    a, b, m = t.ravel().astype(np.int64), np.roll(t, -1, 1).ravel().astype(np.int64), int(t.max()) + 1
    u, i = np.unique(np.r_[a * m + b, b * m + a], return_inverse=True)
    lone = np.bincount(i[:len(a)], minlength=len(u)) != np.bincount(i[len(a):], minlength=len(u))
    out = np.ones(int(lab.max()) + 1, bool)
    out[np.repeat(lab, 3)[lone[i[:len(a)]]]] = False
    return out


def boxes(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The low and the high corner of each triangle's box, (3, n): a number at a time over many is far quicker than three at a time."""
    X = np.ascontiguousarray(X.transpose(2, 1, 0))
    return X.min(1), X.max(1)


def meet(lo, hi, low, high) -> np.ndarray:
    """Which boxes lo..hi meet low..high. All with x, y, z first; what comes after that is matched as numpy does it."""
    out = (lo[0] <= high[0]) & (hi[0] >= low[0])
    for k in (1, 2):
        out &= lo[k] <= high[k]
        out &= hi[k] >= low[k]
    return out


def crossings(X: np.ndarray, lab: np.ndarray, deep: float | None = None) -> np.ndarray:
    """(piece, piece, place, step) wherever an edge of one piece goes through a face of another, with both ends at least deep from it. step: along the edge to its end below that face."""
    from scipy.spatial import cKDTree

    deep = deep if deep is not None else max(DEEP, 0.5 * L.tolerance())
    if not len(X):
        return np.zeros((0, 8))
    order = cKDTree(X.mean(1), leafsize=64).indices                                  # neighbours together: each lot has a small box
    X, lab = X[order], lab[order]
    lo, hi = boxes(X)
    n = unit(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]))

    def look(lot):
        lot, out = np.arange(lot.start, lot.stop), []
        c = np.flatnonzero(meet(lo, hi, lo[:, lot].min(1), hi[:, lot].max(1)))
        if lab[c].min() == lab[c].max():
            return out
        for part in np.array_split(c, len(c) // 8192 + 1):
            i, j = np.nonzero(meet(lo[:, lot, None], hi[:, lot, None], lo[:, None, part], hi[:, None, part]) & (lab[lot][:, None] != lab[part]))
            for w in np.array_split(np.arange(len(i)), len(i) // 50000 + 1):
                a, b = lot[i[w]], part[j[w]]                                         # edges of a, faces of b; the other way round comes with another lot
                for k in range(3):
                    p, q = X[a, k], X[a, (k + 1) % 3]
                    u, v = dot(p - X[b, 0], n[b]), dot(q - X[b, 0], n[b])
                    s = np.flatnonzero((u * v < 0) & (np.minimum(np.abs(u), np.abs(v)) > deep))
                    s = s[pierced(p[s], q[s], X[b[s]])] if len(s) else s
                    if len(s):
                        x = p[s] + (q[s] - p[s]) * (u[s] / (u[s] - v[s]))[:, None]
                        rim = np.min([np.linalg.norm(np.cross(x - X[b[s], e], unit(X[b[s], (e + 1) % 3] - X[b[s], e])), axis=1) for e in range(3)], 0)
                        s, x = s[rim > RIM], x[rim > RIM]                             # along its very border: it stands on that face
                        out.append(np.c_[lab[a[s]], lab[b[s]], x, np.where((u[s] < 0)[:, None], p[s], q[s]) - x])
        return out

    out = list(chain.from_iterable(lots(look, len(X), 128)))
    return np.concatenate(out) if out else np.zeros((0, 8))


def pushed_in(hits: np.ndarray, X: np.ndarray, lab: np.ndarray, whole: np.ndarray) -> np.ndarray:
    """Those of the crossings(X, lab) whose two pieces really stand in each other; the others only lie on each other. whole: which pieces are closed."""
    far, out = max(3e-4, 2 * L.tolerance()), [hits[:0]]                              # what is laid on a curve goes in by about one detail()
    area = np.bincount(lab, 0.5 * np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1), len(whole))
    order = np.argsort(lab, kind="stable")
    ends = np.searchsorted(lab[order], np.arange(len(whole) + 1))
    pair, start = np.unique(hits[:, :2].astype(int), axis=0, return_inverse=True)
    for k, (a, b) in enumerate(pair):
        if not whole[b] and area[b] < area[a]:           # letters without a back: how deep something is in them says nothing, how deep they are in it does
            continue
        some = hits[start.ravel() == k]
        if sunk(some, X[order[ends[b]:ends[b + 1]]], far):
            out.append(some)
    return np.concatenate(out)


def sunk(hits: np.ndarray, X: np.ndarray, far: float, most: int = 60) -> bool:
    """Does one of these crossings lead to a place that lies at least far below the skin X (n, 3, 3) of the other piece? Else the two only lie on each other."""
    lo, hi = X.min(1), X.max(1)
    for h in hits[np.unique(np.linspace(0, len(hits) - 1, most).astype(int))]:
        x, step = h[2:5], h[5:8]
        long = float(np.linalg.norm(step))
        if long < far:
            continue
        S = x + step * np.unique(np.clip(far * np.array([1.05, 1.5, 2.5, 5, 12]) / long, 0, 1))[:, None]
        box = np.minimum(x, S[-1]) - far, np.maximum(x, S[-1]) + far
        near = X[(lo <= box[1]).all(1) & (hi >= box[0]).all(1)]
        a = x + step * (1e-5 / long)
        for s in S:
            if pierced(np.repeat(a[None], len(near), 0), np.repeat(s[None], len(near), 0), near).any():
                break                                                                # out again on the other side
            if (np.linalg.norm(_closest(np.repeat(s[None], len(near), 0), near)[0] - s, axis=1) >= far).all():
                return True
    return False


def pierced(p, q, A) -> np.ndarray:
    """Which lines from p to q go through their triangle."""
    e, f, d = A[:, 1] - A[:, 0], A[:, 2] - A[:, 0], q - p
    h = np.cross(d, f)
    det = dot(e, h)
    ok = np.abs(det) > 1e-18
    k = 1 / np.where(ok, det, 1.0)
    s = p - A[:, 0]
    g = np.cross(s, e)
    u, v, t = dot(s, h) * k, dot(d, g) * k, dot(f, g) * k
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
