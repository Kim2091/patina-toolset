"""Closed bodies joined into one, or taken out of each other, with a rounded inner edge where they meet, as on a cast part.

    body = fuse(block, pipe, round=0.008)                                # one closed net, a fillet of 8 mm where the pipe leaves the block
    body = carve(body, tube([(0, -1, .05), (0, 1, .05)], .01), round=0.001)    # a bore, its rim softened by 1 mm

manifold3d does the exact joining. It has no fillets: for ``round`` a ball is rolled along the line where the surfaces meet, touching both. The space behind the
ball is a body of its own, exact arcs from one surface to the other, and is joined like any other (or taken away, for an outer edge).
"""

from __future__ import annotations

import math
from itertools import chain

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
        self.C, self.R = C[:, :3], C[:, 3]
        size = np.digitize(self.R, [0.04 * r, 0.16 * r])                           # each size on its own: else one wide piece makes every question look at hundreds of small ones
        self.trees = [(cKDTree(C[i, :3]), i, float(self.R[i].max())) for i in (np.flatnonzero(size == k) for k in range(3)) if len(i)]

    def ask(self, P):
        """(signed distances, the way that leads away from the body, nearest places, their triangles, the shares of its three corners)"""
        P = np.atleast_2d(P)
        n = len(P)
        least, some = np.full(n, np.inf), []
        for tree, ids, _ in self.trees:                  # a first guess, then only what could be nearer
            e, j = tree.query(P, k=min(3, len(ids)))
            e, j = np.asarray(e).reshape(n, -1), ids[np.asarray(j).reshape(n, -1)]
            some.append(j)
            least = np.minimum(least, (e - self.R[j]).min(1))
        first = long(_closest(P[:, None], self.A[self.owner[np.concatenate(some, 1)]])[0] - P[:, None]).min(1)
        first = np.maximum(first, least) + 2e-9          # the nearest place of a large triangle may lie on a piece of it that was too far off to be kept
        some = []
        for tree, ids, wide in self.trees:
            near = tree.query_ball_point(P, first + wide, return_sorted=False)
            row = np.repeat(np.arange(n), [len(x) for x in near])
            j = ids[np.fromiter(chain.from_iterable(near), int, len(row))]
            ok = long(self.C[j] - P[row]) - self.R[j] <= first[row]
            some.append(row[ok] * len(self.A) + self.owner[j[ok]])
        some = np.sort(np.concatenate(some))
        row, t = np.divmod(some[np.r_[True, some[1:] != some[:-1]]], len(self.A))  # each triangle once
        y, s = _closest(P[row], self.A[t])
        q = long(y - P[row])
        d = np.minimum.reduceat(q, np.flatnonzero(np.r_[True, row[1:] != row[:-1]]))
        face = np.where(q <= d[row] + 1e-9, np.abs(dot(P[row] - y, self.F[t])), -1.0)
        o = np.lexsort((face, row))                      # of those that are as near: the one that it stands over most squarely tells the side
        i = o[np.r_[row[1:] != row[:-1], True]]
        Y, J, W = y[i], t[i], s[i]
        E = P - Y
        side = np.where(dot(E, self.F[J]) >= 0, 1.0, -1.0)
        G = np.where((d > 1e-9)[:, None], E / np.maximum(d, 1e-30)[:, None] * side[:, None], self.F[J])
        return d * side * self.sign, G * self.sign, Y, J, W

    def corner(self, J, W):
        """The numbers of a corner (place, direction, UV, tint) inside triangles."""
        return (self.X[J] * W[..., None]).sum(1)


# ------------------------------------------------------------------ the way of the ball


def _centres(fa: Field, fb: Field, P, r: float, along=None, rounds: int = 14):
    """Places near P that are r away from both; along: directions in which they do not move. (places, directions away from a, from b, did it work)"""
    P = np.atleast_2d(P)
    C, live = P.copy(), np.ones(len(P), bool)
    Ga, Gb, ok = np.zeros_like(P), np.zeros_like(P), np.zeros(len(P), bool)
    for _ in range(rounds):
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


AHEAD = np.array([0.25, 0.5, 1, 2, 3, 4, 5, 6, 7, 8])      # where a ball looks from its place, in steps


