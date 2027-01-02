"""Building blocks, taken over from the walker (examples/shapes/walker/lib.py, legs.py, details.py): bodies from planes, armour plates on mounts, cylinders, bearings, hoses. Metres."""
import hashlib
import json
from pathlib import Path

from patina.shape import *
from patina.shape.net import ShapeError, turning

X, Y, Z = np.eye(3)
_fuse, _carve = fuse, carve


MEMO = Path(__file__).with_name("fuse_radii.json")               # which radius worked: a failed try is not remembered by Patina and takes up to a minute each time


def _patient(tool, parts, round, what):
    """fuse() and carve() stop at some places where a rounding runs over an older one: then with a slightly other radius, at last with a sharp line."""
    from patina.shape.kept import name
    from patina.shape.lines import tolerance
    known = json.loads(MEMO.read_text()) if MEMO.exists() else {}
    key = hashlib.sha256(b"".join(name(p) for p in parts) + f"{what}{round}{tolerance()}".encode()).hexdigest()[:20]
    tries = (1.0, 0.8, 1.2, 0.5, 0.0)
    for k in tries[tries.index(known.get(key, 1.0)):]:
        try:
            out = tool(*parts, round=round * k if k and round else None)
            if k != known.get(key, 1.0):
                known[key] = k; MEMO.write_text(json.dumps(known, indent=0))
            return out
        except (IndexError, ValueError, ShapeError, MemoryError):
            if not round or k == 0.0:
                raise


def fuse(*parts, round=None):
    return _patient(_fuse, parts, round, "fuse")


def carve(*parts, round=None):
    return _patient(_carve, parts, round, "carve")


# ---------------------------------------------------------------- matrices
def T_(x=0.0, y=0.0, z=0.0):
    M = np.eye(4); M[:3, 3] = (x, y, z); return M


def R_(deg, axis="x"):
    M = np.eye(4); M[:3, :3] = turning(deg, axis); return M


def at(M, p):
    """The place p of the frame M, seen from outside."""
    return (M @ np.append(np.asarray(p, float), 1.0))[:3]


def way(M, v):
    return M[:3, :3] @ np.asarray(v, float)


# ---------------------------------------------------------------- bodies from planes
def flat_basis(n, up=(0, 0, 1)):
    p = place((0, 0, 0), n, up)
    return p.x, p.y, p.z


class Planes:
    """A body between planes: {name: (outward direction, a place on the plane)}. Every side is truly flat, so an armour plate lies flat on it."""

    def __init__(self, sides, mirror=False):
        self.sides = {}
        for k, (n, p) in sides.items():
            n = unit(np.array(n, float)); p = np.array(p, float)
            self.sides[k] = (n, float(n @ p))
            if mirror and abs(n[0]) > 1e-6:
                self.sides[k + "_r"] = (n * (-1, 1, 1), float(n @ p))

    def poly(self, k, out=0.0):
        """Corners of a side, counter-clockwise from outside. out: all planes moved outwards by so much."""
        n, d = self.sides[k]
        x, y, _ = flat_basis(n)
        o = n * (d + out)
        P = [o + 30 * (a * x + b * y) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for j, (m, e) in self.sides.items():
            if j == k:
                continue
            Q = []
            for a, b in zip(P, P[1:] + P[:1]):
                s, t = m @ a - e - out, m @ b - e - out
                if s <= 1e-9:
                    Q.append(a)
                if (s < -1e-9 and t > 1e-9) or (s > 1e-9 and t < -1e-9):
                    Q.append(a + (b - a) * s / (s - t))
            P = Q
            if len(P) < 3:
                return np.zeros((0, 3))
        P = np.array(P)
        keep = np.linalg.norm(P - np.roll(P, 1, 0), axis=1) > 1e-6
        return P[keep]

    def body(self, out=0.0, round=0.015):
        """The closed body."""
        from patina.shape import block
        return block(sides=[(n, n * (d + out)) for n, d in self.sides.values()], round=round)

    def on(self, k, out=0.0):
        """The board of a side: a Place in the middle of it, y up."""
        P = self.poly(k, out)
        n, d = self.sides[k]
        c = (P.min(0) + P.max(0)) / 2                            # the middle of the box round a slanted side need not lie on it
        return place(c - n * (n @ c - d - out), n)

    def flat(self, k, out=0.0):
        """The corners of a side on its board."""
        g = self.on(k, out)
        P = self.poly(k, out) - g.at
        return np.stack([P @ g.x, P @ g.y], 1)


def shrink(P, d):
    """A convex outline with its sides moved in by d (one number, or one for each side i -> i+1). Small sides that vanish go."""
    P = np.asarray(P, float)
    d = np.full(len(P), d) if np.isscalar(d) else np.asarray(d, float)
    big = [np.array(q) for q in ((-50., -50.), (50., -50.), (50., 50.), (-50., 50.))]
    for a, b, e in zip(P, np.roll(P, -1, 0), d):
        t = (b - a) / max(np.linalg.norm(b - a), 1e-9); n = np.array([t[1], -t[0]])
        h = n @ a - e
        Q = []
        for u, v in zip(big, big[1:] + big[:1]):
            s, w = n @ u - h, n @ v - h
            if s <= 1e-9: Q.append(u)
            if (s < -1e-9 and w > 1e-9) or (s > 1e-9 and w < -1e-9): Q.append(u + (v - u) * s / (s - w))
        big = Q
        if len(big) < 3: return np.zeros((0, 2))
    P = np.array(big)
    return P[np.linalg.norm(P - np.roll(P, 1, 0), axis=1) > 1e-5]


def cutcorners(P, c, only=None):
    """Corners cut off at the distance c, as a flame cutter leaves them. only: numbers of the corners."""
    P, out, c0 = np.asarray(P, float), [], c
    n = len(P)
    for i, q in enumerate(P):
        a, b = P[i - 1] - q, P[(i + 1) % n] - q
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        c = min(c0, 0.46 * min(la, lb))
        if (only is not None and i not in only) or c < 0.015 or abs(a[0] * b[1] - a[1] * b[0]) / la / lb < 0.35:
            out.append(q); continue
        out += [q + a / la * c, q + b / lb * c]
    return np.array(out)


# ---------------------------------------------------------------- fasteners: light, there are hundreds
def hexbolt(d, high=None, washer=True, turn=0.0, paint=None):
    """A light bolt head, d over its flats, closed below and 4 mm deep in what it holds. paint: the stuff of the plate; it was painted over together with it, and loses that paint at its corners first."""
    h, r = high or 0.62 * d, d * 0.577; z0 = 0.13 * d if washer else 0.0
    p = turned([(0, z0 - 0.004), (r, z0 - 0.004), (r, z0 + h * 0.80), (r * 0.84, z0 + h), (0, z0 + h)], round=0, n=6).turn(turn)
    if washer:
        p += turned([(0, -0.004), (0.98 * d, -0.004), (0.98 * d, z0), (0, z0)], round=0, n=14)
    return p.of(f"bolt_{paint}" if paint and paint.startswith("paint_") else "bolts")


def disc(r, h, chamfer=0.008, n=None):
    """A round plate or boss that stands on something: no lower side."""
    return turned([(0, -0.004), (r, -0.004), (r, h - chamfer), (r - chamfer, h), (0, h)], round=0, n=n)


def ringof(r0, r1, h, chamfer=0.008, n=None):
    return turned([(r1, -0.004), (r1, h - chamfer), (r1 - chamfer, h), (r0 + chamfer, h), (r0, h - chamfer), (r0, -0.004)], closed=True, round=0, n=n)


def bolts_round(r, n, d, z=0.0, washer=False):
    return join([hexbolt(d, washer=washer, turn=31 * i).move(x=r).turn(360 * i / n + 11).move(z=z) for i in range(n)])


# ---------------------------------------------------------------- armour
def backs(p, down):
    """The faces that look this way are of the stuff `inside`: the back of a plate, which nobody sees, takes no room on its texture."""
    out = Part()
    for n in p.nets:
        t = n.P[n.T]; f = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); f = f / np.maximum(np.linalg.norm(f, axis=1, keepdims=True), 1e-15)
        b = f @ unit(np.array(down, float)) > 0.999
        for m, s in ((~b, n.stuff), (b, "inside")):
            if m.any():
                q = n.only(m); out += Part([type(q)(q.P, q.N, q.T, q.UV, s, q.C)])
    return out


