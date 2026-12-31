"""What every tool of this package takes and gives back: a :class:`Part`, some triangles with the name of the stuff they are made of.

    lid = plate(rect(0.40, 0.30, r=0.03), 0.012, round=0.002).of("paint")
    bolts = bolt(0.010).move(0.17, 0.12).both("x").both("y").of("steel")
    m.add("lid", (lid + bolts).move(z=0.55))

Metres, +Z up, and things face -y (left of the thing is +x). A part never changes: every method gives a new one. Triangles run counter-clockwise seen
from outside. ``UV`` counts metres along the surface (v runs down the picture); None means that the model lays the picture on by itself.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

AXES = {"x": 0, "y": 1, "z": 2}
WELD = 5e-6                                              # metres: corners closer than this are one


class ShapeError(ValueError):
    """What is wrong with a call, in words for the person who writes the shape."""


def unit(a, axis: int = -1) -> np.ndarray:
    """The same directions, each 1 long."""
    a = np.asarray(a, float)
    if axis in (-1, a.ndim - 1):
        return a / np.maximum(long(a), 1e-30)[..., None]
    return a / np.maximum(np.linalg.norm(a, axis=axis, keepdims=True), 1e-30)


def dot(a, b) -> np.ndarray:
    return np.einsum("...i,...i->...", a, b)             # three times as quick as (a * b).sum(-1)


def long(a) -> np.ndarray:
    """How long each direction is."""
    return np.sqrt(dot(a, a))


def cross(a, b) -> np.ndarray:
    """np.cross for (..., 3), twice as quick."""
    out = np.empty(np.broadcast_shapes(a.shape, b.shape))
    x, y, z, u, v, w = a[..., 0], a[..., 1], a[..., 2], b[..., 0], b[..., 1], b[..., 2]
    out[..., 0], out[..., 1], out[..., 2] = y * w - z * v, z * u - x * w, x * v - y * u
    return out


def cross2(a, b) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def ease(t) -> np.ndarray:
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def welded(P: np.ndarray, near: float = WELD) -> np.ndarray:
    """A number per point; points at the same place have the same."""
    if not len(P):
        return np.zeros(0, int)
    return np.unique(np.round(np.asarray(P, float) / near).astype(np.int64), axis=0, return_inverse=True)[1].ravel()


def area_of(P: np.ndarray, T: np.ndarray) -> np.ndarray:
    return np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2


@dataclass
class Net:
    """The triangles of one stuff as arrays: P places, N which way the surface looks, T corners of the triangles (counter-clockwise from outside), UV metres on the picture, C tint."""

    P: np.ndarray                                        # (n, 3) places
    N: np.ndarray                                        # (n, 3) which way the surface looks there
    T: np.ndarray                                        # (t, 3) corners of the triangles
    UV: np.ndarray | None = None                         # (n, 2) metres on the picture, v down
    stuff: str = ""
    C: np.ndarray | None = None                          # (n, 3) tint, 1 = none

    def only(self, keep: np.ndarray) -> Net:
        """The triangles of a mask, without the corners nobody uses."""
        T = self.T[keep]
        used, inv = np.unique(T, return_inverse=True)
        pick = lambda a: None if a is None else a[used]  # noqa: E731
        return Net(self.P[used], self.N[used], inv.reshape(-1, 3), pick(self.UV), self.stuff, pick(self.C))


def one_net(nets: list[Net], stuff: str = "") -> Net:
    """Several nets as one."""
    nets = [n for n in nets if len(n.T)]
    if not nets:
        return Net(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int), None, stuff)
    first = np.cumsum([0] + [len(n.P) for n in nets])
    uv = None if all(n.UV is None for n in nets) else np.concatenate([box_uv(n) if n.UV is None else n.UV for n in nets])
    c = None if all(n.C is None for n in nets) else np.concatenate([np.ones((len(n.P), 3)) if n.C is None else n.C for n in nets])
    return Net(np.concatenate([n.P for n in nets]), np.concatenate([n.N for n in nets]), np.concatenate([n.T + a for n, a in zip(nets, first)]), uv, stuff, c)


def box_uv(n: Net) -> np.ndarray:
    """The picture laid on from the side each corner looks to, in metres; upright on walls. Corners of one triangle can still look to different sides: see boxed()."""
    side = np.abs(n.N).argmax(1)
    x, y, z = n.P.T
    s = np.sign(n.N[np.arange(len(n.N)), side])
    return np.stack([np.choose(side, [s * y, -s * x, x]), np.choose(side, [-z, -z, -s * y])], 1)


def boxed(n: Net) -> Net:
    """The net with its picture laid on from six sides. Every triangle takes one side, so corners on the border between two sides are doubled."""
    if n.UV is not None or not len(n.T):
        return n
    a, b, c = (n.P[n.T[:, i]] for i in range(3))
    f = unit(np.cross(b - a, c - a)) * 0.5 + unit(n.N[n.T].sum(1))
    side = np.abs(f + [0, 0, 1e-6]).argmax(1)
    s = np.sign(f[np.arange(len(f)), side])
    key = n.T.ravel().astype(np.int64) * 6 + np.repeat(side * 2 + (s > 0), 3)
    u, inv = np.unique(key, return_inverse=True)
    v, side, s = u // 6, (u % 6) // 2, np.where(u % 2, 1.0, -1.0)
    x, y, z = n.P[v].T
    uv = np.stack([np.choose(side, [s * y, -s * x, x]), np.choose(side, [-z, -z, -s * y])], 1)
    return Net(n.P[v], n.N[v], inv.reshape(-1, 3), uv, n.stuff, None if n.C is None else n.C[v])


# ------------------------------------------------------------------ parts


def turning(deg: float, axis) -> np.ndarray:
    """The 3 x 3 matrix of a turn round 'x', 'y', 'z' or any direction (counter-clockwise when the axis points at you)."""
    a = np.eye(3)[AXES[axis]] if isinstance(axis, str) else unit(axis)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


@dataclass(frozen=True)
class Place:
    """Where a part goes: the part's own x, y and z (out of the surface) lie along ``x``, ``y`` and ``z``, its origin at ``at``."""

    at: np.ndarray
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray

    @property
    def matrix(self) -> np.ndarray:
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = np.stack([self.x, self.y, self.z], 1), self.at
        return M

    def lift(self, d: float) -> Place:
        """The same place, d metres further out."""
        return replace(self, at=self.at + self.z * d)

    def slide(self, x: float = 0.0, y: float = 0.0) -> Place:
        return replace(self, at=self.at + self.x * x + self.y * y)

    def turn(self, deg: float) -> Place:
        """Turned on the spot."""
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return replace(self, x=self.x * c + self.y * s, y=self.y * c - self.x * s)


