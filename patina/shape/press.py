"""Working on a finished surface: lines pressed into it, gaps, openings, thickness, bending.

    line = side.line([(-0.3, 0), (0.3, 0.02)])                            # drawn on a ground(), laid onto the surface
    body = press(body, line, groove(0.006, 0.003))                       # a pressed line
    body = seam(body, door, 0.004)                                       # a real gap round a door
    body, piece = cut(body, side.line(rect(0.2, 0.1, 0.02), closed=True))     # an opening, and what was in it

The net is cut exactly along every line of the pressed profile, so its edges are clean whatever the triangles looked like before, and stays closed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from patina.shape import lines as L
from patina.shape.ground import Ground, Surface
from patina.shape.kept import kept
from patina.shape.net import Net, Part, ShapeError, dot, ease, long, unit, welded

MANY = 1_500_000                                         # triangles: something is wrong


class Work:
    """The nets of a part as one, so that all of them are cut alike and nothing opens between them."""

    def __init__(self, part: Part):
        self.stuffs = [n.stuff for n in part.nets]
        self.uv = [n.UV is not None for n in part.nets]
        self.tinted = [n.C is not None for n in part.nets]
        first = np.cumsum([0] + [len(n.P) for n in part.nets])
        self.T = np.concatenate([n.T + a for n, a in zip(part.nets, first)])
        self.own = np.concatenate([np.full(len(n.T), i) for i, n in enumerate(part.nets)])
        self.X = np.concatenate([np.concatenate([n.P, n.N, np.zeros((len(n.P), 2)) if n.UV is None else n.UV, np.ones((len(n.P), 3)) if n.C is None else n.C], 1) for n in part.nets])
        self.more: dict[str, np.ndarray] = {}            # other numbers of each corner that are cut along

    P = property(lambda s: s.X[:, :3])
    N = property(lambda s: s.X[:, 3:6])

    def part(self) -> Part:
        out = []
        for i, name in enumerate(self.stuffs):
            m = self.own == i
            if m.any():
                n = Net(self.X[:, :3], unit(self.X[:, 3:6]), self.T, self.X[:, 6:8] if self.uv[i] else None, name, self.X[:, 8:11] if self.tinted[i] else None).only(m)
                out.append(n)
        return Part(out)

    def _edges(self):
        """Each edge once by place (the same on both sides of a fold): (places a, places b, number of the edge for each side of each triangle)"""
        w = welded(self.P)
        a, b = self.T, np.roll(self.T, -1, 1)
        swap = w[a] > w[b]
        a, b = np.where(swap, b, a), np.where(swap, a, b)
        key = w[a].astype(np.int64) * (int(w.max()) + 1) + w[b]
        _, first, inv = np.unique(key, return_index=True, return_inverse=True)
        return self.P[a.ravel()[first]], self.P[b.ravel()[first]], inv.reshape(-1, 3)

    def _cut(self, at: np.ndarray, share: np.ndarray) -> None:
        """New corners on the sides ``at`` (t, 3) says yes to, ``share`` (t, 3) of the way from the side's first corner; the triangles are divided to fit."""
        T, k = self.T, np.argwhere(at)
        i, j = T[k[:, 0], k[:, 1]], T[k[:, 0], (k[:, 1] + 1) % 3]
        s = share[k[:, 0], k[:, 1]]
        flip = i > j
        i, j, s = np.where(flip, j, i), np.where(flip, i, j), np.where(flip, 1 - s, s)
        key = i.astype(np.int64) * len(self.X) + j
        _, first, inv = np.unique(key, return_index=True, return_inverse=True)
        mid = np.full(at.shape, -1)
        mid[k[:, 0], k[:, 1]] = len(self.X) + inv.ravel()
        i, j, s = i[first], j[first], s[first][:, None]
        self.X = np.concatenate([self.X, self.X[i] * (1 - s) + self.X[j] * s])
        self.X[-len(i):, 3:6] = unit(self.X[-len(i):, 3:6])
        self.more = {n: np.concatenate([v, v[i] * (1 - s[:, 0]) + v[j] * s[:, 0]]) for n, v in self.more.items()}
        c, P = at.sum(1), self.X[:, :3]
        new, own = [T[c == 0]], [self.own[c == 0]]

        def put(m, *tris):
            for t in tris:
                new.append(np.stack(t, 1))
                own.append(self.own[m])

        m = c == 3
        F, M = T[m], mid[m]
        put(m, (F[:, 0], M[:, 0], M[:, 2]), (M[:, 0], F[:, 1], M[:, 1]), (M[:, 2], M[:, 1], F[:, 2]), (M[:, 0], M[:, 1], M[:, 2]))
        for q in range(3):
            m = (c == 1) & at[:, q]
            F, M = T[m], mid[m]
            a, b, o = F[:, q], F[:, (q + 1) % 3], F[:, (q + 2) % 3]
            put(m, (a, M[:, q], o), (M[:, q], b, o))
            m = (c == 2) & ~at[:, q]                     # the side a-b is whole, b-o and o-a are divided
            F, M = T[m], mid[m]
            a, b, o, x, y = F[:, q], F[:, (q + 1) % 3], F[:, (q + 2) % 3], M[:, (q + 1) % 3], M[:, (q + 2) % 3]
            put(m, (x, o, y))
            short = (np.linalg.norm(P[a] - P[x], axis=1) < np.linalg.norm(P[b] - P[y], axis=1))[:, None]
            for one, two in (((a, b, x), (a, b, y)), ((a, x, y), (b, x, y))):
                new.append(np.where(short, np.stack(one, 1), np.stack(two, 1)))
                own.append(self.own[m])
        self.T, self.own = np.concatenate(new), np.concatenate(own)
        P = self.P[self.T]                               # needles of no area go
        ok = (self.T[:, 0] != self.T[:, 1]) & (self.T[:, 1] != self.T[:, 2]) & (self.T[:, 2] != self.T[:, 0])
        del P
        self.T, self.own = self.T[ok], self.own[ok]
        if len(self.T) > MANY:
            raise ShapeError(f"this needs more than {MANY:,} triangles; choose a larger detail() or a wider profile")

    def halve(self, which: np.ndarray, side_of: np.ndarray) -> None:
        """Divides edges in the middle. which: one yes or no per edge of _edges(), side_of: its numbers for the triangles."""
        at = which[side_of]
        if at.any():
            self._cut(at, np.full(at.shape, 0.5))

    def slice(self, g: np.ndarray, exact=None, tiny: float = 1e-6) -> np.ndarray:
        """New corners wherever g (a number per corner) goes through 0. exact(places) -> g there: finds the crossing on a curved field. Returns g for all corners,
        exactly 0 on the cut."""
        g = np.where(np.abs(g) < tiny, 0.0, g)
        a, b = self.T, np.roll(self.T, -1, 1)
        at = g[a] * g[b] < 0
        if exact is not None:                            # a distance cannot change by more than the way walked: else it only jumps there
            at &= np.maximum(np.abs(g[a]), np.abs(g[b])) <= long(self.P[a] - self.P[b]) * 1.001
        if not at.any():
            return g
        share = np.zeros(at.shape)
        A, B = np.where(self._first(a, b), a, b)[at], np.where(self._first(a, b), b, a)[at]
        ga, gb = g[A], g[B]
        s = ga / (ga - gb)
        if exact is not None:
            u, k = np.unique(A.astype(np.int64) * len(self.X) + B, return_index=True)
            inv = np.searchsorted(u, A.astype(np.int64) * len(self.X) + B)
            pa, pb, lo, hi, gl, x = self.P[A[k]], self.P[B[k]], np.zeros(len(k)), np.ones(len(k)), ga[k], s[k]
            for _ in range(5):
                gx = exact(pa + (pb - pa) * x[:, None])
                left = gx * gl > 0
                lo, hi = np.where(left, x, lo), np.where(left, hi, x)
                e = 0.02
                gy = exact(pa + (pb - pa) * np.clip(x + e, 0, 1)[:, None])
                with np.errstate(divide="ignore", invalid="ignore"):
                    y = x - gx * (np.clip(x + e, 0, 1) - x) / (gy - gx)
                x = np.where(np.isfinite(y) & (y >= lo) & (y <= hi), y, (lo + hi) / 2)
            real = np.abs(exact(pa + (pb - pa) * x[:, None])) <= np.maximum(2e-5, 0.02 * np.linalg.norm(pb - pa, axis=1))
            s = np.clip(x, 0.002, 0.998)[inv]
            i, j = np.nonzero(at)
            at[i, j] = real[inv]
            A, B, s = A[real[inv]], B[real[inv]], s[real[inv]]
            if not at.any():
                return g
        way = self._first(a, b)[at]
        share[at] = np.where(way, s, 1 - s)
        n = len(self.X)
        self._cut(at, share)
        g = np.concatenate([g, np.zeros(len(self.X) - n)])
        return g

    def _first(self, a, b) -> np.ndarray:
        """The same order of the two ends of an edge on both sides of a fold, so that both are cut at the same place."""
        P = self.P
        d = P[a] - P[b]
        return np.where(np.abs(d[..., 0]) > 1e-12, d[..., 0] > 0, np.where(np.abs(d[..., 1]) > 1e-12, d[..., 1] > 0, d[..., 2] > 0))

    def mean_normals(self) -> np.ndarray:
        """One direction per place, also where the surface has an edge."""
        w = welded(self.P)
        t = self.T.ravel()
        f = np.cross(self.P[self.T[:, 1]] - self.P[self.T[:, 0]], self.P[self.T[:, 2]] - self.P[self.T[:, 0]])
        pairs = np.unique(np.stack([w[t], np.unique(np.round(self.N[t] * 200).astype(np.int64), axis=0, return_inverse=True)[1].ravel()], 1), axis=0, return_index=True)[1]
        del f
        S = np.zeros((w.max() + 1, 3))
        np.add.at(S, w[t[pairs]], self.N[t[pairs]])      # every direction that meets there once
        return unit(S)[w]