def armour(P, thick=0.05, stand=0.0, bolt=0.055, corner=0.11, bolts="corners", stuff="paint_a", edge=0.012, holes=(), only=None, bare=False, inset=None):
    """A flat plate from an outline (drawn on its board), corners cut, on mounts: spacers reach down ``stand`` metres to the frame, bolts stand in the plate."""
    Q = cutcorners(P, corner, only) if corner else np.asarray(P, float)
    p = backs(plate(Q, thick, edge, holes=holes, back="round" if stand else "flat"), (0, 0, -1)).of(stuff)
    if bare or not bolts:
        return p
    if isinstance(bolts, str):
        W = shrink(P, inset or max(corner * 0.75, bolt * 1.7))
        if len(W) > 4:                                           # the four farthest corners are enough
            o = W.mean(0); W = W[np.sort(np.argsort(-np.linalg.norm(W - o, axis=1))[:4])]
    else:
        W = np.asarray(bolts, float)
    for i, (x, y) in enumerate(W):
        p += hexbolt(bolt, washer=False, turn=23 * i, paint=stuff).move(x, y, thick - 0.001)
        p += disc(bolt * 0.98, 0.012, 0.004, n=14).of(stuff).move(x, y, thick - 0.002).move(z=-0.004)
        if stand > 0:
            p += tube([(x, y, -stand - 0.0045), (x, y, 0.004)], bolt * 0.9, n=10).of("frame")
    return p


def clad(B, k, stand=0.06, gap=0.03, **more):
    """The armour of one side of a body from planes, standing off by ``stand``; gap: how far its border stays back."""
    F = B.flat(k, stand) if len(B.poly(k, stand)) else np.zeros((0, 2))
    F = shrink(F, gap) if len(F) else F
    if len(F) < 3 or area2(F) < 0.004:                           # the side is too small for a plate of its own
        return Part()
    return armour(F, stand=stand, **more).on(B.on(k, stand))


def clipped(P, tags, n, d, tag):
    """A flat polygon in space without what lies beyond a plane; tags name the plane that made each side i -> i+1."""
    Q, G = [], []
    m = len(P)
    for i in range(m):
        a, b = P[i], P[(i + 1) % m]
        s, t = n @ a - d, n @ b - d
        if s <= 1e-9:
            Q.append(a); G.append(tags[i])
            if t > 1e-9:
                if s < -1e-9:
                    Q.append(a + (b - a) * s / (s - t)); G.append(tag)
                else:
                    G[-1] = tag
        elif t < -1e-9:
            Q.append(a + (b - a) * s / (s - t)); G.append(tags[i])
    keep = [i for i in range(len(Q)) if np.linalg.norm(Q[i] - Q[(i + 1) % len(Q)]) > 1e-6]
    return [Q[i] for i in keep], [G[i] for i in keep]


