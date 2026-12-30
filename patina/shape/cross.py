"""Where the pieces of a shape run into each other: for the check that names it (check.py) and for the step that joins them (fuse.one_skin)."""

from __future__ import annotations

import numpy as np

from patina.shape import lines as L
from patina.shape.net import dot, unit, welded

DEEP = 1e-4                                              # metres: so far an edge has to reach through a face on both sides; less is lying on it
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


def crossings(X: np.ndarray, lab: np.ndarray, deep: float | None = None) -> np.ndarray:
    """(piece, piece, place) wherever an edge of one piece goes through a face of another and reaches at least deep on both sides of it."""
    from scipy.spatial import cKDTree

    deep = deep if deep is not None else max(DEEP, 0.5 * L.tolerance())
    if not len(X):
        return np.zeros((0, 5))
    order = cKDTree(X.mean(1), leafsize=64).indices                                  # neighbours together: each lot has a small box
    X, lab = X[order], lab[order]
    lo, hi = X.min(1), X.max(1)
    n = unit(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]))
    out = []
    lots = np.array_split(np.arange(len(X)), len(X) // 128 + 1)
    for lot in lots:
        c = np.flatnonzero((lo <= hi[lot].max(0)).all(1) & (hi >= lo[lot].min(0)).all(1))
        if lab[c].min() == lab[c].max():
            continue
        for part in np.array_split(c, len(c) // 8192 + 1):
            i, j = np.nonzero((lo[lot][:, None] <= hi[part]).all(2) & (hi[lot][:, None] >= lo[part]).all(2) & (lab[lot][:, None] != lab[part]))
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
                        out.append(np.c_[lab[a[s]], lab[b[s]], x])
    return np.concatenate(out) if out else np.zeros((0, 5))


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