class Along:
    """How far places lie from a line on a surface: to its left (plus) or right (minus) as one walks along it seen from outside, and how far along."""

    def __init__(self, surface: Surface, line, reach: float, look=None):
        X = np.asarray(line, float)
        if X.ndim != 2 or X.shape[1] != 3 or len(X) < 2:
            raise ShapeError("a line on a surface is a list of at least two places (x, y, z); ground(...).line(points) lays a flat drawing onto it")
        self.closed = len(X) > 3 and np.linalg.norm(X[0] - X[-1]) < 1e-6
        keep = np.r_[True, np.linalg.norm(np.diff(X, axis=0), axis=1) > 1e-7]
        X = X[keep]
        self.total = L.length(X)
        X = L.finer(X, max(self.total / 400, 5e-4), closed=False)
        Y, N, d = surface.near(X, look)
        if (d <= reach).mean() < (0.5 if self.closed else 0.25):         # an open one may run out over the borders
            raise ShapeError(f"the line lies {np.median(d) * 1000:.0f} mm off the surface; lay it on with ground(part, ...).line(...), made anew after the last deep press, or give a larger reach")
        if self.closed:
            Y[-1], N[-1] = Y[0], N[0]
        else:                                            # what runs far beyond the border does not count
            on = np.flatnonzero(d <= reach)
            Y, N = Y[on[0]:on[-1] + 1], N[on[0]:on[-1] + 1]
        e = np.diff(Y, axis=0)
        l_ = np.linalg.norm(e, axis=1)
        ok = np.r_[True, l_ > 1e-9]
        self.X, self.N = Y[ok], N[ok]
        e = np.diff(self.X, axis=0)
        self.len = np.linalg.norm(e, axis=1)
        self.t = e / self.len[:, None]
        self.q = np.r_[0, np.cumsum(self.len)]
        self.total, self.reach = float(self.q[-1]), reach
        n = unit(self.N[1:] + self.N[:-1])
        self.side = unit(np.cross(n, self.t))            # to the left
        k = len(self.t)
        before = np.r_[k - 1 if self.closed else 0, np.arange(k - 1)]
        self.corner = np.concatenate([unit(self.side + self.side[before]), self.side[-1:]])
        if self.closed:
            self.corner[-1] = self.corner[0]
        from scipy.spatial import cKDTree

        self.tree = cKDTree(self.X)
        self.extent = float(np.sort(np.ptp(self.X, axis=0))[1]) if self.closed else self.total       # the smaller width of a loop

    def close(self, P: np.ndarray) -> np.ndarray:
        """Roughly how far places are from the line, whatever lies between."""
        return self.tree.query(P)[0]

    def ask(self, P: np.ndarray, full: bool = False):
        """Signed distances (far places: +-inf by their side, places on another side of a thin thing: nan); full: also how far along, and the way that leads away from the line."""
        P = np.atleast_2d(P)
        k, m = min(4, len(self.X)), len(self.t)
        _, j = self.tree.query(P, k=k)
        j = np.asarray(j).reshape(len(P), -1)
        J = np.concatenate([j - 1, j], 1)
        J = J % m if self.closed else np.clip(J, 0, m - 1)
        D = P[:, None] - self.X[J]
        s = np.clip(dot(D, self.t[J]), 0, self.len[J])
        E = D - s[..., None] * self.t[J]
        n0, n1 = self.N[J], self.N[J + 1]
        f = (s / self.len[J])[..., None]
        n = unit(n0 * (1 - f) + n1 * f)
        h = dot(E, n)
        F = E - h[..., None] * n
        d = long(F) + np.maximum(np.abs(h) - self.reach, 0) * 100
        r, b = np.arange(len(P)), d.argmin(1)
        i, s, F, h, d = J[r, b], s[r, b], F[r, b], h[r, b], long(F[r, b])
        a, z = s < 1e-9, s > self.len[i] - 1e-9
        side = np.where(a[:, None], self.corner[i], np.where(z[:, None], self.corner[i + 1], self.side[i]))
        sign = np.where(dot(F, side) >= 0, 1.0, -1.0)
        g = np.where(np.abs(h) > self.reach, np.nan, sign * d)
        if not full:
            return g
        over = np.zeros(len(P))                          # beyond the ends of an open line
        if not self.closed:
            D = P - self.X[0]
            over = np.where((i == 0) & a, np.maximum(-dot(D, self.t[0]), 0), over)
            D = P - self.X[-1]
            over = np.where((i == m - 1) & z, np.maximum(dot(D, self.t[-1]), 0), over)
        away = np.where((d > 1e-7)[:, None], unit(F) * sign[:, None], self.side[i])
        return g, self.q[i] + s, over, away


