"""Finding places on a surface: where a ray lands, what is nearest, and a flat drawing board laid over a curved side.

    where = land(body, at=(0.3, -2, 0.8), towards=(0, 1, 0))             # a Place: its z looks out of the surface
    m.add("cap", cap.on(where))
    side = ground(body, look=(1, 0, 0), at=(0, 0.2, 0.6))                # the +x side as one sees it, (0, 0) at that place
    m.add("grille", grille(rect(0.3, 0.1, 0.02)).over(side))             # built flat, laid onto the curve
"""

from __future__ import annotations

import numpy as np

from patina.shape.net import Part, Place, ShapeError, dot, long, place, unit, welded


class Surface:
    """All triangles of a part, ready to be asked."""

    def __init__(self, part: Part):
        if not part.nets:
            raise ShapeError("this part is empty, nothing can be found on it")
        self.A = part.corners
        self.N = np.concatenate([n.N[n.T] for n in part.nets])
        c = np.cross(self.A[:, 1] - self.A[:, 0], self.A[:, 2] - self.A[:, 0])
        ok = np.linalg.norm(c, axis=1) > 1e-16
        self.A, self.N, self.c = self.A[ok], self.N[ok], c[ok]
        self.size = float(np.linalg.norm(self.A.max((0, 1)) - self.A.min((0, 1))))
        self._tree = None

    @classmethod
    def of(cls, x) -> Surface:
        if isinstance(x, Surface):
            return x
        s = getattr(x, "_surface", None)
        if s is None:
            s = cls(x)
            x._surface = s                               # parts never change, so it stays true
        return s

    def hit(self, P, towards, far: bool = False):
        """Rays from P along ``towards``: (which hit, places, directions, distances). far: the last thing they meet instead of the first."""
        P = np.atleast_2d(np.asarray(P, float))
        D = np.broadcast_to(unit(towards), P.shape)
        a, e1, e2 = self.A[:, 0], self.A[:, 1] - self.A[:, 0], self.A[:, 2] - self.A[:, 0]
        ok, X, N, L = np.zeros(len(P), bool), P.copy(), -D.copy(), np.full(len(P), np.inf)
        for i, (p, d) in enumerate(zip(P, D)):
            q = np.cross(d, e2)
            det = dot(e1, q)
            with np.errstate(divide="ignore", invalid="ignore"):
                s = p - a
                u = dot(s, q) / det
                r = np.cross(s, e1)
                v = dot(np.broadcast_to(d, r.shape), r) / det
                t = dot(e2, r) / det
                m = (np.abs(det) > 1e-18) & (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1 + 1e-7) & (t > 1e-9)
            if not m.any():
                continue
            j = np.flatnonzero(m)
            j = j[t[j].argmax() if far else t[j].argmin()]
            ok[i], X[i], L[i] = True, p + d * t[j], t[j]
            n = unit((1 - u[j] - v[j]) * self.N[j, 0] + u[j] * self.N[j, 1] + v[j] * self.N[j, 2])
            N[i] = n
        return ok, X, N, L

    def _near_tree(self):
        if self._tree is None:
            from scipy.spatial import cKDTree

            A, own = self.A, np.arange(len(self.A))      # large triangles are looked up by several points
            step = max(self.size / 150, 1e-6)
            pts, who = [A.mean(1)], [own]
            L = np.linalg.norm(A - np.roll(A, -1, 1), axis=2).max(1)
            for i in np.flatnonzero(L > step):
                k = min(int(np.ceil(L[i] / step)), 150)
                e = np.linalg.norm(A[i] - np.roll(A[i], -1, 0), axis=1)
                a, b, c = A[i][(np.arange(3) + int(e.argmin()) + 2) % 3]                         # rows from the sharpest corner to the short side: a long thin one gets one line of points, not a crowd
                w = np.ceil(np.arange(k + 1) * e.min() / (k * step)).astype(int) + 1
                t, s = np.repeat(np.arange(k + 1) / k, w), (np.arange(w.sum()) - np.repeat(np.cumsum(w) - w, w) + 0.5) / np.repeat(w, w)
                q = a + ((b - a) * (1 - s)[:, None] + (c - a) * s[:, None]) * t[:, None]
                pts.append(q)
                who.append(np.full(len(q), i))
            self._tree = cKDTree(np.concatenate(pts)), np.concatenate(who)
        return self._tree

    def near(self, P, look=None):
        """The nearest place on the surface: (places, directions, distances). look: only sides that face about this way."""
        P = np.atleast_2d(np.asarray(P, float))
        if len(P) > 20_000:
            L = [self.near(P[i:i + 20_000], None if look is None else np.broadcast_to(look, P.shape)[i:i + 20_000]) for i in range(0, len(P), 20_000)]
            return tuple(np.concatenate(x) for x in zip(*L))
        tree, who = self._near_tree()
        k = min(48 if look is not None else 24, len(who))
        _, j = tree.query(P, k=k)
        J = who[np.asarray(j).reshape(len(P), -1)]
        X, W = _closest(P[:, None], self.A[J])
        d = np.linalg.norm(X - P[:, None], axis=2)
        if look is not None:
            f = unit(self.c[J])
            L = np.broadcast_to(np.asarray(look, float), P.shape)
            d = np.where(dot(f, unit(L)[:, None]) > 0.1, d, d + 1e6)
        b = d.argmin(1)
        r = np.arange(len(P))
        N = unit((self.N[J[r, b]] * W[r, b][..., None]).sum(1))
        return X[r, b], N, np.where(d[r, b] >= 1e6, np.inf, d[r, b])


