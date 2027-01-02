"""Fewer, larger UV pieces: neighbours are joined wherever the surface runs on smoothly between them and the joined piece still lies flat.

xatlas cuts carefully but leaves a rounded body in hundreds of strips: every cut is a seam and needs room around it. ``join`` starts from its pieces and takes
the pair with the longest common border first. The smaller one is turned and moved so that the borders meet, then the whole is relaxed (as rigid as possible: Liu
et al. 2008, "A Local/Global Approach to Mesh Parameterization"). It stays joined when nothing is stretched beyond LIMIT, nothing is folded over, and
nothing lies on anything else. ``shorten`` cuts what is longer than the picture is wide: one long hose would otherwise make everything else small.

Only corners that are one vertex count as common: patina.mesh.uv gives each face group vertices of its own, so that pieces never reach over a hard edge, from
one part to another or from one material to another."""

from __future__ import annotations

import heapq

import numpy as np

LIMIT = (0.80, 1.25)            # how small and how large a length on the picture may be, 1 = true
EMPTY, LARGE = 0.35, 0.004       # a piece that fills less of the box around it is cut, when the box is larger than this share of the whole
ROUNDS = 6                      # of relaxing
SAME = 1e-3                     # two pairs of pieces are copies of each other when no corner differs by more than this share of their size
NEARLY = 1.05                   # only a piece that misses LIMIT by less than this is relaxed a second time, and longer: of the others 1 in 80 would still come to lie flat
FEW = 96                        # with so many corners at most, a full matrix is turned over quicker than a sparse one is set up. From 100 on OpenBLAS shares it out, and the last digits depend on how many cores there are
MOST = 6000                     # triangles of a joined piece: beyond, relaxing takes long and little is won


def flat(P, T):
    """Each triangle laid flat on its own: (t, 3, 2), true to size, and its area."""
    a, b, c = (P[T[:, i]] for i in range(3))
    e, d = b - a, c - a
    long = np.maximum(np.linalg.norm(e, axis=1), 1e-12)
    x = (e * d).sum(1) / long
    y = np.linalg.norm(np.cross(e, d), axis=1) / long
    q = np.zeros((len(T), 3, 2))
    q[:, 1, 0], q[:, 2, 0], q[:, 2, 1] = long, x, y
    return q, 0.5 * long * y


def lengths(q, area, uv):
    """The largest and the smallest stretch of each triangle (negative: it is turned over). Slivers without area count as true."""
    ok = area > 1e-12
    x1, x2, y2 = (np.where(ok, v, w) for v, w in ((q[:, 1, 0], 1), (q[:, 2, 0], 0), (q[:, 2, 1], 1)))
    e, d = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    u = e / x1[:, None]
    v = (d - u * x2[:, None]) / y2[:, None]
    s, r = np.hypot(u[:, 0] + v[:, 1], u[:, 1] - v[:, 0]), np.hypot(u[:, 0] - v[:, 1], u[:, 1] + v[:, 0])
    return np.where(ok, (s + r) / 2, 1), np.where(ok, (s - r) / 2, 1)


class Relax:
    """As rigid as possible, for one piece: T into n vertices, q its triangles laid flat."""

    def __init__(self, T, n, q):
        self.T, self.n = T, n
        w = []
        for i in range(3):                               # the cotangent of the corner opposite each side; never negative, so that nothing can fold
            o, a, b = q[:, (i + 2) % 3], q[:, i], q[:, (i + 1) % 3]
            x, y = a - o, b - o
            w.append(np.clip((x * y).sum(1) / np.maximum(np.abs(x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]), 1e-12), 0.02, 50))
        self.w = np.stack(w, 1)
        self.i, self.j, k = T.ravel(), T[:, [1, 2, 0]].ravel(), self.w.ravel()
        i, j = self.i, self.j
        a, b, v, least = np.concatenate([i, j, i, j]), np.concatenate([i, j, j, i]), np.concatenate([k, k, -k, -k]), 1e-9 * float(k.sum()) / n + 1e-12
        if n <= FEW:
            L = np.bincount(a * n + b, v, n * n).reshape(n, n)
            L[np.arange(n), np.arange(n)] += least
            self.solve = np.linalg.inv(L).__matmul__
        else:
            import scipy.sparse as sp
            from scipy.sparse.linalg import splu

            self.solve = splu(sp.coo_matrix((v, (a, b)), (n, n)).tocsc() + sp.eye(n, format="csc") * least).solve
        self.side = q - np.roll(q, -1, axis=1)           # each side in the flat triangle

    def __call__(self, uv, rounds=ROUNDS):
        for _ in range(rounds):
            now = uv[self.T] - uv[self.T[:, [1, 2, 0]]]
            c = np.einsum("ts,tsk,tsk->t", self.w, now, self.side)                         # the turn that brings each flat triangle nearest to where it is now
            s = np.einsum("ts,ts->t", self.w, now[..., 1] * self.side[..., 0] - now[..., 0] * self.side[..., 1])
            r = np.maximum(np.hypot(c, s), 1e-20)
            c, s = (c / r)[:, None], (s / r)[:, None]
            x, y = self.side[..., 0], self.side[..., 1]
            want = (np.stack([c * x - s * y, s * x + c * y], -1) * self.w[..., None]).reshape(-1, 2)
            b = np.stack([np.bincount(self.i, want[:, k], self.n) - np.bincount(self.j, want[:, k], self.n) for k in (0, 1)], 1)
            uv = self.solve(b)
        return uv


