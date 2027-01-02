"""Where a thing has outward edges and inward corners, and how far any place on it is from the nearest: two maps in metres, ``edge_convex`` and ``edge_concave``.

    lines = EdgeLines.of([(P, N, T), ...])                       # everything that stands together; metres
    convex, concave = lines.distance(places, looks, lines.pieces(P[T[:, 0]])[triangle])

``patina.mesh.edges`` measures the same two maps from a list of sharp edges that a frozen mesh brings along. This module needs no list: it reads the triangles.

- An **edge** is a hard one (the surface turns by 35 degrees or more at once), or a tight rounding: 35 degrees or more, round a radius of at most ``tight`` metres, with something
  calmer on both sides. The side of a thin pin turns as tightly, but has no calm side, and is no edge. The whole rounding is at distance 0.
- An **inward corner** is the same turned inside out, and also every line where two loose pieces touch or go into each other (a bolt on a plate).
- Distances are straight lines to an edge of the same loose piece that lies along the surface: not one that stands above it or that has an inward corner in front of it.

Numpy and SciPy only: the same on every machine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

FARTHEST = 0.05                                          # metres; the maps end here, as those of patina.mesh.edges do
TIGHT = 0.0015                                           # metres: the largest radius that is an edge
SHARP = math.radians(35)                                 # from this turn on it is an edge
SOFT = math.radians(50)                                  # the same for an edge that is only shaded round
WELD = 5e-6                                              # metres: corners closer than this are one
TOUCH = 3e-4                                             # metres between two pieces that touch: a small rounding at the foot is included
NEXT = 1.5e-4                                            # metres: closer than this, an edge and an inward corner are at the same place
STEPS = 96                                               # triangles that a walk crosses at most
SAMPLES = 3_000_000
LOT = 200_000


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _unit(a):
    return a / np.maximum(np.sqrt(_dot(a, a)), 1e-30)[..., None]


def _pieces(P: np.ndarray, T: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(a number for each place, a number for each triangle: the loose piece it belongs to)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    at = np.unique(np.round(P / WELD).astype(np.int64), axis=0, return_inverse=True)[1].ravel()
    n = int(at.max()) + 1
    F = at[T]
    g = coo_matrix((np.ones(2 * len(F), np.int8), (np.r_[F[:, 0], F[:, 0]], np.r_[F[:, 1], F[:, 2]])), (n, n))
    return at, connected_components(g, directed=False)[1][F[:, 0]]


def _across(F: np.ndarray) -> np.ndarray:
    """(t, 3): the triangle * 3 + side on the other side of each side (corner i to i + 1), -1 at a border and where more than two meet."""
    a, b = F.ravel().astype(np.int64), np.roll(F, -1, 1).ravel().astype(np.int64)
    key = np.minimum(a, b) * (int(F.max()) + 1) + np.maximum(a, b)
    o = np.argsort(key, kind="stable")
    k = key[o]
    first = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
    two = first[np.diff(np.r_[first, len(k)]) == 2]
    out = np.full(len(a), -1)
    x, y = o[two], o[two + 1]
    ok = a[x] == b[y]                                    # both run counter-clockwise, so they go along it in opposite ways
    out[x[ok]], out[y[ok]] = y[ok], x[ok]
    return out.reshape(-1, 3)


class _Walk:
    """Straight on over a net, and how much the surface turns away on the way."""

    def __init__(self, P, N, T, at):
        self.C, self.M = P[T], _unit(N[T])               # places and shaded directions of the corners
        self.f = np.cross(self.C[:, 1] - self.C[:, 0], self.C[:, 2] - self.C[:, 0])
        self.twice = np.sqrt(_dot(self.f, self.f))
        self.f = _unit(self.f)
        self.M = np.where((_dot(self.M, self.f[:, None]) > 0.05)[..., None], self.M, self.f[:, None])
        F = at[T]
        self.good = (self.twice > 1e-14) & (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 2] != F[:, 0])
        self.over = _across(np.where(self.good[:, None], F, F.max() + 1 + np.arange(3 * len(F)).reshape(-1, 3)))
        side = np.roll(self.C, -1, 1) - self.C
        self.side = _unit(side)
        self.out = np.cross(self.side, self.f[:, None])  # in the triangle's plane, away from it over each side
        o = np.where(self.over >= 0, self.over // 3, np.arange(len(T))[:, None])
        self.bend = np.arctan2(_dot(self.f[o], self.out), _dot(self.f[o], self.f[:, None]))      # how the triangles themselves turn over each side, + away

    def shaded(self, t, p):
        """The shaded direction at places p in triangles t."""
        C, f, w = self.C[t], self.f[t], np.maximum(self.twice[t], 1e-30)[:, None]
        u = _dot(np.cross(C[:, 2] - C[:, 1], p - C[:, 1]), f)[:, None] / w
        v = _dot(np.cross(C[:, 0] - C[:, 2], p - C[:, 2]), f)[:, None] / w
        M = self.M[t]
        return _unit(M[:, 0] * u + M[:, 1] * v + M[:, 2] * (1 - u - v))

    def go(self, t, p, d, turned, radius, reach):
        """From p in triangle t in direction d, until the surface is calm, turns inwards, ends, or has turned by more than 200 degrees.
        turned: what it had turned by before. radius: of the bend one starts in. reach: metres after which it is over. Returns (turn, metres until it is calm, was there a calm side)."""
        n = len(t)
        turn, way, calm = np.array(turned, float), np.zeros(n), np.zeros(n, bool)
        flat_way, flat_turn = np.zeros(n), np.zeros(n)
        on = np.arange(n)
        t, p, d = t.copy(), p.copy(), d.copy()
        for _ in range(STEPS):
            if not len(on):
                break
            C, out = self.C[t], self.out[t]
            to = _dot(C - p[:, None], out)                                                       # how far the three sides are, and how quickly one gets there
            fast = _dot(d[:, None], out)
            s = np.where(fast > 1e-9, np.maximum(to, 0) / np.maximum(fast, 1e-9), np.inf)
            i = s.argmin(1)
            s = np.minimum(s[np.arange(len(i)), i], 1.0)
            q = p + d * s[:, None]
            f = self.f[t]
            a, b = self.shaded(t, p), self.shaded(t, q)
            lean = lambda m, d, f: np.arctan2(_dot(m, d), np.maximum(_dot(m, f), 1e-3))          # noqa: E731
            inside = lean(b, d, f) - lean(a, d, f)
            o = self.over[t, i]
            end = o < 0
            t2 = np.where(end, t, o // 3)
            e, g = self.side[t, i], self.out[t, i]
            d2 = np.where(end[:, None], d, _unit(e * _dot(d, e)[:, None] - self.out[t2, o % 3] * _dot(d, g)[:, None]))
            f2 = self.f[t2]
            jump = np.where(end, 0, np.arctan2(_dot(f2, d), _dot(f2, f)) + lean(self.shaded(t2, q), d2, f2) - lean(b, d, f))
            done = np.zeros(len(on), bool)
            for part, long in ((inside, s), (jump, 0 * s)):
                k = on
                fw, ft = flat_way[k] + long, flat_turn[k] + part
                round_ = np.where((way[k] > 0) & (turn[k] > 0.1), way[k] / np.maximum(turn[k], 0.1), radius[k])
                ok = np.abs(ft) <= 0.25 * fw / np.maximum(round_, 1e-9) + 0.03
                got = ~done & ok & (fw >= 0.5 * round_) & (long > 0)
                back = ~done & ~ok & (ft < 0)                                                    # it turns inwards: the edge ended before that
                calm[k[got | back]] = True
                more = ~done & ~ok & ~back
                turn[k[more]] += ft[more]
                way[k[more]] += fw[more]
                keep = ~done & ok
                flat_way[k], flat_turn[k] = np.where(keep, fw, 0), np.where(keep, ft, 0)
                done |= got | back
            calm[on[end]] = True
            done |= end | (turn[on] > math.radians(200)) | (way[on] + flat_way[on] > reach)
            k = ~done
            on, t, p, d = on[k], t2[k], q[k], d2[k]
        return turn, way, calm

    def edges(self, tight: float) -> tuple[np.ndarray, np.ndarray]:
        """What belongs to an outward edge: (triangles that are part of a tight rounding, sides that are an edge as triangle * 3 + side)."""
        reach = 5 * tight
        # hard ones, and steps of a rounding that is shaded flat
        o = self.over
        t, i = np.nonzero((o > np.arange(3 * len(o)).reshape(-1, 3)) & (self.bend > math.radians(5)))
        t2, j = o[t, i] // 3, o[t, i] % 3
        a, b = (_dot(self.M[t, i] + self.M[t, (i + 1) % 3], x) for x in (self.out[t, i], self.f[t]))
        c, e = (_dot(self.M[t2, j] + self.M[t2, (j + 1) % 3], x) for x in (-self.out[t2, j], self.f[t2]))
        turn = self.bend[t, i] + np.arctan2(c, e) - np.arctan2(a, b)                             # with the shading: 0 where it is shaded round
        sure = (turn >= SHARP) | (self.bend[t, i] >= SOFT)
        ask = np.flatnonzero(~sure & (turn > math.radians(5)))
        if len(ask):
            mid = self.C[t[ask], i[ask]] * 0.47 + self.C[t[ask], (i[ask] + 1) % 3] * 0.53
            half = turn[ask] / 2
            A = self.go(t[ask], mid - self.out[t[ask], i[ask]] * 1e-9, -self.out[t[ask], i[ask]], half, np.full(len(ask), tight / 2), reach)
            B = self.go(t2[ask], mid - self.out[t2[ask], j[ask]] * 1e-9, -self.out[t2[ask], j[ask]], half, np.full(len(ask), tight / 2), reach)
            sure[ask] = self._tight(A, B, tight)
        lines = t[sure] * 3 + i[sure]
        # roundings that are shaded round: the direction in which each triangle bends most
        x = self.side[:, 0]
        y = np.cross(self.f, x)
        E = np.stack([self.C[:, 1] - self.C[:, 0], self.C[:, 2] - self.C[:, 0]], 1)
        D = np.stack([self.M[:, 1] - self.M[:, 0], self.M[:, 2] - self.M[:, 0]], 1)
        U = np.stack([_dot(E, x[:, None]), _dot(E, y[:, None])], -1)
        V = np.stack([_dot(D, x[:, None]), _dot(D, y[:, None])], -1)
        det = U[:, 0, 0] * U[:, 1, 1] - U[:, 0, 1] * U[:, 1, 0]
        ok = self.good & (np.abs(det) > 1e-16)
        S = np.zeros((len(x), 2, 2))
        S[ok] = np.linalg.solve(U[ok], V[ok])
        S = (S + S.transpose(0, 2, 1)) / 2
        m, r = (S[:, 0, 0] + S[:, 1, 1]) / 2, np.hypot((S[:, 0, 0] - S[:, 1, 1]) / 2, S[:, 0, 1])
        k = np.flatnonzero(ok & (m + r > 0.5 / tight))
        w = 0.5 * np.arctan2(2 * S[k, 0, 1], S[k, 0, 0] - S[k, 1, 1])
        d = x[k] * np.cos(w)[:, None] + y[k] * np.sin(w)[:, None]
        mid = _dot(self.C[k].transpose(0, 2, 1), np.array([0.35, 0.34, 0.31]))
        A, B = (self.go(k, mid, x, np.zeros(len(k)), 1 / (m + r)[k], reach) for x in (d, -d))
        return k[self._tight(A, B, tight)], lines

    @staticmethod
    def _tight(A, B, tight):
        turn, way = A[0] + B[0], A[1] + B[1]
        return A[2] & B[2] & (turn >= SHARP) & (turn < math.radians(200)) & (way <= tight * turn * 1.15)


class _Faces:
    """Triangles ready to be asked for their nearest place; one whose second and third corner are the same is a line."""

    def __init__(self, C):
        self.a, self.b, self.c = C[:, 0], C[:, 1], C[:, 2]
        self.u, self.v, self.w = self.b - self.a, self.c - self.a, self.c - self.b
        self.uu, self.uv, self.vv = _dot(self.u, self.u), _dot(self.u, self.v), _dot(self.v, self.v)
        self.ww = _dot(self.w, self.w)
        d = self.uu * self.vv - self.uv * self.uv
        self.line = (self.ww < 1e-24) | (d <= 1e-10 * self.uu * self.vv)
        self.per = 1 / np.where(self.line, 1, np.maximum(d, 1e-40))

    def nearest(self, p, i):
        """The place on triangle i (n,) that is nearest to p (n, 3)."""
        x = p - self.a[i]
        pu, pv = _dot(x, self.u[i]), _dot(x, self.v[i])
        s = (self.vv[i] * pu - self.uv[i] * pv) * self.per[i]
        t = (self.uu[i] * pv - self.uv[i] * pu) * self.per[i]
        out = self.a[i] + self.u[i] * s[:, None] + self.v[i] * t[:, None]
        k = np.flatnonzero((s < 0) | (t < 0) | (s + t > 1) | self.line[i])
        if not len(k):
            return out
        p, j = p[k], i[k]
        best = self.a[j] + self.u[j] * np.clip(pu[k] / np.maximum(self.uu[j], 1e-30), 0, 1)[:, None]
        r = np.flatnonzero(~self.line[j] | (self.ww[j] > 1e-24))
        if len(r):
            p, j = p[r], j[r]
            q = best[r]
            far = _dot(p - q, p - q)
            for o, e, ee in ((self.a, self.v, self.vv), (self.b, self.w, self.ww)):
                z = o[j] + e[j] * np.clip(_dot(p - o[j], e[j]) / np.maximum(ee[j], 1e-30), 0, 1)[:, None]
                f = _dot(p - z, p - z)
                q = np.where((f < far)[:, None], z, q)
                far = np.minimum(f, far)
            best[r] = q
        out[k] = best
        return out


@dataclass
class Marks:
    """What a distance is measured to: triangles (a line is one without width), found through places on them."""

    C: np.ndarray                                        # (m, 3, 3)
    piece: np.ndarray                                    # (m,)
    at: np.ndarray                                       # (s, 3) places on them
    of: np.ndarray                                       # (s,) which one
    _ready: tuple | None = field(default=None, repr=False)

    @classmethod
    def of_corners(cls, C, piece, step: float) -> Marks:
        """Places no more than step apart along the longest side of each."""
        if not len(C):
            return cls(np.zeros((0, 3, 3)), np.zeros(0, int), np.zeros((0, 3)), np.zeros(0, int))
        E = np.roll(C, -1, 1) - C
        i = _dot(E, E).argmax(1)
        r = np.arange(len(C))
        a, b, c = C[r, i], C[r, (i + 1) % 3], C[r, (i + 2) % 3]
        long = np.sqrt(_dot(b - a, b - a))
        step = max(step, float(long.sum()) / SAMPLES)
        n = np.ceil(long / step).astype(int) + 1
        k = np.repeat(r, n)
        u = ((np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[k])[:, None]
        top = np.clip(_dot(c - a, b - a) / np.maximum(long**2, 1e-30), 0.01, 0.99)[k, None]
        high = np.minimum(u / top, (1 - u) / (1 - top))                                          # half way up to the third corner
        base = a[k] + (b - a)[k] * u
        return cls(C, np.asarray(piece), base + (c[k] - a[k] - (b - a)[k] * top) * high / 2, k)

    def __len__(self) -> int:
        return len(self.C)

    def ready(self, apart: float):
        """(search tree of the places, with the pieces so far apart; the triangles): made once, a model with thirty stuffs asks thirty times."""
        from scipy.spatial import cKDTree

        if self._ready is None or self._ready[0] != apart:
            self._ready = apart, cKDTree(np.c_[self.at, self.piece[self.of] * apart], balanced_tree=False), _Faces(self.C)
        return self._ready[1:]


@dataclass
class EdgeLines:
    convex: Marks
    concave: Marks
    corners: np.ndarray                                  # every corner of the thing, and its piece
    piece: np.ndarray
    size: float
    step: float                                          # metres between the places on the marks
    touch: Marks | None = None                           # of the inward corners those where another loose piece touches

    @classmethod
    def of(cls, whole: list, tight: float = TIGHT, step: float = 5e-4) -> EdgeLines:
        """whole: [(P, N, T), ...], places, shaded directions, triangles (counter-clockwise from outside). N may be None: shaded flat."""
        flat = [(np.asarray(P, float), None if N is None else np.asarray(N, float), np.asarray(T, np.int64)) for P, N, T in whole if len(T)]
        flat = [(P, N, T) if N is not None else (P[T].reshape(-1, 3), np.repeat(_unit(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])), 3, 0), np.arange(3 * len(T)).reshape(-1, 3))
                for P, N, T in flat]
        first = np.cumsum([0] + [len(x[0]) for x in flat])
        P, N = np.concatenate([x[0] for x in flat]), np.concatenate([x[1] for x in flat])
        T = np.concatenate([x[2] + o for x, o in zip(flat, first)])
        at, piece = _pieces(P, T)
        size = float(np.linalg.norm(np.ptp(P, axis=0)))
        out = []
        for inward in (False, True):
            t = T[:, ::-1] if inward else T
            tri, side = _Walk(P, -N if inward else N, t, at).edges(tight)
            a, b = P[t[side // 3, side % 3]], P[t[side // 3, (side % 3 + 1) % 3]]
            C = np.concatenate([P[t[tri]], np.stack([a, b, b], 1)])
            who = np.r_[piece[tri], piece[side // 3]]
            if inward:
                q, along, x, y = touching(P, T, piece, step)
                half = along * (step / 2)
                line = np.stack([q - half, q + half, q + half], 1)
                touch = Marks.of_corners(np.concatenate([line, line]), np.r_[x, y], step)
                C, who = np.concatenate([C, line, line]), np.r_[who, x, y]
            out.append(Marks.of_corners(C, who, step))
        used = np.unique(T, return_index=True)
        return cls(out[0], out[1], P[used[0]], piece[used[1] // 3], size, step, touch)

    def pieces(self, corners) -> np.ndarray:
        """The loose piece that each of these corners of the thing belongs to."""
        from scipy.spatial import cKDTree

        return self.piece[cKDTree(self.corners).query(np.asarray(corners, float))[1]]

    def distance(self, places, looks, piece=None, farthest: float = FARTHEST) -> tuple[np.ndarray, np.ndarray]:
        """(edge_convex, edge_concave) in metres at places (n, 3) where the surface looks to looks (n, 3), at most farthest.
        piece: the number of the loose piece of each, from pieces(); None: the edges of all pieces count."""
        p, n = np.asarray(places, float), _unit(np.asarray(looks, float))
        near = self._nearest(self.concave, p, -n, piece, farthest, None)
        out = self._nearest(self.convex, p, n, piece, farthest, near)
        return tuple(np.sqrt(_dot(q - p, q - p)).clip(0, farthest).astype(np.float32) for q in (out, near))

    def touched(self, places, looks, piece, farthest: float = FARTHEST) -> np.ndarray:
        """Metres from places (n, 3) to where another loose piece touches the one they are on: a bolt, a washer, a pin. Not the inward corners of the piece itself."""
        p, n = np.asarray(places, float), _unit(np.asarray(looks, float))
        q = self._nearest(self.touch, p, -n, piece, farthest, None)
        return np.sqrt(_dot(q - p, q - p)).clip(0, farthest).astype(np.float32)

    def _nearest(self, m: Marks, p, n, piece, farthest: float, before) -> np.ndarray:
        """The nearest place on the marks; a place `farthest` away where there is none. before: what may lie in front of it."""
        out = p + n * farthest * 2
        if not len(m):
            return out
        apart = 0.0 if piece is None else 4 * (self.size + farthest)                             # every piece in a world of its own
        tree, faces = m.ready(apart)
        left, k = np.arange(len(p)), 6
        while len(left) and k <= 96:
            again = []
            for lot in np.array_split(left, max(1, len(left) * k // (6 * LOT))):
                x, d = p[lot], n[lot]
                far, i = tree.query(np.c_[x, (np.zeros(len(lot)) if piece is None else piece[lot] * apart)], k=k, distance_upper_bound=farthest * 1.01, workers=-1)
                best, at = np.full(len(lot), np.inf), np.zeros((len(lot), 3))
                for j in range(k):                                                               # the nearest first; a place on a triangle is hardly nearer than its neighbours on the list
                    r = np.flatnonzero(np.isfinite(far[:, j]) & (far[:, j] < best + self.step) & ((best == np.inf) | (best < 8 * self.step)))
                    if not len(r):
                        break
                    of = m.of[i[r, j]]
                    if j:                                                                        # the same triangle again
                        r = r[of != m.of[i[r, j - 1]]]
                        of = m.of[i[r, j]]
                    q = faces.nearest(x[r], of)
                    v = q - x[r]
                    l = np.sqrt(_dot(v, v))  # noqa: E741
                    ok = (l < best[r]) & (_dot(v, d[r]) <= 0.35 * l + 2e-5)                      # it does not stand above the surface here
                    if before is not None:
                        b = before[lot[r]] - x[r]
                        bl = np.sqrt(_dot(b, b))
                        ok &= ~((bl < l + 2 * NEXT) & (_dot(b, v) > 0.8 * bl * l))               # nothing turned inwards on the way, or right there: the foot of a piece is no edge
                        ok &= ~((bl < 2 * NEXT) & (l < 4 * NEXT))
                    r = r[ok]
                    best[r], at[r] = l[ok], q[ok]
                got = np.isfinite(best)
                out[lot[got]] = at[got]
                again.append(lot[~got & np.isfinite(far[:, -1])])                                # all of them were refused, and there are more
            left, k = np.concatenate(again), k * 4
        return out


def _company(S, who, near: float) -> np.ndarray:
    """Which places have one of another piece within `near`, or may have. Two that are so close share a cell in one of eight grids, each moved by half a cell."""
    out, size, least, most = np.zeros(len(S), bool), 1 << 23, np.empty(1 << 23, who.dtype), np.empty(1 << 23, who.dtype)
    X = (S - S.min(0)) / (2 * near)
    for k in range(8):
        c = (X + np.array([k & 1, k >> 1 & 1, k >> 2]) / 2).astype(np.int64)
        c = (c[:, 0] * 73856093 ^ c[:, 1] * 19349663 ^ c[:, 2] * 83492791) & (size - 1)
        least.fill(np.iinfo(who.dtype).max)
        most.fill(-1)
        np.minimum.at(least, c, who)
        np.maximum.at(most, c, who)
        out |= least[c] != most[c]
    return out


def touching(P, T, piece, step: float):
    """Where loose pieces touch or go into each other: (places on those lines, their direction, the one piece, the other)."""
    from scipy.spatial import cKDTree

    none = np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, int), np.zeros(0, int)
    many = int(piece.max()) + 1
    if many < 2:
        return none
    C = P[T]
    e1, e2 = C[:, 1] - C[:, 0], C[:, 2] - C[:, 0]
    f = np.cross(e1, e2)
    area = np.sqrt(_dot(f, f)) / 2
    f = _unit(f)
    step = max(step, math.sqrt(area.sum() / SAMPLES))
    ends = np.cumsum(area)
    m = max(1, int(ends[-1] / step**2))
    i = np.minimum(np.searchsorted(ends, (np.arange(m) + 0.5) * ends[-1] / m), len(C) - 1)
    a = np.arange(m)
    u, v = (a * 0.7548776662466927 + 0.5) % 1.0, (a * 0.5698402909980532 + 0.5) % 1.0
    u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
    S, who = C[i, 0] + e1[i] * u[:, None] + e2[i] * v[:, None], piece[i]
    few = _company(S, who, 2.5 * step)                   # all others are far from every other piece
    S, who, i = S[few], who[few], i[few]
    got, faces = [], _Faces(C)
    for bit in range(max(1, int(many - 1).bit_length())):                                        # two pieces differ in at least one bit of their numbers
        one = (who >> bit & 1) == 1
        x, y = np.flatnonzero(one), np.flatnonzero(~one)
        if not len(x) or not len(y):
            continue
        for x, y in ((x, y), (y, x)):  # noqa: B020
            far, j = cKDTree(S[y]).query(S[x], k=6, distance_upper_bound=2.5 * step, workers=-1)
            r, c = np.nonzero(np.isfinite(far))
            s, t = i[x[r]], i[y[j[r, c]]]                                                        # a triangle of each
            line = np.cross(f[s], f[t])
            ll = _dot(line, line)
            k = ll > 0.04                                                                        # 12 degrees: not two faces that lie on each other
            s, t, line, p = s[k], t[k], line[k] / np.sqrt(ll[k])[:, None], S[x[r[k]]]
            # the place nearest to p where the planes of both meet
            h = _dot(p - C[t, 0], f[t])
            w = np.cross(line, f[s])                                                             # in the first plane, straight to the line
            q = p - w * (h / _dot(w, f[t]))[:, None]
            ok = np.sqrt(_dot(q - p, q - p)) < 3 * step
            s, t, line, q = s[ok], t[ok], line[ok], q[ok]
            z, w = faces.nearest(q, s) - q, faces.nearest(q, t) - q
            ok = np.maximum(_dot(z, z), _dot(w, w)) < TOUCH**2
            got.append((q[ok], line[ok], piece[s[ok]], piece[t[ok]]))
    if not got:
        return none
    q, line, a, b = (np.concatenate([g[k] for g in got]) for k in range(4))
    a, b = np.minimum(a, b), np.maximum(a, b)
    key = np.c_[np.round(q / (step / 3)).astype(np.int64), a, b]
    k = np.unique(key, axis=0, return_index=True)[1]
    return q[k], line[k], a[k], b[k]


__all__ = ["FARTHEST", "TIGHT", "EdgeLines", "Marks", "touching"]
