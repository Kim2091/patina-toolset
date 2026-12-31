"""Solid things from outlines and lines. Each stands on z = 0 round its origin and points up (+z), so ``part.on(place)`` sets it onto any surface.

Every edge gets a small rounding by itself (``round=0`` leaves it sharp): real edges are never sharp, and it is the rounding that catches the light.
"""

from __future__ import annotations

import math

import numpy as np

from patina.shape import lines as L
from patina.shape.net import Part, ShapeError, Soup, dot, turning, unit


def _rounding(value, thick: float) -> float:
    return min(0.15 * thick, 0.002) if value is None else min(float(value), 0.499 * thick)


def _corner(r: float) -> np.ndarray:
    """(inwards, up) for a quarter circle from the wall (0, 0) to the top (r, r)."""
    if r <= 0:
        return np.array([[0.0, 0.0]])
    a = np.linspace(0, np.pi / 2, L.steps(r, 90, 2) + 1)
    return r * np.stack([1 - np.cos(a), np.sin(a)], 1)


def _meeting(P, H) -> tuple | None:
    """(hole, other hole or None for the outline, place) where a hole touches, crosses or leaves the outline or another hole: such a plate cannot be filled."""
    box = [(h.min(0), h.max(0)) for h in H]
    for i, h in enumerate(H):
        close = [(j, H[j]) for j in range(i) if (box[j][0] <= box[i][1] + 1e-6).all() and (box[i][0] <= box[j][1] + 1e-6).all()]
        for j, q in ((None, P), *close):
            x = L.meet(h, q)
            if x is None and bool(L.inside(h[:1], q)[0]) == (j is None) and (j is None or not L.inside(q[:1], h)[0]):
                continue
            return i, j, h[0] if x is None else x
    return None


def plate(outline, thick: float, round=None, holes=(), back: str = "flat", step: float | None = None, dome: float = 0.0) -> Part:  # noqa: A002
    """A flat piece of any outline with real holes, from z = 0 to z = thick. round: radius of the edge round its top (and round the holes there), less where the
    holes leave no room for it.
    back: "flat" a sharp lower edge, "round" rounded like the top, "open" no lower side (it lies on something). step: how fine its flat sides are, for a plate that
    is to be bent afterwards. dome: how far the middle of its top bulges (lenses, cushions, buttons)."""
    if thick <= 0:
        raise ShapeError(f"plate: thick is {thick}; it must be more than 0")
    if back not in ("flat", "round", "open"):
        raise ShapeError(f'plate: back={back!r}; one of "flat", "round", "open"')
    P = np.asarray(outline, float)
    P = P if L.area2(P) > 0 else P[::-1]
    H = [h if L.area2(h) > 0 else h[::-1] for h in (np.asarray(h, float) for h in holes)]
    if step:
        P, H = L.finer(P, step), [L.finer(h, step) for h in H]
    if m := _meeting(P, H):
        i, j, x = m
        raise ShapeError(f"plate: hole {i + 1} {'touches or leaves the outline' if j is None else f'touches or crosses hole {j + 1}'} near ({x[0]:.4g}, {x[1]:.4g}); "
                         "leave some room between them, or draw the notch into the outline")
    r = _rounding(round, thick if back != "round" else thick / 2)
    if H:
        for _ in range(8):                               # what stays between two holes may be narrower than two roundings
            if r <= 0 or not _meeting(L.grown(P, -r), [L.grown(h, r) for h in H]):
                break
            r *= 0.7
        else:
            r = 0.0
    top = _corner(r)
    rows = [(0.0, 0.0)] if back != "round" else [(i, r - u) for i, u in top[::-1]]
    rows += [(float(i), thick - r + float(u)) for i, u in top]
    s = Soup()
    ends = []
    for ring, way in [(P, 1), *((h, -1) for h in H)]:
        R = [L.grown(ring, -way * i) for i, _ in rows]
        ends.append((R[0], R[-1]))
        V = np.stack([np.c_[q, np.full(len(q), z)] for q, (_, z) in zip(R, rows)], 1)
        a = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.concatenate([ring, ring[:1]]), axis=0), axis=1))]
        h = np.r_[0, np.cumsum([math.hypot(b[0] - c[0], b[1] - c[1]) for b, c in zip(rows[1:], rows)])]
        uv = np.stack(np.broadcast_arrays(a[:-1, None], -h[None]), -1)
        s.grid(V, uv, wrap=True, wrap_u=a[-1], flip=way < 0)
    grid = step or (np.ptp(P, axis=0).max() / 14 if dome else None)
    Q, F = L.fill(ends[0][1], [e[1] for e in ends[1:]], grid)
    z = np.full(len(Q), float(thick))
    if dome:
        rim = np.concatenate([e[1] for e in ends])
        d = np.min([L.to_line(Q, e[1], True) for e in ends], 0)
        z += dome * np.sqrt(np.maximum(1 - (1 - np.clip(d / max(d.max(), 1e-12), 0, 1)) ** 2, 0)) * (np.arange(len(Q)) >= len(rim))
    s.tris(np.c_[Q, z], F, Q * [1, -1])
    if back != "open":
        Q, F = L.fill(ends[0][0], [e[0] for e in ends[1:]], step)
        s.tris(np.c_[Q, np.zeros(len(Q))], F[:, ::-1], Q * [-1, -1])
    return s.part(40)