def _sides(T):
    return np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)


def rim(T):
    """The sides that belong to one triangle only, (n, 2)."""
    u, k = np.unique(_sides(T), axis=0, return_counts=True)
    return u[k == 1]


def laps(uv, F) -> bool:
    """Do the triangles round a corner lie over each other? A slit whose ends are shut can lap over itself without its outline ever cutting itself: only at its ends one sees it.
    No triangle is turned over."""
    a = uv[F]
    x, y = np.roll(a, -1, 1) - a, np.roll(a, 1, 1) - a
    turn = np.abs(np.arctan2(x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0], (x * y).sum(-1)))
    if np.bincount(F.ravel(), turn.ravel()).max() > 2 * np.pi + 1e-4:
        return True
    b, c = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).T                             # sides along which the surface lies on the left
    n = int(F.max()) + 1
    lone = ~np.isin(b * n + c, c * n + b)
    b, c = b[lone], c[lone]
    twice = np.bincount(b, minlength=n) > 1                                                        # two wedges of surface meet in one corner: going round it, begin and end must take turns
    if not twice.any():
        return False
    begin, end = twice[b], twice[c]
    at, to = np.r_[b[begin], c[end]], np.r_[c[begin], b[end]]
    kind = np.r_[np.ones(begin.sum(), int), np.zeros(end.sum(), int)]
    d = uv[to] - uv[at]
    angle = np.mod(np.arctan2(d[:, 1], d[:, 0]) + 1e-7 * kind, 2 * np.pi)
    o = np.lexsort((angle, at))
    at, kind = at[o], kind[o]
    return bool(((at[1:] == at[:-1]) & (kind[1:] == kind[:-1])).any())


def crosses(uv, sides) -> bool:
    """Does the outline cut itself?"""
    a, b = uv[sides[:, 0]], uv[sides[:, 1]]
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    order = np.argsort(lo[:, 0], kind="stable")
    a, b, lo, hi, s = a[order], b[order], lo[order], hi[order], sides[order]
    n = np.maximum(np.searchsorted(lo[:, 0], hi[:, 0], "right") - np.arange(len(a)) - 1, 0)
    i = np.repeat(np.arange(len(a)), n)
    j = i + 1 + np.arange(len(i)) - np.repeat(np.cumsum(n) - n, n)
    k = (lo[i, 1] <= hi[j, 1]) & (lo[j, 1] <= hi[i, 1]) & (s[i, 0] != s[j, 0]) & (s[i, 0] != s[j, 1]) & (s[i, 1] != s[j, 0]) & (s[i, 1] != s[j, 1])
    i, j = i[k], j[k]

    def side(p, q, r):
        return (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0])

    return bool(((side(a[i], b[i], a[j]) * side(a[i], b[i], b[j]) < 0) & (side(a[j], b[j], a[i]) * side(a[j], b[j], b[i]) < 0)).any())


def _meet(A, B):
    """The turn M and the middles a, b with which (B - b) M^T + a lies on A as well as it can; never mirrored."""
    a, b = A.mean(0), B.mean(0)
    x, y = A - a, B - b
    c, s = (x * y).sum(), (x[:, 1] * y[:, 0] - x[:, 0] * y[:, 1]).sum()
    return np.array([[c, -s], [s, c]]) / max(np.hypot(c, s), 1e-20), a, b


