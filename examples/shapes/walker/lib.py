"""Building blocks of the walker: bodies from planes, armour plates on mounts, cylinders, bearings, hoses. Metres."""
import hashlib
import json
from functools import partial
from pathlib import Path

from patina.shape import *
from patina.shape.extras.plates import *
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


# ---------------------------------------------------------------- fasteners: light, there are hundreds
def hexbolt(d, high=None, washer=True, turn=0.0, paint=None):
    """Patina's own bolt, d over its flats, on a plain washer. paint: the stuff of the plate that it holds: it was painted over together with it, and loses that paint at its corners first."""
    z0 = 0.16 * d if washer else 0.0
    p = bolt(d, high=high, turn=turn).move(z=z0)
    if washer:
        p += turned([(0.98 * d, -0.004), (0.98 * d, 0.13 * d), (0.95 * d, 0.16 * d), (0, 0.16 * d)], n=28)
    name = f"bolt_{paint}" if paint and paint.startswith("paint_") else "bolts"
    return p.of({"dark_steel": name}).of(name)


def disc(r, h, chamfer=0.008, n=None):
    """A round plate or boss that stands on something: no lower side."""
    return turned([(r, -0.004), (r, h - chamfer), (r - chamfer, h), (0, h)], n=n)


def ringof(r0, r1, h, chamfer=0.008, n=None):
    return turned([(r1, -0.004), (r1, h - chamfer), (r1 - chamfer, h), (r0 + chamfer, h), (r0, h - chamfer), (r0, -0.004)], n=n)


def bolts_round(r, n, d, z=0.0, washer=False):
    return join([hexbolt(d, washer=washer, turn=31 * i).move(x=r).turn(360 * i / n + 11).move(z=z) for i in range(n)])


# ---------------------------------------------------------------- armour
_ours = dict(stuff="paint_a", mounts="frame", back="inside", head=lambda d, turn, stuff: hexbolt(d, washer=False, turn=turn, paint=stuff))              # the materials of this machine
armour, clad, folded, rib = partial(armour, **_ours), partial(clad, **_ours), partial(folded, weld=0.015, **_ours), partial(rib, stuff="frame")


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
