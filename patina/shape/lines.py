"""Outlines and lines: the drawings that everything else is made from.

An outline is a closed row of points (n, 2) in metres, counter-clockwise, the last one not repeated. A line is an open row of points, flat (n, 2) or in space (n, 3).
"""

from __future__ import annotations

import math

import numpy as np

from patina.shape.net import ShapeError, cross2, dot, unit

DETAIL = 0.0003                                          # metres that a round thing may stray from its true curve
_detail = [DETAIL]


def detail(tol: float = DETAIL) -> None:
    """How finely round things are made from here on: metres that they may stray from the true curve. 0.0003 suits things of 0.3 to 1.5 m that are looked at closely;
    0.0001 a pistol or a watch, 0.001 a car, 0.002 a house. Finished parts are made lighter within about as much. Call it first in build()."""
    if not 1e-6 <= tol <= 1.0:
        raise ShapeError(f"detail({tol}): metres that a curve may be off, from 0.000001 to 1")
    _detail[0] = float(tol)


def tolerance() -> float:
    return _detail[0]


def steps(r: float, degrees: float = 360.0, least: int = 1) -> int:
    """How many straight pieces an arc of radius r needs. Seen close up, corners show long before a curve is off by much, so that larger ones never turn by more than 15 degrees at once."""
    r = max(abs(float(r)), 1e-9)
    most = 36.0 if r < 8 * _detail[0] else 22.5 if r < 25 * _detail[0] else 15.0
    a = math.degrees(2 * math.acos(max(-1.0, 1 - min(_detail[0] / r, 1.0))))
    return max(least, math.ceil(abs(degrees) / min(max(a, 3.0), most) - 1e-6))


# ------------------------------------------------------------------ outlines


def circle(r: float, at=(0.0, 0.0), n: int | None = None, first: float = 0.0) -> np.ndarray:
    """A circle; n: with so many corners (else as many as it needs), first: where the first one lies, degrees."""
    n = n or steps(r, 360, 8)
    a = math.radians(first) + np.arange(n) * 2 * np.pi / n
    return np.stack([at[0] + r * np.cos(a), at[1] + r * np.sin(a)], 1)


def ellipse(a: float, b: float, at=(0.0, 0.0), n: int | None = None) -> np.ndarray:
    """An ellipse; a, b: half its width and half its height."""
    return circle(1.0, n=n or steps(max(a, b), 360, 12)) * [a, b] + np.asarray(at, float)


def ring(w: float, d: float, z: float = 0.0, square: float = 3.2, n: int = 20, at=(0.0, 0.0)) -> np.ndarray:
    """A line of a sketch: n places round a body at height z, w wide and d deep, for Cage().rows([...], closed=True). square: 2 = an ellipse, 3.2 = a loaf, 5 = a box with round
    corners, 8 = nearly sharp corners. It starts in the middle of the front (-y) and runs to the right as seen from outside. The places lie closer together where it bends,
    and rings of the same n fit onto each other: that keeps the sheet calm. n: a multiple of 4."""
    t = np.arange(n) * 2 * np.pi / n - np.pi / 2
    c, s = np.cos(t).round(12), np.sin(t).round(12)
    return np.stack([at[0] + w / 2 * np.sign(c) * np.abs(c) ** (2 / square), at[1] + d / 2 * np.sign(s) * np.abs(s) ** (2 / square), np.full(n, float(z))], 1)


def arc(r: float, start: float, end: float, at=(0.0, 0.0), n: int | None = None) -> np.ndarray:
    """A line along a circle, from one angle to another (degrees, 0 = to the right, 90 = up)."""
    a = np.radians(np.linspace(start, end, (n or steps(r, end - start)) + 1))
    return np.stack([at[0] + r * np.cos(a), at[1] + r * np.sin(a)], 1)


def rect(w: float, h: float, r=0.0, at=(0.0, 0.0)) -> np.ndarray:
    """w wide, h high, round its middle. r: radius of the corners, one or four (lower left, lower right, upper right, upper left)."""
    x, y = w / 2, h / 2
    P = np.array([[-x, -y], [x, -y], [x, y], [-x, y]]) + np.asarray(at, float)
    return rounded(P, r) if np.any(np.asarray(r) > 0) else P


def ngon(n: int, r: float, corner: float = 0.0, at=(0.0, 0.0), first: float = 0.0) -> np.ndarray:
    """A regular polygon; r reaches to its corners."""
    P = circle(r, at, n, first)
    return rounded(P, corner) if corner else P