def box(uv) -> tuple[float, float]:
    """How long and how wide a piece is, turned as it lies best."""
    w = uv - uv.mean(0)
    a, b = np.ptp(w @ np.linalg.eigh(w.T @ w)[1], axis=0)
    return float(max(a, b)), float(min(a, b))


def _wasteful(uv, area, whole) -> bool:
    """A hoop or a hook: large for the picture, and most of the room around it empty."""
    a, b = box(uv)
    return a * b > LARGE * whole and area < EMPTY * a * b


def join(P, T, piece, uv, longest: float = np.inf):
    """P (n, 3), T (t, 3), piece (t,): the piece of each triangle, 0 = none; uv (t, 3, 2): its corners on the picture in metres, none mirrored.
    Gives (piece, uv) with fewer pieces; the numbers of those that were joined to another fall away."""
    P, T, piece, uv = np.asarray(P, float), np.asarray(T, np.int64), np.asarray(piece, np.int64).copy(), np.asarray(uv, float).copy()
    q, area = flat(P, T)
    whole = float(area.sum())
    tris = {int(c): np.flatnonzero(piece == c) for c in np.unique(piece[piece > 0])}
    e, of = _sides(T), np.tile(np.arange(len(T)), 3)
    order = np.lexsort((e[:, 1], e[:, 0]))
    e, of = e[order], of[order]
    k = np.flatnonzero((e[1:] == e[:-1]).all(1))
    long = np.linalg.norm(P[e[k, 0]] - P[e[k, 1]], axis=1)
    near: dict[int, dict[int, float]] = {c: {} for c in tris}
    for x, y, m in zip(piece[of[k]].tolist(), piece[of[k + 1]].tolist(), long.tolist(), strict=True):
        if x != y and x and y:
            near[x][y] = near[y][x] = near[x].get(y, 0) + m
    age, around, heap, seen = dict.fromkeys(tris, 0), {}, [], {}
    for c, t in tris.items():
        r = rim(T[t])
        around[c] = float(np.linalg.norm(P[r[:, 0]] - P[r[:, 1]], axis=1).sum())

    def offer(x, y):
        x, y = min(x, y), max(x, y)
        heapq.heappush(heap, (-near[x][y] / max(min(around[x], around[y]), 1e-9), x, y, age[x], age[y]))

    for x in near:
        for y in near[x]:
            if x < y:
                offer(x, y)
    while heap:
        _, x, y, i, j = heapq.heappop(heap)
        if x not in tris or y not in tris or age[x] != i or age[y] != j:
            continue
        if len(tris[x]) < len(tris[y]):
            x, y = y, x
        t = np.concatenate([tris[x], tris[y]])
        if len(t) > MOST:
            continue
        got = _again(seen, T[t], len(tris[x]), uv[t], q[t], area[t], longest, whole)
        if got is None:
            continue
        uv[t], piece[tris[y]], tris[x] = got, x, t
        around[x] += around[y] - 2 * near[x][y]
        age[x] += 1
        for z, m in near.pop(y).items():
            del near[z][y]
            if z != x:
                near[x][z] = near[z][x] = near[x].get(z, 0) + m
        del tris[y]
        for z in near[x]:
            offer(x, z)
    return piece, uv


def _upright(uv):
    """A piece with its first corner in the middle and its first side along x, and the turn M and the place a that lead back: uv = it @ M + a."""
    a, d = uv[0, 0], uv[0, 1] - uv[0, 0]
    d = d / max(float(np.hypot(*d)), 1e-20)
    M = np.array([d, [-d[1], d[0]]])
    return (uv - a) @ M.T, M, a


def _again(seen: dict, T, m, uv, q, area, longest, whole):
    """_together, once for all copies of a pair: a screw, a rivet and a letter come many times."""
    v, F = np.unique(T, return_inverse=True)
    F = F.reshape(-1, 3)
    first, M, a = _upright(uv[:m])
    sign = np.concatenate([first.ravel(), _upright(uv[m:])[0].ravel(), q.ravel()])
    known = seen.setdefault((m, F.tobytes()), [])
    for other, got in known:
        if np.abs(other - sign).max() <= SAME * np.abs(sign).max():
            return None if got is None else got @ M + a
    got = _together(F, len(v), m, uv, q, area, longest, whole)
    if len(known) < 32:
        known.append((sign, None if got is None else (got - a) @ M.T))
    return got