def box(w: float, d: float, h: float, round=None, corner: float | None = None, back: str = "round") -> Part:  # noqa: A002
    """A box w wide (x), d deep (y) and h high that stands on z = 0. round: radius of its edges; corner: of its four upright edges, if they are to be rounder.
    back: "round" also its lower edges, "flat" they are sharp, "open" no lower side."""
    r = _rounding(round, min(w, d, h))
    return plate(L.rect(w, d, max(r, corner or 0)), h, r, back=back)


def block(corners=None, sides=None, round=None) -> Part:  # noqa: A002
    """A solid body between flat sides that lie any way: hulls, turrets, armoured housings, wedges, cut stones. corners: places (x, y, z), the body is what a tight skin round them holds; or
    sides: [(direction outwards, a place on that side), ...], it is what lies behind all of them. round: radius of all its edges; its sides stay truly flat, so a plate lies flat on
    them: plate(...).on(land(body, at, towards))."""
    from scipy.optimize import linprog
    from scipy.spatial import ConvexHull, HalfspaceIntersection, QhullError

    if (corners is None) == (sides is None):
        raise ShapeError("block: give it corners= or sides=, one of the two")
    try:
        if sides is None:
            E = ConvexHull(np.asarray(corners, float).reshape(-1, 3)).equations
            A, d = E[:, :3], -E[:, 3]
        else:
            A = unit(np.array([n for n, _ in sides], float))
            d = dot(A, np.array([p for _, p in sides], float))
        far = max(float(np.abs(d).max()), 1e-6)
        _, one = np.unique(np.round(np.c_[A, d / far], 6), axis=0, return_index=True)
        A, d = A[np.sort(one)], d[np.sort(one)]
        most = linprog([0, 0, 0, -1], np.c_[A, np.ones(len(A))], d, bounds=[(None, None)] * 3 + [(0, 1e3 * far)])      # the largest ball that fits in
        if most.status != 0 or not 1e-7 * far < most.x[3] < 999 * far:
            raise ShapeError("block: the sides leave no room between them; each direction must point away from the body" if most.status == 0 and most.x[3] <= 1e-7 * far or most.status == 2 else "block: the sides do not close; it needs one on every side")
        r = min(_rounding(round, 2 * most.x[3]), 0.95 * most.x[3])
        V = HalfspaceIntersection(np.c_[A, -(d - r)], most.x[:3]).intersections      # the body without its rounding: that rolls round this one like a ball
    except QhullError:
        raise ShapeError("block: that is flat, or the sides do not close; it needs corners that are not all in one plane, or a side in every direction") from None
    if not np.isfinite(V).all() or np.abs(V).max() > 1e3 * far:
        raise ShapeError("block: the sides do not close; it needs one on every side")
    _, i, back = np.unique(np.round(V / far, 6), axis=0, return_index=True, return_inverse=True)
    V = V[i]
    s, faces, beside, at = Soup(), [], {}, {}
    for k, (n, h) in enumerate(zip(A, d - r)):
        on = np.flatnonzero(np.abs(V @ n - h) < 3e-6 * far)
        if len(on) < 3:                                  # its rounding has eaten it
            continue
        q = V[on] - V[on].mean(0)
        x = unit(q[np.linalg.norm(q, axis=1).argmax()])
        ring = on[np.argsort(np.arctan2(q @ np.cross(n, x), q @ x))]
        faces.append(k)
        s.tris(V[ring] + r * n, [(0, j, j + 1) for j in range(1, len(ring) - 1)])
        beside.update({(u, v): k for u, v in zip(ring, np.roll(ring, -1))})
    for (u, v), k in beside.items():
        if r <= 0 or u > v or (v, u) not in beside:
            continue
        a, b = A[k], A[beside[v, u]]
        turn = math.acos(np.clip(a @ b, -1, 1))
        t = np.linspace(0, 1, L.steps(r, math.degrees(turn), 1 + (turn > 0.8)) + 1)[:, None]
        N = (np.sin((1 - t) * turn) * a + np.sin(t * turn) * b) / math.sin(turn)
        s.grid(np.stack([V[u] + r * N, V[v] + r * N], 1))
        for w, M in ((u, N[::-1]), (v, N)):
            at.setdefault(w, []).append(M)
    for w, arcs in at.items():
        m = unit(sum(M.sum(0) for M in arcs))            # a corner is a piece of a ball
        for M in arcs:
            s.tris(V[w] + r * np.r_[M, m[None]], [(j, j + 1, len(M)) for j in range(len(M) - 1)])
    return s.part(40 if r > 0 else 10)