def _walk(start, way: float, r: float, tol: float, seam_long: float):
    """Rolls the ball from a place on its way, forwards or backwards, until it comes back to a place where it has been, or until the surfaces run on into each other. It asks for the middles of the ball near several places
    ahead with yield, goes on to the furthest one that a single step may reach, and so on; it returns (its places with both directions, where it came back to: 0 the start, i the place before number i of the row, None nowhere)."""
    c0, ga0, gb0 = start
    least, most, turn = r / 150, 1.5 * r, math.cos(math.radians(8))
    row, h, gone, c, ga, gb = [], 0.3 * r, 0.0, c0, ga0, gb0
    t = way * unit(cross(ga, gb))
    been = [np.r_[c0, t]]                                # places and ways on so far
    def back(h, c, t):                                   # does this step reach one of them? It may not be the start: from a side branch the ball comes into a round that never passes there
        X = np.array(been[:-3]).reshape(-1, 6)
        to = X[:, :3] - c
        on = to @ t
        side = np.linalg.norm(to - on[:, None] * t, axis=1)
        i = np.flatnonzero((on > 0) & (on <= h * 1.001) & (side < np.where(np.arange(len(X)) > 0, 0.05 * r, 0.66 * h + 1e-3 * r)) & (X[:, 3:] @ t > KINK))
        return int(i[0]) if len(i) else None

    curve, last = np.zeros(3), h                  # curve: how the way has bent on the last step, for each metre; last: how long that step was
    while gone < 3 * seam_long + 40 * r and len(row) < 20_000:
        s = h * AHEAD if h > least else np.array([least])
        k = float(np.linalg.norm(curve))
        if k * most > 1e-3:                              # it will most likely go on like that
            ask = c + t * (np.sin(k * s) / k)[:, None] + curve / k * ((1 - np.cos(k * s)) / k)[:, None]
        else:
            ask = c + t * s[:, None]
        C, Na, Nb, ok = yield ask
        x = cross(Na, Nb)
        wide = np.linalg.norm(x, axis=1)
        n, flat = way * unit(x), ok & (wide < FLAT)
        at, i = 0.0, -1                                  # how far it has come, the last place it took
        while i + 1 < len(s):
            step = 0.0
            for j in range(len(s) - 1, i, -1):
                h = s[j] - at                            # after a short step no long one: where it was tight the skin behind the ball needs its places close together
                if h > min(most, 2 * last) * 1.001 and j > i + 1 or not ok[j] or flat[j]:
                    continue
                bend, off = float(n[j] @ t), C[j] - c
                off = off - t * float(off @ t)
                if bend > turn and Na[j] @ ga > turn and Nb[j] @ gb > turn and off @ off < (0.3 * h) ** 2 and abs(float((C[j] - c) @ t) - h) < 0.3 * h and h * math.acos(min(bend, 1)) < 8 * tol:
                    step = h
                    break
            if not step:
                break
            if gone > 2 * h and (b := back(h, c, t)) is not None:
                return row, b
            d = float(np.linalg.norm(C[j] - c))
            curve = (n[j] - t) / max(d, 1e-30)
            gone += d
            row.append((C[j], Na[j], Nb[j]))
            been.append(np.r_[C[j], n[j]])
            c, ga, gb, t, at, i, last = C[j], Na[j], Nb[j], n[j], s[j], j, h
        if i >= 0:
            h = min(max(step or h, s[0], least), most)
            curve = curve - t * float(curve @ t)
            if i + 1 == len(s) or not flat[i + 1]:
                continue
        f = np.flatnonzero(flat[i + 1:])
        if len(f) and s[i + 1 + f[0]] - at <= most * 1.001:                        # here one surface runs on into the other
            j = i + 1 + f[0]
            row.append((C[j], Na[j], Nb[j]))
            return row, None
        if i >= 0:
            continue
        if len(s) > 1:                                   # nowhere to go: smaller steps
            h, curve = max(s[0] / 4, least), np.zeros(3)
            continue
        bend = float(n[0] @ t)
        if not ok[0] or (C[0] - c) @ t < 0.05 * least and (bend > KINK or bend < 0):           # it gets nowhere, or would have to turn back
            return row, None
        if gone > 2 * least and (b := back(least, c, t)) is not None:
            return row, b
        gone += float(np.linalg.norm(C[0] - c))          # round a corner
        row.append((C[0], Na[0], Nb[0]))
        been.append(np.r_[C[0], n[0]])
        c, ga, gb, t, h, last = C[0], Na[0], Nb[0], n[0], least * 1.6, least
    return row, None