class _Board:
    """The drawing board itself as a surface."""

    def near(self, X, look=None):
        return X.copy(), np.tile([0.0, 0.0, 1.0], (len(X), 1)), np.zeros(len(X))


class Straight(Along):
    """The walls of a cutter that goes straight into a drawing board: how far places lie from its outline, seen from the front. Below ``floor`` it does not reach."""

    def __init__(self, g: Ground, ring: np.ndarray, floor: float):
        self.g, self.floor = g, floor
        super().__init__(_Board(), np.c_[np.concatenate([ring, ring[:1]]), np.zeros(len(ring) + 1)], 1.0)

    def _on_board(self, P):
        D = np.atleast_2d(P) - self.g.o
        return np.stack([D @ self.g.x, D @ self.g.y, np.zeros(len(D))], 1), D @ self.g.z

    def close(self, P):
        return super().close(self._on_board(P)[0])

    def ask(self, P, full=False):
        Q, h = self._on_board(P)
        r = super().ask(Q, full)
        if full:
            return r
        return np.where(h < self.floor, np.nan, r)


# ------------------------------------------------------------------ profiles


def groove(wide: float, deep: float, floor: float = 0.0) -> list[tuple[float, float]]:
    """A pressed line: V-shaped, or with a flat floor (floor: its width)."""
    a, b = wide / 2, floor / 2
    return [(-a, 0), (-b, -deep), (b, -deep), (a, 0)] if floor else [(-a, 0), (0, -deep), (a, 0)]


def bead(wide: float, high: float) -> list[tuple[float, float]]:
    """A raised half-round line: stiffening ribs, piping, weld seams."""
    a = np.linspace(0, np.pi, 7)
    return [(float(-wide / 2 * math.cos(x)), float(high * math.sin(x))) for x in a]