def _broken(Q: np.ndarray, ring: bool, outward: bool) -> np.ndarray:
    """A radius for each corner of a profile that sticks out by more than 40 degrees: what a lathe or a file leaves. Inner corners and points on the axis stay as they are."""
    P = Q[:-1] if ring else Q
    a, b = P - np.roll(P, 1, 0), np.roll(P, -1, 0) - P
    la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
    if ring or (Q[0, 0] < 1e-9 and Q[-1, 0] < 1e-9):     # solid: drawn either way round
        outward = L.area2(P) > 0
    turn = np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))) * (1 if outward else -1)
    r = np.where((turn > 40) & (P[:, 0] > 1e-9), np.minimum(0.15 * np.minimum(la, lb), 0.001), 0.0)
    if not ring:
        r[[0, -1]] = 0
    r[r < 0.2 * L.tolerance()] = 0                       # too small to be drawn
    return np.r_[r, r[:1]] if ring else r


def turned(profile, round=None, n: int | None = None, span: float = 360.0, inside: bool = False, squash: float = 1.0, closed: bool = False) -> Part:  # noqa: A002
    """A profile [(radius, height), ...] turned round the z axis: knobs, pots, wheels, lamps, bottles. round: radius of the profile's corners, one or one for each
    point; without it corners that stick out get a small one (at most 1 mm), 0 leaves them sharp. It is solid when the profile starts and ends on the axis or closes in itself (closed=True joins its end to its start: bands, bushes, washers). An open one is a skin that looks to the right of the way it is drawn: drawn
    upwards it looks outwards, drawn towards the axis it looks up, drawn downwards it looks at the axis; inside=True turns it round.
    n: number of sides (else as many as the largest radius needs). span: degrees, less than 360 for a part of the round. squash: how deep (y) it is for its width."""
    Q = np.asarray(profile, float)
    if Q.ndim != 2 or Q.shape[1] != 2 or len(Q) < 2 or Q[:, 0].min() < -1e-9:
        raise ShapeError("turned: the profile is a list of (radius, height); no radius may be negative")
    if closed and not np.allclose(Q[0], Q[-1]):
        Q = np.concatenate([Q, Q[:1]])
    ring = len(Q) > 3 and np.allclose(Q[0], Q[-1])
    if round is None:
        round = _broken(Q, ring, not inside)  # noqa: A001
    if np.any(np.asarray(round) > 0):
        if ring:
            r = np.broadcast_to(np.asarray(round, float), (len(Q),))[:-1]
            Q = L.rounded(Q[:-1], r)
            Q = np.concatenate([Q, Q[:1]])
        else:
            Q = L.rounded(Q, round, closed=False)
    whole = abs(span) >= 359.999
    n = n or L.steps(Q[:, 0].max(), span, 8 if whole else 1)
    a = np.radians(np.linspace(0, span, n + 1))
    a = a[:-1] if whole else a
    V = np.stack([np.outer(np.cos(a), Q[:, 0]), np.outer(np.sin(a), Q[:, 0]) * squash, np.broadcast_to(Q[:, 1], (len(a), len(Q)))], -1)
    d = np.diff(Q, axis=0)
    flat, s = np.abs(d[:, 0]) > np.abs(d[:, 1]) * 1.2, Soup()
    k = 0
    while k < len(d):                                    # runs of the profile that are flat get the picture from above, the others round about
        e = k
        while e + 1 < len(d) and flat[e + 1] == flat[k]:
            e += 1
        W = V[:, k:e + 2]
        if flat[k]:
            s.grid(W, W[..., :2] * [1, -1], wrap=whole)
        else:
            q = max(Q[k:e + 2, 0].max(), 1e-9)
            h = np.r_[0, np.cumsum(np.linalg.norm(d[k:e + 1], axis=1))]
            s.grid(W, np.stack(np.broadcast_arrays((a * q)[:, None], -h[None]), -1), wrap=whole, wrap_u=math.radians(span) * q)
        k = e + 1
    if whole:
        solid = ring or (Q[0, 0] < 1e-9 and Q[-1, 0] < 1e-9)
        p = s.part(40, closed=solid)
        return p.flip() if inside else p
    if ring or (Q[0, 0] < 1e-9 and Q[-1, 0] < 1e-9):     # a part of the round, closed at both cuts
        q = Q[:-1] if ring else Q
        X, F = L.fill(q)
        for t in (0.0, math.radians(span)):
            s.tris(np.stack([X[:, 0] * math.cos(t), X[:, 0] * math.sin(t) * squash, X[:, 1]], 1), F if (t == 0) == (L.area2(q) > 0) else F[:, ::-1], X * [1, -1])
        g = _outwards(s.part(40))
        return g.flip() if inside else g
    return s.part(40).flip() if inside else s.part(40)


