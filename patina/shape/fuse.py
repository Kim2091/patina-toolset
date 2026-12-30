"""Closed bodies joined into one, or taken out of each other, with a rounded inner edge where they meet, as on a cast part.

    body = fuse(block, pipe, round=0.008)                                # one closed net, a fillet of 8 mm where the pipe leaves the block
    body = carve(body, tube([(0, -1, .05), (0, 1, .05)], .01), round=0.001)    # a bore, its rim softened by 1 mm

manifold3d does the exact joining. It has no fillets: for ``round`` a ball is rolled along the line where the surfaces meet, touching both. The space behind the
ball is a body of its own, exact arcs from one surface to the other, and is joined like any other (or taken away, for an outer edge).
"""

from __future__ import annotations

import math

import numpy as np

from patina.shape import lines as L
from patina.shape.ground import _closest
from patina.shape.kept import kept
from patina.shape.net import WELD, Net, Part, ShapeError, cross, dot, long, unit, welded
from patina.shape.press import Work, _part

COLUMNS = 11                                             # of a corner: place, direction, UV, tint
KINK = math.cos(math.radians(20))                        # the ball's way turns by more at once: two arcs meet in a corner there
FLAT = math.sin(math.radians(5))                         # surfaces that run on into each other: there is nothing to round


def _where(p) -> str:
    return "(" + ", ".join(f"{x:.3f}" for x in p) + ")"


def _library():
    try:
        import manifold3d
    except ImportError:
        raise ShapeError("fuse and carve need the package manifold3d: uv sync, or pip install manifold3d") from None
    return manifold3d


# ------------------------------------------------------------------ parts as closed bodies


class Names:
    """What the numbers mean that manifold gives back for each triangle: which stuff, with a UV and tint of its own, turned inside out."""

    def __init__(self):
        self.of: dict[int, tuple[str, bool, bool, bool]] = {}

    def new(self, *what) -> int:
        i = _library().Manifold.reserve_ids(1)
        self.of[i] = what
        return i


def _solid(X, T, own, ids, weld: np.ndarray):
    """Triangles T of corners X as a manifold; weld: a number per corner, the same for corners at one place."""
    M = _library()
    o = np.argsort(own, kind="stable")
    T, own = T[o], own[o]
    used, T = np.unique(T, return_inverse=True)
    X, weld = X[used], weld[used]
    _, first, inv = np.unique(weld, return_index=True, return_inverse=True)
    X = X.copy()
    X[:, :3] = X[first[inv], :3]
    a = np.flatnonzero(first[inv] != np.arange(len(X)))
    runs = np.flatnonzero(np.r_[True, own[1:] != own[:-1]])
    return M.Manifold(M.Mesh64(np.ascontiguousarray(X, np.float64), np.ascontiguousarray(T.reshape(-1, 3), np.uint64), a.astype(np.uint64), first[inv][a].astype(np.uint64),
                               run_index=(np.r_[runs, len(T.reshape(-1, 3))] * 3).astype(np.uint64), run_original_id=np.array([ids[i] for i in own[runs]], np.uint32)))


def _body(part, names: Names, what: str, inside_out: bool = False, default: str = ""):
    """A part as one closed body. Its pieces may stand in each other: they are joined first."""
    from patina.mesh.lean import pieces

    M = _library()
    if not isinstance(part, Part) or not part.nets:
        raise ShapeError(f"{what} is {'empty' if isinstance(part, Part) else 'a ' + type(part).__name__ + ', not a part'}")
    w = Work(part)
    g = welded(w.P)
    t = g[w.T]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    T, own, t = w.T[ok], w.own[ok], t[ok]
    K = int(g.max()) + 1
    a, b = t.ravel().astype(np.int64), np.roll(t, -1, 1).ravel().astype(np.int64)
    k, back = a * K + b, b * K + a
    u, n = np.unique(np.r_[k, back], return_inverse=True)
    lone = np.bincount(n[:len(k)], minlength=len(u)) != np.bincount(n[len(k):], minlength=len(u))
    if lone.any():
        from patina.shape.press import rims

        r = rims(part)
        at = r[0].points.mean(0) if r else w.P[T.ravel()[lone[n[:len(k)]]][0]]
        say = f"{len(r)} open border{'s' * (len(r) != 1)}, the longest {r[0].length * 1000:.0f} mm long round {_where(at)}" if r else f"faces that do not fit together near {_where(at)}"
        raise ShapeError(f"{what} is not closed: {say}. Close it with a lid (Cage.cap, plate), give a sheet its thickness (thick(part, 0.002)), or make a closed net of it: remesh(part)")
    ids = [names.new(s or default, uv, c, inside_out) for s, uv, c in zip(w.stuffs, w.uv, w.tinted)]
    of = pieces(w.P, T, 5e-6)
    X = w.P[T] - w.P.mean(0)
    vol = np.bincount(of, dot(X[:, 0], cross(X[:, 1], X[:, 2])))
    if vol.sum() < 0:
        raise ShapeError(f"{what} is inside out; turn it with part.flip()")
    if (vol < 0).any():                                  # hollow: its inner skin belongs to the outer one
        of = np.zeros(len(T), int)
    try:
        s = [_solid(w.X, T[of == i], own[of == i], ids, g) for i in range(int(of.max()) + 1)]
        return s[0] if len(s) == 1 else M.Manifold.batch_boolean(s, M.OpType.Add)
    except M.ManifoldError as e:
        raise ShapeError(f"{what} cannot be joined ({e}); make a clean net of it first: remesh(part)") from None