def slot(length: float, w: float, at=(0.0, 0.0), turn: float = 0.0) -> np.ndarray:
    """A long hole with round ends, ``length`` over all."""
    P = rect(max(length, w), w, w / 2 * 0.9999)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return P @ np.array([[c, s], [-s, c]]) + np.asarray(at, float)


def outline(points, r=0.0) -> np.ndarray:
    """A closed outline through these corners, whichever way they run. r: radius of its corners, one for all or one for each."""
    P = np.asarray(points, float)
    if P.ndim != 2 or P.shape[1] != 2 or len(P) < 3:
        raise ShapeError("outline: give at least three points (x, y)")
    if np.allclose(P[0], P[-1]):
        P = P[:-1]
    r = np.broadcast_to(np.asarray(r, float), (len(P),))
    if area2(P) < 0:
        P, r = P[::-1], r[::-1]
    return rounded(P, r) if np.any(r > 0) else P.copy()


def mirrored(half) -> np.ndarray:
    """A closed outline from its right half: a line from the lowest point on the middle line (x = 0) up to the highest."""
    H = np.asarray(half, float)
    L = H[::-1] * [-1, 1]
    keep = np.abs(L[:, 0]) > 1e-9
    return outline(np.concatenate([H, L[keep]]))


def area2(P) -> float:
    """Area of an outline; negative when it runs clockwise."""
    P = np.asarray(P, float)
    return float(0.5 * np.sum(cross2(P, np.roll(P, -1, 0))))


def rounded(points, r, closed: bool = True, n: int | None = None) -> np.ndarray:
    """Round corners: r one radius, or one for each point. Works for closed outlines and for open lines, flat or in space."""
    P = np.asarray(points, float)
    R = np.broadcast_to(np.asarray(r, float), (len(P),))
    out = []
    for i in range(len(P)):
        b = P[i]
        if not closed and i in (0, len(P) - 1):
            out.append(b)
            continue
        u, v = P[i - 1] - b, P[(i + 1) % len(P)] - b
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if R[i] <= 0 or lu < 1e-12 or lv < 1e-12:
            out.append(b)
            continue
        u, v = u / lu, v / lv
        th = math.acos(float(np.clip(u @ v, -1, 1)))     # angle between the two sides
        if th > math.pi - 0.02 or th < 0.02:
            out.append(b)
            continue
        t = min(R[i] / math.tan(th / 2), lu * 0.4999, lv * 0.4999)
        rr = t * math.tan(th / 2)
        w = unit(u + v)
        c = b + w * rr / math.sin(th / 2)
        k = n or steps(rr, 180 - math.degrees(th))
        p, q = b + u * t - c, b + v * t - c              # along the arc from p to q round c
        a = math.pi - th
        for j in range(k + 1):
            s = j / k
            out.append(c + (p * math.sin((1 - s) * a) + q * math.sin(s * a)) / math.sin(a) if math.sin(a) > 1e-6 else c + p + (q - p) * s)
    O = np.array(out)
    keep = np.r_[True, np.linalg.norm(np.diff(O, axis=0), axis=1) > 1e-9]
    O = O[keep]
    return O[:-1] if closed and len(O) > 3 and np.linalg.norm(O[0] - O[-1]) < 1e-9 else O


def curve(points, closed: bool = False, n: int | None = None, step: float | None = None) -> np.ndarray:
    """A smooth line through all the points, flat or in space. It has as many points as its bends need; n or step (metres) set the number by hand."""
    from scipy.interpolate import CubicSpline

    P = np.asarray(points, float)
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-9]
    P = P[keep]
    if closed and np.linalg.norm(P[0] - P[-1]) < 1e-9:
        P = P[:-1]
    if len(P) < 3:
        return evenly(P, step=step, n=n) if (step or n) and len(P) == 2 else P
    Q = np.concatenate([P, P[:1]]) if closed else P
    t = np.r_[0, np.cumsum(np.sqrt(np.linalg.norm(np.diff(Q, axis=0), axis=1)))]                 # square roots: no loops where the points crowd
    f = CubicSpline(t, Q, bc_type="periodic" if closed else "natural")
    if n or step:
        X = f(np.linspace(0, t[-1], max(200, 40 * len(Q))))
        X = evenly(X, n=n, step=step)
    else:
        T = np.unique(np.concatenate([np.linspace(a, b, 33) for a, b in zip(t, t[1:])]))
        X = simple(f(T), _detail[0], 20.0)
    return X[:-1] if closed else X


