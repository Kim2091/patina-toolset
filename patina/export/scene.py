"""What goes into a GLB as nodes: pieces that repeat are stored once and placed many times, and the same thing again with fewer triangles for far away.

A scene is a list of groups. The first one is the thing itself, each other one a piece with the places where it stands. All of it is plain arrays in patina's frame.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from patina.mesh import lean
from patina.mesh.report import PIXEL

LEAST_PIECE = 24                                         # triangles: smaller pieces are not looked at
LEAST_NODE = 96                                          # triangles that a node must save: a node costs an engine about as much as so many
LEAST_SAVED = 500                                        # triangles that all of it must save
MOST_NODES = 400
TRIES = 48                                               # ways to lay one piece over another
MOST_LEVELS = 4
ERROR = (0.004, 0.01, 0.025, 0.06)                       # of the longest side: a level may move the surface by no more
TURNS = (1.0, 1.2, 1.5, 2.0)                             # times lean.TURN: shading may turn further, the further away the level is meant for
SHADING = ((60, 1), (15, 6), (0, 40))                    # (a piece at least so many errors large, times lean.PATCH: how large a patch may be shaded wrongly there): no one sees the shading of a screw of ten pixels
SURFACE = (0.92, 0.85, 0.75, 0.65)                       # share of its surface that each material keeps at least: leaves and wires would vanish one by one
WORTH = 0.8                                              # a level with more than this share of the triangles of the one before is not written
STEPS = 7


@dataclass
class Prim:
    """The triangles of one material."""

    material: int
    P: np.ndarray
    N: np.ndarray
    UV: np.ndarray                                       # in the direction that its writer wants
    T: np.ndarray
    G: np.ndarray | None = None                          # tangents (v, 4)
    C: np.ndarray | None = None
    W: np.ndarray | None = None
    plain: bool = False                                  # one colour: where the picture lies does not matter

    def only(self, T: np.ndarray, quick: bool = False) -> Prim:
        """These triangles of it, without the corners that nobody uses. quick: in the order that a card reads quickest."""
        if quick:
            T, old = lean.ordered(T, len(self.P))
        else:
            old, T = np.unique(T, return_inverse=True)
            T = T.reshape(-1, 3)
        f = lambda a: None if a is None else a[old]  # noqa: E731
        return Prim(self.material, self.P[old], self.N[old], self.UV[old], T, f(self.G), f(self.C), f(self.W), self.plain)

    @property
    def surface(self) -> float:
        return _surface(self.P, self.T)


@dataclass
class Group:
    name: str
    prims: list[Prim]
    places: list[tuple[str, np.ndarray]] = field(default_factory=list)           # (name, (4, 4)); none: it stands where it was made

    @property
    def triangles(self) -> int:
        return sum(len(p.T) for p in self.prims)


@dataclass
class Level:
    groups: list[Group]
    triangles: int                                       # that are drawn
    error: float                                         # metres that its surface is off, about: 99 of 100 places lie within it, single ones up to 2.5 times as far
    size: float                                          # the thing's longest side, metres

    def about(self) -> dict:
        """From where on the error is no larger than a pixel (1440 lines, 60 degrees high)."""
        return {"triangles": self.triangles, "error_m": float(f"{self.error:.3g}"), "from_m": float(f"{self.error / PIXEL:.2g}"), "below_pixels": int(float(f"{self.size / self.error:.2g}"))}


def _surface(P, T) -> float:
    return float(np.linalg.norm(np.cross(P[T[:, 1]].astype(float) - P[T[:, 0]], P[T[:, 2]].astype(float) - P[T[:, 0]]), axis=1).sum() / 2)


def drawn(groups: list[Group]) -> int:
    return sum(g.triangles * max(len(g.places), 1) for g in groups)


# ------------------------------------------------------------------ pieces that repeat


def _laid_over(A, B, near: float) -> np.ndarray | None:
    """(n, 3) which corner of B (n, 3, 3), counted through, each corner of A is when A is laid over B; None: they are not the same. For copies whose triangles are in another order."""
    from scipy.spatial import cKDTree

    side = lambda X: np.linalg.norm(X - np.roll(X, -1, 1), axis=2)  # noqa: E731
    a, b, n = side(A), side(B), np.arange(len(A))
    size = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1)
    turned = np.stack([np.roll(b, -k, 1) for k in range(3)], 1)                                         # (n, 3 ways to begin, 3)
    same = [(i, np.argwhere(np.abs(turned - a[i]).max(2) < 8 * near)) for i in np.argsort(-size)[:24]]  # of the largest ones, that with the fewest partners
    i, those = min(same, key=lambda x: (len(x[1]) == 0, len(x[1])))
    tree = cKDTree(B.mean(1))
    for j, k in those[:TRIES]:
        M = lean.fitted(A[i], np.roll(B[j], -k, 0), 8 * near)
        if M is None:
            continue
        X = A @ M[:3, :3].T + M[:3, 3]
        d, to = tree.query(X.mean(1))
        if d.max() > 5e-5 or len(np.unique(to)) < len(n):
            continue
        off = np.stack([np.abs(np.roll(B[to], -r, 1) - X).max((1, 2)) for r in range(3)], 1)
        r = off.argmin(1)
        if off[n, r].max() < 5e-5:
            return 3 * to[:, None] + (r[:, None] + np.arange(3)) % 3
    return None


def _in_line(P, T, of, near: float) -> np.ndarray:
    """(t, 3) corners of T, counted through, so that pieces of the same form have their triangles in the same order."""
    X = np.asarray(P, float)[T]
    size, long_ = np.bincount(of), np.log(np.maximum(np.bincount(of, np.linalg.norm(X - np.roll(X, -1, 1), axis=2).sum(1)), 1e-30)) * 2e3
    o, ends = np.argsort(of, kind="stable"), np.r_[0, np.cumsum(size)]
    out, firsts = np.arange(T.size).reshape(-1, 3), {}
    for i in range(len(size)):
        t = o[ends[i]:ends[i + 1]]
        l = firsts.setdefault(int(size[i]), [])  # noqa: E741
        for f, long in l[:TRIES]:
            if abs(long - long_[i]) < 1 and (c := _laid_over(X[f], X[t], near)) is not None:
                out[t] = 3 * t[c // 3] + c % 3
                break
        else:
            l.append((t, long_[i]))
    return out


def repeated(name: str, prims: list[Prim], keep=(), parts=None) -> tuple[list[Group], list[np.ndarray]]:
    """(the scene, which triangles of each prim are still in its first group). keep: numbers of prims whose copies differ, as those of an atlas do: they stay whole.
    parts: per prim [(name, first triangle, end), ...]; only pieces of one part share a node."""
    found: dict = {}
    for i, p in enumerate(prims):
        if i in keep or len(p.T) < 2 * LEAST_PIECE:
            continue
        of = lean.pieces(p.P, p.T)
        many = np.bincount(of)
        big = (many >= LEAST_PIECE) & (np.bincount(many)[many] > 1)                                    # at least one other has as many triangles
        t = np.flatnonzero(big[of])
        if not len(t):
            continue
        more = [np.ones((len(p.P), 1)) if a is None else np.reshape(a, (len(p.P), -1)) for a in (p.C, p.W)]
        rows = parts[i] if parts else [(name, 0, len(p.T))]
        starts = [a for _, a, _ in rows]
        named = lambda k, rows=rows, starts=starts: rows[int(np.searchsorted(starts, k, "right")) - 1][0]  # noqa: E731
        near = max(2e-6, 4 * float(np.spacing(np.float32(np.abs(p.P).max()))))
        of = np.unique(of[t], return_inverse=True)[1].ravel()
        c = _in_line(p.P, p.T[t], of, near)
        U = p.T[t].ravel()[c]
        t = t[c[:, 0] // 3]
        for first, copies in lean.repeats(p.P, p.N, U, of, np.column_stack([*([] if p.plain else [p.UV]), *more]), near):
            if not copies:
                continue
            names = tuple([named(t[first[0]]), *(named(t[c[0]]) for c, _ in copies)])
            moves = np.array([np.eye(4), *(M for _, M in copies)])
            for g in found.setdefault(names, []):        # what moves together is one piece: tyre, rim and nuts of a wheel
                if np.abs(g["moves"] - moves).max() < 2e-5:
                    break
            else:
                found[names].append(g := {"moves": moves, "of": []})
            g["of"].append((i, t[first], [t[c] for c, _ in copies]))
    n = lambda g: sum(len(a) for _, a, _ in g["of"])  # noqa: E731
    good = sorted(((names, g) for names, l in found.items() for g in l if n(g) >= LEAST_NODE), key=lambda x: -n(x[1]))
    count = np.cumsum([len(g["moves"]) for _, g in good]) if good else []
    good = [x for x, c in zip(good, count) if c <= MOST_NODES]
    left = [np.ones(len(p.T), bool) for p in prims]
    if sum(n(g) * (len(g["moves"]) - 1) for _, g in good) < LEAST_SAVED:
        good = []
    groups, taken = [], {name}
    for names, g in good:
        for i, a, copies in g["of"]:
            for t in (a, *copies):
                left[i][t] = False
        places = []
        for x, M in zip(names, g["moves"]):
            k, y = 2, x
            while y in taken:
                y, k = f"{x}_{k}", k + 1
            taken.add(y)
            places.append((y, M))
        by: dict = {}
        for i, a, _ in g["of"]:
            by.setdefault(i, []).append(a)
        groups.append(Group(places[0][0], [prims[i].only(prims[i].T[np.sort(np.concatenate(a))]) for i, a in by.items()], places))
    if not groups:
        return [Group(name, prims)], [np.arange(len(p.T)) for p in prims]
    rest = [p.only(p.T[k]) for p, k in zip(prims, left) if k.any()]
    if not rest:                                         # all of it repeats: the first piece becomes the root
        rest = [replace(p) for p in groups[0].prims]
        groups[0].places = groups[0].places[1:]
        for i, a, _ in good[0][1]["of"]:
            left[i][a] = True
    return [Group(name, rest), *groups], [np.flatnonzero(k) for k in left]


# ------------------------------------------------------------------ levels of detail


class _Much:
    """A prim that is to be made lighter: what is measured of it once."""

    def __init__(self, p: Prim):
        self.p, of = p, lean.pieces(p.P, p.T)
        X, n = p.P[p.T], int(of.max()) + 1
        lo, hi = np.full((n, 3), np.inf), np.full((n, 3), -np.inf)
        np.minimum.at(lo, of, X.min(1))
        np.maximum.at(hi, of, X.max(1))
        self.large = (hi - lo).max(1)[of]                # of the piece that a triangle belongs to, metres
        a = np.concatenate([p.UV, np.zeros((len(p.UV), 1))], 1)
        self.slip = max(np.sqrt(_surface(a, p.T) / max(p.surface, 1e-12)), 1e-3)                       # units of UV in a metre

    def fewer(self, error: float, k: int) -> np.ndarray:
        p, out, top = self.p, [], np.inf
        for least, patch in SHADING:
            on, top = (self.large >= least * error) & (self.large < top), least * error
            if on.any():
                out.append(self._some(p.T[on], error, k, patch * lean.PATCH))
        return np.concatenate(out)

    def _some(self, T, error, k, patch):
        p, whole = self.p, _surface(self.p.P, T)
        for _ in range(6):
            F = lean.simplify(p.P, p.N, T, error, None if p.plain else p.UV, p.C, turn=lean.TURN * TURNS[k], patch=patch, uv_error=2 * error * self.slip)
            if len(F) and _surface(p.P, F) >= SURFACE[k] * whole:
                return F
            error /= 2
        return T


def levels(groups: list[Group], count: int) -> list[Level]:
    """At most `count` lighter versions with about a half, a quarter, an eighth ... of the triangles. They use corners of the full mesh only, with its UVs and tangents, so all share
    its pictures. Copies stay copies. A level that would save too little takes the next larger error; fewer come back when
    the largest takes nothing more away."""
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for g in groups:
        for _, M in g.places or [("", np.eye(4))]:
            for p in g.prims:
                X = p.P @ M[:3, :3].T + M[:3, 3]
                lo, hi = np.minimum(lo, X.min(0)), np.maximum(hi, X.max(0))
    size, total = float((hi - lo).max()), drawn(groups)
    much = [[_Much(p) for p in g.prims] for g in groups]
    out, before, least = [], total, size * 1e-5

    def tried(e: float, k: int):
        T = [[m.fewer(e, k) for m in l] for l in much]
        return T, sum(sum(map(len, l)) * max(len(g.places), 1) for g, l in zip(groups, T))

    for k in range(MOST_LEVELS):
        if len(out) >= count:
            break
        a, b, want = least, size * ERROR[k], total / 2 ** (len(out) + 1)
        best = tried(b, k)
        want = max(want, 1.05 * best[1])                 # where the largest error gives hardly more, a smaller one does
        if best[1] < want:
            for _ in range(STEPS):
                m = float(np.sqrt(a * b))
                now = tried(m, k)
                if now[1] <= want:
                    b, best = m, now
                else:
                    a = m
        if best[1] > WORTH * before:
            continue
        out.append(Level([Group(g.name, [p.only(T, True) for p, T in zip(g.prims, l)], g.places) for g, l in zip(groups, best[0])], best[1], b, size))
        before, least = best[1], b
    return out


__all__ = ["Group", "Level", "MOST_LEVELS", "Prim", "drawn", "levels", "repeated"]