def crest(high: float, left: float, right: float) -> list[tuple[float, float]]:
    """A crisp character line: the surface rises softly from both sides towards the line and turns sharply on it."""
    f = [(1.0, 0.0), (0.75, 0.04), (0.5, 0.17), (0.25, 0.46), (0.1, 0.77)]
    return [(-right * d, high * h) for d, h in f] + [(0.0, high)] + [(left * d, high * h) for d, h in f[::-1]]


def step(high: float, wide: float = 0.0) -> list[tuple[float, float]]:
    """What lies left of the line (inside a closed one, drawn counter-clockwise) stands ``high`` metres higher, or lower when it is negative. wide: width of the slope."""
    w = max(wide, 0.1 * abs(high))
    return [(0.0, 0.0), (w, high)]


@dataclass
class Rows:
    d: np.ndarray
    h: np.ndarray


def _rows(profile, rounding: float | None) -> Rows:
    Q = np.asarray(profile, float)
    if Q.ndim != 2 or Q.shape[1] != 2 or len(Q) < 2:
        raise ShapeError("a profile is a list of (distance to the left of the line, height)")
    if np.any(np.diff(Q[:, 0]) < -1e-12):
        raise ShapeError("the distances of a profile must grow from point to point: a pressed surface cannot hang over")
    if abs(Q[0, 1]) > 1e-9:
        raise ShapeError("a profile must start at height 0: there it leaves the untouched surface")
    span = float(np.ptp(Q[:, 1]))
    r = min(0.0015, 0.2 * span) if rounding is None else rounding
    for i in range(1, len(Q)):                           # a wall always leans a little
        need = 0.04 * abs(Q[i, 1] - Q[i - 1, 1])
        if Q[i, 0] - Q[i - 1, 0] < need:
            Q[i:, 0] += need - (Q[i, 0] - Q[i - 1, 0])
    if r > 0:
        e = np.r_[[[Q[0, 0] - 4 * r - span, 0]], Q, [[Q[-1, 0] + 4 * r + span, Q[-1, 1]]]]
        a = np.diff(e, axis=0)
        turn = np.degrees(np.abs(np.diff(np.arctan2(a[:, 1], a[:, 0]))))
        Q = L.rounded(e, np.r_[0, np.where(turn > 12, r, 0), 0], closed=False, n=2 if turn.max() < 100 else 3)[1:-1]
    keep = np.r_[True, np.diff(Q[:, 0]) > 1e-7]
    return Rows(Q[keep, 0], Q[keep, 1])


INNER = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [2, 5, 5], [5, 2, 5], [5, 5, 2]], float)
INNER /= INNER.sum(1, keepdims=True)                     # places inside a triangle where it is looked at


def _refined(w: Work, al: Along, rows: np.ndarray, tol: float) -> None:
    """Divides triangles until the distance to the line runs evenly over each of them wherever a row of the profile passes."""
    lo, hi = float(rows.min()), float(rows.max())
    pad = max((hi - lo) * 0.05, 2 * tol)

    def off(A, B, k):
        """How far the distance to the line is from running evenly between two places, where that matters."""
        c = (np.arange(k) + 1) / (k + 1)
        Q = (A[:, None] * (1 - c)[None, :, None] + B[:, None] * c[None, :, None]).reshape(-1, 3)
        g = al.ask(Q).reshape(len(A), k)
        ga, gb = al.ask(A), al.ask(B)
        bad = np.isnan(g)
        even = ga[:, None] * (1 - c) + gb[:, None] * c
        on = (np.minimum(g, even) < hi + pad) & (np.maximum(g, even) > lo - pad)                          # a row passes here, or would where the values ran evenly
        e = np.where(on & ~bad & np.isfinite(even), np.abs(g - even), 0).max(1)
        some = np.isnan(ga) != np.isnan(gb)
        return e, np.where(np.isnan(g), np.inf, np.abs(g)).min(1), some

    r = max(abs(lo), abs(hi))
    for turn in range(26):
        A, B, side = w._edges()
        D = np.linalg.norm(B - A, axis=1)
        mid = (A + B) / 2
        near = al.close(mid) < D * 0.75 + r + al.total / 200
        bad = np.zeros(len(A), bool)
        i = np.flatnonzero(near)
        if len(i):
            e, close, _ = off(A[i], B[i], 7)
            bad[i] = (e > tol) & (D[i] > 4 * tol)
            bad[i] |= (close < D[i] / 8 + r) & (D[i] > max(al.extent * 0.45, 3 * r))                       # a line could slip through between the corners
        longest = np.take_along_axis(side, D[side].argmax(1)[:, None], 1)[:, 0]
        c = w.P[w.T].mean(1)                             # and across the triangles
        t = np.flatnonzero((al.close(c) < D[longest] + r) & (D[longest] > 6 * tol))
        if len(t):
            g = al.ask(w.P[w.T[t]].reshape(-1, 3)).reshape(-1, 3)
            gs = al.ask((INNER @ w.P[w.T[t]]).reshape(-1, 3)).reshape(len(t), -1)
            m = g @ INNER.T
            on = (np.minimum(gs, m) < hi + pad) & (np.maximum(gs, m) > lo - pad)
            far = (on & (np.abs(gs - m) > tol)).any(1)
            for v in {float(lo), float(hi), float(rows[np.abs(rows).argmin()])}:       # where the triangle would be cut: does the row really run straight there?
                a, b = g - v, np.roll(g, -1, 1) - v
                x = a * b < 0
                i = np.flatnonzero((x.sum(1) == 2) & ~far)
                if len(i):
                    k = np.argsort(~x[i], axis=1, kind="stable")[:, :2]
                    s = np.take_along_axis(a[i] / np.where(x[i], a[i] - b[i], 1), k, 1)[..., None]
                    C = w.P[w.T[t[i]]]
                    E = np.take_along_axis(C, k[..., None], 1) * (1 - s) + np.take_along_axis(np.roll(C, -1, 1), k[..., None], 1) * s
                    c = np.array([0.25, 0.5, 0.75])[None, :, None]
                    e = np.abs(al.ask((E[:, :1] * (1 - c) + E[:, 1:] * c).reshape(-1, 3)).reshape(-1, 3) - v)
                    far[i[(np.nan_to_num(e) > tol).any(1)]] = True
            bad[longest[t[far]]] = True
        if not bad.any():
            return
        w.halve(bad, side)