def _left(B, k, out, trim):
    P = list(B.poly(k, out)); G = [""] * len(P)
    for n, p in trim:
        n = unit(np.array(n, float))
        if len(P) >= 3:
            P, G = clipped(P, G, n, float(n @ np.array(p, float)), "t")
    return P


def folded(B, faces, stand=0.05, thick=0.05, gap=0.02, corner=0.1, edge=0.011, stuff="paint_a", ribs=(), axis=2, bolt=0.055, welds=True, trim=(), skip=()):
    """Several sides of a body from planes as ONE plate, folded or welded along their common edges, with a cut and broken edge all round. ribs: heights (along ``axis``) at which it is bolted to
    ribs of the frame, see rib(). trim: more planes (direction, place) that cut it, in the frame of the body. skip: sides without bolts."""
    faces = [k for k in faces if len(_left(B, k, stand, trim)) >= 3]            # a side that the trimming takes away altogether is no neighbour
    group = set(faces)
    lim = {j: (n, d + stand - gap) for j, (n, d) in B.sides.items() if j not in group}
    for i, (n, p) in enumerate(trim):
        n = unit(np.array(n, float)); lim[f"trim{i}"] = (n, float(n @ np.array(p, float)))

    def poly(k, out, back, cuts):
        n, d = B.sides[k]
        x, y, _ = flat_basis(n)
        o = n * (d + out)
        P, G = [o + 30 * (a * x + b * y) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], ["far"] * 4
        for j in [j for j in dict.fromkeys(faces) if j != k]:          # not through the set: its order changes from run to run, and nothing that is kept would fit again
            m, e = B.sides[j]
            P, G = clipped(P, G, m, e + out, j)
        for j, (m, e) in lim.items():
            P, G = clipped(P, G, m, e - back(m, n), j)
        for i, (m, e) in enumerate(cuts):
            P, G = clipped(P, G, m, e - back(m, n), f"cut{i}")
        return P, G

    s, low, beads, mounts, seen = Soup(), Soup(), Part(), Part(), set()
    fan_ = lambda P, up: (s if up else low).tris(np.array(P), [(0, i, i + 1) if up else (0, i + 1, i) for i in range(1, len(P) - 1)]) if len(P) > 2 else None  # noqa: E731
    rims: dict = {}                                              # which faces end at which plane
    for k in faces:
        for g in poly(k, stand, lambda m, n: 0.0, [])[1]:
            if g in lim:
                rims.setdefault(tuple(np.round(lim[g][0], 9)), []).append(k)
    lean = [sum(float(np.array(m) @ B.sides[f][0]) for f in v) / len(v) for m, v in rims.items()]
    for k in faces:
        P, G = poly(k, stand, lambda m, n: 0.0, [])
        if len(P) < 3:
            continue
        n = B.sides[k][0]
        cuts = []
        for i in range(len(P)):                                  # a corner between two free sides is cut off
            if corner and G[i] not in group and G[i - 1] not in group:
                a, b = P[i - 1] - P[i], P[(i + 1) % len(P)] - P[i]
                la, lb = np.linalg.norm(a), np.linalg.norm(b)
                if min(la, lb) > 1.6 * corner and np.linalg.norm(np.cross(a / la, b / lb)) > 0.35:
                    m = -unit(unit(a) + unit(b)); m = unit(m - (m @ n) * n)
                    cuts.append((m, float(m @ (P[i] + a / la * corner))))
        # the border runs round from the face to the rim, whatever the angle between them: t is how far the round has turned at this depth
        def turned_(r, t, way_):
            def back(m, n):
                on = [float(m @ B.sides[f][0]) for f in rims.get(tuple(np.round(m, 9)), ())] or [0.0]      # faces that meet in a fold turn alike, or the fold gapes
                full = math.acos(max(-1.0, min(1.0, way_ * sum(on) / len(on))))
                return r * (1 - math.cos(full - t)) if t < full else 0.0
            return back
        r1 = min(edge, thick * 0.3); e0 = r1 * 0.6
        low_ = [0, 45, 90] + ([120] if max(lean, default=0) > 0.2 else [])          # leaning in: the rim makes a sharp corner with the back
        top_ = ([120] if min(lean, default=0) < -0.2 else []) + [90, 60, 30, 0]     # leaning out: with the front
        rows = [poly(k, stand + e0 * (1 - math.cos(math.radians(t))), turned_(e0, math.radians(t), -1), cuts) for t in low_]
        rows += [poly(k, stand + thick - r1 * (1 - math.cos(math.radians(t))), turned_(r1, math.radians(t), 1), cuts) for t in top_]
        lo, (top, G2) = rows[0][0], rows[-1]
        fan_(lo, False); fan_(top, True)
        for (A, Ga), (C, Gc) in zip(rows, rows[1:]):
            same = [g for g in Ga if g in Gc]                    # walk round both outlines together: a side that only one of them has becomes a triangle
            i, j, i1, j1 = Ga.index(same[0]), Gc.index(same[0]), 0, 0
            while i1 < len(A) or j1 < len(C):
                u, v = (i + i1) % len(A), (j + j1) % len(C)
                a, b, c, d = A[u], A[(u + 1) % len(A)], C[(v + 1) % len(C)], C[v]
                if i1 < len(A) and j1 < len(C) and Ga[u] == Gc[v]:
                    if Ga[u] not in group:
                        s.tris([a, b, c, d], [(0, 1, 2), (0, 2, 3)])
                    i1 += 1; j1 += 1
                elif i1 < len(A) and Ga[u] not in Gc:
                    if Ga[u] not in group:
                        s.tris([a, b, d], [(0, 1, 2)])
                    i1 += 1
                else:
                    if Gc[v] not in group:
                        s.tris([a, c, d], [(0, 1, 2)])
                    j1 += 1
        for i, g in enumerate(G2):
            if welds and g in group and (g, k) not in seen:
                seen.add((k, g))
                a, b = top[i], top[(i + 1) % len(top)]
                if np.linalg.norm(b - a) > 0.05:
                    into = -0.007 * unit(n + B.sides[g][0])          # most of the bead lies in the fold; it has the paint of its plate, and its round ends meet those of the others
                    t = 0.02 * unit(b - a)                           # an end that meets no other seam stays inside the edge of the plate
                    a, b = a if G2[i - 1] in group else a + t, b if G2[(i + 1) % len(G2)] in group else b - t
                    beads += tube(np.array([a + into, b + into]), 0.015, n=10, ends="round").smooth(80).of(stuff)
        for r in ribs:
            if k in skip:
                break
            Q = []
            for a, b in zip(top, top[1:] + top[:1]):
                u, v = a[axis] - r, b[axis] - r
                if u * v < 0:
                    Q.append(a + (b - a) * u / (u - v))
            if len(Q) != 2 or (w := np.linalg.norm(Q[1] - Q[0])) < 0.16:
                continue
            t = (Q[1] - Q[0]) / w
            for q in ([Q[0] + t * w / 2] if w < 0.42 else [Q[0] + t * 0.11, Q[1] - t * 0.11]):
                g = place(q, n)
                mounts += (hexbolt(bolt, washer=False, turn=17 * len(mounts.nets), paint=stuff).move(z=-0.002) + turned([(bolt * 0.9, -0.004), (bolt * 0.9, 0.006), (0, 0.006)], n=28).of(stuff)).on(g)
                mounts += tube([(0, 0, -thick - stand - 0.004), (0, 0, -thick + 0.004)], bolt * 0.85, n=8).of("frame").on(g)
    for q in (s, low):
        q.P, q.UV = [np.round(np.concatenate(q.P), 6)], [np.concatenate(q.UV)]
    return s.part(12).of(stuff) + low.part(12).of("inside") + beads + mounts