def simple(X: np.ndarray, tol: float, turn: float = 1e9) -> np.ndarray:
    """A line with only the points it needs: straight pieces stay within tol of it and turn no more than ``turn`` degrees each."""
    X = np.asarray(X, float)
    d = unit(np.diff(X, axis=0))
    a = np.r_[0, np.cumsum(np.degrees(np.arccos(np.clip(dot(d[1:], d[:-1]), -1, 1))))]            # how far the line has turned so far
    out, i = [0], 0
    while i < len(X) - 1:
        lo, hi, best = i + 1, len(X) - 1, i + 1
        while lo <= hi:                                  # the farthest point that one straight piece can reach
            j = (lo + hi) // 2
            e = X[j] - X[i]
            L = np.linalg.norm(e)
            D = X[i:j + 1] - X[i]
            off = np.linalg.norm(D - np.outer(D @ e / max(L, 1e-30) ** 2, e), axis=1).max()
            if off <= tol and a[j - 1] - a[i] <= turn:
                best, lo = j, j + 1
            else:
                hi = j - 1
        out.append(best)
        i = best
    if len(out) > 3:                                     # the last piece may be very short: share it out
        out[-2] = (out[-3] + out[-1]) // 2 if out[-1] - out[-2] < 0.4 * (out[-2] - out[-3]) else out[-2]
    return X[out]


def length(line, closed: bool = False) -> float:
    """How long a line is, metres."""
    P = np.asarray(line, float)
    return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum() + (np.linalg.norm(P[0] - P[-1]) if closed else 0))


def evenly(line, step: float | None = None, n: int | None = None) -> np.ndarray:
    """Points along a line at even distances, both ends kept: n of them, or ``step`` metres apart (or a little less)."""
    P = np.asarray(line, float)
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    n = n or max(2, math.ceil(q[-1] / step - 1e-6) + 1)
    t = np.linspace(0, q[-1], n)
    return np.stack([np.interp(t, q, P[:, i]) for i in range(P.shape[1])], 1)


def finer(P, step: float, closed: bool = True) -> np.ndarray:
    """The same outline with a point at least every ``step`` metres; all its own points stay."""
    P = np.asarray(P, float)
    out = []
    for a, b in zip(P, np.roll(P, -1, 0) if closed else P[1:]):
        k = max(1, math.ceil(np.linalg.norm(b - a) / step - 1e-6))
        out.append(a + (b - a) * (np.arange(k) / k)[:, None])
    return np.concatenate(out if closed else [*out, P[-1:]])


def grown(P, d: float) -> np.ndarray:
    """The outline moved outwards by d metres, inwards when d is negative; corners stay sharp. It keeps its number of points: where the inside gets too narrow
    for a rounding, several points fall together."""
    P = np.asarray(P, float)
    if not d:
        return P.copy()
    if area2(P) < 0:
        return grown(P[::-1], d)[::-1]
    e = np.roll(P, -1, 0) - P                            # side i runs from point i to i + 1
    L = np.linalg.norm(e, axis=1)
    u = unit(e)
    out = np.stack([u[:, 1], -u[:, 0]], 1)
    n = len(P)
    alive = [i for i in range(n) if L[i] > 1e-12]

    def meet(i, j):
        """Where the moved sides i and j (the next one) cross."""
        c = u[i, 0] * u[j, 1] - u[i, 1] * u[j, 0]
        a, b = P[i] + out[i] * d, P[j] + out[j] * d
        if abs(c) < 1e-4:                                # nearly one straight line
            return P[j] + unit(out[i] + out[j]) * d if i != j else a
        t = ((b - a)[0] * u[j, 1] - (b - a)[1] * u[j, 0]) / c
        X = a + u[i] * t
        far = np.linalg.norm(X - P[j])
        return P[j] + (X - P[j]) * min(1.0, 4 * abs(d) / far) if far > 4 * abs(d) and (j - i) % n == 1 else X

    while len(alive) > 3:                                # sides that turned round when they moved vanish, their neighbours meet instead
        K = len(alive)
        X = np.array([meet(alive[k - 1], alive[k]) for k in range(K)])          # start of side alive[k]
        back = [dot(X[(k + 1) % K] - X[k], u[alive[k]]) for k in range(K)]
        k = int(np.argmin(back))
        if back[k] >= -1e-12:
            break
        alive.pop(k)
    K = len(alive)
    X = np.array([meet(alive[k - 1], alive[k]) for k in range(K)])
    Q, k = np.empty_like(P), 0
    where = np.searchsorted(alive, np.arange(n))         # point i starts side i; a side that is gone starts where the next living one does
    for i in range(n):
        k = where[i] % K
        Q[i] = X[k]
    return Q


