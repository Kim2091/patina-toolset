"""Cleaning a mesh that came from somewhere else, and saying what is wrong with it.

    old = read("old/crate.glb", mend=True)               # or old = mend(read(...)): same corners become one, triangles without area and double ones go
    print(faults(old))                                   # holes, edges with three faces, faces turned round
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from patina.shape.kept import kept
from patina.shape.net import Net, Part, ShapeError, cross, long, unit
from patina.shape.press import Rim, Work, rims

NEAR = 1e-5                                              # metres


def _places(P, near: float) -> np.ndarray:
    """The number of the first corner that lies in the same place, for each corner."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    _, first, same = np.unique(P, axis=0, return_index=True, return_inverse=True)
    pairs = cKDTree(P[first]).query_pairs(near, output_type="ndarray")
    n, lab = connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(first),) * 2), directed=False)
    low = np.full(n, len(P))
    np.minimum.at(low, lab, first)
    return low[lab][same.ravel()]


def _thin(P, T, near: float) -> np.ndarray:
    """Triangles without area: no higher than near over their longest side."""
    X = P[T]
    side = np.stack([long(X[:, (i + 1) % 3] - X[:, i]) for i in range(3)], 1).max(1)
    return long(cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])) <= near * side


def _without_splinters(X, w, T, own, near: float):
    """Triangles without area go. Where one lay between two others, its third corner is put into the side of the neighbour: no gap opens."""
    P = X[:, :3]
    live = {i: t for i, t in enumerate(T.tolist())}
    whose = own.tolist()
    new, at = [], defaultdict(set)
    edge = lambda a, b: (min(w[a], w[b]), max(w[a], w[b]))  # noqa: E731

    def book(i, put: bool):
        for k in range(3):
            s = at[edge(live[i][k], live[i][(k + 1) % 3])]
            s.add(i) if put else s.discard(i)

    todo = np.flatnonzero(_thin(P, T, near)).tolist()
    if not todo:
        return X, T, own
    w = w.tolist()
    for i in live:
        book(i, True)
    where = lambda c: P[c] if c < len(P) else new[c - len(P)][:3]  # noqa: E731
    done = set()                                         # splinters that lie on each other would split each other for ever: each three places have their turn once
    while todo:
        i = todo.pop()
        if i not in live:
            continue
        t = live[i]
        book(i, False)
        del live[i]
        three = frozenset(w[c] for c in t)
        if len(three) < 3 or three in done:
            continue
        done.add(three)
        k = int(np.argmax([np.linalg.norm(where(t[(j + 1) % 3]) - where(t[j])) for j in range(3)]))
        c, mid = t[(k + 2) % 3], where(t[(k + 2) % 3])
        for j in list(at[edge(t[k], t[(k + 1) % 3])]):
            q = live[j]
            m = next(m for m in range(3) if edge(q[m], q[(m + 1) % 3]) == edge(t[k], t[(k + 1) % 3]))
            a, b, o = q[m], q[(m + 1) % 3], q[(m + 2) % 3]
            full = lambda e: X[e] if e < len(X) else new[e - len(X)]  # noqa: E731
            A, B = full(a), full(b)
            s = float(np.clip((mid - A[:3]) @ (B[:3] - A[:3]) / max((B[:3] - A[:3]) @ (B[:3] - A[:3]), 1e-30), 0, 1))
            C = A * (1 - s) + B * s
            C[:3], C[3:6] = mid, C[3:6] / max(np.linalg.norm(C[3:6]), 1e-30)
            new.append(C)
            w.append(w[c])
            book(j, False)
            del live[j]
            for tri in ((a, len(X) + len(new) - 1, o), (len(X) + len(new) - 1, b, o)):
                e = len(whose)
                whose.append(whose[j])
                live[e] = list(tri)
                book(e, True)
                if len({w[v] for v in tri}) < 3 or _thin(np.array([where(v) for v in tri]), np.array([[0, 1, 2]]), near)[0]:
                    todo.append(e)
    keep = sorted(live)
    return np.concatenate([X, np.array(new).reshape(-1, X.shape[1])]), np.array([live[i] for i in keep], int).reshape(-1, 3), np.array([whose[i] for i in keep], int)


