"""Building blocks, taken over from the walker (examples/shapes/walker/lib.py, legs.py, details.py): bodies from planes, armour plates on mounts, cylinders, bearings, hoses. Metres."""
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
armour = partial(armour, stuff="paint_a", mounts="frame", back="inside", head=lambda d, turn, stuff: hexbolt(d, washer=False, turn=turn, paint=stuff))              # the materials of the tank


def weld(line, r=0.011, closed=False):
    return tube(np.asarray(line, float), r, n=6, closed=closed, ends="flat").smooth(80).of("welds")


# ---------------------------------------------------------------- bearings, pins, cylinders. Axis z, middle at 0
def eye(r, w, bore):
    """A cylinder eye round z, with its spherical bush."""
    e = turned([(bore, -w / 2), (r - 0.012, -w / 2), (r, -w / 2 + 0.012), (r, w / 2 - 0.012), (r - 0.012, w / 2), (bore, w / 2), (bore, -w / 2)])
    return e


# ---------------------------------------------------------------- hoses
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

def mark(p, stuff):
    return p.of(stuff)

def number(text, high):
    return letters(text, high, 0.0015, weight=0.2)

def stripes(w, h, n, step, lean=0.35):
    return join([plate(np.array([(i * step, 0), (i * step + w, 0), (i * step + w + lean * h, h), (i * step + lean * h, h)]) - ((n - 1) * step / 2 + w / 2 + lean * h / 2, h / 2), 0.0015) for i in range(n)])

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