def rib(B, at_, thick=0.035, stand=0.05, axis=2, trim=(), hole=None):
    """The rib of the frame that carries armour at this height: the section of the body, with a border that the plates lie on."""
    n = np.eye(3)[axis]
    o = np.zeros(3); o[axis] = at_
    x, y = np.eye(3)[(axis + 1) % 3], np.eye(3)[(axis + 2) % 3]
    P, G = [o + 30 * (a * x + b * y) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], ["far"] * 4
    for j, (m, e) in B.sides.items():
        P, G = clipped(P, G, m, e, j)
    for m, p in trim:
        m = unit(np.array(m, float)); P, G = clipped(P, G, m, float(m @ np.array(p, float)), "t")
    Q = np.array([[p @ x, p @ y] for p in P])
    p = plate(Q, thick, 0.004, back="round", holes=[hole] if hole is not None else ()).of("frame")
    M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2] = x, y, n; M[axis, 3] = at_ - thick / 2
    return p.put(M)


def weld(line, r=0.011, closed=False):
    return tube(np.asarray(line, float), r, n=6, closed=closed, ends="flat").smooth(80).of("welds")


# ---------------------------------------------------------------- bearings, pins, cylinders. Axis z, middle at 0
def pin(long, r, stuff="steel"):
    """A pin through a bracket: chamfered ends, a keeper plate with its bolt at one end."""
    e = min(0.006, r * 0.2)
    p = turned([(0, -long / 2), (r - e, -long / 2), (r, -long / 2 + e), (r, long / 2 - e), (r - e, long / 2), (0, long / 2)]).of(stuff)
    k = plate(rect(r * 1.3, r * 0.7, r * 0.1), 0.012, 0.003).of("frame") + hexbolt(r * 0.42, washer=False).move(r * 0.3, 0, 0.011)      # it stays on the end of the pin
    return p + k.move(z=long / 2 - 0.002)


def bearing_cap(r, high=0.07, n=10, stuff="cast"):
    """The outer end of a bearing: housing ring, cover with its ring of bolts, a sunk middle with the grease nipple. It stands on z = 0."""
    body = turned([(r, -0.02), (r, high * 0.55), (r * 0.955, high * 0.72), (r * 0.80, high * 0.72), (r * 0.78, high), (r * 0.46, high), (r * 0.42, high * 0.45), (0, high * 0.45)],
                  round=[0, 0.008, 0.008, 0.004, 0.008, 0.008, 0.004, 0]).of(stuff)
    nip = turned([(0.016, 0), (0.016, 0.018), (0.008, 0.022), (0.010, 0.040), (0, 0.046)], n=8).of("brass")
    return body + bolts_round(r * 0.62, n, min(r * 0.17, 0.062), high - 0.001) + nip.move(r * 0.16, 0, high * 0.45 - 0.002)


def eye(r, w, bore):
    """A cylinder eye round z, with its spherical bush."""
    e = turned([(bore, -w / 2), (r - 0.012, -w / 2), (r, -w / 2 + 0.012), (r, w / 2 - 0.012), (r - 0.012, w / 2), (bore, w / 2), (bore, -w / 2)])
    return e


def cylinder(*a, **k):
    """cylinder_pair in one piece, and its ports."""
    barrel, rod, ends, side = cylinder_pair(*a, **k)
    return barrel + rod, ends, side


def frame_of(at_, out, up):
    f = place(at_, out, up); M = np.eye(4); M[:3, :3] = np.stack([f.x, f.y, f.z], 1); M[:3, 3] = at_
    return M


