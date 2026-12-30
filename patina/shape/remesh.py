"""A new, clean, closed net for parts that are fused, grown, open or tangled.

    lump = remesh(old, size=0.004)                                       # cells of 4 mm, then as few triangles as detail() allows
    skin = remesh(sheet_metal, size=0.002, thick=0.004)                  # an open sheet becomes a closed plate

meshoptimizer lays a grid of cells over the part and draws a closed skin round it. After that the corners lie on the old surface, folds run along the old edges, directions, stuffs and tints
come from the old surface, and what is not needed goes.
"""

from __future__ import annotations

import math

import numpy as np

from patina.shape import lines as L
from patina.shape.fuse import Field
from patina.shape.kept import kept
from patina.shape.net import Net, Part, ShapeError, cross, dot, long, unit, welded
from patina.shape.press import Work, _part, rims

CELLS = 256                                              # along the longest side; more the library does not do


class _Old:
    """The old surface, to be asked for the nearest place on it."""

    def __init__(self, part: Part, near, cell: float):
        w = Work(part)
        self.w, self.f = w, Field(w.X, w.T, near, 4 * cell, 1.5 * cell, own=np.arange(len(w.T)))
        self.own = w.own

    def ask(self, P):
        """(distances, places, triangles, shares of their corners)"""
        if not len(P):
            return np.zeros(0), np.zeros((0, 3)), np.zeros(0, int), np.zeros((0, 3))
        out = [self.f.ask(P[i:i + 20_000]) for i in range(0, len(P), 20_000)]
        d, _, Y, J, W = (np.concatenate(x) for x in zip(*out))
        return np.abs(d), Y, J, W

    def looks(self, P):
        _, _, J, W = self.ask(P)
        return unit(self.f.corner(J, W)[:, 3:6])


def _sides(T, n: int):
    """Every edge between two triangles: (its ends a, b as the first triangle has them, the corner c across in the first, d in the second, both triangles)"""
    a, b, c = T.ravel(), np.roll(T, -1, 1).ravel(), np.roll(T, -2, 1).ravel()
    key, back = a.astype(np.int64) * n + b, b.astype(np.int64) * n + a
    _, i, j = np.intersect1d(key, back, return_indices=True)
    m = a[i] < b[i]
    i, j = i[m], j[m]
    return a[i], b[i], c[i], c[j], i // 3, j // 3


def _turned(P, T, old: _Old, cell: float, line) -> np.ndarray:
    """Neighbours exchange their common edge where the other one lies nearer to the old surface: so edges run along a fold and not across it. line: corners that lie on a sharp edge or a border of stuffs."""
    n, fresh = len(P), np.ones(len(T), bool)
    for _ in range(12):
        a, b, c, d, s, t = _sides(T, n)
        have = np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)
        g = (c != d) & (fresh[s] | fresh[t])
        a, b, c, d, s, t = (x[g] for x in (a, b, c, d, s, t))
        N = cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        F1, F2 = np.stack([a, d, c], 1), np.stack([d, b, c], 1)
        N1, N2 = (cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) for F in (F1, F2))
        S = unit(N[s] + N[t])
        low = 0.02 * cell**2
        ok = (dot(unit(N1), S) > 0.3) & (dot(unit(N2), S) > 0.3) & (np.minimum(long(N1), long(N2)) > np.minimum(low, 0.5 * np.minimum(long(N[s]), long(N[t]))))
        ok &= ~np.isin(np.minimum(c, d).astype(np.int64) * n + np.maximum(c, d), have)
        ok &= long(P[c] - P[d]) < np.maximum(1.2 * long(P[a] - P[b]), 1.8 * cell)      # no long chords over a fold
        i = np.flatnonzero(ok)
        e1 = old.ask((P[a[i]] + P[b[i]]) / 2)[0]
        along = line[c[i]] & line[d[i]] & ~(line[a[i]] & line[b[i]])
        m = (e1 > 0.002 * cell) | along
        i, e1, along = i[m], e1[m], along[m]
        if not len(i):
            break
        gain = (e1 - old.ask((P[c[i]] + P[d[i]]) / 2)[0]) / cell
        gain = np.where((np.abs(gain) < 0.02) & along, 0.02, gain)
        m = gain > 0.002
        i, gain = i[m], gain[m]
        if not len(i):
            break
        fresh = np.zeros(len(T), bool)
        fresh[s[i]] = fresh[t[i]] = True
        rank = np.zeros(len(T))
        gain = gain + 1e-9 * np.arange(len(gain))
        np.maximum.at(rank, s[i], gain)
        np.maximum.at(rank, t[i], gain)
        m = (rank[s[i]] == gain) & (rank[t[i]] == gain)  # each triangle takes part in one exchange at most
        i = i[m]
        _, u = np.unique(np.minimum(c[i], d[i]).astype(np.int64) * n + np.maximum(c[i], d[i]), return_index=True)
        i = i[u]
        T = T.copy()
        T[s[i]], T[t[i]] = F1[i], F2[i]
    return T