def place(at=(0, 0, 0), out=(0, 0, 1), up=(0, 0, 1)) -> Place:
    """A place in space: ``out`` is where the part's z goes, ``up`` where its y goes as far as it can (a lamp on a wall: out=(0, -1, 0))."""
    z = unit(out)
    y = np.asarray(up, float) - dot(up, z) * z
    if np.linalg.norm(y) < 1e-6:                         # lies flat: its y points to the back of the thing
        y = np.array([0, 1.0, 0]) - z[1] * z
        if np.linalg.norm(y) < 1e-6:
            y = np.array([0, 0, 1.0])
    y = unit(y)
    return Place(np.asarray(at, float), np.cross(y, z), y, z)


class Part:
    """A piece of a mesh, made of one or more stuffs. Every method gives a new part and leaves this one as it is; a + b is both. part.lo, part.hi, part.size, part.middle: its box; part.triangles: how many."""

    def __init__(self, nets=()):
        self.nets: list[Net] = [n for n in nets if len(n.T)]

    # -------------------------------------------------------------- what it is

    def __add__(self, other) -> Part:
        if other == 0 or other is None:                  # sum([...]) starts with 0
            return self
        if not isinstance(other, Part):
            raise ShapeError(f"only parts can be added to a part, not {type(other).__name__}")
        return Part([*self.nets, *other.nets])

    __radd__ = __add__

    def __repr__(self) -> str:
        if not self.nets:
            return "Part(empty)"
        return f"Part({self.triangles:,} triangles, {' x '.join(f'{x:.4g}' for x in self.size)} m, {', '.join(sorted({n.stuff or '-' for n in self.nets}))})"

    @property
    def triangles(self) -> int:
        return sum(len(n.T) for n in self.nets)

    def _box(self) -> tuple[np.ndarray, np.ndarray]:
        if not self.nets:
            raise ShapeError("this part is empty")
        return np.min([n.P.min(0) for n in self.nets], 0), np.max([n.P.max(0) for n in self.nets], 0)

    @property
    def lo(self) -> np.ndarray:
        return self._box()[0]

    @property
    def hi(self) -> np.ndarray:
        return self._box()[1]

    @property
    def size(self) -> np.ndarray:
        lo, hi = self._box()
        return hi - lo

    @property
    def middle(self) -> np.ndarray:
        lo, hi = self._box()
        return (lo + hi) / 2

    @property
    def corners(self) -> np.ndarray:
        """All triangles as (t, 3, 3) places."""
        return np.concatenate([n.P[n.T] for n in self.nets]) if self.nets else np.zeros((0, 3, 3))

    def pick(self, *stuffs: str) -> Part:
        """Only what is made of these."""
        return Part([n for n in self.nets if n.stuff in stuffs])

    def without(self, *stuffs: str) -> Part:
        return Part([n for n in self.nets if n.stuff not in stuffs])

    def where(self, test) -> Part:
        """Only the triangles for whose middles test(places) says True: where(lambda p: p[:, 2] > 0.1)"""
        return Part([n.only(np.asarray(test(n.P[n.T].mean(1)), bool)) for n in self.nets])

    # -------------------------------------------------------------- what it is made of

    def of(self, stuff: str | dict) -> Part:
        """Says what it is made of. A name is for everything that has none yet; {"steel": "brass"} changes one into another."""
        if isinstance(stuff, dict):
            return Part([replace(n, stuff=stuff.get(n.stuff, n.stuff)) for n in self.nets])
        return Part([n if n.stuff else replace(n, stuff=stuff) for n in self.nets])

    def tint(self, colour) -> Part:
        """Multiplies the colour: one (r, g, b), or a function of the places that gives one for each (dirt towards the ground)."""
        def one(n):
            c = np.broadcast_to(np.asarray(colour(n.P) if callable(colour) else colour, float), (len(n.P), 3))
            return replace(n, C=np.clip(c if n.C is None else n.C * c, 0, 1))
        return Part([one(n) for n in self.nets])

    def picture(self, turn: float = 0.0, shift=(0.0, 0.0), scale: float = 1.0) -> Part:
        """Turns (degrees), shifts (metres) and scales the picture on it: wood that runs the other way, two planks that do not look the same."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        out = []
        for n in map(boxed, self.nets):
            out.append(replace(n, UV=(n.UV @ np.array([[c, -s], [s, c]])) / scale + np.asarray(shift, float)))
        return Part(out)

    # -------------------------------------------------------------- where it is

    def put(self, M) -> Part:
        """Moved by a 4 x 4 (or 3 x 4) matrix."""
        M = np.asarray(M, float)
        R, t = M[:3, :3], M[:3, 3]
        det = np.linalg.det(R)
        if abs(det) < 1e-15:
            raise ShapeError("this would press the part flat")
        inv, turn = np.linalg.inv(R), det < 0
        return Part([replace(n, P=n.P @ R.T + t, N=unit(n.N @ inv), T=n.T[:, ::-1] if turn else n.T) for n in self.nets])

    def move(self, x=0.0, y: float = 0.0, z: float = 0.0) -> Part:
        """move(x, y, z), move(z=0.2) or move((x, y, z))"""
        M = np.eye(4)
        M[:3, 3] = np.asarray(x, float) if np.ndim(x) else (x, y, z)
        return self.put(M)

    def turn(self, deg: float, axis="z", about=(0, 0, 0)) -> Part:
        """Turned round an axis ('x', 'y', 'z' or a direction) that runs through ``about``."""
        M, a = np.eye(4), np.asarray(about, float)
        M[:3, :3] = turning(deg, axis)
        M[:3, 3] = a - M[:3, :3] @ a
        return self.put(M)

    def scale(self, x: float, y: float | None = None, z: float | None = None, about=(0, 0, 0)) -> Part:
        k = np.array([x, x if y is None else y, x if z is None else z], float)
        M, a = np.diag([*k, 1.0]), np.asarray(about, float)
        M[:3, 3] = a - k * a
        return self.put(M)

    def mirror(self, axis: str = "x", at: float = 0.0) -> Part:
        """The mirror image alone; ``at``: where the mirror stands."""
        M, i = np.eye(4), AXES[axis]
        M[i, i], M[i, 3] = -1, 2 * at
        return self.put(M)

    def both(self, axis: str = "x", at: float = 0.0) -> Part:
        """This and its mirror image."""
        return self + self.mirror(axis, at)

    def on(self, where: Place | list[Place], onto: Part | None = None) -> Part:
        """Set onto a place, or one copy onto each place of a list: its own z points out of the surface. onto: the body it stands on; on a curve its flat underside (all that lies
        at z = 0) is then drawn down, or up, to the skin, so that it neither hangs over nor sinks in: bolt(0.01).on(places, body)."""
        if onto is not None:
            from patina.shape.ground import seated

            return Part([n for w in ([where] if isinstance(where, Place) else where) for n in seated(self, w, onto).nets])
        if isinstance(where, Place):
            return self.put(where.matrix)
        return Part([n for w in where for n in self.put(w.matrix).nets])

    def row(self, n: int, step) -> Part:
        """n copies, each one ``step`` = (x, y, z) further."""
        return Part([x for i in range(n) for x in self.move(np.asarray(step, float) * i).nets])

    def round(self, n: int, axis="z", about=(0, 0, 0), first: float = 0.0, span: float = 360.0) -> Part:
        """n copies round an axis, spread over ``span`` degrees (less than 360: the last one stands at its end)."""
        d = span / n if abs(span) >= 360 else span / max(n - 1, 1)
        return Part([x for i in range(n) for x in self.turn(first + i * d, axis, about).nets])

    # -------------------------------------------------------------- its surface

    def flip(self) -> Part:
        """Turned inside out."""
        return Part([replace(n, N=-n.N, T=n.T[:, ::-1]) for n in self.nets])

    def smooth(self, angle: float = 40.0) -> Part:
        """Works out anew which way the surface looks: round over every edge that turns less than ``angle`` degrees, crisp over the others."""
        return Part([finish(n.P[n.T], angle, None if n.UV is None else n.UV[n.T], n.stuff, None if n.C is None else n.C[n.T]) for n in self.nets])

    def one(self) -> Part:
        """One net for each stuff."""
        names = list(dict.fromkeys(n.stuff for n in self.nets))
        return Part([one_net([n for n in self.nets if n.stuff == s], s) for s in names])


def join(*parts) -> Part:
    """All of them as one part; lists are fine too."""
    out = Part()
    for p in parts:
        out = out + (p if isinstance(p, Part) else join(*p))
    return out


# ------------------------------------------------------------------ triangles in the making


class Soup:
    """Loose triangles, to be finished into a part: the inside of the tools, and of tools of your own."""

    def __init__(self):
        self.P, self.UV = [], []

    def tris(self, V, F, uv=None) -> Soup:
        V, F = np.asarray(V, float), np.asarray(F, int).reshape(-1, 3)
        self.P.append(V[F])
        self.UV.append(np.full((len(F), 3, 2), np.nan) if uv is None else np.asarray(uv, float)[F])
        return self

    def grid(self, V, uv=None, wrap: bool = False, flip: bool = False, wrap_u: float = 0.0) -> Soup:
        """V (n, m, 3): a sheet of quads, seen from outside when n runs to the right and m up. wrap: the first direction closes, its uv runs on by wrap_u."""
        V = np.asarray(V, float)
        if wrap:
            V = np.concatenate([V, V[:1]])
            if uv is not None:
                uv = np.concatenate([np.asarray(uv, float), np.asarray(uv, float)[:1] + [wrap_u, 0]])
        n, m = V.shape[:2]
        F = quads(np.arange(n * m).reshape(n, m), V.reshape(-1, 3))
        return self.tris(V.reshape(-1, 3), F[:, ::-1] if flip else F, None if uv is None else np.asarray(uv, float).reshape(-1, 2))

    def part(self, angle: float = 40.0, closed: bool = False, stuff: str = "") -> Part:
        """closed: it is the skin of a solid thing; if it came out inside out, it is turned."""
        if not self.P:
            return Part()
        P, uv = np.concatenate(self.P), np.concatenate(self.UV)
        if closed:
            o = P.mean((0, 1))
            if np.einsum("ij,ij->", P[:, 0] - o, np.cross(P[:, 1] - o, P[:, 2] - o)) < 0:
                P, uv = P[:, ::-1], uv[:, ::-1]
        return Part([finish(P, angle, None if np.isnan(uv).any() else uv, stuff)])


def quads(I: np.ndarray, V: np.ndarray) -> np.ndarray:  # noqa: E741
    """Two triangles for each cell of a grid of corner numbers, cut along the shorter diagonal."""
    a, b, c, d = I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]
    e = (np.linalg.norm(V[a] - V[c], axis=-1) <= np.linalg.norm(V[b] - V[d], axis=-1) * 1.0001)[..., None]
    return np.concatenate([np.where(e, np.stack([a, b, c], -1), np.stack([a, b, d], -1)).reshape(-1, 3), np.where(e, np.stack([a, c, d], -1), np.stack([b, c, d], -1)).reshape(-1, 3)])


def _paired(w: np.ndarray) -> np.ndarray:
    """Which triangles (numbers of welded corners) have a neighbour at each of their edges."""
    a, b = w.ravel().astype(np.int64), np.roll(w, -1, 1).ravel().astype(np.int64)
    _, i, n = np.unique(np.minimum(a, b) * (int(w.max()) + 1) + np.maximum(a, b), return_inverse=True, return_counts=True)
    return (n[i.ravel()] > 1).reshape(-1, 3).all(1)


def finish(P: np.ndarray, angle: float = 40.0, uv: np.ndarray | None = None, stuff: str = "", C: np.ndarray | None = None) -> Net:
    """Loose triangles (t, 3, 3) -> a net. The surface runs round over edges that turn less than ``angle`` degrees and breaks at the others. Large and
    small faces count by their size, so flat faces stay flat and the narrow rounded edges between them carry the turn."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    P = np.asarray(P, float).reshape(-1, 3, 3)
    w = welded(P.reshape(-1, 3)).reshape(-1, 3)
    P = P.reshape(-1, 3)[np.unique(w, return_index=True)[1]][w]      # what counts as one place is one place: turned later, two that lie a hair apart could part again
    c = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    A = np.linalg.norm(c, axis=1)
    ok = (w[:, 0] != w[:, 1]) & (w[:, 1] != w[:, 2]) & (w[:, 0] != w[:, 2])
    needle = ok & (A <= 1e-13)                           # a corner on the edge of a neighbour: no area, but without it the skin has a slit there
    if needle.any():
        needle[ok] &= _paired(w[ok])
    ok &= needle | (A > 1e-13)
    P, w, c, A, needle = P[ok], w[ok], c[ok], A[ok], needle[ok]
    uv, C = (None if x is None else np.asarray(x, float)[ok] for x in (uv, C))
    n = len(P)
    if not n:
        return Net(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int), None, stuff)
    f = c / np.maximum(A, 1e-300)[:, None]
    turn = np.stack([np.arccos(np.clip(dot(unit(P[:, (i + 1) % 3] - P[:, i]), unit(P[:, (i + 2) % 3] - P[:, i])), -1, 1)) for i in range(3)], 1)
    a, b = w.ravel(), np.roll(w, -1, 1).ravel()
    key = np.minimum(a, b).astype(np.int64) * (int(w.max()) + 1) + np.maximum(a, b)
    o = np.argsort(key, kind="stable")
    k = np.flatnonzero(key[o][1:] == key[o][:-1])
    x, y = o[k], o[k + 1]
    if needle.any():                                     # a needle looks where the face at its longest edge looks
        long = np.linalg.norm(P - np.roll(P, -1, 1), axis=2).ravel()
        for _ in range(8):
            e, g = np.r_[x, y], np.r_[y, x]
            e, g = (v[needle[e // 3] & ~needle[g // 3]] for v in (e, g))
            if not len(e):
                break
            i = np.argsort(long[e], kind="stable")       # the last one written is the longest
            f[e[i] // 3] = f[g[i] // 3]
            needle[e // 3] = False
    soft = dot(f[x // 3], f[y // 3]) > math.cos(math.radians(angle))
    x, y = x[soft], y[soft]
    nxt = lambda e: e - e % 3 + (e % 3 + 1) % 3  # noqa: E731
    same = a[x] == a[y]                                  # corners that meet over a smooth edge look the same way
    I = np.concatenate([x, nxt(x)])  # noqa: E741
    J = np.concatenate([np.where(same, y, nxt(y)), np.where(same, nxt(y), y)])
    lab = connected_components(coo_matrix((np.ones(len(I)), (I, J)), shape=(3 * n, 3 * n)), directed=False)[1]
    m = (np.maximum(A, 1e-20)[:, None] * np.maximum(turn, 1e-6)).ravel()          # never nothing: a corner of needles only has a direction too
    N = unit(np.stack([np.bincount(lab, m * np.repeat(f[:, i], 3)) for i in range(3)], 1))[lab]
    cols = [w.reshape(-1, 1), lab[:, None]]
    if uv is not None:
        cols.append(np.round(uv.reshape(-1, 2) * 1e6).astype(np.int64))
    if C is not None:
        cols.append(np.round(C.reshape(-1, 3) * 1e4).astype(np.int64))
    _, first, inv = np.unique(np.concatenate(cols, 1), axis=0, return_index=True, return_inverse=True)
    return Net(P.reshape(-1, 3)[first], N[first], inv.reshape(-1, 3), None if uv is None else uv.reshape(-1, 2)[first], stuff, None if C is None else C.reshape(-1, 3)[first])


__all__ = ["Net", "Part", "Place", "ShapeError", "Soup", "area_of", "boxed", "cross2", "dot", "ease", "finish", "join", "one_net", "place", "quads", "turning", "unit", "welded"]
