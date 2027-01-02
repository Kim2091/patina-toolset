"""Flat plates on a body with slanted sides: hulls, turrets, machine housings, cladding.

Name the flat sides of the body once with Planes, and plates lie true on them, at any angle:

    B = Planes({"top": ((0, 0, 1), (0, 0, 1.3)), "front": ((0, -1, 0.35), (0, -1, 0.6)), "side": ((1, 0, 0.15), (0.8, 0, 0.5)),      # direction outwards, a place on that side
                "corner": ((1, -1, 0.2), (0.6, -0.8, 0.5)), "back": ((0, 1, 0), (0, 0.9, 0)), "low": ((0, 0, -1), (0, 0, 0))}, mirror=True)      # "side_r", "corner_r" come by themselves
    m.add("body", B.body(round=0.03), "cast")
    m.add("lid", clad(B, "top", holes=[circle(0.2)]))                                    # one side: cut corners, bolts, on spacers
    m.add("nose", folded(B, ["front", "corner", "corner_r"], ribs=(0.9,)))               # several sides in one piece, welded along the folds

B.on("side") is the place for what stands on a side, rib(B, 0.9) the frame behind ribs=. The sizes given are those of a vehicle: on a small thing set stand, thick, gap, corner, edge and bolt."""

from __future__ import annotations

import math

import numpy as np

from patina.shape import lines as L
from patina.shape.kit import bolt as _bolt
from patina.shape.net import Part, Place, ShapeError, Soup, cross, place, unit
from patina.shape.solids import block, plate, tube, turned

FAR = 1e3                                                # metres: a side that reaches this far has nothing that ends it


def _clipped(P, tags, n, d: float, tag=""):
    """A flat convex outline without what lies beyond a plane (or, in 2D, a line); tags name what made each side i -> i+1."""
    Q, G = [], []
    for i, a in enumerate(P):
        b = P[(i + 1) % len(P)]
        s, t = n @ a - d, n @ b - d
        if s <= 1e-9:
            Q.append(a)
            G.append(tag if t > 1e-9 and s >= -1e-9 else tags[i])
        if (s < -1e-9 and t > 1e-9) or (s > 1e-9 and t < -1e-9):
            Q.append(a + (b - a) * s / (s - t))
            G.append(tag if t > 0 else tags[i])
    keep = [i for i in range(len(Q)) if np.linalg.norm(Q[i] - Q[(i + 1) % len(Q)]) > 1e-6]
    return [Q[i] for i in keep], [G[i] for i in keep]


def _all(x, y, o=0.0):
    return [o + FAR * (a * x + b * y) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], ["far"] * 4


def _plane(n, p) -> tuple[np.ndarray, float]:
    n = unit(np.array(n, float))
    return n, float(n @ np.array(p, float))


class Planes:
    """A body between flat sides that have names: {name: (direction outwards, a place on that side)}. mirror: every side that looks left or right gets a partner "name_r" on the other side.
    ``body()`` is the solid, ``on("front")`` the place in the middle of a side for what stands on it, ``flat("front")`` the outline of a side there."""

    def __init__(self, sides: dict, mirror: bool = False):
        self.sides = {}
        for k, (n, p) in sides.items():
            n, d = _plane(n, p)
            self.sides[k] = (n, d)
            if mirror and abs(n[0]) > 1e-6:
                self.sides[k + "_r"] = (n * (-1, 1, 1), d)

    def side(self, k: str) -> tuple[np.ndarray, float]:
        """(direction outwards, distance from 0)."""
        if k not in self.sides:
            raise ShapeError(f"Planes: no side {k!r}; there are " + ", ".join(self.sides))
        return self.sides[k]

    def poly(self, k: str, out: float = 0.0) -> np.ndarray:
        """The corners of a side in space, counter-clockwise from outside; none when the others cut it away. out: all sides moved outwards by so much."""
        n, d = self.side(k)
        g = place((0, 0, 0), n)
        P, G = _all(g.x, g.y, n * (d + out))
        for j, (m, e) in self.sides.items():
            if j != k:
                P, G = _clipped(P, G, m, e + out)
        if "far" in G:
            raise ShapeError(f"Planes: nothing ends the side {k!r}; give a side more that cuts it")
        return np.array(P).reshape(-1, 3) if len(P) > 2 else np.zeros((0, 3))

    def body(self, out: float = 0.0, round: float = 0.015) -> Part:  # noqa: A002
        """The closed body, its edges rounded."""
        return block(sides=[(n, n * (d + out)) for n, d in self.sides.values()], round=round)

    def on(self, k: str, out: float = 0.0) -> Place:
        """The middle of a side, out metres above it; y goes up."""
        P = self.poly(k, out)
        if not len(P):
            raise ShapeError(f"Planes: the other sides cut {k!r} away altogether")
        n, d = self.side(k)
        c = (P.min(0) + P.max(0)) / 2                    # the middle of the box round a slanted side need not lie on it
        return place(c - n * (n @ c - d - out), n)

    def flat(self, k: str, out: float = 0.0) -> np.ndarray:
        """The outline of a side, as it is seen on ``on(k, out)``."""
        g = self.on(k, out)
        P = self.poly(k, out) - g.at
        return np.stack([P @ g.x, P @ g.y], 1)