def _arrays(body, names: Names):
    """(corners (n, 11), triangles, number of the stuff of each triangle), corners at one place with exactly the same numbers"""
    m = body.to_mesh64()
    X, T = np.array(m.vert_properties, float), np.asarray(m.tri_verts, np.int64).reshape(-1, 3)
    X[np.asarray(m.merge_from_vert, np.int64), :3] = X[np.asarray(m.merge_to_vert, np.int64), :3]
    ends = np.asarray(m.run_index, np.int64) // 3
    own = np.zeros(len(T), np.int64)
    for i, a, b in zip(np.asarray(m.run_original_id), ends, ends[1:]):
        own[a:b] = i
    turned = np.array([i for i, x in names.of.items() if x[3]], np.int64)
    if len(turned):
        flip = np.isin(own, turned)
        X = np.concatenate([X, X])                       # a corner may belong to both
        T = np.where(flip[:, None], T + len(X) // 2, T)
        X[len(X) // 2:, 3:6] *= -1
    return X, T, own


def _apart(P) -> np.ndarray:
    """Places nearer to each other than what counts as one become exactly one, so that the net is closed for every later tool too."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    U, inv = np.unique(P, axis=0, return_inverse=True)
    k = cKDTree(U).query_pairs(2 * WELD, output_type="ndarray")
    if len(k):
        c = connected_components(coo_matrix((np.ones(len(k)), (k[:, 0], k[:, 1])), shape=(len(U),) * 2), directed=False)[1]
        U = U[np.unique(c, return_index=True)[1]][c]
    return U[inv.ravel()]


def _as_part(body, names: Names) -> Part:
    X, T, own = _arrays(body, names)
    if not len(T):
        raise ShapeError("nothing is left")
    kinds = list(dict.fromkeys(names.of[i][:3] for i in own[np.sort(np.unique(own, return_index=True)[1])]))
    num = {i: kinds.index(x[:3]) for i, x in names.of.items() if x[:3] in kinds}
    own = np.vectorize(num.__getitem__, otypes=[int])(own)
    X[:, :3] = _apart(X[:, :3])
    Y = X[T]
    F = unit(cross(Y[:, 1, :3] - Y[:, 0, :3], Y[:, 2, :3] - Y[:, 0, :3]))
    F = np.where((long(F) < 0.5)[:, None], unit(Y[..., 3:6].sum(1) + [0, 0, 1e-9]), F)            # a splinter without area
    bad = dot(F, Y[..., 3:6].sum(1)) < 0                 # tiny ones, where the ball swings round a sharp edge
    bad = bad[:, None] | (long(Y[..., 3:6]) < 0.5)       # and the flat ends of a rounding
    Y[..., 3:6] = np.where(bad[..., None], F[:, None], Y[..., 3:6])
    p = _part(Y, own, [k[0] for k in kinds], [k[1] for k in kinds], [k[2] for k in kinds])
    from patina.mesh import lean

    if lean.ready():
        from patina.shape.tidy import lightened

        return lightened(p, L.tolerance() / 10, 1.0)     # only the splinters along the cut
    return p


# ------------------------------------------------------------------ how far away is it


class Field:
    """The distance to a closed skin near some places: exact, plus outside, minus inside."""

    def __init__(self, X, T, near, reach: float, r: float, sign: float = 1.0, own=None):
        from scipy.spatial import cKDTree

        A = X[T][..., :3]
        ok = long(cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])) > 1e-16
        self.X, self.A, self.sign, self.own = X[T][ok], A[ok], sign, None if own is None else own[ok]
        self.F = unit(cross(self.A[:, 1] - self.A[:, 0], self.A[:, 2] - self.A[:, 0]))
        tree = cKDTree(near)
        Q, who, done, owner = self.A, np.arange(len(self.A)), [], []
        while len(Q):                                    # large triangles are looked up by several pieces
            c = Q.mean(1)
            R = np.linalg.norm(Q - c[:, None], axis=2).max(1)
            here = tree.query(c)[0] - R < reach
            Q, who, c, R = Q[here], who[here], c[here], R[here]
            small = R < 0.6 * r
            done.append(np.c_[c[small], R[small]])
            owner.append(who[small])
            Q, who = Q[~small], who[~small]
            i = np.argmax(long(np.roll(Q, -1, 1) - Q), 1)                          # the longest side in two: a long thin one becomes a row, not a crowd
            Q = np.take_along_axis(Q, ((i[:, None] + np.arange(3)) % 3)[..., None], 1)
            m = (Q[:, 0] + Q[:, 1]) / 2
            Q, who = np.concatenate([np.stack([Q[:, 0], m, Q[:, 2]], 1), np.stack([m, Q[:, 1], Q[:, 2]], 1)]), np.tile(who, 2)
        C, self.owner = np.concatenate(done), np.concatenate(owner)
        self.R, self.wide = C[:, 3], float(C[:, 3].max()) if len(C) else 0.0
        self.tree, self.many = cKDTree(C[:, :3]) if len(C) else None, 24

    def ask(self, P):
        """(signed distances, the way that leads away from the body, nearest places, their triangles, the shares of its three corners)"""
        P = np.atleast_2d(P)
        n = len(P)
        d, Y, J, W = np.full(n, np.inf), P.copy(), np.zeros(n, int), np.zeros((n, 3))
        count = len(self.owner)
        e, j = self.tree.query(P, k=min(4, count))       # a first guess, then only what could be nearer
        e, j = np.asarray(e).reshape(n, -1), np.asarray(j).reshape(n, -1)
        first = long(_closest(P[:, None], self.A[self.owner[j]])[0] - P[:, None]).min(1)
        first = np.maximum(first, (e - self.R[j]).min(1))      # the nearest place of a large triangle may lie on a piece of it that was too far off to be kept
        left, k = np.arange(n), self.many if n < 8 else 24
        while len(left):
            k = last = min(k, count)
            Q = P[left]
            e, j = self.tree.query(Q, k=k)
            e, j = np.asarray(e).reshape(len(left), -1), np.asarray(j).reshape(len(left), -1)
            enough = (e[:, -1] - self.wide >= first[left]) | (k == count)
            left, Q, e, j = left[enough], Q[enough], e[enough], j[enough]
            if len(left):
                row, col = np.nonzero(e - self.R[j] <= first[left][:, None] + 2e-9)
                t = self.owner[j[row, col]]
                _, o = np.unique(row * len(self.A) + t, return_index=True)         # each triangle once
                row, t = row[o], t[o]
                y, s = _closest(Q[row], self.A[t])
                q = long(y - Q[row])
                best = np.minimum.reduceat(q, np.flatnonzero(np.r_[True, row[1:] != row[:-1]]))
                face = np.where(q <= best[row] + 1e-9, np.abs(dot(Q[row] - y, self.F[t])), -1.0)
                o = np.lexsort((face, row))              # of those that are as near: the one that it stands over most squarely tells the side
                i = o[np.r_[row[1:] != row[:-1], True]]
                d[left], Y[left], J[left], W[left] = best, y[i], t[i], s[i]
            left, k = np.flatnonzero(np.isinf(d)), k * 2
        if n < 8:
            self.many = max(24, last // 2)               # the next question is much like this one
        E = P - Y
        side = np.where(dot(E, self.F[J]) >= 0, 1.0, -1.0)
        G = np.where((d > 1e-9)[:, None], E / np.maximum(d, 1e-30)[:, None] * side[:, None], self.F[J])
        return d * side * self.sign, G * self.sign, Y, J, W

    def corner(self, J, W):
        """The numbers of a corner (place, direction, UV, tint) inside triangles."""
        return (self.X[J] * W[..., None]).sum(1)


# ------------------------------------------------------------------ the way of the ball


def _centres(fa: Field, fb: Field, P, r: float, along=None):
    """Places near P that are r away from both; along: directions in which they do not move. (places, directions away from a, from b, did it work)"""
    P = np.atleast_2d(P)
    C, live = P.copy(), np.ones(len(P), bool)
    Ga, Gb, ok = np.zeros_like(P), np.zeros_like(P), np.zeros(len(P), bool)
    for _ in range(14):
        i = np.flatnonzero(live)
        (da, ga, *_), (db, gb, *_) = fa.ask(C[i]), fb.ask(C[i])
        Ga[i], Gb[i] = ga, gb
        e = np.stack([r - da, r - db], 1)
        good = np.abs(e).max(1) < 1e-4 * r
        c = dot(ga, gb)
        den = np.maximum(1 - c * c, 1e-3)
        s = ((e[:, 0] - c * e[:, 1]) / den)[:, None] * ga + ((e[:, 1] - c * e[:, 0]) / den)[:, None] * gb
        if along is not None:                            # and stay in the plane across the seam
            t = unit(cross(ga, gb))
            q = dot(t, along[i])
            k = np.where(np.abs(q) > 0.3, dot(P[i] - C[i] - s, along[i]) / np.where(np.abs(q) > 0.3, q, 1), 0)
            s += np.clip(k, -r, r)[:, None] * t
            good &= np.abs(dot(P[i] - C[i], along[i])) < 0.02 * r
        s *= np.minimum(1, 1.5 * r / np.maximum(long(s), 1e-30))[:, None]
        ok[i] = good
        live[i[good]] = False
        if not live.any():
            break
        m = ~good
        C[i[m]] += s[m]
    return C, Ga, Gb, ok


class Way:
    """The line along which the middle of the ball runs, with the directions away from both surfaces."""

    def __init__(self, C, Ga, Gb, closed: bool):
        self.C, self.Ga, self.Gb, self.closed = np.array(C), np.array(Ga), np.array(Gb), closed
        self.t = unit(cross(self.Ga, self.Gb))


def _roll(fa: Field, fb: Field, start, r: float, tol: float, seam_long: float) -> Way:
    """Rolls the ball from a place on its way until it comes back, or until the surfaces run on into each other."""
    c0, ga0, gb0 = start
    least, most, turn = r / 150, 1.5 * r, math.cos(math.radians(8))

    def walk(way: float):
        row, h, gone, c, ga, gb = [], 0.3 * r, 0.0, c0, ga0, gb0
        t = way * unit(cross(ga, gb))
        t0 = t
        while gone < 3 * seam_long + 40 * r and len(row) < 20_000:
            C, Na, Nb, ok = _centres(fa, fb, c + t * h, r)
            C, Na, Nb = C[0], Na[0], Nb[0]
            x = cross(Na, Nb)
            if ok[0] and np.linalg.norm(x) < FLAT:       # here one surface runs on into the other
                row.append((C, Na, Nb))
                return row, False
            n = way * unit(x)
            bend, off = float(n @ t), float(np.linalg.norm(C - c - t * h))
            fine = ok[0] and bend > turn and Na @ ga > turn and Nb @ gb > turn and off < 0.3 * h and h * math.acos(min(bend, 1)) < 8 * tol
            if not fine and h > least:
                h = max(h / 2, least)
                continue
            if not ok[0] or (C - c) @ t < 0.05 * h and bend > KINK:
                return row, False
            to = c0 - c                                  # past the start: it is round
            if gone > 2 * h and 0 < to @ t <= h * 1.001 and np.linalg.norm(to) < 1.2 * h + 1e-3 * r and t0 @ t > KINK:
                return row, True
            gone += float(np.linalg.norm(C - c))
            row.append((C, Na, Nb))
            c, ga, gb, t = C, Na, Nb, n
            h = min(h * 1.6, most)
        return row, False

    row, shut = walk(1.0)
    row = [(c0, ga0, gb0), *row]
    if not shut:
        back, _ = walk(-1.0)
        row = back[::-1] + row
    elif len(row) > 3 and np.linalg.norm(row[-1][0] - c0) < 0.02 * r:
        row.pop()
    return Way(*zip(*row), shut)


def _ways(fa: Field, fb: Field, S, Na, Nb, r: float, tol: float) -> list[Way]:
    """All ways of the ball along the seam. S: middles of its pieces, with the directions of both surfaces there."""
    from scipy.spatial import cKDTree

    c = np.clip(dot(Na, Nb), -1, 1)
    angle = np.degrees(np.arccos(c))
    some = angle > 8
    if not some.any():
        return []
    S, Na, Nb, c, angle = S[some], Na[some], Nb[some], c[some], angle[some]
    first = S + (Na + Nb) * (r / np.maximum(1 + c, 0.15))[:, None]
    C, Ga, Gb, ok = _centres(fa, fb, first, r, unit(cross(Na, Nb)))
    ok &= (long(C - S) < 8 * r) & (long(cross(Ga, Gb)) > FLAT)
    total, out = len(S) * r + float(np.linalg.norm(np.ptp(S, axis=0))) * 4, []
    left = ok.copy()
    while left.any():
        i = np.flatnonzero(left)
        i = i[np.abs(dot(Ga[i], Gb[i])).argmin()]        # begin where the two stand most squarely to each other
        w = _roll(fa, fb, (C[i], Ga[i], Gb[i]), r, tol, total)
        left[i] = False
        out.append(w)
        X = L.finer(np.concatenate([w.C, w.C[:1]]) if w.closed else w.C, 0.25 * r, closed=False) if len(w.C) > 1 else w.C
        left &= cKDTree(X).query(C)[0] > 0.3 * r
    return [w for w in out if len(w.C) > 1]


def _ended(w: Way, fa: Field, fb: Field, ends, r: float) -> list[Way]:
    """The ball stops square to where the seam ends: at a side that both bodies share. ends: (place, the way out of the seam, directions of both surfaces) for each."""
    at = []
    for V, t, Na, Nb in ends:
        C, Ga, Gb, ok = _centres(fa, fb, V + (Na + Nb) * (r / max(1 + Na @ Nb, 0.15)), r, t[None])
        if not ok[0]:
            continue
        X = np.concatenate([w.C, w.C[:1]]) if w.closed else w.C
        e = np.diff(X, axis=0)
        s = np.clip(dot(C - X[:-1], e) / np.maximum(dot(e, e), 1e-30), 0, 1)
        d = long(X[:-1] + s[:, None] * e - C)
        i = int(d.argmin())
        if d[i] < 0.2 * r:
            at.append((i + float(s[i]), C[0], Ga[0], Gb[0], t))
    if not at:
        return [w]
    at.sort(key=lambda x: x[0])
    n, row = len(w.C), [(w.C[i], w.Ga[i], w.Gb[i]) for i in range(len(w.C))]
    if w.closed:
        spans = list(zip(at, [*at[1:], (at[0][0] + n, *at[0][1:])]))
    else:
        spans = list(zip([None, *at], [*at, None]))
    out = []
    for a, b in spans:
        lo, hi = 0 if a is None else math.floor(a[0]) + 1, n if b is None else math.ceil(b[0])
        x = [row[i % n] for i in range(lo, hi)]
        x = [y for y in x if all(z is None or np.linalg.norm(y[0] - z[1]) > 0.02 * r for z in (a, b))]
        x = [*([a[1:4]] if a else []), *x, *([b[1:4]] if b else [])]
        if len(x) > 1 and not (a and (x[1][0] - a[1]) @ a[4] > 0) and not (b and (x[-2][0] - b[1]) @ b[4] > 0):
            out.append(Way(*zip(*x), False))
    return out


# ------------------------------------------------------------------ what lies behind the ball


def _spread(Z, t) -> np.ndarray:
    """Sections (n, m, columns) whose places would run backwards along t are drawn together: where the ball swings round an edge, all of them stay at that edge."""
    Z = Z.copy()
    for j in range(Z.shape[1]):
        blocks: list[list] = []                          # (sum of the numbers, how many, the first one)
        for i, x in enumerate(Z[:, j]):
            blocks.append([x, 1, i])
            while len(blocks) > 1:
                (a, na, ia), (b, nb, ib) = blocks[-2:]
                if (b[:3] / nb - a[:3] / na) @ (t[ib] + t[ib - 1]) >= 0:
                    break
                blocks[-2:] = [[a + b, na + nb, ia]]
        for s, n, i in blocks:
            if n > 1:
                Z[i:i + n, j] = s / n
    N = Z[..., 3:6]
    Z[..., 3:6] = N / np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9)
    return Z


def _behind(w: Way, fa: Field, fb: Field, seam, r: float, names: Names, inner: bool):
    """The space between the ball's way and the two surfaces as closed bodies, a little of it inside both."""
    n, e = len(w.C), 0.08 * r
    A, B = seam
    x = dot(A[None] - w.C[:, None], w.t[:, None])        # where the seam goes through the plane across the ball's way
    y = dot(B[None] - w.C[:, None], w.t[:, None])
    s = np.clip(x / np.where(np.abs(x - y) > 1e-15, x - y, 1), 0, 1)[..., None]
    Q = A[None] * (1 - s) + B[None] * s
    d = np.linalg.norm(Q - w.C[:, None], axis=2) + np.where(x * y <= 0, 0, 1e3 * r)
    foot = Q[np.arange(n), d.argmin(1)]
    span = np.degrees(np.arccos(np.clip(dot(w.Ga, w.Gb), -1, 1)))
    k = max(L.steps(r, float(span.max()), 3), 3)
    qa, qb = fa.ask(w.C), fb.ask(w.C)
    Pa, Pb = qa[2], qb[2]
    f = np.linspace(0, 1, k + 1)[None, :, None]
    om = np.radians(span)[:, None, None]
    D = -(np.sin((1 - f) * om) * w.Ga[:, None] + np.sin(f * om) * w.Gb[:, None]) / np.maximum(np.sin(om), 1e-9)
    arc = w.C[:, None] + r * unit(D)
    arc[:, 0], arc[:, -1] = Pa - 1e-5 * r * w.Ga, Pb - 1e-5 * r * w.Gb             # a hair inside: ends that lie exactly on an edge give splinters all along it
    N = -unit(D)
    for q, G, field, share in ((qa, w.Ga, fa, 1 - f), (qb, w.Gb, fb, f)):         # at both ends it is shaded as the surface it runs into
        M = unit(field.corner(*q[3:])[:, 3:6]) * field.sign
        M = np.where((dot(M, G) > math.cos(math.radians(14)))[:, None], M, G)
        N = N + (M - G)[:, None] * share
    N = unit(N)
    m, rows = max(k // 2, 2), []
    for P, field, G in ((Pa, fa, w.Ga), (Pb, fb, w.Gb)):
        g = np.linspace(0, 1, m + 1)[None, :-1, None]
        X = P[:, None] * (1 - g) + foot[:, None] * g
        _, H, Y, *_ = field.ask(X.reshape(-1, 3))
        Y, H = Y.reshape(X.shape), H.reshape(X.shape)
        H = np.where((np.abs(dot(H, G[:, None])) > 0.7)[..., None], H, G[:, None])               # on an edge: as at the ball
        Y[:, 0], H[:, 0] = P, G
        rows.append(Y - e * H)
    c = dot(w.Ga, w.Gb)[:, None]
    deep = np.concatenate([rows[0], (foot - e * (w.Ga + w.Gb) / np.maximum(1 + c, 0.3))[:, None], rows[1][:, ::-1]], 1)
    sect = np.concatenate([arc, deep], 1)
    look = fa.corner(*fa.ask(sect.reshape(-1, 3))[3:])[:, 6:].reshape(*sect.shape[:2], -1)       # picture and tint of a run on over it
    X = np.concatenate([sect, np.concatenate([N, np.zeros_like(deep)], 1), look], 2)
    own = fa.own[qa[3]]
    turn = dot(w.t[1:], w.t[:-1])
    ends = np.flatnonzero(turn < KINK) + 1
    closed = w.closed and not (w.t[-1] @ w.t[0] < KINK)
    if closed and not len(ends):
        pieces = [(np.arange(n), True, None, None)]
    else:
        order = np.arange(n)
        if closed:                                       # begin at a corner
            order = np.roll(order, -ends[0])
            ends = np.sort((ends - ends[0]) % n)[1:]
        pieces = []
        for i in np.split(order, ends):
            pieces.append((i, False, w.t[i[0] - 1] if w.closed or i[0] else None, w.t[(i[-1] + 1) % n] if w.closed or i[-1] + 1 < n else None))
    out = []
    size = np.maximum(long(Pa - foot), long(Pb - foot))
    for i, shut, before, after in pieces:
        if len(i) < 2 and before is None and after is None:
            continue
        Z, o, t = X[i], own[i], w.t[i]
        if not shut:                                     # in a corner both run on until they are inside the other wall
            for at, other, way in ((0, before, -1), (-1, after, 1)):
                if other is None:
                    continue
                a = math.acos(float(np.clip(t[at] @ other, -1, 1)))
                more = Z[at].copy()
                more[:, :3] += way * t[at] * (min(math.tan(a / 2), 3) * max(r, size[i[at]]) + e)
                Z, o, t = (np.concatenate([x[None], y] if way < 0 else [y, x[None]]) for x, y in ((more, Z), (o[at], o), (t[at], t)))
        out.append(_strip(_spread(Z, t), o, k, shut, names, inner))
    return out, foot


def _strip(Z, own, k: int, shut: bool, names: Names, inner: bool):
    """The skin of a body from its sections (n, m, columns): 0 .. k run along the arc from a to b, the others inside from a to b."""
    n, m = Z.shape[:2]
    ring = np.r_[np.arange(k + 1), np.arange(m - 1, k, -1)]                       # once round the section
    I = np.arange(n * m).reshape(n, m)[:, ring]  # noqa: E741
    J = np.concatenate([I, I[:1]]) if shut else I
    a, b, c, d = J[:-1], np.roll(J, -1, 1)[:-1], np.roll(J, -1, 1)[1:], J[1:]
    V = Z[..., :3].reshape(-1, 3)
    short = (long(V[a] - V[c]) <= long(V[b] - V[d]))[..., None]
    F = np.concatenate([np.where(short, np.stack([a, b, c], -1), np.stack([a, b, d], -1)).reshape(-1, 3), np.where(short, np.stack([a, c, d], -1), np.stack([b, c, d], -1)).reshape(-1, 3)])
    o = np.tile(np.repeat(own[:len(J) - 1], m), 2)
    if not shut:
        u, v = np.arange(k + 1), np.r_[0, np.arange(k + 1, m), k]                 # two chains from a to b: the arc, and the way inside
        caps, i, j = [], 0, 0
        while i < len(u) - 1 or j < len(v) - 1:
            if j == len(v) - 1 or i < len(u) - 1 and (i + 1) * (len(v) - 1) <= (j + 1) * (len(u) - 1):
                caps.append((u[i], v[j], u[i + 1]))
                i += 1
            else:
                caps.append((u[i], v[j], v[j + 1]))
                j += 1
        caps = np.array([x for x in caps if len(set(x)) == 3])
        F = np.concatenate([F, caps, caps[:, ::-1] + (n - 1) * m])
        o = np.r_[o, np.full(len(caps), own[0]), np.full(len(caps), own[-1])]
    w = welded(V, 1e-9)
    t = w[F]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    F, o = F[ok], o[ok]
    o0 = V.mean(0)
    if (dot(V[F[:, 0]] - o0, cross(V[F[:, 1]] - o0, V[F[:, 2]] - o0))).sum() < 0:
        F = F[:, ::-1]
    kinds = np.unique(o)
    ids = {i: names.new(*names.of[int(i)][:3], not inner) for i in kinds}
    return _solid(Z.reshape(-1, COLUMNS), F, o, ids, w)


def _seam(X, T, own, first: np.ndarray):
    """The edges at which triangles of one body meet those of the other: (starts, ends, direction of the one there, of the other)."""
    g = welded(X[:, :3], 1e-9)
    F = unit(cross(X[T[:, 1], :3] - X[T[:, 0], :3], X[T[:, 2], :3] - X[T[:, 0], :3]))
    mine = np.repeat(np.isin(own, first), 3)
    a, b = T.ravel(), np.roll(T, -1, 1).ravel()
    K = int(g.max()) + 1
    ka, kb = g[a].astype(np.int64) * K + g[b], g[b].astype(np.int64) * K + g[a]
    i, j = np.flatnonzero(mine), np.flatnonzero(~mine)
    _, x, y = np.intersect1d(ka[i], kb[j], return_indices=True)
    i, j = i[x], j[y]
    A, B = X[a[i], :3], X[b[i], :3]
    ok = long(A - B) > 1e-9
    return A[ok], B[ok], F[i[ok] // 3], F[j[ok] // 3]


def _room(A, B, a, b, feet, r: float) -> None:
    """Says where a ball of this size finds no place: a line of the seam that it never came by. a, b: numbers of its ends."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    if not len(A):
        return
    n = int(max(a.max(), b.max())) + 1
    line = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)[1][a]
    M = (A + B) / 2
    far = cKDTree(feet).query(M)[0] if len(feet) else np.full(len(M), np.inf)
    by = np.zeros(int(line.max()) + 1, bool)
    long_ = np.bincount(line, long(B - A))
    if len(feet):
        e = cKDTree(np.concatenate([A, M, B])).query(feet)
        by[np.tile(line, 3)[e[1][e[0] < 0.1 * r]]] = True
        by[line[far < 1e-3 * r]] = True
    bad = (~by[line] & (long_[line] > r)) | (far > 6 * r)
    if bad.any():
        raise ShapeError(f"round={r:g}: a ball of that size finds no room near {_where(M[np.flatnonzero(bad)[0]])}; take a smaller round, or make the narrow place wider or solid")


def _two(a, b, names: Names, r: float | None, inner: bool):
    """a and b as one, or a without b, with the edge between them rounded."""
    M = _library()
    out = a + b if inner else a - b
    if not r:
        return out
    Xa, Ta, oa = _arrays(a, names)
    Xb, Tb, _ = _arrays(b, names)
    X, T, own = _arrays(out, names)
    A, B, Na, Nb = _seam(X, T, own, np.unique(oa))
    if not len(A):
        return out
    k = np.maximum(np.ceil(long(B - A) / (0.7 * r)).astype(int), 1)
    i = np.repeat(np.arange(len(A)), k)
    s = ((np.arange(len(i)) - np.repeat(np.cumsum(k) - k, k) + 0.5) / k[i])[:, None]
    S = A[i] * (1 - s) + B[i] * s
    fa = Field(Xa, Ta, S, 9 * r, r, 1.0 if inner else -1.0, oa)
    if not inner:                                        # the skin of b as a says it: looking away from b
        Xb = Xb * np.r_[np.ones(3), -np.ones(3), np.ones(COLUMNS - 6)]
    fb = Field(Xb, Tb, S, 9 * r, r)
    flip = 1.0 if inner else -1.0                        # inside the material the skins of both look the other way
    strong = np.degrees(np.arccos(np.clip(dot(Na, Nb), -1, 1))) > 8
    ways = _ways(fa, fb, S, Na[i] * flip, Nb[i] * flip, r, L.tolerance() / 2)
    g = welded(np.concatenate([A, B]), 1e-7)
    many = np.bincount(np.r_[g[:len(A)][strong], g[len(A):][strong]], minlength=int(g.max()) + 1)
    ends = [(X, unit(X - Y), Na[j] * flip, Nb[j] * flip) for j in np.flatnonzero(strong) for X, Y, k in ((A[j], B[j], g[j]), (B[j], A[j], g[len(A) + j])) if many[k] == 1]
    if ends:
        ways = [x for w in ways for x in _ended(w, fa, fb, ends, r)]
    more, feet = [], [np.zeros((0, 3))]
    for w in ways:
        x, foot = _behind(w, fa, fb, (A, B), r, names, inner)
        more += x
        feet.append(L.finer(foot, 0.3 * r, closed=False))
    _room(A[strong], B[strong], g[:len(A)][strong], g[len(A):][strong], np.concatenate(feet), r)
    if not more:
        return out
    try:
        return M.Manifold.batch_boolean([out, *more], M.OpType.Add if inner else M.OpType.Subtract)
    except M.ManifoldError as e:
        raise ShapeError(f"round={r:g} does not work on this seam ({e}); take a smaller one") from None


def _checked(name: str, parts, r) -> list:
    out = []
    for p in parts:
        out += p if isinstance(p, (list, tuple)) else [p]
    if len(out) < 2:
        raise ShapeError(f"{name}: give it at least two bodies")
    if r is not None and not (isinstance(r, (int, float)) and 0 <= r < 1e3):
        raise ShapeError(f"{name}: round={r!r}; the radius of the rounding in metres")
    return out


def _most(part) -> str:
    """The stuff that covers most of a part."""
    from patina.shape.net import area_of

    a: dict = {}
    for n in part.nets if isinstance(part, Part) else ():
        a[n.stuff] = a.get(n.stuff, 0) + area_of(n.P, n.T).sum()
    return max(a, key=a.get) if a else ""


@kept
def _joined(parts: list, r, inner: bool) -> Part:
    M = _library()
    names, what = Names(), "fuse" if inner else "carve"
    nth = lambda i: f"{what}: body {i + 1} of {len(parts)}"  # noqa: E731
    body = _body(parts[0], names, nth(0))
    for i, p in enumerate(parts[1:], 1):
        b = _body(p, names, nth(i), not inner, "" if inner else _most(parts[0]))
        try:
            body = _two(body, b, names, r, inner)
            if body.is_empty():
                raise ShapeError(f"{what}: nothing is left of the first body")
        except M.ManifoldError as e:
            raise ShapeError(f"{nth(i)} cannot be {'joined to' if inner else 'taken out of'} the others ({e})") from None
    return _as_part(body, names)


def fuse(*parts, round: float | None = None) -> Part:  # noqa: A002
    """Makes one closed body of several closed ones that stand in each other: what is inside goes, and the skin runs on over the line where they meet. (`a + b` only puts parts together.)
    round: radius of the fillet along that line, as on a cast part or a weld; it is made of what the first body is made of. A ball of that size has to find room there. Materials, tints, textures and hard edges
    stay as they are. Every part must be closed: a sheet first gets its thickness (thick) or a lid."""
    return _joined(_checked("fuse", parts, round), round, True)


def carve(part, *tools, round: float | None = None) -> Part:  # noqa: A002
    """Takes closed bodies out of a closed body: bores, slots, pockets, a bite of any form, all the way through or not. The new walls are made of what the tool is made of; a tool without a stuff
    leaves the stuff of the part. round: radius of the rounding along the rim, where the tool's surface leaves the part's. For an opening in a sheet that is not closed: punch()."""
    return _joined(_checked("carve", (part, *tools), round), round, False)


# ------------------------------------------------------------------ one skin for each part


def _within(V, X) -> bool:
    """Do all places V lie inside the closed skin X (n, 3, 3)?"""
    from patina.shape.cross import pierced

    lo, hi = X.reshape(-1, 3).min(0), X.reshape(-1, 3).max(0)
    if (V < lo).any() or (V > hi).any():
        return False
    way = np.array([0.3717, 0.5571, 0.7424]) * 2 * float(np.linalg.norm(hi - lo))
    for v in V:                                          # a line to the outside goes through the skin an odd number of times
        near = X[(X.max(1) >= v).all(1)]                 # it runs towards larger numbers only
        if pierced(np.repeat(v[None], len(near), 0), np.repeat(v[None] + way, len(near), 0), near).sum() % 2 == 0:
            return False
    return True


def _lids(P, t):
    """The triangles (n, 3, 3) that shut the open borders of one piece, its triangles t into the places P; None when that is not simple."""
    a, b = t.ravel(), np.roll(t, -1, 1).ravel()
    K = int(t.max()) + 1
    lone = ~np.isin(a.astype(np.int64) * K + b, b.astype(np.int64) * K + a)
    a, b = a[lone], b[lone]
    if len(np.unique(a)) < len(a) or len(np.unique(b)) < len(b) or not np.array_equal(np.sort(a), np.sort(b)):
        return None
    after, loops = dict(zip(a.tolist(), b.tolist())), []
    while after:
        k, loop = next(iter(after)), []
        while k in after:
            loop.append(k)
            k = after.pop(k)
        loops.append(np.array(loop))
    area = [0.5 * np.cross(P[q] - P[q[0]], np.roll(P[q], -1, 0) - P[q[0]]).sum(0) for q in loops]
    out, left = [], list(range(len(loops)))
    while left:                                          # borders in one plane belong together: a ring has two
        k = max(left, key=lambda q: float(np.linalg.norm(area[q])))
        n = unit(area[k][None])[0]
        if np.linalg.norm(n) < 0.5:
            return None
        flat = [q for q in left if np.abs((P[loops[q]] - P[loops[k][0]]) @ n).max() < max(1e-4, 0.05 * float(np.sqrt(np.linalg.norm(area[k]))))]
        if k not in flat:
            return None
        x = unit(np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0])[None])[0]
        y, ids = np.cross(n, x), np.concatenate([loops[q] for q in flat])
        T = np.asarray(_library().triangulate([np.c_[P[loops[q]] @ x, P[loops[q]] @ y] for q in flat]), int).reshape(-1, 3)
        if len(T) != len(ids) + 2 * (len(flat) - 2):     # borders that cross, or lie beside each other
            return None
        out.append(P[ids[T[:, ::-1]]])
        left = [q for q in left if q not in flat]
    return np.concatenate(out)


LID = "\0lid"                                            # the stuff of a lid that is taken off again


def _shut(nets, P, T, own, lab, good, apart) -> tuple[list, list]:
    """Lids for open pieces that stand in another one with all of their open border, as the head of a screw without its underside: [(net, places (n, 3, 3), stays open), ...]. Joined with it, the lid is gone again.
    The other one may be open itself, as a barrel where its rod comes out: then it gets a lid as well, only for the joining. Of these: [(a triangle of the body, a triangle of each piece that stands in it), ...]."""
    from patina.shape.cross import closed, crossings

    clear = np.isin(own, [j for j, n in enumerate(nets) if n.stuff in apart])
    whole, X, t = closed(P, T, lab), P[T], welded(P)[T]
    at = np.zeros((int(t.max()) + 1, 3))
    at[t.ravel()] = X.reshape(-1, 3)
    hits = np.unique(crossings(X[~clear], lab[~clear])[:, :2].astype(int), axis=0)
    beside: dict[int, set] = {}
    for a, b in hits.tolist():
        beside.setdefault(a, set()).add(b)
        beside.setdefault(b, set()).add(a)
    todo = {k: None for k in beside if not whole[k]}
    order = np.argsort(lab, kind="stable")
    ends = np.searchsorted(lab[order], np.arange(len(whole) + 1))
    of = lambda k: order[ends[k]:ends[k + 1]]  # noqa: E731
    skin, edge, out, held = {k: X[of(k)] for k in beside if good[k]}, {}, [], []
    for _ in range(3):                                   # a screw on a plate on the hull: first the plate, then the screw
        now = []
        for k in list(todo):
            if todo[k] is None:
                todo[k] = _lids(at, t[of(k)])
                if todo[k] is None:
                    del todo[k]
                    continue
            c = todo[k].mean(1, keepdims=True)           # a little smaller: a border may lie on the other skin, as that of a gland on its rod
            V = np.concatenate([(c + 0.95 * (todo[k] - c)).reshape(-1, 3), c[:, 0]])
            edge[k] = V
            if any(b in skin and _within(V, skin[b]) for b in beside[k]):
                now.append(k)
        for k in now:
            lid = todo.pop(k)
            Y = np.concatenate([X[of(k)], lid])
            if dot(Y[:, 0] - Y[0, 0], cross(Y[:, 1] - Y[0, 0], Y[:, 2] - Y[0, 0])).sum() > 0:
                skin[k] = Y
                out.append((int(own[of(k)[0]]), lid, False))
        if not now:
            break
    size = {k: float(np.linalg.norm(np.ptp(X[of(k)].reshape(-1, 3), axis=0))) for k in todo}
    for k in sorted(todo, key=size.get, reverse=True):   # the large ones first: they carry the small ones
        if k not in todo:
            continue
        Y = np.concatenate([X[of(k)], todo[k]])
        if dot(Y[:, 0] - Y[0, 0], cross(Y[:, 1] - Y[0, 0], Y[:, 2] - Y[0, 0])).sum() <= 0:
            continue
        on = [b for b in beside[k] if b in todo and size[b] < 0.5 * size[k] and _within(edge[b], Y)]
        if on:                                           # what goes through the lid would lose what is behind it
            Z = [np.concatenate([X[of(b)], todo[b]]) for b in on]
            U = np.concatenate([todo[k], *Z])
            hit = crossings(U, np.repeat(np.arange(len(on) + 1), [len(todo[k]), *map(len, Z)]))[:, :2].astype(int)
            on = [b for i, b in enumerate(on, 1) if not ((hit == 0).any(1) & (hit == i).any(1)).any()]
        if on:
            out += [(int(own[of(b)[0]]), todo[b], b == k) for b in (k, *on)]
            held.append([int(of(b)[0]) for b in (k, *on)])
            for b in (k, *on):
                del todo[b]
    return out, held


@kept
def one_skin(part: Part, apart: list) -> Part:
    """A finished part whose pieces run into each other, with those joined: no hidden faces, no two skins that cross. A piece counts as closed also when its open border lies inside another one (the head of a
    screw, a weld); what was open to see stays open. Other open pieces, pieces that only touch and stuffs in apart (glass) stay as they are."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    from patina.shape.cross import closed, crossings, pieces_of

    nets = [n for n in part.nets if len(n.T)]
    if not nets:
        return part

    def read(nets):
        first = np.cumsum([0] + [len(n.P) for n in nets])
        P, T = np.concatenate([n.P for n in nets]), np.concatenate([n.T + o for n, o in zip(nets, first)])
        own = np.repeat(np.arange(len(nets)), [len(n.T) for n in nets])
        lab = pieces_of(P, T)
        k = int(lab.max()) + 1
        X = P[T] - P.mean(0)
        good = closed(P, T, lab) & (np.bincount(lab, dot(X[:, 0], cross(X[:, 1], X[:, 2])), k) > 0)          # not the inner skin of something hollow either
        good[lab[np.isin(own, [j for j, n in enumerate(nets) if n.stuff in apart])]] = False
        return P, T, own, lab, k, good

    P, T, own, lab, k, good = read(nets)
    if k == 1:
        return part
    real = len(nets)                                     # what comes after these are lids
    held = []
    if not good.all():
        lids, held = _shut(nets, P, T, own, lab, good, apart)
        for j, Y, off in lids:
            n = nets[j]
            nets = [*nets, Net(Y.reshape(-1, 3), np.repeat(unit(cross(Y[:, 1] - Y[:, 0], Y[:, 2] - Y[:, 0])), 3, 0), np.arange(3 * len(Y)).reshape(-1, 3),
                               None if n.UV is None else np.zeros((3 * len(Y), 2)), LID if off else n.stuff, None if n.C is None else np.repeat(n.C[:1], 3 * len(Y), 0))]
        if lids:
            P, T, own, lab, k, good = read(nets)
    held = [lab[h] for h in held]                        # the lids came last: the triangles kept their numbers
    for h in held:
        good[h] = False
    of = good[lab]
    hits = crossings(P[T[of]], lab[of])[:, :2].astype(int)
    if not len(hits) and not held:
        return part
    group = connected_components(coo_matrix((np.ones(len(hits), bool), (hits[:, 0], hits[:, 1])), shape=(k, k)), directed=False)[1]
    group = np.where(np.isin(group, group[hits[:, 0]]), group, -1)
    for i, h in enumerate(held):
        group[h] = k + i
    group = group[lab]

    def some(which, lids: bool = False) -> Part:
        return Part([n.only(which[own == j]) for j, n in enumerate(nets) if (lids or j < real) and which[own == j].any()])

    out = some(group < 0)
    for g in np.unique(group[group >= 0]):
        try:
            names = Names()
            whole = _as_part(_body(some(group == g, True), names, "part"), names)
            out = out + Part([n for n in whole.nets if n.stuff != LID])
        except ShapeError:                               # not to be joined: as it was, and patina check names it
            out = out + some(group == g)
    return out


__all__ = ["carve", "fuse", "one_skin"]
