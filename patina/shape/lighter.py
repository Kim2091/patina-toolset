"""Fewer triangles for the same look: corners that a calm surface does not need go, and splinters turn into better triangles."""

from __future__ import annotations

import math

import numpy as np

from patina.shape import lines as L
from patina.shape.kept import kept
from patina.shape.net import Part, ShapeError, cross, dot, long, unit, welded
from patina.shape.press import Work


def _shape(P, N, F):
    """Of triangles F: how well shaped (height for length), how well they agree with the directions of their corners, their longest side, their own direction."""
    i, j, k = F[:, 0], F[:, 1], F[:, 2]
    a, b, c = P.take(i, 0), P.take(j, 0), P.take(k, 0)   # take: four times as quick as P[i]
    u, v, w = b - a, c - a, c - b
    m = cross(u, v)
    A = long(m) + 1e-30
    m /= A[:, None]
    far = np.maximum(np.maximum(dot(u, u), dot(v, v)), dot(w, w))
    return A / np.maximum(far, 1e-20), np.minimum(np.minimum(dot(m, N.take(i, 0)), dot(m, N.take(j, 0))), dot(m, N.take(k, 0))), np.sqrt(far), m


def _swapped(P, N, U, F, tol: float, turn: float, uv: float, far: float, rounds: int) -> np.ndarray:
    """Neighbours that lie in one sheet exchange their common edge where that gives better shaped triangles."""
    nv, near = len(P), math.cos(math.radians(turn))
    for _ in range(rounds):
        a, b, c = F.ravel(), np.roll(F, -1, 1).ravel(), np.roll(F, -2, 1).ravel()
        f = np.repeat(np.arange(len(F)), 3)
        key = np.minimum(a, b).astype(np.int64) * nv + np.maximum(a, b)
        o = np.argsort(key, kind="stable")
        k = key[o]
        i = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        i = i[np.diff(np.r_[i, len(k)]) == 2]
        x, y = o[i], o[i + 1]
        g = (a[x] == b[y]) & (c[x] != c[y])
        x, y = x[g], y[g]
        A, B, C, D = a[x], b[x], c[x], c[y]
        F1, F2 = np.stack([A, D, C], 1), np.stack([D, B, C], 1)
        (q0, w0, _, _), (q1, w1, _, _) = _shape(P, N, np.stack([A, B, C], 1)), _shape(P, N, np.stack([B, A, D], 1))
        (q2, w2, l2, _), (q3, w3, l3, _) = _shape(P, N, F1), _shape(P, N, F2)
        q0, w0, q2, w2, l2 = np.minimum(q0, q1), np.minimum(w0, w1), np.minimum(q2, q3), np.minimum(w2, w3), np.maximum(l2, l3)
        u, w, e = P[B] - P[A], P[D] - P[C], P[A] - P[C]
        uu, ww, uw, ue, we = dot(u, u), dot(w, w), dot(u, w), dot(u, e), dot(w, e)
        den = uu * ww - uw * uw + 1e-30
        s, z = np.clip((uw * we - ww * ue) / den, 0, 1), np.clip((uu * we - uw * ue) / den, 0, 1)
        S, Z = s[:, None], z[:, None]
        gap = long(P[A] + u * S - P[C] - w * Z)
        du = np.abs(U[A] * (1 - S) + U[B] * S - U[C] * (1 - Z) - U[D] * Z).max(1)
        dn = dot(unit(N[A] * (1 - S) + N[B] * S), unit(N[C] * (1 - Z) + N[D] * Z))
        gain = q2 / (q0 + 1e-9)
        fresh = ~np.isin(np.minimum(C, D).astype(np.int64) * nv + np.maximum(C, D), k)
        ok = fresh & (l2 < far) & (gap < tol) & (du < uv) & (dn > near) & (w2 >= np.minimum(w0 - 1e-3, 0.97)) & (w2 > 0.2) & (gain > 1.08) & (s > 1e-3) & (s < 1 - 1e-3)
        j = np.flatnonzero(ok)
        if not len(j):
            break
        rank, R = np.zeros(len(F)), gain[j] * (1 + 1e-6 * (j % 997))
        fx, fy = f[x[j]], f[y[j]]
        np.maximum.at(rank, fx, R)
        np.maximum.at(rank, fy, R)
        h = (rank[fx] == R) & (rank[fy] == R)            # each triangle takes part in one exchange at most
        j, fx, fy = j[h], fx[h], fy[h]
        two = np.bincount(np.r_[fx, fy], minlength=len(F))
        h = (two[fx] == 1) & (two[fy] == 1)
        j, fx, fy = j[h], fx[h], fy[h]
        _, h = np.unique(np.minimum(C[j], D[j]).astype(np.int64) * nv + np.maximum(C[j], D[j]), return_index=True)
        j, fx, fy = j[h], fx[h], fy[h]
        F = F.copy()
        F[fx], F[fy] = F1[j], F2[j]
        if len(j) < 0.002 * len(F):
            break
    return F