_NEXT = np.array([1, 2, 0])
_FROM, _TO = np.eye(3), np.eye(3)[_NEXT]                 # the shares of the corners at both ends of each edge


def _closest(P, A):
    """The point of each triangle A (..., 3, 3) nearest to P, and its shares of the three corners."""
    E, to = A.take(_NEXT, -2) - A, P[..., None, :] - A                             # the three edges at once: many ask about a few places, where each call of numpy counts
    ab, ac, ap = E[..., 0, :], A[..., 2, :] - A[..., 0, :], to[..., 0, :]
    EE, along = dot(E, E), dot(to, E)
    d00, d01, d11, d20, d21 = EE[..., 0], dot(ab, ac), dot(ac, ac), along[..., 0], dot(ap, ac)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-40)
    v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    X = A[..., 0, :] + ab * v[..., None] + ac * w[..., None]
    best = np.where((u < 0) | (v < 0) | (w < 0), np.inf, long(X - P))
    t = np.minimum(np.maximum(along / np.maximum(EE, 1e-40), 0), 1)
    Y = A + E * t[..., None]
    d = long(Y - P[..., None, :])
    i = d.argmin(-1)
    at = (*np.ogrid[tuple(map(slice, i.shape))], i)
    m, t = (d[at] < best)[..., None], t[at][..., None]
    return np.where(m, Y[at], X), np.where(m, _FROM[i] * (1 - t) + _TO[i] * t, np.stack([u, v, w], -1))


def land(part: Part, at, towards=(0, 1, 0), up=(0, 0, 1), turn: float = 0.0, miss="error") -> Place:
    """The place where a ray from ``at`` along ``towards`` first meets the part. The place's z looks out of the surface, its y goes ``up``. miss: what comes back when the ray
    goes past the part, for a loop that leaves such places out: miss=None; without it that is an error."""
    ok, X, N, _ = Surface.of(part).hit(at, towards)
    if not ok[0]:
        if miss != "error":
            return miss
        lo, hi = part.lo, part.hi
        raise ShapeError(f"land: the ray from {np.round(at, 3).tolist()} towards {np.round(unit(towards), 2).tolist()} misses the part, which reaches from {np.round(lo, 3).tolist()} to {np.round(hi, 3).tolist()}")
    n = N[0] if N[0] @ unit(towards) < 0 else -N[0]
    p = place(X[0], n, up)
    return p.turn(turn) if turn else p


def nearest(part: Part, at, up=(0, 0, 1), turn: float = 0.0) -> Place:
    """The place on the part that is nearest to ``at``."""
    X, N, _ = Surface.of(part).near(at)
    p = place(X[0], N[0], up)
    return p.turn(turn) if turn else p