def _roll(fa: Field, fb: Field, starts, r: float, tol: float, seam_long: float) -> list[list[Way]]:
    """The ways from several places. All balls roll in step: a question about many places takes hardly longer than one about a single place."""
    runs = {(i, 1.0): _walk(s, 1.0, r, tol, seam_long) for i, s in enumerate(starts)}
    asks, rows = {k: next(w) for k, w in runs.items()}, {}
    while asks:
        keys = list(asks)
        ends = np.cumsum([0] + [len(asks[k]) for k in keys])
        found = _centres(fa, fb, np.concatenate([asks[k] for k in keys]), r, rounds=14 if min(np.diff(ends)) == 1 else 5)
        for k, a, b in zip(keys, ends, ends[1:]):
            try:
                asks[k] = runs[k].send([x[a:b] for x in found])
            except StopIteration as e:
                rows[k] = e.value
                del asks[k]
                if k[1] > 0 and e.value[1] != 0:          # it did not come round: from the start the other way as well
                    b = k[0], -1.0
                    runs[b] = _walk(starts[k[0]], -1.0, r, tol, seam_long)
                    asks[b] = next(runs[b])
    out = []
    for i, s in enumerate(starts):
        on, back = rows[i, 1.0]
        if back == 0:
            row = [s, *on]
            if len(row) > 3 and np.linalg.norm(row[-1][0] - row[0][0]) < 0.02 * r:
                row.pop()
            out.append([Way(*zip(*row), True)])
            continue
        off, there = rows[i, -1.0]
        rounds = [x for x in ((on, back), (off[::-1], None if there is None else len(off) + 1 - there)) if x[1]]
        ways = [Way(*zip(*(x[b - 1:] if x is on else x[:b])), True) for x, b in rounds]                      # a round it came into, and the branch up to there
        row = [*off[:None if there is None else there + 1][::-1], s, *on[:None if back is None else back + 1]]
        out.append([*ways, Way(*zip(*row), False)])
    return out


def _ways(fa: Field, fb: Field, S, Na, Nb, line, r: float, tol: float) -> list[Way]:
    """All ways of the ball along the seam. S: middles of its pieces, with the directions of both surfaces there; line: which pieces hang together."""
    from scipy.spatial import cKDTree

    c = np.clip(dot(Na, Nb), -1, 1)
    angle = np.degrees(np.arccos(c))
    some = angle > 8
    if not some.any():
        return []
    S, Na, Nb, line, c = S[some], Na[some], Nb[some], line[some], c[some]
    first = S + (Na + Nb) * (r / np.maximum(1 + c, 0.15))[:, None]
    C, Ga, Gb, ok = _centres(fa, fb, first, r, unit(cross(Na, Nb)))
    ok &= (long(C - S) < 8 * r) & (long(cross(Ga, Gb)) > FLAT)
    total, out = len(S) * r + float(np.linalg.norm(np.ptp(S, axis=0))) * 4, []
    left = ok.copy()
    while left.any():
        i = np.flatnonzero(left)
        i = i[np.argsort(np.abs(dot(Ga[i], Gb[i])), kind="stable")]              # begin where the two stand most squarely to each other, once on each line of the seam
        i = i[np.sort(np.unique(line[i], return_index=True)[1])]
        for k, ways in zip(i, _roll(fa, fb, [(C[k], Ga[k], Gb[k]) for k in i], r, tol, total)):
            if not left[k]:                              # another one came by here
                continue
            left[k] = False
            out += ways
            for w in ways:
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


def _even(w: Way, step: float) -> Way:
    """The same way with places at even distances; its corners stay."""
    n = len(w.C)
    i = np.r_[np.arange(n), 0] if w.closed else np.arange(n)
    C, Ga, Gb, t = w.C[i], w.Ga[i], w.Gb[i], w.t[i]
    s = np.r_[0, np.cumsum(long(np.diff(C, axis=0)))]
    ends = np.unique(np.r_[0, np.flatnonzero(dot(t[1:], t[:-1]) < KINK), np.flatnonzero(dot(t[1:], t[:-1]) < KINK) + 1, len(i) - 1])
    at = [np.linspace(s[a], s[b], max(math.ceil((s[b] - s[a]) / step), 1), endpoint=False) for a, b in zip(ends, ends[1:])]
    at = np.concatenate([*at, [] if w.closed else [s[-1]]])
    if len(at) < 3:
        return w
    C, Ga, Gb = (np.stack([np.interp(at, s, X[:, j]) for j in range(3)], 1) for X in (C, Ga, Gb))
    return Way(C, unit(Ga), unit(Gb), w.closed)