def cylinder_frames(A, B, pinA):
    """Where barrel and rod are, whatever the length: the frame of either eye, z along the rod."""
    A, B = np.asarray(A, float), np.asarray(B, float); d = unit(B - A)
    return frame_of(A, d, pinA), frame_of(B, d, pinA)


def cylinder_pair(A, B, pinA, pinB, bore, closed, stroke, eyeA=None, pins=(0.0, 0.0), ports=1, turn=0.0, stuff="cyl_paint"):
    """A hydraulic cylinder from eye to eye: the barrel with its eye, and the rod with its own, as two rigid pieces that slide in each other.
    bore: inside radius; closed: from eye to eye when it is run in; pins: length of the pins (0: none, the bracket has its own)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    L = np.linalg.norm(B - A); d = (B - A) / L
    out = bore * 1.24                                            # outside of the barrel
    rod, er = bore * 0.70, bore * 1.18
    gland = closed - er - 0.07                                   # the face where the rod comes out
    if not closed - 1e-6 <= L <= closed + stroke + 1e-6:
        raise ValueError(f"cylinder {bore}: {L:.3f} m is outside {closed:.3f} .. {closed + stroke:.3f}")
    p = place(A, d, pinA)
    b = turned([(0, er * 0.72), (out * 0.86, er * 0.72), (out * 0.98, er * 0.98), (out, er * 1.1), (out, gland - 0.13), (out * 1.13, gland - 0.125), (out * 1.13, gland - 0.02),
                (out * 1.06, gland - 0.008), (rod * 1.32, gland - 0.008), (rod * 1.30, gland), (rod * 1.02, gland), (rod * 1.02, gland - 0.02), (0, gland - 0.02)],
               round=[0, 0.006, 0.01, 0.01, 0, 0.004, 0.004, 0, 0, 0.004, 0, 0, 0]).of(stuff)
    b += turned([(out * 0.96, er * 1.45), (out * 1.055, er * 1.45), (out * 1.055, er * 1.45 + 0.05), (out * 0.96, er * 1.45 + 0.05), (out * 0.96, er * 1.45)], round=[0, 0.004, 0.004, 0, 0]).of("cast")
    b += bolts_round(out * 0.92, 8, out * 0.20, gland - 0.009)
    foot_ = L - (closed + stroke) + gland - 0.04                 # so long that it still sits in the gland when it is run out
    if closed - (closed + stroke) + gland - 0.04 < er * 0.80:
        raise ValueError(f"cylinder {bore}: the rod is longer than the barrel; stroke {stroke:.3f}, gland {gland:.3f}")
    r = tube([(0, 0, foot_), (0, 0, L - er * 0.7)], rod).of("rod")
    r += turned([(rod * 0.9, L - er * 1.35), (rod * 1.1, L - er * 1.35), (rod * 1.25, L - er * 1.3), (rod * 1.32, L - er * 1.1), (rod * 1.32, L - er * 0.6), (rod * 0.9, L - er * 0.6), (rod * 0.9, L - er * 1.35)]).of("cast")
    # ports with their hose fittings, on one side of the barrel
    q = place((0, 0, 0), (0, 0, 1), (1, 0, 0))
    for z, r_ in ((er * 1.45 + 0.025, out * 1.055), (gland - 0.075, out * 1.13)):
        s = box(0.085, 0.075, 0.05, 0.006).of("cast") + plate(ngon(6, 0.030), 0.028, 0.003).move(z=0.049).of("steel")
        b += s.turn(90, "y").move(r_ - 0.004, 0, z).turn(turn)
    ew = bore * 1.9
    pair = [b.on(p) + (eye(er, ew, bore * 0.57).of("cast")).on(place(A, pinA)), r.on(p) + (eye(er * 0.98, ew, bore * 0.57).of("cast")).on(place(B, pinB))]
    for i, (c, a, k) in enumerate(((A, pinA, pins[0]), (B, pinB, pins[1]))):
        if k:
            pair[i] += pin(k, bore * 0.55).on(place(c, a))
    f = place(A, d, pinA)
    side = math.cos(math.radians(turn)) * f.x + math.sin(math.radians(turn)) * f.y
    ends = [A + d * z + side * (out + 0.07) for z in (er * 1.45 + 0.025, gland - 0.075)]
    return *pair, ends, side


def lug(r, w, reach, wide=None):
    """An ear for a pin: its hole lies along x at the origin, it grows out of something that lies ``reach`` below."""
    wide = wide or 2.6 * r
    a = np.radians(np.linspace(0, 180, 9))
    P = np.concatenate([np.stack([r * np.cos(a), r * np.sin(a)], 1), [(-wide / 2, -reach), (wide / 2, -reach)]])
    return plate(P, w, 0.008, back="round").turn(90, "x").turn(90, "z").move(x=-w / 2)


def clevis(r, gap, w, reach, wide=None):
    """Two ears with room for an eye between them."""
    return lug(r, w, reach, wide).move(x=(gap + w) / 2).both("x")


def slot_for(c, x, pin_, bore, dirs=None, play=0.0):
    """Cuts the room of a cylinder's eye out of a bracket (pin along x at (y, z) = pin_). dirs: the outermost directions (degrees in y, z) in which the cylinder leaves; with ``barrel`` room when
    it is the barrel's end: the bracket is opened wider where the barrel begins."""
    y, z = pin_
    w, er = bore * 1.9 + 0.022 + play, bore * 1.18 + 0.03
    a0, a1 = dirs[:2]
    t = np.radians(np.linspace(a1 + 90, a0 + 270, 9))            # round behind the pin, then along both outermost directions
    P = [(y + er * np.cos(u), z + er * np.sin(u)) for u in t]
    for a, side in ((a0, -1), (a1, 1)):
        d = np.radians(a); P.append((y + 1.0 * np.cos(d) - side * er * np.sin(d), z + 1.0 * np.sin(d) + side * er * np.cos(d)))
    c = carve(c, _slab(P, x - w / 2, x + w / 2), round=0.005)
    if len(dirs) > 2:
        w, r = bore * 2.62 + 0.024, bore * 1.45
        e = bore * 1.18 * 1.02
        P = []
        for a, side in ((a0, -1), (a1, 1)):
            d = np.radians(a); q = lambda f: (y + f * np.cos(d) - side * r * np.sin(d), z + f * np.sin(d) + side * r * np.cos(d))  # noqa: E731,B023
            P += [q(e), q(1.0)] if side < 0 else [q(1.0), q(e)]
        from scipy.spatial import ConvexHull
        P = np.array(P); P = P[ConvexHull(P).vertices]
        c = carve(c, _slab(P, x - w / 2, x + w / 2), round=0.005)
    return c