def _lines(w: Work, sharp: float) -> np.ndarray:
    """(n, 2, 3): the edges of the old surface that turn sharply, marked by its directions or by its faces, and those at which one stuff ends and another begins."""
    names = {s: i for i, s in enumerate(dict.fromkeys(w.stuffs))}
    kind = np.array([names[s] for s in w.stuffs])[w.own]
    A, B, side = w._edges()
    X = w.P[w.T]
    F = unit(cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]))
    of, tri = side.ravel(), np.repeat(np.arange(len(w.T)), 3)
    o = np.argsort(of, kind="stable")
    k = np.flatnonzero(of[o][1:] == of[o][:-1])
    e, s, t = of[o[k]], tri[o[k]], tri[o[k + 1]]
    m = (kind[s] != kind[t]) | (dot(F[s], F[t]) < math.cos(math.radians(sharp)))
    e = np.unique(e[m])
    e = e[long(A[e] - B[e]) > 1e-9]
    return np.stack([A[e], B[e]], 1)


class _Lines:
    """Those lines, to be asked for the nearest place on them."""

    def __init__(self, lines, cell: float):
        from scipy.spatial import cKDTree

        self.lines = lines
        k = np.maximum(np.ceil(long(lines[:, 1] - lines[:, 0]) / (0.05 * cell)).astype(int), 1) + 1
        self.i = i = np.repeat(np.arange(len(lines)), k)
        s = ((np.arange(len(i)) - np.repeat(np.cumsum(k) - k, k)) / (k[i] - 1))[:, None]
        self.tree = cKDTree(lines[i, 0] * (1 - s) + lines[i, 1] * s) if len(lines) else None

    def near(self, P) -> tuple[np.ndarray, np.ndarray]:
        """(places on the lines, distances)"""
        if self.tree is None:
            return P.copy(), np.full(len(P), np.inf)
        i = self.i[self.tree.query(P)[1]]
        a, e = self.lines[i, 0], self.lines[i, 1] - self.lines[i, 0]
        to = a + np.clip(dot(P - a, e) / dot(e, e), 0, 1)[:, None] * e
        return to, long(P - to)


def _snapped(P, T, along: _Lines, cell: float) -> tuple[np.ndarray, np.ndarray]:
    """Corners close to a line go onto it, and to where lines meet or turn, if no triangle turns over: (places, which lie on a line)."""
    from scipy.spatial import cKDTree

    lines = along.lines
    if not len(lines):
        return P, np.zeros(len(P), bool)
    to, d = along.near(P)
    # where lines meet or turn, one corner goes exactly there
    ends = lines.reshape(-1, 3)
    way = unit(np.stack([lines[:, 1] - lines[:, 0], lines[:, 0] - lines[:, 1]], 1)).reshape(-1, 3)
    w = welded(ends)
    n = int(w.max()) + 1
    pull = long(np.stack([np.bincount(w, way[:, q], n) for q in range(3)], 1))
    knot = np.flatnonzero((np.bincount(w, minlength=n) != 2) | (pull > 0.5))
    V = np.zeros((n, 3))
    V[w] = ends
    far, who = cKDTree(P).query(V[knot])
    near = far < 0.6 * cell
    to[who[near]], d[who[near]] = V[knot[near]], 0
    go = d < 0.45 * cell
    old = unit(cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]))
    for _ in range(20):
        Q = np.where(go[:, None], to, P)
        new = cross(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]])
        bad = ((dot(unit(new), old) < 0.3) | (long(new) < 0.02 * cell**2)) & go[T].any(1)
        if not bad.any():
            break
        move = np.where(go[T], long(to - P)[T], -1)
        go[T[np.arange(len(T)), move.argmax(1)][bad]] = False
    return np.where(go[:, None], to, P), go


