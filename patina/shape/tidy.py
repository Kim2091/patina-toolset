"""The last step of a shape: every finished part gets the triangles it needs and no more, and pieces that repeat are treated once, so that all copies stay the same."""

from __future__ import annotations

import numpy as np

from patina.core.helpers import several
from patina.mesh import lean
from patina.shape import lines as L
from patina.shape.kept import kept
from patina.shape.net import dot, Net, Part, unit, welded

FEW = 60                                                 # triangles: less is not worth looking at
LARGE, MANY = 1500, 20_000                                # triangles of a part, and of all such parts together, from which helpers are worth their start


def lightened(part: Part, tol: float, turn: float = lean.TURN) -> Part:
    """Fewer triangles within tol metres and about turn degrees. Needs the library (lean.ready())."""
    from patina.shape.lighter import _swapped
    from patina.shape.press import Work

    if part.triangles < FEW:
        return part
    w = Work(part)
    P, N, U = w.P, unit(w.N), w.X[:, 6:11]
    slip = max(2 * tol, 1e-3)                            # finer than that is lost in the 32 bit numbers of the library, and flat faces would keep triangles for it
    of_corner = np.zeros(len(P), int)
    of_corner[w.T.ravel()] = np.repeat(w.own, 3)
    stuffs = [n.stuff for n in part.nets]
    of_stuff = np.array([stuffs.index(s) for s in stuffs])[of_corner]                         # not the number of the net: copies may be nets of their own
    new = []
    for t, copies in lean.repeats(P, N, w.T, lean.pieces(P, w.T), np.column_stack([U, of_stuff])):
        used, T = np.unique(w.T[t], return_inverse=True)
        T, p, n, u = T.reshape(-1, 3), P[used], N[used], U[used]
        F = T
        if len(T) >= 8:
            far, marks = 2 * float(np.linalg.norm(np.ptp(p, axis=0))), np.concatenate([u[:, :2], u[:, 2:] * slip * 30], 1)
            F = lean.careful(p, n, T, tol, u[:, :2], u[:, 2:], turn=turn, uv_error=slip,
                             after=lambda F, p=p, n=n, marks=marks, far=far: _swapped(p, n, marks, F, tol * 0.7, turn, slip, far, 8))
            if not len(F):                               # smaller than the error: it stays as it was, nothing disappears
                F = T
        new.append(used[F])
        for c, _ in copies:
            there = np.zeros(len(used), np.int64)
            there[T.ravel()] = w.T[c].ravel()
            new.append(there[F])
    w.T = np.concatenate(new)
    w.own = of_corner[w.T[:, 0]]
    out = []
    for n in w.part().nets:
        T, old = lean.ordered(n.T, len(n.P))
        out.append(Net(n.P[old], n.N[old], T, None if n.UV is None else n.UV[old], n.stuff, None if n.C is None else n.C[old]))
    return Part(out)


def tidied(part: Part, detail: float | None = None) -> Part:
    """A finished part as it is given out: 99 % of it within half of detail() of what was made, single spots up to about one and a half times detail()."""
    return lightened(part, (detail or L.tolerance()) / 2)


@kept
def _finished(part: Part, apart: list, detail: float | None, version: int) -> Part:
    from patina.shape.fuse import one_skin

    p = one_skin(part, apart)
    return p if detail is None else tidied(p, detail)


def _in_helper(fine: float, *job) -> Part:
    L.detail(fine)
    return _finished(*job)


def finished(jobs: list[tuple[Part, list, float | None]]) -> list[Part]:
    """For each (part, stuffs that stay apart, its detail() or None when its triangles stay): its closed pieces that run into each other as one skin, with the triangles that it needs.
    The large ones that are not known from last time are done by several processes at once; the result is the same."""
    jobs = [(*j, lean.VERSION) for j in jobs]
    todo = sorted((j for j in jobs if j[0].triangles >= LARGE and not _finished.known(*j)), key=lambda j: -j[0].triangles)
    done = {}
    if sum(j[0].triangles for j in todo) >= MANY:
        done = {id(j): p for j, p in zip(todo, several("patina.shape.tidy:_in_helper", [(L.tolerance(), *j) for j in todo])) if p is not None}
    return [done[id(j)] if id(j) in done else _finished(*j) for j in jobs]


def level(part: Part) -> Part:
    """Large flat faces are shaded flat, and the narrow strips of a rounding beside them do all of the bending. Else a face shares its corners' directions with the rounding,
    and a reflection swims over it as if it were bowed."""
    from dataclasses import replace

    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    nets = [n for n in part.nets if len(n.T)]
    if not nets:
        return part
    first = np.cumsum([0] + [len(n.P) for n in nets])
    P, N, T = np.concatenate([n.P for n in nets]), unit(np.concatenate([n.N for n in nets])), np.concatenate([n.T + o for n, o in zip(nets, first)])
    w, c = welded(P), np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    f, area, W = unit(c), np.linalg.norm(c, axis=1) / 2, w[T]
    lo, hi = np.minimum(W, np.roll(W, -1, 1)).ravel(), np.maximum(W, np.roll(W, -1, 1)).ravel()
    o = np.lexsort((hi, lo))
    same = (lo[o][1:] == lo[o][:-1]) & (hi[o][1:] == hi[o][:-1])
    a, b = o[:-1][same] // 3, o[1:][same] // 3
    even = dot(f[a], f[b]) > np.cos(np.radians(0.3))
    k, face = connected_components(coo_matrix((np.ones(even.sum()), (a[even], b[even])), (len(T), len(T))), directed=False)
    size, wide = np.bincount(face, area, k), np.zeros(k)
    mean = np.stack([np.bincount(face, area * f[:, i], k) for i in range(3)], 1) / np.maximum(size, 1e-30)[:, None]
    u, v = face[a[~even]], face[b[~even]]
    np.maximum.at(wide, np.r_[u, v], size[np.r_[v, u]])  # the largest face beside each
    flat = (np.linalg.norm(mean, axis=1) > 1 - 2e-5) & (size > 4 * wide) & (size > 0)                # one plane, not a gentle curve; the facets of a round bar lie beside others as large
    mean = unit(mean)
    corner, of = T.ravel(), np.repeat(face, 3)
    lean = dot(N[corner], mean[of])
    todo = np.flatnonzero(flat[of] & (lean < 1 - 1e-6) & (lean > 0.9))                                # further off than 25 degrees somebody meant it
    if not len(todo):
        return part
    todo = todo[np.argsort(size[of[todo]], kind="stable")]                                           # where two of them meet the larger one wins
    new = N.copy()
    new[corner[todo]] = mean[of[todo]]
    way = np.unique(np.c_[w, np.round(N * 500).astype(np.int64)], axis=0, return_inverse=True)[1].ravel()                 # corners that were one but for their UVs stay one
    lead = np.full(int(way.max()) + 1, -1)
    lead[way[corner[todo]]] = corner[todo]
    on = lead[way] >= 0
    new[on] = new[lead[way[on]]]
    now = np.einsum("tci,ti->tc", new[T], f)
    worse = (now < 0.3) & (now < np.einsum("tci,ti->tc", N[T], f) - 1e-3)       # a small face beside it would be lit wrongly
    back = np.isin(way, way[T[worse]])
    new[back] = N[back]
    return Part([replace(n, N=new[i:i + len(n.P)]) for n, i in zip(nets, first)])


__all__ = ["finished", "level", "lightened", "tidied"]