def _met(w: Way, S, r: float) -> list[Way]:
    """The stretches of the way where the two bodies really meet. In a narrow gap the ball rolls on up between them, but nobody welds a gap."""
    from scipy.spatial import cKDTree

    far = r * np.sqrt(2 / np.maximum(1 + dot(w.Ga, w.Gb), 0.06))          # from the ball to where its two walls meet
    on = cKDTree(S).query(w.C)[0] < 1.3 * far + 0.3 * r
    if on.all():
        return [w]
    i = np.arange(len(on))
    if w.closed:
        i = np.roll(i, -int(np.flatnonzero(~on)[0]))
    return [Way(w.C[j], w.Ga[j], w.Gb[j], False) for j in np.split(i, np.flatnonzero(np.diff(on[i].astype(int))) + 1) if on[j[0]] and len(j) > 1]


def _run(w: Way, Pa, Pb, k: int, pitch: float):
    """The outside of a weld (n, k + 1, 3) and its directions: a flat arch from wall to wall, laid down drop by drop."""
    s = np.r_[0, np.cumsum(long(np.diff(w.C, axis=0)))]
    around = max(s[-1] + (float(np.linalg.norm(w.C[0] - w.C[-1])) if w.closed else 0), 1e-12)
    drops = max(round(around / pitch), 1)                # whole ones all the way round
    pitch = around / drops
    hand = [(2 * np.pi * max(round(drops * m), 1) / around, at) for m, at in ((0.13, 0.4), (0.31, 2.1), (0.43, 4.4))]                 # no hand is quite even
    f = np.linspace(0, 1, k + 1)[None, :]
    arch, wide, out = 4 * f * (1 - f), long(Pb - Pa)[:, None], unit(w.Ga + w.Gb)[:, None]

    def at(s):
        a, b, c = (np.sin(k * s + x)[:, None] for k, x in hand)
        drop = np.abs(np.sin(np.pi * ((s[:, None] - 0.3 * wide * arch) / pitch + 0.1 * a + 0.05 * b)))                 # the edge of each drop is a crescent
        high = wide * arch * (0.17 + 0.02 * a + 0.015 * c) + wide * 0.075 * np.sqrt(arch) * (1 + 0.3 * b) * (drop - 0.5)
        return Pa[:, None] * (1 - f[..., None]) + Pb[:, None] * f[..., None] + out * high[..., None], high

    X, _ = at(s)
    e = 0.12 * pitch
    along = (at(s + e)[1] - at(s - e)[1]) / (2 * e)
    N = cross(w.t[:, None] + out * along[..., None], np.gradient(X, axis=1))
    return X, unit(N * np.sign(dot(N, np.broadcast_to(out, N.shape)).sum()))


def _behind(w: Way, fa: Field, fb: Field, seam, r: float, names: Names, inner: bool, bead=None):
    """The space between the ball's way and the two surfaces as closed bodies, a little of it inside both. bead: (length of a drop, stuff) for a weld instead of a hollow."""
    if bead:
        w = _even(w, bead[0] / 5)
    n, e = len(w.C), 0.08 * r
    A, B = seam
    x = dot(A[None] - w.C[:, None], w.t[:, None])        # where the seam goes through the plane across the ball's way
    y = dot(B[None] - w.C[:, None], w.t[:, None])
    s = np.clip(x / np.where(np.abs(x - y) > 1e-15, x - y, 1), 0, 1)[..., None]
    Q = A[None] * (1 - s) + B[None] * s
    c = np.maximum(1 + dot(w.Ga, w.Gb), 0.06)
    due, deep_ = w.C - (w.Ga + w.Gb) * (r / c)[:, None], r * np.sqrt(2 / c)        # where two flat walls would meet, and how far from the ball that is
    off = np.where(x * y <= 0, 0, 1e3 * r)
    by = Q[np.arange(n), (np.linalg.norm(Q - w.C[:, None], axis=2) + off).argmin(1)]                # the seam it came by
    d = np.linalg.norm(Q - due[:, None], axis=2) + off
    foot = np.where((d.min(1) < np.maximum(r, 0.6 * deep_))[:, None], Q[np.arange(n), d.argmin(1)], due)                     # in a narrow gap the nearest seam may be another one, far off
    span = np.degrees(np.arccos(np.clip(dot(w.Ga, w.Gb), -1, 1)))
    k = 6 if bead else max(L.steps(r, float(span.max()), 3), 3)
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
    if bead:
        X, N = _run(w, Pa, Pb, k, bead[0])
        arc[:, 1:-1] = X[:, 1:-1]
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
    own = fa.own[qa[3]] if not (bead and bead[1]) else np.full(n, names.new(bead[1], False, False, False))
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
                a, more = math.acos(float(np.clip(t[at] @ other, -1, 1))), Z[at].copy()
                most = min(math.tan(a / 2), 3) * max(r, size[i[at]])
                more[:, :3] += way * t[at] * (_until(more[:, :3], way * t[at], most, k, fa, fb, r) + e)[:, None]
                Z, o, t = (np.concatenate([x[None], y] if way < 0 else [y, x[None]]) for x, y in ((more, Z), (o[at], o), (t[at], t)))
        out += _bodies(_spread(Z, t), o, k, shut, r, names, inner)
    return out, by