def shrink(P, d) -> np.ndarray:
    """A convex outline with its sides moved in by d, or by one number for each side (from point i to i + 1). Other than with grown(), sides that become too short go, and nothing turns over; no points: nothing is left."""
    P = np.asarray(P, float)
    Q, G = _all(np.array([1.0, 0]), np.array([0, 1.0]))
    for a, b, e in zip(P, np.roll(P, -1, 0), np.broadcast_to(d, len(P))):
        t = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        n = np.array([t[1], -t[0]])
        Q, G = _clipped(Q, G, n, n @ a - e)
    return np.array(Q) if len(Q) > 2 else np.zeros((0, 2))


def cutcorners(P, c: float, only=None) -> np.ndarray:
    """An outline with its corners cut off, c metres from each, as a flame cutter leaves a plate. only: the numbers of the corners that are cut."""
    P, out = np.asarray(P, float), []
    for i, q in enumerate(P):
        a, b = P[i - 1] - q, P[(i + 1) % len(P)] - q
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        e = min(c, 0.46 * min(la, lb))
        if (only is not None and i not in only) or e < min(0.015, c / 4) or abs(a[0] * b[1] - a[1] * b[0]) / la / lb < 0.35:
            out.append(q)
        else:
            out += [q + a / la * e, q + b / lb * e]
    return np.array(out)


def _head(d: float, turn: float, stuff: str) -> Part:
    return _bolt(d, turn=turn)


def _fixed(d: float, turn: float, stuff: str, head, lift: float, r: float, n: int | None) -> Part:
    """A bolt on the low boss that is welded to its plate; 0 is the face of the plate."""
    h = min(0.012, 0.3 * d)
    boss = turned([(r, -h / 3), (r, h - h / 3), (r - h / 3, h), (0, h)], n=n).of(stuff)
    return (head or _head)(d, turn, stuff).move(z=lift) + boss.move(z=-h / 2)


def _mount(d: float, x: float, y: float, low: float, high: float, stuff: str, n: int) -> Part:
    return tube([(x, y, low), (x, y, high)], d, n=n).of(stuff)


def _lined(p: Part, back: str | None) -> Part:
    """The lower side of a plate, which nobody sees, in a stuff of its own: so it takes no room on the picture of the plate."""
    if back is None:
        return p
    out = Part()
    for n in p.nets:
        t = n.P[n.T]
        b = unit(cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))[:, 2] < -0.999
        for m, s in ((~b, n.stuff), (b, back)):
            if m.any():
                q = n.only(m)
                out += Part([type(q)(q.P, q.N, q.T, q.UV, s, q.C)])
    return out


def armour(P, thick: float = 0.05, stand: float = 0.0, bolt: float = 0.055, corner: float = 0.11, bolts="corners", stuff: str = "paint", edge: float = 0.012, holes=(), only=None, inset: float | None = None, head=None,
           mounts: str = "dark_steel", back: str | None = None) -> Part:
    """A flat plate from an outline, with cut corners, on spacers that reach ``stand`` metres down to what it protects, held by bolts. bolts: "corners" (the four outermost), places [(x, y), ...] or None; bolt: width of their heads,
    inset: how far they stand from the border; head: your own, a function (width, turn, stuff) -> part on z = 0. corner: how much is cut off, only: numbers of the corners. mounts: stuff of the spacers.
    back: a stuff for its hidden lower side, which then takes no room on the plate's picture. The sizes given are those of a vehicle."""
    p = plate(cutcorners(P, corner, only) if corner else P, thick, edge, holes=holes, back="round" if stand else "flat").of(stuff)
    p = _lined(p, back)
    if bolts is None or not len(bolts):
        return p
    if isinstance(bolts, str):
        if bolts != "corners":
            raise ShapeError(f'armour: bolts={bolts!r}; "corners", places [(x, y), ...] or None')
        W = shrink(P, inset or max(corner * 0.75, bolt * 1.7))
        if len(W) > 4:
            W = W[np.sort(np.argsort(-np.linalg.norm(W - W.mean(0), axis=1))[:4])]
    else:
        W = np.asarray(bolts, float)
    for i, (x, y) in enumerate(W):
        p += _fixed(bolt, 23 * i, stuff, head, -0.02 * bolt, bolt * 0.98, 14).move(x, y, thick)
        if stand > 0:
            p += _mount(bolt * 0.9, x, y, -stand - 0.08 * bolt, 0.07 * bolt, mounts, 10)
    return p