def _slab(P, x0, x1):
    P = np.asarray(P, float)
    P = P if area2(P) > 0 else P[::-1]
    return plate(P, x1 - x0).turn(90, "x").turn(90, "z").move(x=x0)


def perforated(r, thick, z0, z1, cols, rows, w, h):
    """A sheet bent round z with rows of slots: w wide, h high. Drawn cell by cell, so that every triangle is where a slot needs it."""
    a, b = 2 * math.pi / cols, (z1 - z0) / rows
    W = a * r
    c = min(w, h) * 0.3
    H = outline([(-w / 2, -h / 2 + c), (-w / 2 + c, -h / 2), (w / 2 - c, -h / 2), (w / 2, -h / 2 + c), (w / 2, h / 2 - c), (w / 2 - c, h / 2), (-w / 2 + c, h / 2), (-w / 2, h / 2 - c)])
    R = np.array([(-W / 2, -b / 2), (0, -b / 2), (W / 2, -b / 2), (W / 2, b / 2), (0, b / 2), (-W / 2, b / 2)])
    V, F = fill(R, [H]); H1 = grown(H, 0.0035); V1, F1 = fill(R, [H1])
    f = lambda q, k, i, j: np.stack([k * np.sin(q[:, 0] / r + i * a), -k * np.cos(q[:, 0] / r + i * a), q[:, 1] + z0 + (j + 0.5) * b], 1)  # noqa: E731
    s = Soup()
    for i in range(cols):
        for j in range(rows):
            s.tris(f(V1, r + thick, i, j), F1); s.tris(f(V, r, i, j), F[:, ::-1])
            s.grid(np.stack([f(np.r_[H1, H1[:1]], r + thick, i, j), f(np.r_[H, H[:1]], r + thick - 0.0035, i, j), f(np.r_[H, H[:1]], r, i, j)], 1), flip=area2(H) < 0)
    q = np.stack([R[[0, 1, 2]][:, 0], np.zeros(3)], 1)
    for i in range(cols):
        for z, fl in ((z0, False), (z1, True)):
            m = lambda k: np.stack([k * np.sin(q[:, 0] / r + i * a), -k * np.cos(q[:, 0] / r + i * a), np.full(3, z)], 1)  # noqa: E731,B023
            s.grid(np.stack([m(r), m(r + thick)], 1), flip=fl)
    return s.part(35)


# ---------------------------------------------------------------- hoses
def bend_(points, straight):
    """A soft line through these places that leaves both ends straight for so many metres (a hose cannot bend inside of its sleeve)."""
    P = [np.asarray(p, float) for p in points]
    d0, d1 = unit(P[1] - P[0]), unit(P[-2] - P[-1])
    s = min(straight, 0.3 * np.linalg.norm(P[-1] - P[0])) if len(P) < 4 else straight
    if len(P) >= 4:
        mid = P[2:-2]
        K = [P[0] + d0 * max(s, np.linalg.norm(P[1] - P[0])), *mid, P[-1] + d1 * max(s, np.linalg.norm(P[-2] - P[-1]))]
    else:
        K = [P[0] + d0 * s, *P[1:-1], P[-1] + d1 * s]
    K = np.array(K)
    l = np.linalg.norm(np.diff(K, axis=0), axis=1)
    D = [d0] + [unit(K[i + 1] - K[i - 1]) for i in range(1, len(K) - 1)] + [-d1]
    Q = [P[0]]
    for i in range(len(K) - 1):
        t = np.linspace(0, 1, max(4, int(l[i] / 0.03)), endpoint=False)[:, None]
        Q += list((2 * t ** 3 - 3 * t ** 2 + 1) * K[i] + (t ** 3 - 2 * t ** 2 + t) * D[i] * l[i] + (3 * t ** 2 - 2 * t ** 3) * K[i + 1] + (t ** 3 - t ** 2) * D[i + 1] * l[i])
    return np.array(Q + [K[-1], P[-1]])