def _together(F, n, m, uv, q, area, longest, whole):
    """The corners (t, 3, 2) of two pieces as one, F into its n vertices, the first m triangles being the first piece; None when they do not go together."""
    at = np.full((2, n, 2), np.nan)
    for k, s in enumerate((slice(0, m), slice(m, None))):
        at[k, F[s].ravel()] = uv[s].reshape(-1, 2)
    both = np.isfinite(at[:, :, 0]).all(0)
    if both.sum() < 2:
        return None
    M, a, b = _meet(at[0, both], at[1, both])
    other = (at[1] - b) @ M.T + a
    off = float(np.linalg.norm(other[both] - at[0, both], axis=1).max())
    out = np.where(both[:, None], (at[0] + other) / 2, np.where(np.isfinite(at[0]), at[0], other))
    size = float(np.linalg.norm(np.ptp(out, axis=0)))
    if off > 0.35 * size:                                # the borders bend away from each other: a ring that would have to close
        return None
    good, relax = area > 1e-10, None
    for rounds in (*((0,) if off < 1e-4 * size else ()), ROUNDS, 4 * ROUNDS):
        if rounds:
            relax = relax or Relax(F, n, q)
            out = relax(out, rounds)
        hi, lo = lengths(q, area, out[F])
        if not good.any() or (lo[good].min() >= LIMIT[0] and hi[good].max() <= LIMIT[1]):
            break
        off = max(LIMIT[0] / max(lo[good].min(), 1e-9), hi[good].max() / LIMIT[1])
        if off > (NEARLY if rounds else 2):
            return None
    else:
        return None
    if box(out)[0] > longest or _wasteful(out, float(area.sum()), whole) or crosses(out, rim(F)) or laps(out, F):
        return None
    return out[F]


def shorten(T, piece, uv, longest: float):
    """Cuts in two, again and again, what is longer than `longest` or a hoop around nothing. Gives the new numbers of the pieces."""
    piece = np.asarray(piece, np.int64).copy()
    e, d = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    area = np.abs(e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0]) / 2
    whole, new = float(area.sum()), int(piece.max(initial=0))
    todo = [np.flatnonzero(piece == c) for c in range(1, new + 1)]
    while todo:
        t = todo.pop()
        if len(t) < 2 or not (box(uv[t].reshape(-1, 2))[0] > longest or _wasteful(uv[t].reshape(-1, 2), float(area[t].sum()), whole)):
            continue
        w = uv[t].reshape(-1, 2) - uv[t].reshape(-1, 2).mean(0)
        x = (w @ np.linalg.eigh(w.T @ w)[1][:, 1]).reshape(-1, 3).mean(1)
        far = x > _shortest(T[t], uv[t], x)
        if far.all() or not far.any():
            continue
        parts = [h[own == g] for h in (t[~far], t[far]) for own in (_loose(T[h]),) for g in range(own.max() + 1)]
        for h in parts[1:]:
            new += 1
            piece[h] = new
        todo += parts
    return piece


def _shortest(T, uv, x) -> float:
    """Where between a third and two thirds of the way along x the cut is shortest: beside long thin triangles it would otherwise run up and down between them."""
    e, of = _sides(T), np.tile(np.arange(len(T)), 3)
    long = np.linalg.norm(uv[:, [0, 1, 2]] - uv[:, [1, 2, 0]], axis=2).T.ravel()
    o = np.lexsort((e[:, 1], e[:, 0]))
    k = np.flatnonzero((e[o][1:] == e[o][:-1]).all(1))
    a, b = x[of[o][k]], x[of[o][k + 1]]
    at = x.min() + np.ptp(x) * np.linspace(1 / 3, 2 / 3, 21)[np.argsort(np.abs(np.arange(21) - 10), kind="stable")]       # from the middle outwards: the first of equals is the most even
    cut = ((np.minimum(a, b) <= at[:, None]) & (np.maximum(a, b) > at[:, None])) @ long[o][k]
    ok = (x > at[:, None]).any(1) & (x <= at[:, None]).any(1)
    return float(at[np.where(ok, cut, np.inf).argmin()])


def _loose(T):
    """The connected group of each triangle, from 0."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if not len(T):
        return np.zeros(0, int)
    e, of = _sides(T), np.tile(np.arange(len(T)), 3)
    o = np.lexsort((e[:, 1], e[:, 0]))
    k = np.flatnonzero((e[o][1:] == e[o][:-1]).all(1))
    return connected_components(coo_matrix((np.ones(len(k)), (of[o][k], of[o][k + 1])), (len(T), len(T))), directed=False)[1]