def _dressed(P, T, old: _Old, cell: float, sharp: float) -> Part:
    """Directions, stuffs and tints from the old surface. An edge is hard where the old surface looks to different sides right and left of it."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    n, X = len(P), P[T]
    M = X.mean(1)
    F = unit(cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]))
    d, _, J, _ = old.ask(M)
    own = old.own[old.f.own[J]]
    a, b, c, e, s, t = _sides(T, n)
    mid = (P[a] + P[b]) / 2

    def looks(Q, face):
        """Which way the old surface looks at Q; what looks to another side than the triangle belongs to another sheet."""
        _, _, j, w = old.ask(Q)
        N = unit(old.f.corner(j, w)[:, 3:6])
        return np.where((dot(N, face) > 0.3)[:, None], N, face)

    step = lambda q: q / np.maximum(long(q), 1e-30)[:, None] * np.minimum(0.3 * long(q), 0.15 * cell)[:, None]  # noqa: E731
    one, two = looks(mid + step(M[s] - mid), F[s]), looks(mid + step(M[t] - mid), F[t])
    soft = dot(one, two) > math.cos(math.radians(sharp))
    at = lambda tri, v: tri * 3 + (T[tri] == v[:, None]).argmax(1)  # noqa: E731
    I = np.concatenate([at(s, a)[soft], at(s, b)[soft]])  # noqa: E741
    K = np.concatenate([at(t, a)[soft], at(t, b)[soft]])
    lab = connected_components(coo_matrix((np.ones(len(I)), (I, K)), shape=(3 * len(T),) * 2), directed=False)[1]
    m = int(lab.max()) + 1
    count = np.bincount(lab, minlength=m)
    C, G = (np.stack([np.bincount(lab, np.repeat(x[:, i], 3), m) for i in range(3)], 1) for x in (M, F))
    V = np.zeros((m, 3))
    V[lab] = X.reshape(-1, 3)
    place = np.zeros(m, int)
    place[lab] = T.ravel()
    parted = count < np.bincount(T.ravel(), minlength=n)[place]                    # on a hard edge: asked a little beside it
    Q = V + parted[:, None] * step(C / count[:, None] - V)
    _, _, j, w = old.ask(Q)
    Y = old.f.corner(j, w)
    G = unit(G)
    N = unit(Y[:, 3:6])
    N = np.where((dot(N, G) > 0.5)[:, None], N, G)[lab]
    i = np.flatnonzero(dot(N, np.repeat(F, 3, 0)) < 0.8)                           # a splinter along an edge joined the two sides: each looks its own way again
    if len(i):
        V, C = X.reshape(-1, 3)[i], M[i // 3]
        N[i] = looks(V + step(C - V), F[i // 3])
    w = old.w
    out = np.concatenate([X.reshape(-1, 3), N, np.zeros((len(lab), 2)), Y[lab, 8:11]], 1).reshape(-1, 3, 11)
    return _part(out, own, w.stuffs, [False] * len(w.stuffs), w.tinted)


def _plate(sheet: Part, t: float) -> tuple[Part, Part]:
    """A sheet with a back and a flat border all round: (all of it, to find out what is inside; without the pieces of the back that are no use as a guide). Close to its border a
    sheet is often bent over by a hair: the back goes the way of the surface beside it."""
    from scipy.spatial import cKDTree

    w, loops = Work(sheet), rims(sheet)
    border = _Lines(np.concatenate([np.stack([r.points, np.roll(r.points, -1, 0)], 1)[:None if r.closed else -1] for r in loops]), t)
    N = w.mean_normals()
    edge = border.near(w.P)[1] < 0.3 * t
    if edge.any() and not edge.all():
        N[edge] = N[~edge][cKDTree(w.P[~edge]).query(w.P[edge])[1]]
    X = w.X.copy()
    X[:, :3], X[:, 3:6] = w.P - N * t, -N
    back = [Net(X[:, :3], X[:, 3:6], w.T[w.own == i][:, ::-1], None, n.stuff, X[:, 8:11] if w.tinted[i] else None) for i, n in enumerate(sheet.nets)]
    tree = cKDTree(w.P)
    for r in loops:
        P = np.concatenate([r.points, r.points[:1]]) if r.closed else r.points
        Q, n = P - N[tree.query(P)[1]] * t, len(P)
        i = np.arange(n - 1)
        T = np.concatenate([np.stack([i + 1, i, i + n], 1), np.stack([i + 1, i + n, i + n + 1], 1)])      # the surface lies on the left of its border, seen from outside
        V = np.concatenate([P, Q])[T].reshape(-1, 3)
        F = cross(V[1::3] - V[::3], V[2::3] - V[::3])
        back.append(Net(V, np.repeat(unit(F), 3, 0), np.arange(len(V)).reshape(-1, 3), None, sheet.nets[0].stuff, None))
    front, guide = Field(w.X, w.T, w.P, 2 * t, t), list(sheet.nets)
    for n in back:
        V = n.P[n.T]
        ok = dot(cross(V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]), n.N[n.T].sum(1)) > 0      # else a sharp bend turned it over
        d, _, Y = front.ask(V.mean(1))[:3]
        ok &= (np.abs(d) > 0.5 * t) | (border.near(Y)[1] < 0.2 * t)                     # else it runs close under the sheet
        if ok.any():
            guide.append(Net(n.P, n.N, n.T[ok], n.UV, n.stuff, n.C))
    return Part([*sheet.nets, *back]), Part(guide)


@kept
def _anew(part: Part, size: float, error: float, sharp: float, thick: float | None) -> Part:
    from patina.mesh import lean
    from patina.shape.tidy import lightened

    longest, first = float(part.size.max()), None
    if any(np.ptp(r.points, axis=0).max() > size for r in rims(part)):
        first = part.triangles
        part, guide = _plate(part, max(thick or 0, 2.5 * size))
        longest = float(part.size.max())
    w = Work(part)
    P, T = lean.voxels(w.P, w.T, int(np.clip(math.ceil(longest / size), 4, CELLS)))
    if not len(T):
        raise ShapeError(f"remesh: nothing is left at size={size:g}; take a smaller one")
    cell = longest / int(np.clip(math.ceil(longest / size), 4, CELLS))
    if first:
        part, w = guide, Work(guide)
    old = _Old(part, P, cell)
    P = old.ask(P)[1]
    along = _Lines(_lines(w, sharp), cell)
    P, on = _snapped(P, T, along, cell)
    T = _turned(P, T, old, cell, on)
    for _ in range(5):                                   # finer where the old surface is rounder than the cells
        x = Work(Part([Net(P, np.zeros_like(P) + [0, 0, 1.0], T)]))
        A, B, side = x._edges()
        far = long(A - B)
        ends = np.zeros((2, len(A)), int)
        ends[:, side.ravel()] = T.ravel(), np.roll(T, -1, 1).ravel()
        new = old.f.own[old.ask(P)[2]] >= first if first else np.zeros(len(P), bool)          # the back that a sheet was given: any shape will do
        may = ~new[ends].any(0)
        i = np.flatnonzero((far > 0.2 * cell) & may)
        which = np.zeros(len(A), bool)
        off = old.ask((A[i] + B[i]) / 2)[0]
        which[i] = (off > 0.5 * error) & (off < 0.3 * far[i])                          # further off is no bow but a fold, and halving does not help
        i = np.flatnonzero(~on[ends].any(0) & (far > 0.02 * cell) & may)
        N = old.looks(P)
        i = i[dot(N[ends[0, i]], N[ends[1, i]]) < math.cos(math.radians(sharp))]
        which[i] |= along.near((A[i] + B[i]) / 2)[1] < 0.6 * far[i]                    # it runs from one side of a sharp edge to the other
        if not which.any():
            break
        n = len(P)
        x.halve(which, side)
        Q = x.P[n:]
        to, d = along.near(Q)
        fold = d < np.maximum(2 * old.ask(Q)[0], 0.01 * cell)                          # it cuts a corner off: the new one goes onto the edge
        P, T = np.concatenate([P, np.where(fold[:, None], to, old.ask(Q)[1])]), x.T
        on = np.r_[on, fold]
        T = _turned(P, T, old, cell, on)
    return lightened(_dressed(P, T, old, cell, sharp), error / 2, 2.0)


def remesh(part: Part, size: float | None = None, error: float | None = None, sharp: float = 30.0, thick: float | None = None) -> Part:
    """Makes a new, clean, closed net of a part, whatever state the old one is in: pieces that stand in each other, holes, faces that do not fit, a tangle from a scan. For a sound part that only has too many
    triangles, take lighter(). size: metres of a cell (None: a hundredth of the longest side; at most 256 along it). What is thinner than two cells, or closer to each other, can grow together or vanish; a line
    five cells wide stays crisp. error: how far the new surface may lie from the old one, metres (None: detail()); single spots along sharp edges can lie a little further off. sharp: edges whose sides turn by
    more degrees stay hard. thick: an open sheet becomes a closed plate this thick, inwards; at least two and a half cells. Stuffs, tints and the shading of the old surface are taken over. Lost are the old layout
    of the textures (UV): they are laid on anew from six sides, so a picture that was painted for this mesh no longer fits; and all that lies inside."""
    from patina.mesh import lean

    if not isinstance(part, Part) or not part.nets:
        raise ShapeError("remesh: give it a part that has a surface")
    if not lean.ready():
        raise ShapeError("remesh needs the library meshoptimizer: bash scripts/fetch_toolchain.sh meshoptimizer")
    longest = float(part.size.max())
    size = longest / 100 if size is None else float(size)
    if not size > 0:
        raise ShapeError(f"remesh: size={size:g}; metres of a cell")
    if longest / size > CELLS + 0.5:
        raise ShapeError(f"remesh: size={size:g} is too fine for a part {longest:.3g} m long; at least {longest / CELLS:.2g}, or remesh it in pieces")
    return _anew(part, size, error or L.tolerance(), sharp, thick)


__all__ = ["remesh"]