def seated(part: Part, where: Place, body: Part) -> Part:
    """part.on(where), with its underside on the skin of the body: each corner at z = 0 goes along the part's own z to the surface below or above it."""
    from dataclasses import replace

    out = part.put(where.matrix)
    if not part.nets:
        return out
    size, s = float(np.linalg.norm(part.size)), Surface.of(body)
    near = 1e-6 + 1e-4 * size
    reach = max(float(np.abs(np.concatenate([n.P[:, :2] for n in part.nets])).max()), 1e-6)         # a skin that falls away faster than 45 degrees is no seat
    lo, hi = s.A.min(1), s.A.max(1)
    close = ((lo < where.at + 2 * reach) & (hi > where.at - 2 * reach)).all(1)
    if not close.any():
        raise ShapeError("on: there is no surface of the body at that place")
    few = Surface.__new__(Surface)
    few.A, few.N = s.A[close], s.N[close]
    nets = []
    for a, b in zip(part.nets, out.nets):
        k = np.flatnonzero(np.abs(a.P[:, 2]) < near)
        if len(k):
            Q, back = np.unique(np.round(b.P[k] / 1e-7).astype(np.int64), axis=0, return_inverse=True)
            ok, X, _, d = few.hit(Q * 1e-7 + reach * where.z, -where.z)
            if not (ok & (d < 2 * reach + near)).all():
                raise ShapeError(f"on: a part {2 * reach:.3g} m wide hangs over the edge of the body at {np.round(where.at, 3).tolist()}, or stands on a step; move it, or make it smaller")
            P = b.P.copy()
            P[k] = X[back.ravel()]
            b = replace(b, P=P)
        nets.append(b)
    return Part(nets)


def along(part: Part, line, n: int | None = None, step: float | None = None, look=None, up=None, inset: float = 0.0) -> list[Place]:
    """Places at even distances along a line on (or near) the surface: rows of rivets, stitches, studs. The y of each place runs along the line, unless ``up`` is given.
    n places, or one about every ``step`` metres; inset: how far the first and the last stand from the line's ends."""
    from patina.shape.lines import evenly, length

    X, _, _ = Surface.of(part).near(evenly(line, n=max(2, min(400, int(length(line) / 0.005) + 2))), look)
    total = length(X)
    if inset * 2 >= total:
        raise ShapeError(f"along: the line is only {total:.3g} m long")
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]
    n = n or max(2, round((total - 2 * inset) / (step or total / 8)) + 1)
    shut = np.linalg.norm(X[0] - X[-1]) < 1e-6 * total + 1e-6
    t = np.linspace(inset, total - inset, n + 1)[:-1] if shut else np.linspace(inset, total - inset, n) if n > 1 else np.array([total / 2])
    at = lambda s: np.stack([np.interp(s, q, X[:, i]) for i in range(3)], 1)  # noqa: E731
    e = total / 200
    Y, N, _ = Surface.of(part).near(at(t), look)
    d = unit(at(np.minimum(t + e, total)) - at(np.maximum(t - e, 0)))
    return [place(y, m, up if up is not None else v) for y, m, v in zip(Y, N, d)]


def around(part: Part, at=(0, 0, 0), out=(0, 0, 1), near=None) -> np.ndarray:
    """The line where a flat plane cuts the surface: all the way round a body for a belt, a seam, a groove, a row of rivets. The plane runs through ``at`` and looks along ``out``:
    around(body, (0, 0, 0.2)) is the line at height 0.2. The longest one, or the one closest to the place ``near``. It runs counter-clockwise seen from the tip of ``out``; closed ones
    end where they start."""
    n = unit(np.asarray(out, float))
    P, T = np.concatenate([x.P for x in part.nets]), []
    k = 0
    for x in part.nets:
        T.append(x.T + k)
        k += len(x.P)
    w, T = welded(P), np.concatenate(T)
    g = dot(P - np.asarray(at, float), n)
    g = np.where(np.abs(g) < 1e-9, 1e-9, g)
    a, b = T, np.roll(T, -1, 1)
    x = g[a] * g[b] < 0
    t = np.flatnonzero(x.sum(1) == 2)
    if not len(t):
        raise ShapeError("around: the plane does not meet the part")
    j = np.argsort(~x[t], axis=1, kind="stable")[:, :2]
    a, b = np.take_along_axis(a[t], j, 1), np.take_along_axis(b[t], j, 1)
    s = (g[a] / (g[a] - g[b]))[..., None]
    X = (P[a] * (1 - s) + P[b] * s).reshape(-1, 3)
    lo, hi = np.minimum(w[a], w[b]).astype(np.int64), np.maximum(w[a], w[b])
    _, first, e = np.unique((lo * (int(w.max()) + 1) + hi).ravel(), return_index=True, return_inverse=True)
    X, e = X[first], e.reshape(-1, 2)
    f = np.cross(P[T[t, 1]] - P[T[t, 0]], P[T[t, 2]] - P[T[t, 0]])
    back = dot(np.cross(n, f), X[e[:, 1]] - X[e[:, 0]]) < 0                       # with the outside on the right hand
    e = np.where(back[:, None], e[:, ::-1], e)
    follow, start = dict(zip(e[:, 0].tolist(), e[:, 1].tolist())), sorted(set(e[:, 0].tolist()) - set(e[:, 1].tolist()))
    lines = []
    while follow:
        i = start.pop() if start else next(iter(follow))
        l = [i]  # noqa: E741
        while l[-1] in follow:
            l.append(follow.pop(l[-1]))
        lines.append(X[l])
    if near is not None:
        return min(lines, key=lambda q: float(np.linalg.norm(q - np.asarray(near, float), axis=1).min()))
    return max(lines, key=lambda q: float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum()))


