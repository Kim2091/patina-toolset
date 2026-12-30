"""The last step of a shape: every finished part gets the triangles it needs and no more, and pieces that repeat are treated once, so that all copies stay the same."""

from __future__ import annotations

import numpy as np

from patina.mesh import lean
from patina.shape import lines as L
from patina.shape.kept import kept
from patina.shape.net import Net, Part, unit

FEW = 60                                                 # triangles: less is not worth looking at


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


@kept
def _tidied(part: Part, tol: float, version: int) -> Part:
    return lightened(part, tol)


def tidied(part: Part, detail: float | None = None) -> Part:
    """A finished part as it is given out: 99 % of it within half of detail() of what was made, single spots up to about one and a half times detail()."""
    return _tidied(part, (detail or L.tolerance()) / 2, lean.VERSION)


__all__ = ["lightened", "tidied"]