def _until(X, t, most: float, k: int, fa: Field, fb: Field, r: float) -> np.ndarray:
    """How far the points of a section (0 .. k on the arc, the others inside the walls) go along t to be inside the next wall: all of them so far, as long as the walls go on as well. Where these
    bend away before, so that even what was inside them comes out, each goes until it meets one, and stays where it is if it meets none: the fillet would stand out in the air as a bundle of splinters."""
    s = most * np.linspace(0, 1, 17)[1:]
    P = (X[:, None] + s[None, :, None] * t).reshape(-1, 3)
    d = np.minimum(fa.ask(P)[0], fb.ask(P)[0]).reshape(len(X), -1)
    if (d[k + 1:] < 0.1 * r).all():
        return np.full(len(X), most)
    within = d < -0.02 * r
    out = np.where(within.any(1), s[within.argmax(1)], 0)
    leaves = np.where(within.all(1), most, np.r_[0, s][(~within).argmax(1)])
    out[k + 1:] = np.minimum(out[:k + 1].max(), leaves[k + 1:])                                 # those go along as long as the wall goes on round them
    return out


def _folded(Z, k: int, shut: bool, r: float) -> np.ndarray:
    """Which of the pieces between two sections would be inside out: where the ball swings round in a narrow gap one section cuts through the next."""
    P = Z[:, np.r_[np.arange(k + 1), np.arange(Z.shape[1] - 1, k, -1)], :3]
    P = np.concatenate([P, P[:1]]) if shut else P
    a, b, mid = P[:-1], P[1:], P.mean(1)[:, None]
    o = (mid[:-1] + mid[1:]) / 2
    a2, b2 = np.roll(a, -1, 1), np.roll(b, -1, 1)
    v = sum(dot(x - o, cross(y - o, z - o)).sum(1) for x, y, z in ((a, a2, b2), (a, b2, b), (np.broadcast_to(mid[:-1], a.shape), a2, a), (np.broadcast_to(mid[1:], b.shape), b, b2))) / 6
    return v * np.sign(v.sum()) < -1e-5 * r ** 3


def _wedges(Z, own, k: int, r: float, names: Names, inner: bool) -> list:
    """The space between two sections (2, m, columns) as convex wedges, one for each piece of the arc: they cannot turn inside out."""
    M, m = _library(), Z.shape[1]
    foot, ids = (k + 1 + m) // 2, {int(own): names.new(*names.of[int(own)][:3], not inner)}
    out = []
    for j in range(k):
        i = np.r_[j, j + 1, foot, np.arange(k + 1, foot) if j == 0 else [], np.arange(foot + 1, m) if j == k - 1 else []].astype(int)
        X = Z[:, i].reshape(-1, COLUMNS)
        h = M.Manifold.hull_points(np.ascontiguousarray(X[:, :3], np.float64))
        if h.is_empty() or h.volume() < 1e-7 * r ** 3:
            continue
        q = h.to_mesh64()
        V, T = np.asarray(q.vert_properties, float)[:, :3], np.asarray(q.tri_verts, np.int64).reshape(-1, 3)
        V = np.concatenate([V, X[long(X[None, :, :3] - V[:, None]).argmin(1)][:, 3:]], 1)
        out.append(_solid(V, T, np.full(len(T), int(own)), ids, np.arange(len(V))))
    return out