class Ground:
    """A flat drawing board laid over a side of a part: (x, y) as one sees it from outside, x to the right, y up. Made with :func:`ground`."""

    def __init__(self, part: Part, look, at=None, up=(0, 0, 1), turn: float = 0.0):
        self._from = part, look, at, up, turn
        s = self.s = Surface.of(part)
        f = place((0, 0, 0), look, up)
        f = f.turn(turn) if turn else f
        self.x, self.y, self.z = f.x, f.y, f.z
        front = dot(s.c, self.z) > 1e-3 * np.linalg.norm(s.c, axis=1)
        if not front.any():
            raise ShapeError("ground: no side of the part faces this way; `look` points out of the surface, towards the one who looks at it")
        self.A, self.N = s.A[front], s.N[front]
        self.o = np.zeros(3)
        if at is not None:
            self.o = np.asarray(at, float)
        else:
            lo, hi = self.A.min((0, 1)), self.A.max((0, 1))
            self.o = (lo + hi) / 2
        B = self.A - self.o
        self.uv, self.h = np.stack([dot(B, self.x), dot(B, self.y)], -1), dot(B, self.z)
        self._buckets()

    def told(self) -> tuple:
        return self._from

    def _buckets(self) -> None:
        lo, hi = self.uv.min(1), self.uv.max(1)
        self.lo = lo.min(0)
        span = np.maximum(hi.max(0) - self.lo, 1e-9)
        self.cell = max(float(np.sqrt(span[0] * span[1] / max(len(self.uv), 1)) * 1.5), float(span.max()) / 400)
        self.n = np.floor(span / self.cell).astype(int) + 1
        a, b = np.floor((lo - self.lo) / self.cell).astype(int), np.floor((hi - self.lo) / self.cell).astype(int)
        w = b - a + 1
        k = w[:, 0] * w[:, 1]
        t = np.repeat(np.arange(len(k)), k)
        i = np.arange(len(t)) - np.repeat(np.cumsum(k) - k, k)
        c = (a[t, 0] + i % w[t, 0]) * self.n[1] + a[t, 1] + i // w[t, 0]
        o = np.argsort(c, kind="stable")
        self.tri, self.first = t[o], np.searchsorted(c[o], np.arange(self.n[0] * self.n[1] + 1))
        from scipy.spatial import cKDTree

        self.tree = cKDTree(self.uv.reshape(-1, 2))

    def _find(self, q: np.ndarray):
        """Per point: height over the board, direction, was it there at all."""
        c = np.floor((q - self.lo) / self.cell).astype(int)
        there = np.all((c >= 0) & (c < self.n), 1)
        c = np.where(there, c[:, 0] * self.n[1] + c[:, 1], 0)
        k = np.where(there, self.first[c + 1] - self.first[c], 0)
        r = np.repeat(np.arange(len(q)), k)
        t = self.tri[self.first[c][r] + np.arange(len(r)) - np.repeat(np.cumsum(k) - k, k)] if len(r) else np.zeros(0, int)
        a, b, d = self.uv[t, 0], self.uv[t, 1], self.uv[t, 2]
        x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]  # noqa: E731
        det = x(b - a, d - a)
        ok = np.abs(det) > 1e-18
        det = np.where(ok, det, 1)
        w1, w2 = x(q[r] - a, d - a) / det, x(b - a, q[r] - a) / det
        ok &= (w1 > -1e-6) & (w2 > -1e-6) & (w1 + w2 < 1 + 1e-6)
        r, t, w1, w2 = r[ok], t[ok], w1[ok], w2[ok]
        h = self.h[t, 0] * (1 - w1 - w2) + self.h[t, 1] * w1 + self.h[t, 2] * w2
        o = np.lexsort((h, r))                           # the highest one is what one sees
        last = np.flatnonzero(np.r_[r[o][1:] != r[o][:-1], True]) if len(r) else np.zeros(0, int)
        i = o[last]
        H, N, found = np.zeros(len(q)), np.zeros((len(q), 3)), np.zeros(len(q), bool)
        H[r[i]], found[r[i]] = h[i], True
        N[r[i]] = unit(self.N[t[i], 0] * (1 - w1 - w2)[i, None] + self.N[t[i], 1] * w1[i, None] + self.N[t[i], 2] * w2[i, None])
        if not found.all():                              # beside the part: its surface runs on straight from the nearest corner
            m = ~found
            _, j = self.tree.query(q[m])
            n = self.N.reshape(-1, 3)[j]
            nz = np.maximum(dot(n, self.z), 0.25)
            e = q[m] - self.uv.reshape(-1, 2)[j]
            N[m], H[m] = n, self.h.reshape(-1)[j] - (e[:, 0] * dot(n, self.x) + e[:, 1] * dot(n, self.y)) / nz
        return H, N, found

    def at(self, q, d=0.0) -> np.ndarray:
        """Places in space for points of the board, d metres above the surface."""
        q = np.atleast_2d(np.asarray(q, float))
        H, N, _ = self._find(q)
        d = np.broadcast_to(np.asarray(d, float), (len(q),))
        return self.o + q[:, :1] * self.x + q[:, 1:2] * self.y + H[:, None] * self.z + d[:, None] * N

    def out(self, q) -> np.ndarray:
        """Which way the surface looks there."""
        return self._find(np.atleast_2d(np.asarray(q, float)))[1]

    def meets(self, q) -> np.ndarray:
        """Is there any surface behind these points of the board?"""
        return self._find(np.atleast_2d(np.asarray(q, float)))[2]

    def flat(self, P) -> np.ndarray:
        """Places in space back to points of the board."""
        B = np.atleast_2d(np.asarray(P, float)) - self.o
        return np.stack([dot(B, self.x), dot(B, self.y)], 1)

    def place(self, x: float = 0.0, y: float = 0.0, turn: float = 0.0) -> Place:
        H, N, _ = self._find(np.array([[x, y]], float))
        p = place(self.at([[x, y]])[0], N[0], self.y)
        return p.turn(turn) if turn else p

    def line(self, points, closed: bool = False, step: float | None = None) -> np.ndarray:
        """A flat line or outline laid onto the surface, as places in space, for press(), seam(), cut(), sweep() and tube(). A closed one always runs counter-clockwise
        seen from outside, also when the drawing was mirrored: step() presses or lifts its inside."""
        from patina.shape.lines import area2, finer

        q = np.asarray(points, float)
        if closed and area2(q) < 0:
            q = q[::-1]
        if closed and np.linalg.norm(q[0] - q[-1]) > 1e-9:
            q = np.concatenate([q, q[:1]])
        q = finer(q, step or max(float(np.ptp(q, axis=0).max()) / 60, 1e-4), closed=False)
        return self.at(q)


def ground(part: Part, look=(0, -1, 0), at=None, up=(0, 0, 1), turn: float = 0.0) -> Ground:
    """A drawing board on the side of the part that looks towards ``look`` ((0, -1, 0) its front, (1, 0, 0) its +x side, (0, 0, 1) its top). at: the place in space
    whose picture on the board is (0, 0), else the middle of that side. Draw on it flat and small; the board does not stretch what it lays onto steep places."""
    return Ground(part, look, at, up, turn)


__all__ = ["Ground", "Surface", "along", "around", "ground", "land", "nearest"]