def _outwards(p: Part) -> Part:
    v = 0.0
    for n in p.nets:
        P = n.P[n.T]
        v += np.einsum("ij,ij->", P[:, 0], np.cross(P[:, 1], P[:, 2]))
    return p.flip() if v < 0 else p


def ball(r: float, squash: float = 1.0) -> Part:
    """A ball round the origin; squash: its height for its width."""
    a = np.radians(np.linspace(-90, 90, L.steps(r, 180, 6) + 1))
    p = np.stack([r * np.cos(a), r * np.sin(a) * squash], 1)
    p[0, 0] = p[-1, 0] = 0
    return turned(p, n=L.steps(r, 360, 10))


def frames(path, up=None, closed: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """For each point of a line in space: forwards, to the right, up, and how much a section has to be stretched towards the bend (n, 3) so that corners are true
    mitres. up: a direction that stays up (rails, frames); None: the section turns as little as it can (pipes, cables)."""
    P = np.asarray(path, float)
    a = unit(P - np.roll(P, 1, 0))
    b = unit(np.roll(P, -1, 0) - P)
    if not closed:
        a[0], b[-1] = b[0], a[-1]
    t = unit(a + b)
    half = np.sqrt(np.clip((1 + dot(a, b)) / 2, 0.02, 1))                                             # cosine of half the turn
    stretch = unit(b - a) * (np.minimum(1 / half, 3.0) - 1)[:, None] * (np.linalg.norm(b - a, axis=1) > 1e-6)[:, None]
    if up is not None:
        U = np.broadcast_to(np.asarray(up, float), P.shape)
        u = U - dot(U, t)[:, None] * t
        if np.linalg.norm(u, axis=1).min() < 1e-4:
            raise ShapeError("sweep: the line runs along `up` somewhere; choose another direction or leave `up` out")
        u = unit(u)
        return t, np.cross(t, u), u, stretch
    s = np.array([0, 0, 1.0]) if abs(t[0, 2]) < 0.9 else np.array([0, 1.0, 0])
    u = [unit(s - (s @ t[0]) * t[0])]
    for i in range(1, len(P)):                           # carried along without turning (two mirrors)
        v = P[i] - P[i - 1]
        c = max(v @ v, 1e-30)
        w, q = u[-1] - 2 / c * (v @ u[-1]) * v, t[i - 1] - 2 / c * (v @ t[i - 1]) * v
        e = t[i] - q
        c = e @ e
        w = w - 2 / c * (e @ w) * e if c > 1e-20 else w
        u.append(unit(w - (w @ t[i]) * t[i]))
    u = np.array(u)
    if closed:                                           # what it has turned when it comes home is shared out
        v = P[0] - P[-1]
        c = max(v @ v, 1e-30)
        w, q = u[-1] - 2 / c * (v @ u[-1]) * v, t[-1] - 2 / c * (v @ t[-1]) * v
        e = t[0] - q
        w = w - 2 / (e @ e) * (e @ w) * e if e @ e > 1e-20 else w
        off = math.atan2(np.cross(w, u[0]) @ t[0], w @ u[0])
        q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        q = q / (q[-1] + np.linalg.norm(v))
        g = (off * q)[:, None]
        u = u * np.cos(g) + np.cross(t, u) * np.sin(g)
    return t, np.cross(t, u), u, stretch


def rings(path, wide, high, square: float = 2.0, n: int = 12, up=None) -> np.ndarray:
    """ring()s set across a line in space, one at each of its points, for Cage().rows(rings(...), closed=True): limbs, grips, horns, tanks, hoods, noses. wide, high: across
    the line and upwards; one number, one for each point, or a function of 0..1 along it. square: 2 = an ellipse, 5 = a box with round corners. up: the direction in which
    ``high`` is measured (None: it turns as little as it can). Close the ends with cap(r[0], flip=True) and cap(r[-1]); a last small ring makes a round end."""
    P = np.asarray(path, float)
    if P.ndim != 2 or P.shape[1] != 3 or len(P) < 2:
        raise ShapeError("rings: the path needs two or more places (x, y, z)")
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    size = []
    for name, x in (("wide", wide), ("high", high)):
        x = np.array([x(s) for s in q / max(q[-1], 1e-12)], float) if callable(x) else np.asarray(x, float)
        if x.ndim and len(x) != len(P):
            raise ShapeError(f"rings: {name} has {len(x)} numbers, but the path has {len(P)} places")
        size.append(np.broadcast_to(x, (len(P),)))
    _, r, u, _ = frames(P, up)
    S = L.ring(1.0, 1.0, 0.0, square, n)
    return P[:, None] - r[:, None] * S[None, :, :1] * size[0][:, None, None] + u[:, None] * S[None, :, 1:2] * size[1][:, None, None]


def sweep(section, path, up=None, closed: bool = False, bend: float = 0.0, scale=1.0, twist: float = 0.0, ends: bool = True, line: bool = False, angle: float = 40.0) -> Part:
    """A section carried along a line in space: rails, frames, mouldings, seals, cables of any shape. section: a closed outline (x to the right when you walk along the
    line, y up); line=True: it is an open line and makes a strip that looks up when it is drawn from left to right. up: where the section's y points, all along the line; without it the section turns as little as it can and may start on its side. For an arch, a mudguard or a handle in one plane say
    up= the direction across that plane, (0, 1, 0) for one drawn in x and z: the section's x then lies in that plane.
    closed: the line runs back to its start. bend: rounds the line's corners by this radius; without it they are mitred. scale: one factor for each point of the
    path, or a function of 0..1 along it. twist: degrees it turns on the way."""
    P = np.asarray(path, float)
    if P.shape[1] == 2:
        P = np.c_[P, np.zeros(len(P))]
    if closed and np.allclose(P[0], P[-1]):
        P = P[:-1]
    if bend:
        if np.ndim(scale) or callable(scale):
            raise ShapeError("sweep: bend adds points to the path, so scale must be one number; round the path yourself with rounded(path, r, closed=False)")
        P = L.rounded(P, bend, closed)
    if len(P) < 2:
        raise ShapeError("sweep: the path needs at least two different points")
    S = np.asarray(section, float)
    if not line and L.area2(S) < 0:
        S = S[::-1]
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    share = q / max(q[-1], 1e-12)
    k = np.broadcast_to(np.array([scale(x) for x in share], float) if callable(scale) else np.asarray(scale, float), (len(P),))
    t, r, u, m = frames(P, up, closed)
    if twist:
        g = np.radians(twist * share)[:, None]
        r, u = r * np.cos(g) + u * np.sin(g), u * np.cos(g) - r * np.sin(g)
    D = r[None] * S[:, None, :1] * k[None, :, None] + u[None] * S[:, None, 1:] * k[None, :, None]                # (section, path, 3)
    b = unit(m)
    D = D + m[None] * (D * b[None]).sum(-1, keepdims=True)
    V = P[None] + D
    h = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
    round_ = h[-1] + np.linalg.norm(S[0] - S[-1])
    s = Soup()
    uv = np.stack(np.broadcast_arrays(h[:, None], q[None]), -1)
    if closed:
        V = np.concatenate([V, V[:, :1]], 1)
        uv = np.concatenate([uv, uv[:, :1] + [0, q[-1] + np.linalg.norm(P[0] - P[-1])]], 1)
    s.grid(V, uv, wrap=not line, wrap_u=round_, flip=not line)
    if ends and not closed and not line:
        X, F = L.fill(S)
        s.tris(V[:, 0], F, X * [1, -1]).tris(V[:, -1], F[:, ::-1], X * [1, -1])
    return s.part(angle)


def tube(path, r, inner: float = 0.0, bend: float = 0.0, ends: str = "flat", closed: bool = False, n: int | None = None, smooth: bool = False) -> Part:
    """A round bar or pipe along a line in space. r: its radius, one number, one for each point of the path or a function of 0..1 along it. inner: radius of the
    hole, for a pipe one can look into. bend: rounds the path's corners by this radius; smooth=True: a soft line through the points. ends: "flat", "round" or "open"."""
    P = np.asarray(path, float)
    if P.shape[1] == 2:
        P = np.c_[P, np.zeros(len(P))]
    if closed and np.allclose(P[0], P[-1]):
        P = P[:-1]
    if ends not in ("flat", "round", "open"):
        raise ShapeError(f'tube: ends={ends!r}; one of "flat", "round", "open"')
    R = None if np.isscalar(r) or callable(r) else np.asarray(r, float)
    if R is not None and len(R) != len(P):
        raise ShapeError(f"tube: {len(R)} radii for {len(P)} points")
    if smooth and len(P) > 2:
        q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        P2 = L.curve(P, closed=closed)
        if R is not None:                                # the radii go along with their places
            from scipy.interpolate import PchipInterpolator

            i = [int(np.linalg.norm(P2 - x, axis=1).argmin()) for x in P]
            q2 = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P2, axis=0), axis=1))]
            at = np.maximum.accumulate(q2[i] + np.arange(len(i)) * 1e-9)
            R = PchipInterpolator(at, R)(np.clip(q2, at[0], at[-1]))
        del q
        P = P2
    elif bend:
        if R is not None:
            raise ShapeError("tube: bend adds points to the path, so r must be one number or a function; or use smooth=True")
        P = L.rounded(P, bend, closed)
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if callable(r):
        if len(P) == 2:
            P = L.evenly(P, n=25)
            q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        R = np.array([float(r(x)) for x in q / max(q[-1], 1e-12)])
    if R is None:
        R = np.full(len(P), float(r))
    n = n or L.steps(R.max(), 360, 6)
    t, right, up, m = frames(P, None, closed)
    a = np.arange(n) * 2 * np.pi / n

    def skin(R, P=P):
        D = np.cos(a)[:, None, None] * right[None] * R[None, :, None] + np.sin(a)[:, None, None] * up[None] * R[None, :, None]
        return P[None] + D + m[None] * (D * unit(m)[None]).sum(-1, keepdims=True)

    s, V, top = Soup(), skin(R), float(R.max())
    if ends == "round" and not closed:                   # half a ball at each end, squashed if the tube is thin there
        c = np.radians(np.linspace(0, 90, L.steps(top, 90, 3) + 1))[1:]
        first = [P[0] - t[0] * R[0] * np.sin(x) + (V[:, 0] - P[0]) * np.cos(x) for x in c[::-1]]
        last = [P[-1] + t[-1] * R[-1] * np.sin(x) + (V[:, -1] - P[-1]) * np.cos(x) for x in c]
        V = np.concatenate([np.stack(first, 1), V, np.stack(last, 1)], 1)
        q = np.concatenate([q[0] - R[0] * c[::-1], q, q[-1] + R[-1] * c])
    uv = np.stack(np.broadcast_arrays((a * top)[:, None], q[None]), -1)
    if closed:
        V = np.concatenate([V, V[:, :1]], 1)
        uv = np.concatenate([uv, uv[:, :1] + [0, q[-1] + np.linalg.norm(P[0] - P[-1])]], 1)
    s.grid(V, uv, wrap=True, wrap_u=2 * np.pi * top, flip=True)
    if ends == "flat" and not closed:
        X = np.stack([np.cos(a), np.sin(a)], 1)
        if inner:
            I = skin(np.full(len(P), float(inner)))  # noqa: E741
            s.grid(I, uv, wrap=True, wrap_u=2 * np.pi * inner)
            for i, f in ((0, True), (-1, False)):
                s.grid(np.stack([I[:, i], V[:, i]], 1), np.stack([X * inner, X * R[i]], 1), wrap=True, flip=f)
        else:
            _, F = L.fill(X)
            s.tris(V[:, 0], F, X * R[0]).tris(V[:, -1], F[:, ::-1], X * R[-1])
    elif inner:
        s.grid(skin(np.full(len(P), float(inner))), uv[:, :len(P)], wrap=True, wrap_u=2 * np.pi * inner)
    return s.part(40)