def _thinned(part: Part, tol: float | None = None, turn: float = 2.0, far: float | None = None, rounds: int = 40, old: np.ndarray | None = None) -> Part:
    """lighter() without the library, and with what that cannot do: far, old."""
    if part.triangles < 24:
        return part
    tol = tol if tol is not None else L.tolerance() / 4
    w = Work(part)
    P, N, U = w.P.copy(), unit(w.N), w.X[:, 6:8]
    col = w.X[:, 8:11]
    size = float(np.linalg.norm(P.max(0) - P.min(0)))
    far, uv = far or size, max(2 * tol, 2e-4)
    F, own = w.T.astype(np.int64), w.own
    of_vertex = np.zeros(len(P), int)
    of_vertex[F.ravel()] = np.repeat(own, 3)
    U = np.concatenate([U, col * uv * 30], 1)            # a tint may be off by 1/30
    F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
    nv, G = len(P), welded(P)
    ng = int(G.max()) + 1
    acc = np.zeros(ng)                                   # what each place has given up so far
    kept, rest, enough = np.zeros(ng, bool), np.zeros((0, 3), np.int64), 0.001
    if old is not None:                                  # only what is new is looked at
        both = welded(np.concatenate([P, old]))
        kept[G[np.isin(both[:nv], both[nv:])]] = True
        new = ~kept[G[F]].all(1)
        F, rest, enough = F[new], F[~new], 0.004
        if len(F) < 2:
            return part
    F = _swapped(P, N, U, F, tol * 0.7, turn, uv, far, 6)
    fold, slim = math.cos(math.radians(30)), 0.012                       # the bands of a pressed line are long and thin, and turn a good deal from one to the next
    for r in range(rounds):
        if r and r % 3 == 0:
            F = _swapped(P, N, U, F, tol * 0.5, turn * 0.7, uv, far, 3)
        used = np.zeros(nv, bool)
        used[F] = True
        many = np.bincount(G[used], minlength=ng)
        a, b = F.ravel(), np.roll(F, -1, 1).ravel()
        _, inv, c = np.unique(np.minimum(a, b) * nv + np.maximum(a, b), return_inverse=True, return_counts=True)
        rim = c[inv] == 1
        stay = kept.copy()                               # places that must not go
        stay[G[a[c[inv] > 2]]] = stay[G[b[c[inv] > 2]]] = True
        nr = np.bincount(a[rim], minlength=nv) + np.bincount(b[rim], minlength=nv)
        stay[G[used & (nr != 0) & (nr != 2)]] = True
        mixed = np.bincount(G[used & (nr == 2)], minlength=ng)
        stay |= (many > 2) | ((many == 2) & (mixed != 2))
        cnt = np.bincount(a, minlength=nv)
        first, of = np.r_[0, np.cumsum(cnt)], np.argsort(a, kind="stable") // 3
        ea, eb, er = np.r_[a, b[rim]], np.r_[b, a[rim]], np.r_[rim, rim[rim]]                         # every edge once in each direction: ea goes into eb
        g = ~stay[G[ea]] & (er == (nr[ea] == 2)) & (long(P[ea] - P[eb]) < far)
        ea, eb, er = ea[g], eb[g], er[g]
        if not len(ea):
            break
        bent = np.zeros(len(ea))
        if er.any():                                     # along a border: is the line straight there?
            other = np.zeros(nv, np.int64)
            np.add.at(other, a[rim], b[rim])
            np.add.at(other, b[rim], a[rim])
            A, B, X = P[eb[er]], P[other[ea[er]] - eb[er]], P[ea[er]]
            bent[er] = long(cross(X - A, B - A)) / (long(B - A) + 1e-30) / (tol * 0.6) + (dot(X - A, X - B) >= 0) * 9
        k = np.repeat(np.arange(len(ea)), cnt[ea])
        i = np.arange(len(k)) - np.repeat(np.r_[0, np.cumsum(cnt[ea])[:-1]], cnt[ea])
        T = F[of[first[ea][k] + i]]
        has = (T == eb[k][:, None]).any(1)
        shared = np.bincount(k[has], minlength=len(ea))
        k, T = k[~has], T[~has]
        if not len(k):
            break
        V = np.where(T == ea[k][:, None], eb[k][:, None], T)
        q1, face, reach, m = _shape(P, N, V)
        q0, face0, _, m0 = _shape(P, N, T)
        ok = (reach < far) & ((q1 > slim) | (q1 >= q0)) & ((face > fold) | (face >= face0 - 0.002)) & ((dot(m, m0) > 0.9) | (q0 < 0.01))
        A, B, C, X = P.take(V[:, 0], 0), P.take(V[:, 1], 0), P.take(V[:, 2], 0), P.take(ea[k], 0)
        d = dot(cross(B - A, C - A), m) + 1e-30
        w1, w2 = dot(cross(B - X, C - X), m) / d, dot(cross(C - X, A - X), m) / d
        w0 = 1 - w1 - w2
        within = np.minimum(np.minimum(w0, w1), w2)      # the new triangle that the corner falls into
        bad = np.bincount(k[~ok], minlength=len(ea)) > 0
        o = np.lexsort((within, k))
        i = o[np.r_[k[o][1:] != k[o][:-1], True]]
        W = np.stack([w1, w2, w0], 1)[i]
        h = np.abs(dot(X[i] - A[i], m[i]))
        dn = dot(unit((N[V[i]] * W[..., None]).sum(1)), N[ea[k[i]]])
        du = np.abs((U[V[i]] * W[..., None]).sum(1) - U[ea[k[i]]]).max(1)
        e = np.max([h / tol, du / uv, np.degrees(np.arccos(np.clip(dn, -1, 1))) / turn, bent[k[i]]], 0) + acc[G[ea[k[i]]]]
        good = (within[i] > np.where(er[k[i]], -0.06, -0.02)) & (e < 1) & ~bad[k[i]] & (shared[k[i]] == np.where(er[k[i]], 1, 2))
        cost = np.full(len(ea), np.inf)
        cost[k[i][good]] = e[good] + 1e-3 * long(P[ea] - P[eb])[k[i][good]] / size
        pu, pi = np.unique(G[ea].astype(np.int64) * ng + G[eb], return_inverse=True)                 # both sides of a fold together
        worst = np.zeros(len(pu))
        np.maximum.at(worst, pi, cost)
        src = pu // ng
        worst[np.bincount(pi) != many[src]] = np.inf
        best = np.full(ng, np.inf)
        np.minimum.at(best, src, worst)
        win = np.flatnonzero(np.isfinite(worst) & (worst == best[src]))
        if not len(win):
            break
        win = win[np.unique(src[win], return_index=True)[1]]
        rank = np.full(ng, np.inf)
        rank[src[win]] = best[src[win]] + 1e-7 * (src[win] * 7919 % 100003)
        low, mine = rank[G[F]].min(1), np.full(ng, np.inf)
        for j in range(3):
            np.minimum.at(mine, G[F[:, j]], low)
        sel = np.zeros(len(pu), bool)
        sel[win] = mine[src[win]] == rank[src[win]]      # places that go at the same time share no triangle
        go, to = sel[pi], np.arange(nv)
        to[ea[go]] = eb[go]
        np.maximum.at(acc, G[eb[go]], worst[pi][go])     # errors add up along the way
        F = to[F]
        F = F[(F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2])]
        if sel.sum() < max(4, enough * len(F) / 2):
            break
    w.T = np.concatenate([_swapped(P, N, U, F, tol * 0.7, turn, uv, far, 8), rest])
    w.own = of_vertex[w.T[:, 0]]
    return w.part()