def _bodies(Z, own, k: int, shut: bool, r: float, names: Names, inner: bool) -> list:
    """The skin as one body, or as several that reach into each other where it would fold over itself."""
    bad = _folded(Z, k, shut, r)
    if not bad.any():
        return [_strip(Z, own, k, shut, names, inner)]
    n = len(bad)
    if shut:                                             # begin at a fold; the last piece ends at the first section
        f = int(np.flatnonzero(bad)[0])
        i = np.r_[f:n, 0:f + 1]
        Z, own, bad = Z[i], own[i], np.roll(bad, -f)
    wide = bad | np.r_[bad[1:], False] | np.r_[False, bad[:-1]]
    if shut:
        wide[-1] = True
    out = [w for i in np.flatnonzero(wide) for w in _wedges(Z[i:i + 2], own[i], k, r, names, inner)]
    good = np.flatnonzero(~bad)
    for run in np.split(good, np.flatnonzero(np.diff(good) > 1) + 1):
        if len(run):
            out.append(_strip(Z[run[0]:run[-1] + 2], own[run[0]:run[-1] + 2], k, False, names, inner))
    return out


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
        F = np.concatenate([F, caps + n * m, caps[:, ::-1] + (n + 1) * m])        # the ends have corners of their own: flat, not shaded like the arc
        lids = Z[[0, -1]].copy()
        lids[..., 3:6] = 0
        Z = np.concatenate([Z, lids])
        V = Z[..., :3].reshape(-1, 3)
        o = np.r_[o, np.full(len(caps), own[0]), np.full(len(caps), own[-1])]
    w = welded(V, 1e-9)
    t = w[F]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    F, o = F[ok], o[ok]
    o0 = V.mean(0)
    if (dot(V[F[:, 0]] - o0, cross(V[F[:, 1]] - o0, V[F[:, 2]] - o0))).sum() < 0:
        F = F[:, ::-1]
    X = Z.reshape(-1, COLUMNS)
    if not shut:
        for i in (n, n + 1):
            f = F[(F[:, 0] >= i * m) & (F[:, 0] < (i + 1) * m)]
            X[i * m:(i + 1) * m, 3:6] = unit(cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]).sum(0))
    kinds = np.unique(o)
    ids = {i: names.new(*names.of[int(i)][:3], not inner) for i in kinds}
    return _solid(X, F, o, ids, w)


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