def _parts_of(w: Work, wall: np.ndarray) -> np.ndarray:
    """A number per triangle: pieces that hang together without crossing an edge whose two ends are both in ``wall`` (a mask of places)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    p = welded(w.P)
    blocked = np.zeros(p.max() + 1, bool)
    blocked[p[wall]] = True
    a, b = p[w.T], np.roll(p[w.T], -1, 1)
    key = (np.minimum(a, b).astype(np.int64) * (p.max() + 1) + np.maximum(a, b)).ravel()
    free = ~(blocked[a] & blocked[b]).ravel()
    tri = np.repeat(np.arange(len(w.T)), 3)
    o = np.flatnonzero(free)
    o = o[np.argsort(key[o], kind="stable")]
    s = np.flatnonzero(key[o][1:] == key[o][:-1])
    i, j = tri[o[s]], tri[o[s + 1]]
    return connected_components(coo_matrix((np.ones(len(i)), (i, j)), shape=(len(w.T),) * 2), directed=False)[1]


def _drawn(part: Part, line, reach: float | None, look) -> tuple[Work, Along]:
    if not isinstance(part, Part) or not part.nets:
        raise ShapeError("press, seam and cut work on a part that has a surface; this one is empty")
    s = Surface.of(part)
    reach = reach if reach is not None else max(0.02 * s.size, 0.004)
    return Work(part), Along(s, line, reach, look)


@kept
def press(part: Part, line, profile, ends: float | None = None, round: float | None = None, stuff: str | tuple | None = None, inner: str | None = None,  # noqa: A002
          reach: float | None = None, look=None) -> Part:
    """Presses a profile along a line into (or out of) the surface. line: places on or near it; when the last is the first, the line is closed. profile: (distance to
    the left of the line, height) from right to left: groove(), bead(), crest(), step(), or your own points. Beyond its last point everything on that side
    keeps the last height: a closed line drawn counter-clockwise with step(-0.004) is a sunk panel.
    ends: an open line runs out over this length; None: it stops round, like a milled slot (or simply runs over the border of the part). round: radius of the
    profile's corners (None: a small one, 0: sharp). stuff: what the pressed band is made of, or (name, from distance, to distance); inner: what everything beyond the profile is made of.
    reach: how far from the surface the line may lie, and how thick the thing must be for its other side to be left alone. look: only sides that face this way."""
    R = _rows(profile, round)
    w, al = _drawn(part, line, reach, look)
    lift = abs(R.h[-1]) > 1e-9 or inner is not None
    tol = min(L.tolerance() / 2, 0.08 * max(R.d[-1] - R.d[0], 1e-5))
    _refined(w, al, R.d, tol)
    spacing = float(np.diff(R.d).min()) if len(R.d) > 1 else 1e-3
    tiny = min(5e-6, spacing * 0.1)
    row = np.full(len(w.X), -1)
    for k, d in enumerate(R.d):                          # clean cuts along every row
        g = al.ask(w.P)
        g = np.where(np.isfinite(g), g, 1e3)
        on = row >= 0
        g[on] = R.d[row[on]]
        n = len(w.X)
        g = w.slice(g - d, lambda P, d=d: np.nan_to_num(al.ask(P), nan=1e3) - d, tiny)
        row = np.concatenate([row, np.full(len(w.X) - n, -1)])
        row[(g == 0) & (row < 0)] = k
    g, along_, over, away = al.ask(w.P, True)
    on = row >= 0
    g[on] = R.d[row[on]]
    mid = al.ask(w.P[w.T].mean(1))
    if ends:
        q = np.minimum(along_, al.total - along_)
        fade = np.where(over > 0, 0.0, ease(q / ends)) if not al.closed else np.ones(len(g))
    else:
        fade = np.ones(len(g))
    known = np.isfinite(g)
    H = np.where(known, np.interp(np.where(known, g, 0), R.d, R.h, left=0.0, right=0.0), 0.0)
    band = np.clip(np.searchsorted(R.d, np.where(np.isfinite(mid), mid, -1e9)) - 1, -1, len(R.d) - 1)      # of each triangle: between which rows
    band = np.where(np.isfinite(mid), band, -1)
    beyond = np.zeros(len(w.T), bool)
    if lift:
        last = len(R.d) - 1
        lab = _parts_of(w, row == last)
        seed = np.isfinite(mid) & (mid > R.d[-1]) & (row[w.T] == last).any(1)
        start = np.isfinite(mid) & (mid < R.d[-1]) & (row[w.T] == last).any(1)
        good = np.setdiff1d(lab[seed], lab[start])
        if not len(good):
            raise ShapeError("press: the profile ends at another height than 0, so the line must close or run from border to border and divide the surface; or its closed line runs clockwise")
        beyond = np.isin(lab, good)
        v = np.unique(w.T[beyond])
        H[v] = R.h[-1]
        fade[v] = 1.0
    out = w.mean_normals()
    slope = np.diff(R.h) / np.diff(R.d)
    slope = np.r_[slope, 0.0, 0.0]                       # [-1] = before the first row, [len - 1] = beyond the last
    f = np.where(band < 0, len(slope) - 1, band)
    N = w.N[w.T].copy()
    C = np.arctan(slope[f])[:, None] * np.ones(3)        # each corner's own slope as an angle
    r = row[w.T]
    has = r >= 0
    i, j = np.where(r > 0, r - 1, len(slope) - 1), np.where(r >= 0, r, 0)
    left, right = np.arctan(slope[i]), np.arctan(slope[j])
    wide = np.r_[np.diff(R.d), 1e6, 1e6]                 # what is wide stays flat, the narrow bands of a rounding carry the turn
    mild = np.abs(left - right) < math.radians(50)
    C = np.where(has & mild, (left * wide[i] + right * wide[j]) / (wide[i] + wide[j]), C)
    C = np.where(beyond[:, None] & ~has, 0, C)
    s = np.tan(np.clip(C, -1.54, 1.54)) * fade[w.T]
    m = np.isfinite(g)[w.T] & (np.abs(s) > 1e-9) & ((band >= 0) | has.any(1))[:, None]
    A = away[w.T]
    A = unit(A - dot(A, N)[..., None] * N)
    N = np.where(m[..., None], unit(N - s[..., None] * A), N)
    X = w.X[w.T].copy()                                  # (t, 3, columns): every triangle its own corners, welded again below
    X[..., :3] = w.P[w.T] + (out * (H * fade)[:, None])[w.T]
    X[..., 3:6] = N
    own, names, uv, tinted = w.own.copy(), list(w.stuffs), list(w.uv), list(w.tinted)

    def renamed(mask, name):
        for i in np.unique(own[mask]):
            names.append(name)
            uv.append(uv[i])
            tinted.append(tinted[i])
            own[mask & (own == i)] = len(names) - 1

    if stuff:
        name, a, b = stuff if isinstance(stuff, tuple) else (stuff, R.d[0], R.d[-1])
        renamed(np.isfinite(mid) & (mid > a) & (mid < b) & (band >= 0) & (band < len(R.d) - 1), name)
    if inner:
        renamed(beyond, inner)
    return _calm(_part(X, own, names, uv, tinted), part)


def _calm(new: Part, old: Part) -> Part:
    """Takes away the corners that were only needed for the work. Those of the old part stay."""
    from patina.shape.lighter import _thinned

    return _thinned(new, L.tolerance() / 10, 0.8, old=np.concatenate([n.P for n in old.nets]))


def _part(X, own, names, uv, tinted) -> Part:
    out = []
    for i, name in enumerate(names):
        m = own == i
        if not m.any():
            continue
        Y = X[m].reshape(-1, X.shape[-1])
        key = np.concatenate([np.round(Y[:, :3] / 1e-7), np.round(Y[:, 3:6] * 3000), np.round(Y[:, 6:8] * 1e6), np.round(Y[:, 8:] * 1000)], 1).astype(np.int64)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        T = inv.reshape(-1, 3)
        T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        Z = Y[first]
        out.append(Net(Z[:, :3], unit(Z[:, 3:6]), T, Z[:, 6:8] if uv[i] else None, name, Z[:, 8:11] if tinted[i] else None))
    return Part(out)


def seam(part: Part, line, wide: float = 0.004, deep: float | None = None, round: float | None = None, stuff: str | None = None, **more) -> Part:  # noqa: A002
    """A real gap along a line: round a door, a lid, a hatch, between two plates. deep: how far down one can look into it (else three times its width)."""
    deep = deep or 3 * wide
    r = min(0.3 * wide, 0.0015) if round is None else round
    lean = 0.04 * deep
    x = np.linspace(0, np.pi / 2, L.steps(r, 90, 2) + 1) if r else np.zeros(1)
    c = [(float(-wide / 2 - r + r * math.sin(i)), float(r * math.cos(i) - r)) for i in x]
    f = max(wide / 2 - lean, 0.1 * wide)
    prof = [*c, (-f, -deep), (f, -deep), *[(-d, h) for d, h in c[::-1]]]
    if stuff:
        more["stuff"] = (stuff, -wide / 2, wide / 2)
    return press(part, line, prof, round=0, **more)


@kept
def cut(part: Part, line, reach: float | None = None, look=None) -> tuple[Part, Part]:
    """Cuts a part along a closed line, or a line from border to border. Gives (what lies outside or to the right of the line, what lies inside or to its left).
    The first is a sheet with an opening; the second the piece that was in it, to be sunk, hinged, or left away."""
    w, al = _drawn(part, line, reach, look)
    if al.closed:                                        # it does not matter which way round it was drawn
        c = al.X[:-1].mean(0)
        if np.cross(al.X[:-1] - c, al.X[1:] - c).sum(0) @ al.N.mean(0) < 0:
            al = Along(Surface.of(part), np.asarray(line, float)[::-1], al.reach, look)
    return _divided(part, w, al, "the line does not divide the part; close it, or let it run from border to border. Across a steep step: punch()")


@kept
def punch(part: Part, g: Ground, outline, deep: float | None = None) -> tuple[Part, Part]:
    """Cuts straight in, like a cookie cutter: outline is a flat drawing on the ground g, and everything in it is cut out, over steps, ribs and pressed panels, down to ``deep``
    metres below the lowest place of the surface there. Gives (what lies outside, what lay inside), as cut() does."""
    if not isinstance(g, Ground):
        raise ShapeError("punch: give it a ground(part, look) and a flat outline on it")
    ring = np.asarray(outline, float)
    if ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3:
        raise ShapeError("punch: outline is a flat drawing, (n, 2)")
    ring = ring if L.area2(ring) > 0 else ring[::-1]
    size = float(np.linalg.norm(part.size))
    H = Ground(part, g.z, g.o, g.y)._find(L.fill(ring, step=float(np.ptp(ring, axis=0).max()) / 12)[0])[0]      # the part as it is now, pressed or not
    floor = float(np.nanmin(H)) - (deep if deep is not None else max(0.01 * size, 0.002))
    return _divided(part, Work(part), Straight(g, ring, floor), "punch: it does not go all the way through the surface; give a larger deep, or keep the outline on the part")


def _divided(part: Part, w: Work, al: Along, why: str) -> tuple[Part, Part]:
    _refined(w, al, np.zeros(1), min(L.tolerance() / 2, al.extent / 200))
    g = al.ask(w.P)
    g = w.slice(np.where(np.isfinite(g), g, 1e3), lambda P: np.nan_to_num(al.ask(P), nan=1e3), 5e-6)
    on = g == 0
    if not on.any():
        raise ShapeError("cut: the line does not cross the part")
    lab = _parts_of(w, on)
    mid, touch = g[w.T].sum(1), on[w.T].sum(1) == 2
    left = np.unique(lab[touch & (mid > 0)])
    right = np.unique(lab[touch & (mid < 0)])
    both = np.intersect1d(left, right)
    if len(both):
        raise ShapeError(why)
    m = np.isin(lab, left)
    keep = Work.__new__(Work)
    out = []
    for mask in (~m, m):
        keep.__dict__.update(w.__dict__)
        keep.T, keep.own = w.T[mask], w.own[mask]
        out.append(_calm(keep.part(), part) if mask.any() else Part())
    return out[0], out[1]


# ------------------------------------------------------------------ borders


@dataclass
class Rim:
    """A border of an open sheet: its places in order (the surface on the left when seen from outside), which way the surface looks there, and does it close."""

    points: np.ndarray
    out: np.ndarray
    closed: bool

    @property
    def length(self) -> float:
        return L.length(self.points, self.closed)


def rims(part: Part, near=None) -> list[Rim]:
    """The borders of a part, the longest first; near: only the one closest to this place."""
    n = part.one().nets
    P, N, T, k = np.concatenate([x.P for x in n]), np.concatenate([x.N for x in n]), [], 0
    for x in n:
        T.append(x.T + k)
        k += len(x.P)
    T = np.concatenate(T)
    w = welded(P)
    t = w[T]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    K = int(w.max()) + 1
    a, b = t.ravel(), np.roll(t, -1, 1).ravel()
    lone = ~np.isin(a.astype(np.int64) * K + b, b.astype(np.int64) * K + a)
    nxt: dict[int, list[int]] = {}
    for i, j in zip(a[lone].tolist(), b[lone].tolist()):
        nxt.setdefault(i, []).append(j)
    X, M = np.zeros((K, 3)), np.zeros((K, 3))
    X[w] = P
    np.add.at(M, w, N)
    M = unit(M)
    starts = set(nxt) - {j for v in nxt.values() for j in v}
    out = []
    while nxt:
        s = next(iter(starts & set(nxt)), None)
        s = next(iter(nxt)) if s is None else s
        row = [s]
        while row[-1] in nxt:
            v = nxt[row[-1]]
            j = v.pop()
            if not v:
                del nxt[row[-1]]
            row.append(j)
            if j == s:
                break
        shut = row[0] == row[-1] and len(row) > 3
        i = np.array(row[:-1] if shut else row)
        if len(i) > 1:
            out.append(Rim(X[i], M[i], shut))
    out.sort(key=lambda r: -r.length)
    if near is not None:
        out.sort(key=lambda r: np.linalg.norm(r.points - np.asarray(near, float), axis=1).min())
        return out[:1]
    return out


def thick(part: Part, t: float, round: bool = True, inner: str | None = None) -> Part:  # noqa: A002
    """Gives a sheet its thickness inwards: the back, and a (rounded) border all round. inner: what the back is made of, if not the same."""
    w = Work(part)
    N = w.mean_normals()
    back = Work.__new__(Work)
    back.__dict__.update(w.__dict__)
    back.X, back.T = w.X.copy(), w.T[:, ::-1]
    back.X[:, :3] = w.P - N * t
    back.X[:, 3:6] = -w.N
    b = back.part()
    if inner:
        b = Part([Net(n.P, n.N, n.T, n.UV, inner, n.C) for n in b.nets])
    out = [*part.nets, *b.nets]
    name = part.nets[0].stuff
    for r in rims(part):
        P, U = r.points, r.out
        f = unit((np.roll(P, -1, 0) - np.roll(P, 1, 0)) if r.closed else np.gradient(P, axis=0))
        E = unit(np.cross(f, U))                         # away from the sheet
        a = np.linspace(0, np.pi, 5 if round else 2)
        bulge = 0.35 * t if round else 0.0
        V = np.stack([P - U * t * (1 - math.cos(x)) / 2 + E * bulge * math.sin(x) for x in a], 1)
        M = np.stack([unit(U * math.cos(x) + E * max(math.sin(x), 0)) if round else E for x in a], 1)
        q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        uv = np.stack(np.broadcast_arrays(q[:, None], (np.linspace(0, 1, len(a)) * t)[None]), -1)
        if r.closed:
            V, M = np.concatenate([V, V[:1]]), np.concatenate([M, M[:1]])
            uv = np.concatenate([uv, uv[:1] + [q[-1] + np.linalg.norm(P[0] - P[-1]), 0]])
        i = np.arange(V.shape[0] * V.shape[1]).reshape(V.shape[:2])
        p, s, u, v = i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]
        T = np.concatenate([np.stack([p, s, u], -1).reshape(-1, 3), np.stack([p, u, v], -1).reshape(-1, 3)])
        V, M = V.reshape(-1, 3), M.reshape(-1, 3)
        if (dot(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), M[T].sum(1))).sum() < 0:
            T = T[:, ::-1]
        out.append(Net(V, M, T, uv.reshape(-1, 2), name))
    return Part(out)


# ------------------------------------------------------------------ bending


@kept
def move(part: Part, to, tol: float | None = None, turn: float = 9.0, rounds: int = 12) -> Part:
    """Moves every place of a part: ``to(places)`` gives the new ones, (n, 3) for (n, 3). Triangles are divided where the new shape is round, and only as many
    stay as it needs; the surface looks the right way afterwards. For bends, twists, bulges, tapers of your own. tol: metres it may stray from the true shape (None: detail())."""
    from patina.shape.lighter import lighter

    w = Work(part)
    size = float(np.linalg.norm(part.hi - part.lo))
    tol = tol or L.tolerance()
    e = size * 1e-4

    def jac(P):
        return np.stack([(to(P + e * d) - to(P - e * d)) / (2 * e) for d in np.eye(3)], 2)

    def turned(P, N):
        J = jac(P)
        c = np.stack([np.cross(J[:, :, 1], J[:, :, 2]), np.cross(J[:, :, 2], J[:, :, 0]), np.cross(J[:, :, 0], J[:, :, 1])], 2)
        return unit(np.einsum("nij,nj->ni", c, N)) * (-1 if mirrors else 1)

    mirrors = float(np.median(np.linalg.det(jac(w.P)))) < 0          # the new shape is a mirror image: the triangles turn round with it
    for _ in range(rounds):
        A, B, side = w._edges()
        a, b = to(A), to(B)
        bad = np.zeros(len(A), bool)
        for c in (0.5, 0.25, 0.75):
            bad |= np.linalg.norm(to(A * (1 - c) + B * c) - a * (1 - c) - b * c, axis=1) > tol * 0.8
        n = unit(np.cross(B - A, [0.31, 0.52, 0.79]))
        bad |= np.degrees(np.arccos(np.clip(dot(turned(A, n), turned(B, n)), -1, 1))) > turn * 2
        bad &= np.linalg.norm(b - a, axis=1) > 3 * tol
        if not bad.any():
            break
        w.halve(bad, side)
    N, P = turned(w.P, w.N), to(w.P)
    w.X = np.concatenate([P, N, w.X[:, 6:]], 1)
    p = _reversed(w.part()) if mirrors else w.part()
    return lighter(p, tol=tol * 0.4, turn=5.0) if p.triangles > part.triangles else p         # halves cross the bend also where nothing bends


def _reversed(p: Part) -> Part:
    return Part([replace(n, T=n.T[:, ::-1]) for n in p.nets])


@kept
def over(part: Part, g: Ground, tol: float | None = None) -> Part:
    """Lays a flat-built part onto a ground: its x and y are places on the drawing board, its z is the height above the surface."""
    if not isinstance(g, Ground):
        raise ShapeError("over: give it a ground(part, look)")
    w = Work(part)
    tol = tol or L.tolerance()

    def bent(P):
        H, N, _ = g._find(P[:, :2])
        return g.o + P[:, :1] * g.x + P[:, 1:2] * g.y + H[:, None] * g.z + P[:, 2:] * N, N

    for _ in range(10):
        A, B, side = w._edges()
        (a, na), (b, nb), (m, _) = bent(A), bent(B), bent((A + B) / 2)
        d = np.linalg.norm(b - a, axis=1)
        bad = (np.linalg.norm(m - (a + b) / 2, axis=1) > tol) & (d > 6 * tol)
        bad |= (dot(na, nb) < math.cos(math.radians(14))) & (d > 12 * tol)
        if not bad.any():
            break
        w.halve(bad, side)
    P, n = bent(w.P)
    x = unit(g.x - dot(n, g.x)[:, None] * n)             # how the surface leans there turns the part's own directions
    y = np.cross(n, x)
    M = w.N
    N = unit(M[:, :1] * x + M[:, 1:2] * y + M[:, 2:] * n)
    w.X = np.concatenate([P, N, w.X[:, 6:]], 1)
    return w.part()


def wrapped(part: Part, r: float, axis: str = "y") -> Part:
    """Bends a flat-built part (z up) round a cylinder of radius r, so that it lies on its outside: labels on a bottle, plates on a barrel. axis: the direction that stays
    straight, "y" or "x". Lengths along the bend stay true. The origin stays where it is; the middle of the cylinder lies at z = -r."""
    if axis not in ("x", "y"):
        raise ShapeError('wrapped: axis is "x" or "y"')
    i = 0 if axis == "y" else 1

    def to(P):
        Q, a, h = P.copy(), P[:, i] / r, r + P[:, 2]
        Q[:, i], Q[:, 2] = h * np.sin(a), h * np.cos(a) - r
        return Q
    return move(part, to)


Part.over = over
Part.wrapped = wrapped

__all__ = ["Rim", "bead", "crest", "cut", "groove", "move", "over", "press", "punch", "rims", "seam", "step", "thick", "wrapped"]