def loft(rows, closed: bool = True, smooth: bool = True, ends: bool = True, crisp=(), n: int | None = None, angle: float = 40.0) -> Part:
    """A skin through a row of outlines in space: hulls, casings, limbs, handles, blades. rows: each an outline (k, 3), drawn the same way round and starting at the
    same side; different numbers of points are evened out. closed: the outlines close (a body); False: they are open lines (a sheet, seen from outside when the
    lines run to the right and the rows upwards). smooth: rounds from row to row; crisp: numbers of the rows where it has an edge instead. ends: closes the first and
    the last. n: rows between two of yours (else as many as the bends need)."""
    from scipy.interpolate import CubicSpline

    R = [np.asarray(r, float) for r in rows]
    if len(R) < 2 or any(r.ndim != 2 or r.shape[1] != 3 for r in R):
        raise ShapeError("loft: give at least two outlines, each a list of places (x, y, z)")
    k = max(len(r) for r in R)
    if any(len(r) != k for r in R):
        k = max(k, 24)
        R = [L.evenly(np.concatenate([r, r[:1]]), n=k + 1)[:-1] if closed else L.evenly(r, n=k) for r in R]
    V = np.stack(R)                                      # (rows, k, 3)
    if smooth and len(V) > 2:
        t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V, axis=0), axis=2).mean(1))]
        stops = [0, *sorted(i % len(V) for i in crisp), len(V) - 1]
        out = [V[:1]]
        for a, b in zip(stops, stops[1:]):
            if b <= a:
                continue
            f = CubicSpline(t[a:b + 1], V[a:b + 1], bc_type="natural") if b - a > 1 else None
            for i in range(a, b):
                if f is None:
                    out.append(V[i + 1:i + 2])
                    continue
                x = np.linspace(t[i], t[i + 1], 13)
                g = f(x)
                d = unit(np.diff(g, axis=0))
                turn = np.degrees(np.arccos(np.clip(dot(d[1:], d[:-1]), -1, 1))).sum(0).max()
                off = max(np.linalg.norm(g - (g[0] + (g[-1] - g[0]) * np.linspace(0, 1, 13)[:, None, None]), axis=2).max(), 1e-12)
                m = n + 1 if n else max(1, min(24, max(math.ceil(math.sqrt(off / L.tolerance() / 1.5)), math.ceil(turn / 24))))
                out.append(f(np.linspace(t[i], t[i + 1], m + 1)[1:]))
        V = np.concatenate(out)
    V = V.transpose(1, 0, 2)
    s = Soup()
    h = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V, axis=0), axis=2).max(1))]
    q = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V, axis=1), axis=2).max(0))]
    uv = np.stack(np.broadcast_arrays(h[:, None], -q[None]), -1)
    s.grid(V, uv, wrap=closed, wrap_u=h[-1] + np.linalg.norm(V[0] - V[-1], axis=1).max())
    if closed and ends:
        for i in (0, -1):
            o = V[:, i] - V[:, i].mean(0)
            if np.linalg.norm(o, axis=1).max() < 1e-7:
                continue
            _, _, B = np.linalg.svd(o, full_matrices=False)
            X = o @ B[:2].T
            _, F = L.fill(X)
            z = np.cross(o, np.roll(o, -1, 0)).sum(0) @ np.cross(B[0], B[1])                          # which way the outline runs in this flat picture
            s.tris(V[:, i], F if (z > 0) != (i == 0) else F[:, ::-1], X)
    return s.part(angle, closed=closed)