def inside(points, ring) -> np.ndarray:
    """Which of the points lie inside a closed outline."""
    p, a = np.asarray(points, float).reshape(-1, 2), np.asarray(ring, float)
    b = np.roll(a, -1, 0)
    odd = np.zeros(len(p), bool)
    for i in range(0, len(p), 4096):
        x, y = p[i:i + 4096, :1], p[i:i + 4096, 1:]
        with np.errstate(divide="ignore", invalid="ignore"):
            c = ((a[:, 1] > y) != (b[:, 1] > y)) & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0])
        odd[i:i + 4096] = c.sum(1) % 2 == 1
    return odd


def meet(a, b, near: float = 1e-6) -> np.ndarray | None:
    """A place where two closed outlines cross or touch, or None."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if (a.max(0) + near < b.min(0)).any() or (b.max(0) + near < a.min(0)).any():
        return None
    for p, q in ((a, b), (b, a)):
        d = to_line(p, q, True)
        if d.min() < near:
            return p[d.argmin()]
    e, f = np.roll(a, -1, 0) - a, np.roll(b, -1, 0) - b
    side = lambda p, d, x: d[:, 0] * (x[..., 1] - p[:, 1]) - d[:, 1] * (x[..., 0] - p[:, 0])  # noqa: E731
    of_b, of_a = side(a, e, b[:, None]), side(b, f, a[:, None])                      # (b, a) and (a, b): on which side of the other's lines the corners lie
    k = np.argwhere((of_b * np.roll(of_b, -1, 0) < 0) & (of_a * np.roll(of_a, -1, 0) < 0).T)
    if not len(k):
        return None
    j, i = k[0]
    t = of_a[i, j] / (of_a[i, j] - of_a[(i + 1) % len(a), j])
    return a[i] + t * e[i]


def to_line(points, line, closed: bool = False) -> np.ndarray:
    """Distance of points to a line (its straight pieces), flat or in space."""
    p, a = np.asarray(points, float), np.asarray(line, float)
    b = np.roll(a, -1, 0) if closed else a[1:]
    a = a if closed else a[:-1]
    e, out = b - a, np.empty(len(p))
    ee = np.maximum(dot(e, e), 1e-30)
    for i in range(0, len(p), 2048):
        d = p[i:i + 2048, None] - a
        t = np.clip(dot(d, e) / ee, 0, 1)
        out[i:i + 2048] = np.linalg.norm(d - t[..., None] * e, axis=-1).min(1)
    return out


# ------------------------------------------------------------------ lines in space


def helix(r: float, pitch: float, turns: float, r_end: float | None = None) -> np.ndarray:
    """A line that winds up round z from z = 0: springs, coiled leads, threads."""
    n = max(8, int(steps(max(r, r_end or 0), 360, 12) * turns))
    t = np.linspace(0, turns, n + 1)
    q = r + ((r if r_end is None else r_end) - r) * t / max(turns, 1e-9)
    return np.stack([q * np.cos(2 * np.pi * t), q * np.sin(2 * np.pi * t), t * pitch], 1)


def hanging(a, b, sag: float, n: int = 16) -> np.ndarray:
    """A cable between two places that hangs down ``sag`` metres in its middle."""
    a, b, t = np.asarray(a, float), np.asarray(b, float), np.linspace(0, 1, n + 1)[:, None]
    return a + (b - a) * t - np.array([0, 0, 4.0]) * sag * t * (1 - t)


# ------------------------------------------------------------------ areas


def fill(ring, holes=(), step: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The area inside an outline and outside the holes: (points, triangles). The points are those of the ring, then those of the holes, in their order; with ``step``
    more follow inside, about that far apart, so that the area can be bent."""
    rings = [np.asarray(g, float) for g in (ring, *holes)]
    P = np.concatenate(rings)
    first = np.cumsum([0] + [len(g) for g in rings])
    need = [(int(a + i), int(a + (i + 1) % len(g))) for a, g in zip(first, rings) for i in range(len(g))]
    if step:
        lo, hi = rings[0].min(0), rings[0].max(0)
        if np.prod((hi - lo) / step) > 4e5:
            raise ShapeError(f"a net of {step} m is too fine for an area of {hi[0] - lo[0]:.3g} x {hi[1] - lo[1]:.3g} m")
        G = np.array([(x + (j % 2) * step / 2, y) for j, y in enumerate(np.arange(lo[1] + step * 0.5, hi[1], step * 0.87)) for x in np.arange(lo[0], hi[0] + step, step)]).reshape(-1, 2)
        if len(G):
            ok = inside(G, rings[0])
            for h in rings[1:]:
                ok &= ~inside(G, h)
            G = G[ok]
        for g in rings:
            G = G[to_line(G, g, True) > step * 0.45] if len(G) else G
        P = np.concatenate([P, G]) if len(G) else P
    T = net_of(P, need)
    m = P[T].mean(1)
    ok = inside(m, rings[0])
    for h in rings[1:]:
        ok &= ~inside(m, h)
    return P, T[ok]