def hose(points, r=0.026, ends=True, n=None, smooth=True, stuff="hose"):
    """A pressure hose through these places, a steel sleeve and a nut at both ends. smooth=False: along exactly this line."""
    Q = bend_(points, 0.05 + 2.4 * r) if smooth else np.asarray(points, float)
    Q = simple_line(Q, 0.0025) if smooth else Q; A0, A1 = Q[0], Q[-1]
    if ends:                                                     # the hose begins inside of the sleeve, close to its mouth
        l = 0.04 + 2.4 * r - 0.02
        for _ in (0, 1):
            d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]; i = int(np.searchsorted(d, l)); t = (l - d[i - 1]) / (d[i] - d[i - 1])
            Q = np.concatenate([[Q[i - 1] + (Q[i] - Q[i - 1]) * t], Q[i:]])[::-1]
    p = tube(Q, r, n=8, ends="open").smooth(60).of(stuff)
    if ends:
        l = 0.04 + 2.4 * r
        for a, b in ((A0, Q[0]), (A1, Q[-1])):
            p += turned([(0, -0.002), (r * 1.55, -0.002), (r * 1.55, 0.03), (r * 1.28, 0.034), (r * 1.28, l - 0.005), (r * 1.04, l), (r * 1.04, l - 0.025), (0, l - 0.025)], n=10).of("steel").on(place(a, unit(b - a)))
    return p


def simple_line(Q, tol):
    """Fewer places on a line, within tol."""
    Q = np.asarray(Q, float)
    keep = [0]
    i = 0
    while i < len(Q) - 1:
        j = len(Q) - 1
        while j > i + 1:
            a, b = Q[i], Q[j]; t = unit(b - a)
            w = Q[i:j + 1] - a
            if np.linalg.norm(w - np.outer(w @ t, t), axis=1).max() <= tol:
                break
            j -= 1
        keep.append(j); i = j
    return Q[keep]


def xtube(r, x0, x1, y=0.0, z=0.0, chamfer=0.012, n=None):
    """A solid round bar along x."""
    a, b = min(x0, x1), max(x0, x1)
    return turned([(0, a), (r - chamfer, a), (r, a + chamfer), (r, b - chamfer), (r - chamfer, b), (0, b)], n=n).turn(90, "y").move(0, y, z)

def ytube(r, y0, y1, x=0.0, z=0.0, chamfer=0.012, n=None):
    a, b = min(y0, y1), max(y0, y1)
    return turned([(0, -b), (r - chamfer, -b), (r, -b + chamfer), (r, -a - chamfer), (r - chamfer, -a), (0, -a)], n=n).turn(90, "x").move(x, 0, z)

def slab_x(P, x0, x1, round=0.012):
    """An outline drawn in (y, z), as thick as from x0 to x1."""
    return plate(np.asarray(P, float), x1 - x0, round, back="round").turn(90, "x").turn(90, "z").move(x=x0)

def slab_y(P, y0, y1, round=0.012):
    """An outline drawn in (x, z), as thick as from y0 to y1."""
    return plate(np.asarray(P, float), y1 - y0, round, back="round").turn(90, "x").move(y=y1)

def hullof(circles, n=10):
    """The outline round some circles (x, y, r): a plate with round ends."""
    from scipy.spatial import ConvexHull
    P = np.concatenate([np.asarray(c[:2]) + c[2] * np.stack([np.cos(t), np.sin(t)], 1) for c in circles for t in [np.linspace(0, 2 * np.pi, 4 * n, False)]])
    return P[ConvexHull(P).vertices]

def clip2(P, n, d):
    """The part of a flat convex outline where n . p <= d."""
    P = np.asarray(P, float); n = np.asarray(n, float)
    Q = []
    for a, b in zip(P, np.roll(P, -1, 0)):
        s, t = n @ a - d, n @ b - d
        if s <= 0: Q.append(a)
        if s * t < 0: Q.append(a + (b - a) * s / (s - t))
    return np.array(Q)

def hole_tool(P, g, deep, stuff="dark", proud=0.25):
    return plate(P, deep + proud).move(z=-deep).of(stuff).on(g)

def bar(points, r, stuff="rungs", n=14, bend=0.03):
    return tube(points, r, bend=bend, n=n).smooth(80).of(stuff)

def grip(w=0.22, high=0.07, r=0.011):
    return bar([(-w / 2, 0, -0.005), (-w / 2, 0, high), (w / 2, 0, high), (w / 2, 0, -0.005)], r, n=12) + join([disc(r * 2.2, 0.008, 0.002, n=20).move(s * w / 2).of("frame") for s in (-1, 1)])

def hinge_(w, r, stuff="cast", sides=(1, -1)):
    """Three knuckles on a pin along x with their two leaves."""
    k = join([xtube(r, a * w, b * w, chamfer=0.002, n=8) for a, b in ((-0.5, -0.19), (-0.17, 0.17), (0.19, 0.5))]).of(stuff) + xtube(r * 0.55, -0.53 * w, 0.53 * w, chamfer=0.002, n=8).of("steel")
    leaf = plate(rect(w, r * 3.4), r * 0.55, 0.003).of(stuff)
    k = k.move(z=r * 0.7) + join([leaf.move(y=s * r * 2.2, z=-0.002) for s in sides])
    return k + join([hexbolt(r * 0.95, washer=False, turn=20 * i).move(x * w, s * r * 2.7, r * 0.52) for i, (x, s) in enumerate(((-0.33, 1), (0.33, 1), (-0.33, -1), (0.33, -1))) if s in sides])

def latch(l=0.20):
    """A swing latch: base with a bolt, lever, and the hook under which it is pulled. Along y."""
    p = plate(rect(l * 0.42, l * 0.5, 0.008), 0.014, 0.003).of("cast") + hexbolt(l * 0.16, washer=False).move(z=0.030)
    p += plate(outline([(-0.035, -0.03), (0.035, -0.03), (0.022, l), (-0.022, l)], 0.008), 0.018, 0.004).move(z=0.012).of("steel_worn")
    return p + box(l * 0.40, l * 0.18, 0.035, 0.004).move(0, l * 0.86, -0.002).of("cast")