def spring(r: float, wire: float, pitch: float, turns: float) -> Part:
    """A coil spring that stands on z = 0. r: radius of the coil (middle of the wire), wire: radius of the wire, pitch: height of one turn."""
    return tube(L.helix(r, pitch, turns), wire, n=max(6, L.steps(wire))).move(z=wire)


def bellows(path, r: float, deep: float, pitch: float, ends: str = "flat", smooth: bool = True) -> Part:
    """A ribbed hose or rubber boot along a line. r: outer radius, deep: how deep the folds go, pitch: from fold to fold."""
    P = np.asarray(path, float)
    P = L.curve(P) if smooth and len(P) > 2 else P
    total = L.length(P)
    k = max(1, round(total / pitch))
    P = L.evenly(P, n=8 * k + 1)
    a = np.arange(8 * k + 1) * np.pi / 4
    return tube(P, r - deep * (0.5 + 0.5 * np.cos(a)) ** 1.2, ends=ends, n=L.steps(r, 360, 10))


def rope(path, r: float, strands: int = 3, lay: float | None = None, smooth: bool = True) -> Part:
    """Strands twisted round each other along a line: rope, steel cable, twisted wires. r: radius over all; lay: length of one full twist."""
    P = np.asarray(path, float)
    P = L.curve(P) if smooth and len(P) > 2 else P
    lay = lay or 9 * r
    total = L.length(P)
    P = L.evenly(P, n=max(8, math.ceil(total / lay * 10) + 1))
    t, right, up, _ = frames(P)
    q = np.linspace(0, total / lay * 2 * np.pi, len(P))
    k = math.sin(math.pi / strands)
    wire = r * k / (1 + k)                               # touching each other
    return Part([x for i in range(strands) for x in tube(P + (r - wire) * (np.cos(q + 2 * np.pi * i / strands)[:, None] * right + np.sin(q + 2 * np.pi * i / strands)[:, None] * up),
                                                          wire * 1.03, n=max(5, L.steps(wire, 360, 5))).nets])