def net_of(P: np.ndarray, need: list[tuple[int, int]]) -> np.ndarray:
    """Triangles over the points (counter-clockwise) in which every edge of ``need`` occurs."""
    from scipy.spatial import Delaunay, QhullError

    P = np.asarray(P, float)
    lo, k = P.min(0), max(float(np.ptp(P, axis=0).max()), 1e-12)
    Q = (P - lo) / k
    _, first, same = np.unique(np.round(Q * 1e9).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    X, same = Q[first], same.ravel()
    try:
        T = Delaunay(X).simplices.astype(int)
    except QhullError:
        return np.zeros((0, 3), int)
    s = cross2(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    T = np.where((s < 0)[:, None], T[:, ::-1], T)[np.abs(s) > 1e-15]
    want = same[np.asarray(need, int).reshape(-1, 2)]
    want = want[want[:, 0] != want[:, 1]]
    a, b = T, np.roll(T, -1, 1)
    miss = ~np.isin(want.min(1) * len(X) + want.max(1), (np.minimum(a, b) * len(X) + np.maximum(a, b)).ravel())
    if not miss.any():                                   # nearly always
        return first[T[np.abs(cross2(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])) > 1e-13]]
    E = {}
    for i, t in enumerate(T.tolist()):
        for j in range(3):
            E[t[j], t[(j + 1) % 3]] = (i, t[(j + 2) % 3])
    T = T.tolist()
    side = lambda a, b, c: (X[b, 0] - X[a, 0]) * (X[c, 1] - X[a, 1]) - (X[b, 1] - X[a, 1]) * (X[c, 0] - X[a, 0])  # noqa: E731

    def cross(a, b, c, d):
        return a not in (c, d) and b not in (c, d) and side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0

    for a, b in want[miss].tolist():                     # edges that the net does not have by itself are won by turning the edges that lie across
        if (a, b) in E or (b, a) in E:
            continue
        lo_, hi_ = np.minimum(X[a], X[b]) - 1e-12, np.maximum(X[a], X[b]) + 1e-12
        T_ = np.array(T)
        box = np.all((X[T_].min(1) <= hi_) & (X[T_].max(1) >= lo_), 1)
        todo = list({(min(t[j], t[(j + 1) % 3]), max(t[j], t[(j + 1) % 3])) for t in T_[box].tolist() for j in range(3) if cross(a, b, t[j], t[(j + 1) % 3])})
        tries = 0
        while todo and tries < 4000:
            tries += 1
            c, d = todo.pop(0)
            if (c, d) not in E or (d, c) not in E:
                continue
            (i, e), (j, f) = E[c, d], E[d, c]
            if side(e, f, c) * side(e, f, d) >= -1e-18 or side(c, d, e) * side(c, d, f) >= 0:       # not a convex pair yet: later
                todo.append((c, d))
                continue
            T[i], T[j] = [e, c, f], [f, d, e]
            del E[c, d], E[d, c]
            E[e, c], E[c, f], E[f, e] = (i, f), (i, e), (i, c)
            E[f, d], E[d, e], E[e, f] = (j, e), (j, f), (j, d)
            if cross(a, b, e, f):
                todo.append((min(e, f), max(e, f)))
    T = np.array(T, int)
    s = cross2(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    return first[T[np.abs(s) > 1e-13]]


__all__ = ["arc", "area2", "circle", "curve", "detail", "ellipse", "evenly", "fill", "finer", "grown", "hanging", "helix", "inside", "length", "mirrored", "net_of", "ngon", "outline", "rect",
           "ring", "rounded", "simple", "slot", "steps", "to_line", "tolerance"]