@kept
def lighter(part: Part, tol: float | None = None, turn: float = 2.0, far: float | None = None, rounds: int = 40, old: np.ndarray | None = None, to: int | None = None) -> Part:
    """The same part with the triangles it needs. A corner goes when the surface stays within ``tol`` metres of it (None: a quarter of detail()) and its direction within ``turn``
    degrees. Corners on an edge, a border or a change of material go only along that line and only where it is straight; both sides go together, so nothing opens.
    to: at most so many triangles, with as small a change as that allows (tol and turn then follow by themselves). far: no side gets longer than this. old: places (n, 3) that must stay."""
    if to is None:
        return _once(part, tol, turn, far, rounds, old)
    if to < 4:
        raise ShapeError(f"lighter: to={to}; a closed body has at least 4 triangles")
    if part.triangles <= to:
        return part
    P = np.concatenate([n.P for n in part.nets])
    first, most = L.tolerance() / 4, 0.1 * float(np.linalg.norm(np.ptp(P, axis=0)))
    at = lambda x: _once(part, first * (most / first) ** x, min(2 + 38 * x, 40), far, rounds, old)  # noqa: E731
    lo, hi, best, least = 0.0, 1.0, None, None
    p = at(0.0)
    if p.triangles <= to:
        return p
    for _ in range(9):                                   # the smallest change that is enough
        x = (lo + hi) / 2
        p = at(x)
        least = p.triangles if least is None else min(least, p.triangles)
        if p.triangles <= to:
            hi, best = x, p
            if p.triangles > 0.97 * to:
                break
        else:
            lo = x
    if best is None:
        raise ShapeError(f"lighter: to={to} is not enough for this part, {least} is about the least that keeps its pieces and edges; take fewer pieces or a simpler form")
    return best


def _once(part: Part, tol, turn, far, rounds, old) -> Part:
    from patina.mesh import lean

    if far is None and old is None and rounds == 40 and lean.ready():                    # better and quicker; what it cannot do is done here
        from patina.shape.tidy import lightened

        return lightened(part, tol or L.tolerance() / 4, turn)
    return _thinned(part, tol, turn, far, rounds, old)


__all__ = ["lighter"]