def clad(B: Planes, k: str, stand: float = 0.06, gap: float = 0.03, **more) -> Part:
    """An armour() plate on one side of a body, standing off by ``stand``; gap: how far it stays back from the edges. Nothing where the side is too small for a plate with bolts."""
    F = shrink(B.flat(k, stand), gap) if len(B.poly(k, stand)) else ()
    if len(F) < 3 or L.area2(F) < 1.3 * more.get("bolt", 0.055) ** 2:
        return Part()
    return armour(F, stand=stand, **more).on(B.on(k, stand))


def _left(B: Planes, k: str, out: float, trim) -> list:
    """What the trimming leaves of a side."""
    P = list(B.poly(k, out))
    for n, d in trim:
        P = _clipped(P, [""] * len(P), n, d)[0]
    return P


def folded(B: Planes, sides, stand: float = 0.05, thick: float = 0.05, gap: float = 0.02, corner: float = 0.1, edge: float = 0.011, stuff: str = "paint", ribs=(), axis: int = 2, bolt: float = 0.055, inset: float | None = None,
           weld: float | None = None, trim=(), skip=(), head=None, mounts: str = "dark_steel", back: str | None = None) -> Part:
    """Several sides of a body as ONE plate, folded or welded along their common edges, with a cut and broken edge all round. ribs: heights (along axis 0, 1 or 2) at which it is bolted to rib()s of the frame;
    skip: sides without bolts. weld: radius of the bead along the folds, 0 for none. trim: more planes [(direction, place), ...] that cut it. The rest is as in armour()."""
    trim = [_plane(n, p) for n, p in trim]
    sides = [k for k in dict.fromkeys(sides) if len(_left(B, k, stand, trim)) >= 3]            # a side that the trimming takes away altogether is no neighbour
    weld, inset = 0.3 * thick if weld is None else weld, inset or 2 * bolt
    lim = {j: (n, d + stand - gap) for j, (n, d) in B.sides.items() if j not in sides} | {f"trim{i}": x for i, x in enumerate(trim)}

    def poly(k, out, back_, cuts):
        n, d = B.sides[k]
        g = place((0, 0, 0), n)
        P, G = _all(g.x, g.y, n * (d + out))
        for j in sides:
            if j != k:
                P, G = _clipped(P, G, B.sides[j][0], B.sides[j][1] + out, j)
        for j, (m, e) in [*lim.items(), *((f"cut{i}", c) for i, c in enumerate(cuts))]:
            P, G = _clipped(P, G, m, e - back_(m, n), j)
        return P, G

    s, low, more, seen, count = Soup(), Soup(), Part(), set(), 0
    rims: dict = {}                                      # which sides end at which plane
    for k in sides:
        for g in poly(k, stand, lambda m, n: 0.0, [])[1]:
            if g in lim:
                rims.setdefault(tuple(np.round(lim[g][0], 9)), []).append(k)
    lean = [sum(float(np.array(m) @ B.sides[f][0]) for f in v) / len(v) for m, v in rims.items()]
    for k in sides:
        P, G = poly(k, stand, lambda m, n: 0.0, [])
        if len(P) < 3:
            continue
        n, cuts = B.sides[k][0], []
        for i in range(len(P)):                          # a corner between two free sides is cut off
            if corner and G[i] not in sides and G[i - 1] not in sides:
                a, b = P[i - 1] - P[i], P[(i + 1) % len(P)] - P[i]
                la, lb = np.linalg.norm(a), np.linalg.norm(b)
                if min(la, lb) > 1.6 * corner and np.linalg.norm(np.cross(a / la, b / lb)) > 0.35:
                    m = -unit(unit(a) + unit(b))
                    m = unit(m - (m @ n) * n)
                    cuts.append((m, float(m @ (P[i] + a / la * corner))))

        def round_(r, t, way):
            """The border runs round from the face to the rim, whatever the angle between them: t is how far the round has turned at this depth."""
            def back_(m, n):
                on = [float(m @ B.sides[f][0]) for f in rims.get(tuple(np.round(m, 9)), ())] or [0.0]      # sides that meet in a fold turn alike, or the fold gapes
                full = math.acos(max(-1.0, min(1.0, way * sum(on) / len(on))))
                return r * (1 - math.cos(full - t)) if t < full else 0.0
            return back_

        r1 = min(edge, thick * 0.3)
        r0 = r1 * 0.6
        under = [0, 45, 90] + ([120] if max(lean, default=0) > 0.2 else [])                 # leaning in: the rim makes a sharp corner with the back
        over = ([120] if min(lean, default=0) < -0.2 else []) + [90, 60, 30, 0]             # leaning out: with the front
        rows = [poly(k, stand + r0 * (1 - math.cos(math.radians(t))), round_(r0, math.radians(t), -1), cuts) for t in under]
        rows += [poly(k, stand + thick - r1 * (1 - math.cos(math.radians(t))), round_(r1, math.radians(t), 1), cuts) for t in over]
        top, G = rows[-1]
        for net, Q, f in ((low, rows[0][0], -1), (s, top, 1)):
            if len(Q) > 2:
                net.tris(np.array(Q), [(0, i, i + 1)[::f] for i in range(1, len(Q) - 1)])
        for (A, Ga), (C, Gc) in zip(rows, rows[1:]):     # walk round both outlines together: a side that only one of them has becomes a triangle
            first = next(g for g in Ga if g in Gc)
            i, j, i1, j1 = Ga.index(first), Gc.index(first), 0, 0
            while i1 < len(A) or j1 < len(C):
                u, v = (i + i1) % len(A), (j + j1) % len(C)
                a, b, c, d = A[u], A[(u + 1) % len(A)], C[(v + 1) % len(C)], C[v]
                if i1 < len(A) and j1 < len(C) and Ga[u] == Gc[v]:
                    Q, by, i1, j1 = [a, b, c, d], Ga[u], i1 + 1, j1 + 1
                elif i1 < len(A) and Ga[u] not in Gc:
                    Q, by, i1 = [a, b, d], Ga[u], i1 + 1
                else:
                    Q, by, j1 = [a, c, d], Gc[v], j1 + 1
                if by not in sides:
                    s.tris(Q, [(0, 1, 2), (0, 2, 3)][:len(Q) - 2])
        for i, g in enumerate(G):
            a, b = top[i], top[(i + 1) % len(top)]
            if weld and g in sides and (g, k) not in seen and np.linalg.norm(b - a) > 3.3 * weld:
                seen.add((k, g))
                into, t = -0.47 * weld * unit(n + B.sides[g][0]), 1.33 * weld * unit(b - a)                 # most of the bead lies in the fold; an end that meets no other bead stays inside the edge of the plate
                a, b = a if G[i - 1] in sides else a + t, b if G[(i + 1) % len(G)] in sides else b - t
                more += tube(np.array([a + into, b + into]), weld, n=10, ends="round").smooth(80).of(stuff)
        for r in ribs if k not in skip else ():
            Q = [a + (b - a) * (a[axis] - r) / (a[axis] - b[axis]) for a, b in zip(top, top[1:] + top[:1]) if (a[axis] - r) * (b[axis] - r) < 0]
            if len(Q) != 2 or (w := np.linalg.norm(Q[1] - Q[0])) < 1.45 * inset:
                continue
            t = (Q[1] - Q[0]) / w
            for q in [Q[0] + t * w / 2] if w < 3.8 * inset else [Q[0] + t * inset, Q[1] - t * inset]:
                more += (_fixed(bolt, 17 * count, stuff, head, -0.04 * bolt, bolt * 0.9, 28) + _mount(bolt * 0.85, 0, 0, -thick - stand - 0.08 * bolt, -thick + 0.07 * bolt, mounts, 8)).on(place(q, n))
                count += 1
    if not s.P:
        return Part()
    for q in (s, low):
        q.P, q.UV = [np.round(np.concatenate(q.P), 6)], [np.concatenate(q.UV)]
    return s.part(12).of(stuff) + low.part(12).of(back or stuff) + more


def rib(B: Planes, at: float, thick: float = 0.035, axis: int = 2, trim=(), hole=None, stuff: str = "dark_steel") -> Part:
    """The section of a body at this height along axis 0, 1 or 2, as a plate: a rib of the frame that carries folded() plates. trim: as there. hole: an outline cut out of its middle."""
    n, x, y = np.roll(np.eye(3), -axis, 0)
    P, G = _all(x, y, n * at)
    for m, d in [*B.sides.values(), *(_plane(*t) for t in trim)]:
        P, G = _clipped(P, G, m, d)
    if len(P) < 3 or "far" in G:
        raise ShapeError(f"rib: at {at:g} along axis {axis} " + ("nothing of the body is left" if len(P) < 3 else "nothing ends the body"))
    p = plate(np.array([[p @ x, p @ y] for p in P]), thick, min(0.004, thick / 8), back="round", holes=[hole] if hole is not None else ()).of(stuff)
    return p.put(np.r_[np.c_[x, y, n, n * (at - thick / 2)], [[0, 0, 0, 1]]])


__all__ = ["Planes", "armour", "clad", "cutcorners", "folded", "rib", "shrink"]