def _lines(a, b) -> np.ndarray:
    """Which edges hang together. a, b: numbers of their ends."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    n = int(max(a.max(), b.max())) + 1
    return connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(n, n)), directed=False)[1][a]


def _room(A, B, a, b, feet, r: float) -> None:
    """Says where a ball of this size finds no place: a line of the seam that it never came by. a, b: numbers of its ends."""
    from scipy.spatial import cKDTree

    if not len(A):
        return
    line = _lines(a, b)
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


def _two(a, b, names: Names, r: float | None, inner: bool, bead=None):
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
    if bead:                                             # as broad as asked, whatever the angle of the walls
        half = np.sqrt(np.clip((1 - dot(Na, Nb)) / 2, 0.06, 1))
        r = r * math.sqrt(0.5) / float(np.average(half, weights=long(B - A)))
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
    g = welded(np.concatenate([A, B]), 1e-7)
    ways = _ways(fa, fb, S, Na[i] * flip, Nb[i] * flip, _lines(g[:len(A)], g[len(A):])[i], r, L.tolerance() / 2)
    many = np.bincount(np.r_[g[:len(A)][strong], g[len(A):][strong]], minlength=int(g.max()) + 1)
    ends = [(X, unit(X - Y), Na[j] * flip, Nb[j] * flip) for j in np.flatnonzero(strong) for X, Y, k in ((A[j], B[j], g[j]), (B[j], A[j], g[len(A) + j])) if many[k] == 1]
    if ends:
        ways = [x for w in ways for x in _ended(w, fa, fb, ends, r)]
    if bead:
        ways = [x for w in ways for x in _met(w, S, r)]
    more, feet = [], [np.zeros((0, 3))]
    for w in ways:
        x, foot = _behind(w, fa, fb, (A, B), r, names, inner, bead)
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


def _at_once(bodies, gap: float) -> list[list[int]]:
    """The bodies in lots: those of a lot are further than gap from each other, so their roundings know nothing of each other. Of two that are closer, the first one stays first."""
    box, lot = [np.array(b.bounding_box()).reshape(2, 3) for b in bodies], []
    for i, b in enumerate(bodies):
        lot.append(max((lot[j] + 1 for j in range(i) if (box[i][0] - gap < box[j][1]).all() and (box[j][0] - gap < box[i][1]).all() and b.min_gap(bodies[j], gap) < gap), default=0))
    return [[i for i, k in enumerate(lot) if k == n] for n in range(max(lot) + 1)]


@kept
def _joined(parts: list, r, inner: bool, bead=None) -> Part:
    M = _library()
    names, what = Names(), "weld" if bead else "fuse" if inner else "carve"
    nth = lambda i: f"{what}: body {i + 1} of {len(parts)}"  # noqa: E731
    body = _body(parts[0], names, nth(0))
    others = [_body(p, names, nth(i), not inner, "" if inner else _most(parts[0])) for i, p in enumerate(parts[1:], 1)]
    for these in _at_once(others, 8 * r if r else 0.0):
        try:
            body = _two(body, others[these[0]] if len(these) == 1 else M.Manifold.batch_boolean([others[i] for i in these], M.OpType.Add), names, r, inner, bead)
            if body.is_empty():
                raise ShapeError(f"{what}: nothing is left of the first body")
        except M.ManifoldError as e:
            raise ShapeError(f"{nth(these[0] + 1)} cannot be {'joined to' if inner else 'taken out of'} the others ({e})") from None
    return _as_part(body, names)


def fuse(*parts, round: float | None = None) -> Part:  # noqa: A002
    """Makes one closed body of several closed ones that stand in each other: what is inside goes, and the skin runs on over the line where they meet. (`a + b` only puts parts together.)
    round: radius of the fillet along that line, as on a cast part or a weld; it is made of what the first body is made of. A ball of that size has to find room there: a gap
    between two parts that is narrower than the ball (twice the radius) gets a bridge, so leave it wider or let the parts meet. Materials, tints, textures and hard edges stay as they are. Every part must be closed: a sheet first gets its thickness (thick) or a lid."""
    return _joined(_checked("fuse", parts, round), round, True)


def weld(*parts, wide: float = 0.008, drop: float | None = None, stuff: str | None = None) -> Part:
    """Joins closed bodies like fuse() and lays a weld along the whole line where they meet: a flat arch with the ripples of a bead laid down by hand, round corners and where several lines meet too. It ends where the bodies part: a gap between them stays open.
    wide: how broad it is where two walls stand square to each other; drop: length of one ripple, half of that if you do not say. stuff: what it is made of, otherwise the same as the first body
    (a welded frame is painted as one). Two parts that only touch have no line to weld: let one stand a millimetre in the other."""
    if not 0 < wide < 1e3 or drop is not None and not 0 < drop < 1e3:
        raise ShapeError(f"weld: wide={wide!r}, drop={drop!r}; both are lengths in metres")
    drop = max(drop or wide / 2, L.tolerance())
    try:
        return _joined(_checked("weld", parts, wide), wide / math.sqrt(2), True, (drop, stuff))
    except ShapeError as e:
        if not str(e).startswith("round="):
            raise
        raise ShapeError(f"weld: wide={wide:g} finds no room{str(e).partition('no room')[2] or ' on this seam'}".replace("smaller round", "smaller wide")) from None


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
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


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


# ------------------------------------------------------------------ parts that stand in each other


def _cut(piece: Part, others: list) -> Part:
    """What of a piece lies outside the closed bodies others, without the faces of the cut: they lie on the others and nobody sees them. An open piece is shut for the cut only."""
    names = Names()
    P, first = np.concatenate([n.P for n in piece.nets]), np.cumsum([0] + [len(n.P) for n in piece.nets])
    T = np.concatenate([n.T + a for n, a in zip(piece.nets, first)])
    g = welded(P)
    at = np.zeros((int(g.max()) + 1, 3))
    at[g] = P
    lid = _lids(at, g[T])
    if lid is None:
        return piece
    shut = piece
    if len(lid):
        n = np.repeat(unit(cross(lid[:, 1] - lid[:, 0], lid[:, 2] - lid[:, 0])), 3, 0)
        Y = np.concatenate([P[T], lid]) - P.mean(0)
        if dot(Y[:, 0], cross(Y[:, 1], Y[:, 2])).sum() < 6e-5 * float(np.linalg.norm(np.ptp(P, axis=0))) ** 3:             # a leaf, a sheet: there is no inside
            return piece
        shut = Part([*piece.nets, Net(lid.reshape(-1, 3), n, np.arange(len(n)).reshape(-1, 3), None, LID)])
    try:
        body, own = _body(shut, names, "part"), set(names.of)
        body = body - _library().Manifold.batch_boolean([_body(p, names, "part", True) for p in others], _library().OpType.Add)
        for i in set(names.of) - own:
            names.of[i] = (LID, False, False, True)
        return piece if body.is_empty() else Part([n for n in _as_part(body, names).nets if n.stuff != LID])
    except (ShapeError, _library().ManifoldError):       # not to be cut: as it was, and patina check names it
        return piece


@kept
def _ends(parts: list, apart: list, stay: list) -> tuple[Part, ...]:
    """For cut_back: what has become of each part, empty where nothing has."""
    from patina.shape.cross import closed, crossings, pieces_of, pushed_in

    nets = [(i, n) for i, p in enumerate(parts) for n in p.nets if len(n.T)]
    if not nets:
        return ()
    first, start = (np.cumsum([0] + [len(x) for x in q]) for q in ([n.P for _, n in nets], [n.T for _, n in nets]))
    P, T = np.concatenate([n.P for _, n in nets]), np.concatenate([n.T + a for (_, n), a in zip(nets, first)])
    net = np.repeat(np.arange(len(nets)), np.diff(start))
    own = np.array([i for i, _ in nets])[net]
    lab = np.unique(pieces_of(P, T) * len(parts) + own, return_inverse=True)[1].ravel()                               # two parts may share corners
    k = int(lab.max()) + 1
    of, X = np.zeros(k, int), P[T] - P.mean(0)
    of[lab] = own
    size = np.bincount(lab, dot(X[:, 0], cross(X[:, 1], X[:, 2])), k)
    glass = np.zeros(k, bool)
    glass[lab[np.isin(net, [j for j, (_, n) in enumerate(nets) if n.stuff in apart])]] = True
    whole = closed(P, T, lab)
    size[~whole] = 0
    at, stays = P[T], np.isin(of, list(stay))
    hits = crossings(at[~glass[lab]], lab[~glass[lab]])
    hits = hits[~stays[hits[:, :2].astype(int)].any(1)]
    one = of[hits[:, 0].astype(int)] == of[hits[:, 1].astype(int)]                 # of one part: only what the check would name, one_skin has seen to the rest
    hits = np.unique(np.sort(np.concatenate([hits[~one], pushed_in(hits[one], at, lab, whole)])[:, :2].astype(int), axis=1), axis=0)
    swap = size[hits[:, 0]] < size[hits[:, 1]]
    hits[swap] = hits[swap][:, ::-1]                     # the one that stays comes first
    hits = hits[size[hits[:, 0]] > 0]
    if not len(hits):
        return ()
    order = np.argsort(lab, kind="stable")
    ends = np.searchsorted(lab[order], np.arange(k + 1))

    def piece(q):
        t = order[ends[q]:ends[q + 1]]
        return Part([nets[j][1].only(np.isin(np.arange(start[j], start[j + 1]), t[net[t] == j])) for j in np.unique(net[t])])

    made = {q: piece(q) for q in np.unique(hits)}
    out = [[] for _ in parts]
    cut = np.unique(hits[:, 1])
    for j, (i, n) in enumerate(nets):
        rest = ~np.isin(lab[start[j]:start[j + 1]], cut)
        if rest.any():
            out[i].append(n.only(rest))
    for q in cut:
        by = hits[hits[:, 1] == q, 0]
        new = _cut(made[q], [made[w] for w in by])
        if new.triangles > 2 * made[q].triangles + 40 and (of[by] == of[q]).all():
            new = made[q]                                # the fins of a radiator round each of its tubes: many triangles for what nobody sees
        out[of[q]] += new.nets
    changed = set(of[cut].tolist())
    return tuple(Part(out[i]) if i in changed else Part() for i in range(len(parts)))


def cut_back(parts: list, apart: list, stay: list) -> list[Part]:
    """The parts of a model, none of whose pieces stands in another any more: each ends at the surface of the one that it was pushed into. Of two the smaller one gives way, and an open one to a closed one.
    apart: stuffs that one looks through. stay: numbers of parts that are left as they are."""
    return [new if new.nets else p for p, new in zip(parts, _ends(parts, apart, stay) or parts)]


__all__ = ["carve", "cut_back", "fuse", "one_skin", "weld"]