@kept
def mend(part: Part, near: float = NEAR) -> Part:
    """Cleans a mesh from a file: corners closer together than near (metres) come to lie in one place, corners that are the same in everything become one, triangles without area go (without leaving a gap), and
    so does the second of two triangles that are the same. Texture layout, hard edges, materials and tints stay as they are, and so do open borders and a second face that looks the other way. What it cannot
    put right, faults() says."""
    if not isinstance(part, Part):
        raise ShapeError("mend: give it a part")
    if not part.nets:
        return part
    w = Work(part)
    X, T, own = w.X.copy(), w.T, w.own
    at = _places(X[:, :3], near)
    X[:, :3] = X[at, :3]
    ok = (at[T] != at[np.roll(T, 1, 1)]).all(1)
    X, T, own = _without_splinters(X, at, T[ok], own[ok], near)
    _, place = np.unique(X[:, :3], axis=0, return_inverse=True)
    t = place.ravel()[T]
    turn = t.argmin(1)[:, None]
    t = np.take_along_axis(t, (np.arange(3) + turn) % 3, 1)
    stuff = np.unique([n.stuff or "" for n in part.nets], return_inverse=True)[1].ravel()
    _, first = np.unique(np.c_[t, stuff[own]], axis=0, return_index=True)
    first.sort()
    T, own = T[first], own[first]
    out = []
    for i, n in enumerate(part.nets):
        F = T[own == i]
        if not len(F):
            continue
        used, F = np.unique(F, return_inverse=True)
        Y = X[used]
        _, one, same = np.unique(np.c_[Y[:, :3], np.round(Y[:, 3:], 5)], axis=0, return_index=True, return_inverse=True)
        Y, F = Y[one], same.ravel()[F].reshape(-1, 3)
        out.append(Net(Y[:, :3], unit(Y[:, 3:6]), F, None if n.UV is None else Y[:, 6:8], n.stuff, None if n.C is None else Y[:, 8:11]))
    return Part(out)


@dataclass
class Faults:
    """What is wrong with a mesh; as text: a sentence for each kind."""

    holes: list[Rim]                                     # open borders, the longest first
    crowded: np.ndarray                                  # (k, 2, 3): edges with more than two faces
    turned: np.ndarray                                   # (k, 2, 3): edges whose two faces look to different sides
    thin: int                                            # triangles without area
    double: int                                          # triangles that are there twice

    def __bool__(self) -> bool:
        return bool(self.holes or len(self.crowded) or len(self.turned) or self.thin or self.double)

    def __str__(self) -> str:
        at = lambda p: "(" + ", ".join(f"{x:.3f}" for x in p) + ")"  # noqa: E731
        s = lambda n, one, many: f"{n:,} {one if n == 1 else many}"  # noqa: E731
        out = []
        if self.holes:
            out.append(f"{s(len(self.holes), 'open border', 'open borders')}, the longest {self.holes[0].length:.3g} m, near {at(self.holes[0].points.mean(0))}")
        if len(self.crowded):
            out.append(f"{s(len(self.crowded), 'edge', 'edges')} with more than two faces, the first near {at(self.crowded[0].mean(0))}")
        if len(self.turned):
            out.append(f"{s(len(self.turned), 'edge', 'edges')} between faces that look to different sides, the first near {at(self.turned[0].mean(0))}")
        if self.thin:
            out.append(f"{s(self.thin, 'triangle', 'triangles')} without area: mend(part)")
        if self.double:
            out.append(f"{s(self.double, 'triangle', 'triangles')} there twice: mend(part)")
        return "\n".join(out) or "closed and sound"


def faults(part: Part, near: float = NEAR) -> Faults:
    """What is wrong with a mesh: open borders (`.holes`), edges with more than two faces (`.crowded`), neighbours that look to different sides (`.turned`), triangles without area and double ones. `print(faults(part))`
    says it in words; `if faults(part):` asks whether there is anything."""
    if not isinstance(part, Part) or not part.nets:
        raise ShapeError("faults: give it a part that has a surface")
    w = Work(part)
    at, stuff = _places(w.P, near), np.unique([n.stuff or "" for n in part.nets], return_inverse=True)[1].ravel()
    P, T = w.P[at], at[w.T]
    bad = (T == np.roll(T, 1, 1)).any(1) | _thin(P, T, near)
    T, own = T[~bad], stuff[w.own[~bad]]
    t = np.take_along_axis(T, (np.arange(3) + T.argmin(1)[:, None]) % 3, 1)
    one = np.unique(np.c_[t, own], axis=0, return_index=True)[1]
    a, b = T[one].ravel(), np.roll(T[one], -1, 1).ravel()
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    _, first, which, n = np.unique(lo.astype(np.int64) * len(P) + hi, return_index=True, return_inverse=True, return_counts=True)
    way = np.bincount(which.ravel(), np.where(a < b, 1, -1), len(n))
    seg = np.stack([P[lo[first]], P[hi[first]]], 1)
    return Faults(rims(mend.__wrapped__(part, near)), seg[n > 2], seg[(n == 2) & (way != 0)], int(bad.sum()), len(T) - len(one))


__all__ = ["Faults", "faults", "mend"]