def chain(path, long: float, wire: float, wide: float | None = None) -> Part:
    """Links along a line, each turned by a quarter. long: outside length of a link, wire: radius of its wire, wide: outside width. Real chains: long about 10 x wire."""
    P = np.asarray(path, float)
    pitch = long - 4.1 * wire                            # the next link has a hair of play in this one
    if pitch <= 0:
        raise ShapeError("chain: the wire is too thick for links of this length")
    total = L.length(P)
    k = max(1, int(np.ceil(total / pitch - 1e-6)))       # pulled further apart the links would cut into each other
    P = L.evenly(P, n=k + 1)
    a = long / 2 - wire
    w = min((wide or max(0.68 * long, 6.3 * wire)) / 2 - wire, 0.999 * a)      # wide enough for the wire of the next link
    line = np.concatenate([L.arc(w, -90, 90, (a - w, 0), 6), L.arc(w, 90, 270, (w - a, 0), 6)])
    link = tube(np.c_[line, np.zeros(len(line))], wire, closed=True, n=max(6, L.steps(wire)))          # lies along x
    out, up = [], np.array([0, 0, 1.0])
    for i in range(k):
        x = unit(P[i + 1] - P[i])
        up = up - (up @ x) * x
        up = unit(up) if np.linalg.norm(up) > 1e-3 else unit(np.cross(x, [0.3, 1, 0.2]))
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = np.stack([x, np.cross(up, x), up], 1) @ turning(90 * (i % 2), "x"), (P[i] + P[i + 1]) / 2
        out += link.put(M).nets
    return Part(out)


__all__ = ["ball", "bellows", "block", "box", "chain", "frames", "loft", "plate", "rings", "rope", "spring", "sweep", "tube", "turned"]