def lifting_eye(r=0.075):
    P = np.concatenate([[(r * 1.25, 0)], r * np.stack([np.cos(np.radians(np.linspace(0, 180, 9))), np.sin(np.radians(np.linspace(0, 180, 9)))], 1) + (0, r * 1.35), [(-r * 1.25, 0)]])
    e = plate(P, 0.045, 0.006, holes=[circle(r * 0.5, at=(0, r * 1.35), n=14)], back="round").turn(90, "x").move(y=0.0225)
    return e.of("cast") + weld([(-r * 1.25, 0.03, 0.002), (r * 1.25, 0.03, 0.002)], 0.010) + weld([(-r * 1.25, -0.03, 0.002), (r * 1.25, -0.03, 0.002)], 0.010)

def spot(r=0.11):
    """A search light in a steel housing with a guard; it looks along +z."""
    h = turned([(0, -0.17), (r * 0.62, -0.17), (r * 0.95, -0.11), (r * 1.12, -0.03), (r * 1.12, 0.05), (r * 1.02, 0.05), (r * 1.0, 0.005), (r * 0.62, -0.062), (0, -0.086)], round=[0, 0.02, 0.02, 0.004, 0.004, 0.002, 0, 0, 0], n=24).of({"": "frame"})
    bowl = turned([(r * 0.97, 0.006), (r * 0.59, -0.052), (0.02, -0.074), (0, -0.074)], n=24).of("mirror")
    glass = turned([(r * 0.985, 0.012), (r * 0.6, 0.022), (0, 0.026)], n=24).of("lens_clear")
    bulb = ball(0.020).move(z=-0.052).of("lit")
    g = join([bar([(x, -r * 0.98, 0.045), (x, -r * 0.5, 0.065), (x, r * 0.5, 0.065), (x, r * 0.98, 0.045)], 0.006, "frame", n=5, bend=0) for x in (-r * 0.35, r * 0.35)])
    return h.of("frame") + bowl + glass + bulb + g

def lens(r, stuff="glass_dark"):
    return ringof(r, r * 1.35, 0.03, 0.006, n=18).of("frame") + turned([(r * 0.985, 0.010), (r * 0.5, 0.019), (0, 0.022)], n=18).of(stuff)

def louvres(P, step=0.11, wide=0.10, thick=0.010, lean=38, sink=0.05, stuff="paint_b", framed=True):
    """Slats that fill an opening, in a welded frame. On the board of the opening."""
    return slats(P, step, thick, wide, lean=lean).move(z=-sink).of(stuff) + (frame(P, 0.035, 0.022, round=0.005).of(stuff) if framed else Part())

def mark(p, stuff):
    return p.of(stuff)

def number(text, high):
    return letters(text, high, 0.0015, weight=0.2)

def stripes(w, h, n, step, lean=0.35):
    return join([plate(np.array([(i * step, 0), (i * step + w, 0), (i * step + w + lean * h, h), (i * step + lean * h, h)]) - ((n - 1) * step / 2 + w / 2 + lean * h / 2, h / 2), 0.0015) for i in range(n)])

def badge(r):
    """The unit's mark: a shield cut by a stair of three steps."""
    P = np.array([(-0.8, 0.9), (0.8, 0.9), (0.8, 0.0), (0.0, -1.0), (-0.8, 0.0)]) * r
    st = np.array([(-0.55, -0.12), (-0.18, -0.12), (-0.18, 0.18), (0.18, 0.18), (0.18, 0.48), (0.55, 0.48), (0.55, 0.12), (0.0, -0.58)]) * r
    return plate(P, 0.0015).of("mark_w") + plate(st, 0.0015).move(z=0.0014).of("mark_o")


# ---------------------------------------------------------------- for the tank
RINGAT, TRUNNION = (0.0, -0.10, 1.606), (0.0, -0.90, 0.39)
UP = (0, 0, 1)


def copies(part, Ms):
    """A copy of the part for each matrix (n, 4, 4), one net for each stuff."""
    Ms, out = np.asarray(Ms, float), []
    for n in part.one().nets:
        P = np.einsum("nij,kj->nki", Ms[:, :3, :3], n.P) + Ms[:, None, :3, 3]; N = np.einsum("nij,kj->nki", Ms[:, :3, :3], n.N)
        T = (n.T[None] + np.arange(len(Ms))[:, None, None] * len(n.P)).reshape(-1, 3)
        out.append(type(n)(P.reshape(-1, 3), N.reshape(-1, 3), T, None, n.stuff))
    return Part(out)


def sbox(w, d, h, c=0.0):
    """A box with cut edges on top and bottom: few triangles."""
    return plate(rect(w, d), h, c, back="round") if c else box(w, d, h, 0)


def strap(points, w=0.03, t=0.005, stuff="strap"):
    return sweep(rect(w, t), points).of(stuff)


def can(stuff="paint_b"):
    """A 20 litre can, standing."""
    b = box(0.345, 0.165, 0.40, 0.022)
    b = fuse(b, plate(rect(0.24, 0.30, 0.03), 0.012, 0.004).turn(90, "x").move(0, -0.080, 0.20), plate(rect(0.24, 0.30, 0.03), 0.012, 0.004).turn(-90, "x").move(0, 0.080, 0.20), round=0.003)
    b = b.of(stuff) + turned([(0, 0), (0.032, 0), (0.032, 0.03), (0, 0.03)], n=12).move(-0.125, 0, 0.398).of("frame")
    for y in (-0.045, 0, 0.045):
        b += tube([(-0.07, y, 0.395), (-0.07, y, 0.435), (0.13, y, 0.435), (0.13, y, 0.395)], 0.008, n=6, bend=0.015).of(stuff)
    return b
