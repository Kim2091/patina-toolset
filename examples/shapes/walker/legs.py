"""Pelvis and legs. Every function draws one stiff piece in its own frame; walker.py sets them where the angles say."""
from rig import *

XM, YM, ZM = T_, None, None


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


# ---------------------------------------------------------------- pelvis
def pelvis():
    """A beam with the block of the slewing ring. Under each end hangs the yoke of a leg on its king pin; the keel between them carries the roll cylinders, the tail behind the two that steer."""
    top = plate(circle(0.80, n=72), 0.20, 0.02, back="round").move(z=SLEW - 0.38)
    c = fuse(top, plate(hullof([(-ROLL_X, 0, 0.34), (ROLL_X, 0, 0.34)], n=16), 0.19, 0.02, back="round").move(z=0.515), round=0.03)
    c = fuse(c, box(0.36, 0.92, 1.05, 0.03).move(z=-0.50), round=0.04)
    keel = hullof([(-0.40, -0.62, 0.17), (0.40, -0.62, 0.17), (-0.10, -0.36, 0.07), (0.10, -0.36, 0.07)])
    for y0, y1 in ((-0.60, -0.44), (0.44, 0.60)):
        c = fuse(c, slab_y(keel, y0, y1, 0.02), round=0.03)
    x, y = STEER_A
    e = 0.050 * 1.9 / 2 + 0.006                                  # half the width of an eye, with play
    for z0, z1 in ((STEER_Z - e - 0.07, STEER_Z - e), (STEER_Z + e, STEER_Z + e + 0.075)):
        c = fuse(c, plate(hullof([(-x, y, 0.085), (x, y, 0.085), (-0.10, 0.40, 0.06), (0.10, 0.40, 0.06)]), z1 - z0, 0.01, back="round").move(z=z0), round=0.015)
    for s_ in (-1, 1):                                           # the collar that the yoke runs against
        c = fuse(c, turned([(0, 0.45), (0.258, 0.45), (0.27, 0.462), (0.27, 0.56), (0, 0.56)], n=40).move(x=s_ * ROLL_X), round=0.008)
    c = carve(c, *[turned([(0, 0.30), (0.154, 0.30), (0.154, 0.655), (0, 0.655)], n=36).move(x=s_ * ROLL_X) for s_ in (-1, 1)], round=0.004).of("cast")
    for s_ in (-1, 1):
        c += pin(1.25, 0.052).turn(90, "x").move(s_ * 0.40, 0, -0.62) + pin(0.29, 0.0275).move(s_ * x, y, STEER_Z)
    return c


def yoke():
    """Hangs on its king pin under the beam and steers the leg: two cheeks hold the roll pin at both ends, the crank behind takes the cylinder. In its own frame: the king pin along z, the roll pin along y."""
    c = box(0.54, 1.10, 0.10, 0.02).move(z=0.34)
    for y0, y1 in ((-0.55, -0.36), (0.36, 0.55)):
        c = fuse(c, slab_y(hullof([(0, 0, 0.27), (-0.20, 0.36, 0.07), (0.20, 0.36, 0.07)]), y0, y1, 0.02), round=0.03)
    y, e = STEER_B[1], 0.050 * 1.9 / 2 + 0.006
    c = fuse(c, box(0.26, 0.15, 0.205, 0.012).move(0, 0.55, 0.287), round=0.01)
    for z0, z1 in ((STEER_Z - e - 0.062, STEER_Z - e), (STEER_Z + e, 0.492)):
        c = fuse(c, plate(hullof([(0, y, 0.075), (-0.08, 0.55, 0.045), (0.08, 0.55, 0.045)]), z1 - z0, 0.006, back="round").move(z=z0), round=0.006)
    c = fuse(c, turned([(0, 0.40), (0.15, 0.40), (0.15, 0.64), (0.14, 0.65), (0, 0.65)], n=36), round=0.006)
    c = carve(c, *[ytube(0.144, q - 0.2, q + 0.2) for q in (-0.455, 0.455)], round=0.004).of("cast")
    for q, k in ((-0.55, 90), (0.55, -90)):
        c += bearing_cap(0.225, 0.06, 8).turn(k, "x").move(0, q, 0)
    return c + pin(0.21, 0.0275).move(0, y, STEER_Z - 0.012)


def pelvis_apron():
    """A shield in front of the roll cylinders, hung on the keel by four arms; the yokes swing behind it."""
    B = Planes({"up": ((0, -1, 0.10), (0, -0.84, 0.0)), "low": ((0, -1, -0.45), (0, -0.84, -0.30)), "x": ((1, -0.55, 0), (0.28, -0.84, 0)), "t": ((0, 0, 1), (0, 0, 0.42)), "b": ((0, 0, -1), (0, 0, -0.86)), "s": ((1, 0, 0.10), (0.44, 0, 0)), "k": ((0, 1, 0), (0, -0.71, 0))}, mirror=True)
    p = folded(B, ["up", "low", "x", "x_r"], stand=0.0, thick=0.05, corner=0.10, gap=0.0, stuff="paint_b", ribs=(0.26, -0.48), skip=("x", "x_r", "low"))
    for x in (-0.12, 0.12):
        p += box(0.09, 0.42, 0.12, 0.01).move(x, -0.64, 0.24).of("frame") + box(0.10, 0.24, 0.10, 0.01).move(x, -0.69, -0.52).of("frame")
    return p


def slewing():
    """Slewing ring under the hull: the lower ring stands on the pelvis, its teeth lie open; two geared motors hang from the hull (see torso)."""
    n, a = 60, []
    for i in range(n):
        for k, r in ((0.0, 0.775), (0.28, 0.775), (0.40, 0.83), (0.62, 0.83), (0.74, 0.775)):
            t = 2 * math.pi * (i + k) / n; a.append((r * math.cos(t), r * math.sin(t)))
    g = plate(outline(a, 0.005), 0.075, 0.003, holes=[circle(0.60, n=40)]).move(z=SLEW - 0.16).of("steel")
    low = turned([(0.60, SLEW - 0.195), (0.74, SLEW - 0.195), (0.74, SLEW - 0.158), (0.60, SLEW - 0.158), (0.60, SLEW - 0.195)], n=40).of("cast")
    up = turned([(0.60, SLEW - 0.087), (0.79, SLEW - 0.087), (0.79, SLEW), (0.60, SLEW), (0.60, SLEW - 0.087)], n=40).of("cast")
    return g + low + up


# ---------------------------------------------------------------- hip carrier
def carrier(sy):
    """Turns on the roll pin between the cheeks of the yoke; its axle carries the thigh, held at both ends. sy: before or behind the middle, where its cylinder sits."""
    roll = ytube(0.26, -0.34, 0.34)
    axle = [ytube(0.14, -0.575, 0.575), xtube(0.20, 0.30, OUT + 0.374)]      # turn in the pelvis, and in the thigh
    lower = slab_y(hullof([(0.0, 0.0, 0.20), (ROLL_B[0], ROLL_B[1], 0.125)]), sy * ROLL_Y - 0.19, sy * ROLL_Y + 0.19, 0.015)
    lower = carve(lower, plate(rect(1.0, 0.27), 0.50).move(ROLL_B[0], sy * ROLL_Y, -0.98), round=0.005)
    inner = xtube(0.27, 0.12, OUT - 0.295)
    rib = slab_x([(-0.30, 0.10), (-0.30, -0.12), (-0.14, -0.40), (0.14, -0.40), (0.30, -0.12), (0.30, 0.10)], 0.06, 0.24, 0.015)
    c = fuse(inner, roll, round=0.05)
    c = fuse(c, rib, round=0.03)
    c = fuse(c, lower, round=0.03)
    for a in axle:
        c = fuse(c, a, round=0.006)
    return c.of("cast") + pin(0.42, 0.052).turn(90, "x").move(ROLL_B[0], sy * ROLL_Y, ROLL_B[1])


def hip_arm():
    """Bolted to the outer end of the axle (frame of the hub): it holds the hip cylinder."""
    a = slab_x(hullof([(0, 0, 0.265), (HIP_A[0] - 0.26, HIP_A[1] + 0.02, 0.15)]), 0.375, 0.52, 0.02)
    e = slab_x(hullof([(HIP_A[0], HIP_A[1], 0.13), (HIP_A[0] - 0.42, HIP_A[1] + 0.02, 0.15)]), HIP_X - 0.19, HIP_X + 0.19, 0.02)
    a = fuse(a, e, round=0.03)
    a = slot_for(a, HIP_X, HIP_A, CYL["hip"][0], (212, 259, "barrel")).of("cast")
    a += bearing_cap(0.25, 0.075, 10).turn(90, "y").move(0.515)
    return a + pin(0.46, 0.055).turn(90, "y").move(HIP_X, *HIP_A)


# ---------------------------------------------------------------- thigh
ARM_T = Planes({"front": ((0.05, -1, 0.10), (0, -0.62, -0.8)), "outer": ((1, -0.10, 0.02), (0.69, 0, -0.8)), "inner": ((-1, -0.06, 0), (-0.37, 0, -0.8)), "corner": ((1, -1.0, 0), (0.50, -0.62, -0.8)),
                "icorner": ((-1, -1.1, 0), (-0.22, -0.60, 0)), "top": ((0, -0.35, 1), (0, -0.4, -0.20)), "low": ((0, 0.15, -1), (0, -0.3, -1.34)), "back": ((0, 1, 0), (0, 0.14, 0))})


def thigh():
    hub = xtube(0.40, -0.28, 0.355, chamfer=0.02)
    knee = xtube(0.35, -0.275, 0.275, z=-THIGH, chamfer=0.015)
    B = lambda w, d, z, y=0.0: np.c_[cutcorners(rect(w, d), 0.09) + (0, y), np.full(8, z)]
    beam = loft([B(0.56, 0.72, -0.10), B(0.62, 0.80, -0.60, -0.02), B(0.54, 0.66, -1.25), B(0.42, 0.42, -THIGH + 0.05)], smooth=False)
    c = fuse(hub, beam, round=0.05)
    c = fuse(c, knee, round=0.05)
    y, z = KNEE_A[0], KNEE_A[1] - THIGH
    horn = slab_x(hullof([(y, z, 0.15), (0.20, -0.30, 0.14), (0.20, 0.12, 0.14)]), -0.215, 0.215, 0.02)
    c = fuse(c, horn, round=0.04)
    ear = slab_x(hullof([(HIP_B[0], HIP_B[1], 0.13), (0.10, HIP_B[1] + 0.22, 0.10), (0.10, HIP_B[1] - 0.10, 0.10)]), 0.18, HIP_X + 0.20, 0.02)
    c = fuse(c, ear, round=0.03)
    c = slot_for(c, 0, (y, z), CYL["knee"][0], (256, 290, "barrel"))
    c = slot_for(c, HIP_X, HIP_B, CYL["hip"][0], (30, 115))
    c = carve(c, xtube(0.204, -0.6, 0.6), xtube(0.154, -0.5, 0.5, z=-THIGH), round=0.004)
    c = c.of("cast")
    c += pin(0.46, 0.069).turn(90, "y").move(0, y, z) + pin(0.46, 0.055).turn(90, "y").move(HIP_X, *HIP_B)
    return c


def thigh_armour(steps=False):
    cut_ = [((0, 1, 0), (0, 0.10, 0))]
    a = dict(stand=0.045, thick=0.055, ribs=(-0.46, -1.10))
    p = folded(ARM_T, ["front", "corner", "icorner"], corner=0.10, trim=[((-1, 0, 0), (-0.36, 0, 0))], **a) + folded(ARM_T, ["outer"], corner=0.16, trim=cut_, **a) + folded(ARM_T, ["inner"], corner=0.12, trim=[*cut_, ((0, 0, 1), (0, 0, -0.90))], **a)
    if steps:
        g = ARM_T.on("front", 0.10)
        p += join([rung_(0.32).move(-0.06, y, -0.002) for y in (0.20, -0.14)]).on(g)
    return p + rib(ARM_T, -0.46, trim=[((-1, 0, 0), (-0.32, 0, 0))]) + rib(ARM_T, -1.10)


# ---------------------------------------------------------------- shin
ARM_S = Planes({"front": ((0, -1, 0.16), (0, -0.82, -0.75)), "flow": ((0, -1, -0.30), (0, -0.82, -0.80)), "outer": ((1, -0.04, 0.02), (0.80, 0, -0.7)), "olow": ((1, -0.04, -0.30), (0.80, 0, -0.95)),
                "corner": ((1, -1.05, 0.10), (0.50, -0.82, -0.75)), "clow": ((1, -1.05, -0.42), (0.50, -0.82, -0.80)), "top": ((0, -0.45, 1), (0, -0.6, -0.24)), "low": ((0, -0.30, -1), (0, -0.4, -1.55)), "back": ((0, 1, 0.12), (0, 0.60, -0.8))}, mirror=True)
KNEE = Planes({"front": ((0, -1, 0.38), (0, -0.78, 0.06)), "flow": ((0, -1, -0.35), (0, -0.80, 0.0)), "corner": ((1, -1.0, 0.26), (0.32, -0.78, 0.04)), "side": ((1, -0.12, 0.04), (0.64, -0.3, 0)),
               "top": ((0, -0.3, 1), (0, -0.4, 0.56)), "low": ((0, -0.45, -1), (0, -0.6, -0.22)), "back": ((0, 1, 0), (0, -0.12, 0))}, mirror=True)


def shin():
    cheek = hullof([(0, 0, 0.37), (-0.12, -0.62, 0.22), (0.12, -0.62, 0.22)])
    fork = hullof([(0, -SHIN, 0.225), (-0.13, -1.25, 0.16), (0.10, -1.25, 0.16)])
    B = lambda w, d, z, y=0.0: np.c_[cutcorners(rect(w, d), 0.10) + (0, y), np.full(8, z)]
    c = loft([B(0.86, 0.62, -0.50, -0.10), B(0.96, 0.74, -0.85, -0.14), B(0.86, 0.60, -1.40, -0.06)], smooth=False)
    for s in (-1, 1):
        a, b = sorted((s * 0.295, s * 0.445))
        c = fuse(c, slab_x(cheek, a, b, 0.02), round=0.04)
        c = fuse(c, slab_x(fork, a, b, 0.02), round=0.04)
    y, z = KNEE_B
    lever = slab_x(hullof([(y, z, 0.15), (0.10, z - 0.45, 0.12), (0.10, z - 0.08, 0.12)]), -0.20, 0.20, 0.02)
    c = fuse(c, lever, round=0.04)
    y, z = ANK_A[0], ANK_A[1] - SHIN
    for s in (-1, 1):
        e = slab_x(hullof([(y, z, 0.115), (0.12, z - 0.30, 0.10), (0.12, z - 0.12, 0.09)]), s * ANK_X - 0.145, s * ANK_X + 0.145, 0.012)
        c = fuse(c, e, round=0.015)
    for s in (-1, 1):
        c = slot_for(c, s * ANK_X, (y, z), CYL["ankle_o"][0], (262, 296, "barrel"))
    c = slot_for(c, 0, KNEE_B, CYL["knee"][0], (45, 120))
    c = fuse(c, xtube(0.15, -0.32, 0.32), round=0.006)
    c = carve(c, xtube(0.134, -0.6, 0.6, z=-SHIN), round=0.004)
    for s_ in (-1, 1):                                           # what carries the knee guard, below the bearing
        a, b = sorted((s_ * 0.40, s_ * 0.655))
        c = fuse(c, box(b - a, 0.21, 0.11, 0.01).move((a + b) / 2, -0.395, 0.0), round=0.01)
    c = c.smooth(24).of("cast") + pin(0.415, 0.069).turn(90, "y").move(0, *KNEE_B)
    c += pin(0.32, 0.0495).turn(90, "y").move(ANK_X, y, z).both("x")
    c += bearing_cap(0.27, 0.07, 10).turn(90, "y").move(0.44).both("x") + bearing_cap(0.175, 0.055, 8).turn(90, "y").move(0.44, 0, -SHIN).both("x")
    return c


def rung_(w=0.34, high=0.12, r=0.015):
    """A step of a ladder on a wall: bar along x, on two welded feet."""
    p = tube([(-w / 2, 0, -0.01), (-w / 2, 0, high), (w / 2, 0, high), (w / 2, 0, -0.01)], r, bend=0.03, n=14).of("rungs")
    foot = disc(r * 2.4, 0.010, 0.003, n=24).of("paint_a")
    return p + foot.move(-w / 2) + foot.move(w / 2)


def shin_armour(steps=False):
    a = dict(stand=0.05, thick=0.06, ribs=(-0.62, -1.272))
    p = folded(ARM_S, ["front", "corner", "corner_r", "flow", "clow", "clow_r"], corner=0.10, **a)
    for k in ("", "_r"):
        p += folded(ARM_S, ["outer" + k, "olow" + k], corner=0.20, **a)
    t = [((0, 1, 0), (0, 0.06, 0))]
    if steps:
        p += rung_(0.36).on(ARM_S.on("front", 0.11).slide(0, 0.05)) + join([rung_(0.36).on(ARM_S.on("flow", 0.11).slide(0, y)) for y in (0.17, -0.15)])
    p += rib(ARM_S, -0.62, trim=t) + rib(ARM_S, -1.272, trim=t)
    t = [((0, 1, 0), (0, 0.54, 0)), ((0, -1, 0), (0, 0.09, 0))]
    for z in (-0.62, -1.272):                                     # behind, the side plates hang on arms that pass outside of the cylinders
        for s_ in (1, -1):
            p += rib(ARM_S, z, thick=0.045, trim=[*t, ((-s_, 0, 0), (s_ * 0.52, 0, 0))])
    return p


def knee_guard(steps=False):
    p = folded(KNEE, ["front", "flow", "corner", "corner_r", "side", "side_r"], stand=0.02, thick=0.065, gap=0.0, corner=0.12, stuff="paint_b", ribs=(0.10,), skip=("front", "corner", "corner_r"))
    if steps:                                                    # its upper edge is a step: a tread plate with studs
        p += box(0.44, 0.17, 0.03, 0.006).move(0, -0.55, 0.53).of("steel_worn") + join([disc(0.013, 0.008, 0.003, n=6).move(0.05 * i, -0.55 + 0.05 * j, 0.559).of("steel_worn") for i in range(-3, 4) for j in (-1, 0, 1)])
        p += join([box(0.04, 0.24, 0.16, 0.006).move(x, -0.56, 0.38).of("frame") for x in (-0.16, 0.16)])
    # carried by two arms on the cheeks of the shin, see shin()
    return p


# ---------------------------------------------------------------- ankle and foot
def cross():
    c = fuse(box(0.36, 0.36, 0.36, 0.05).move(z=-0.18), xtube(0.13, -0.47, 0.47), round=0.03)
    return fuse(c, ytube(0.13, -0.50, 0.50), round=0.03).of("cast")


G = -ANKLE                               # the ground in the frame of the foot
FOOT = Planes({"front": ((0, -1, 0.95), (0, -0.62, -0.42)), "side": ((1, 0, 0.32), (0.92, 0, G + 0.15)), "back": ((0, 1, 0.25), (0, 1.04, G + 0.2)), "fcorner": ((1, -0.9, 0.75), (0.80, -0.62, -0.60)),
               "bcorner": ((1, 1, 0.3), (0.72, 0.98, G + 0.2)), "top": ((0, 0, 1), (0, 0, -0.34)), "low": ((0, 0, -1), (0, 0, G + 0.13)), "toe": ((0, -1, 0), (0, -0.78, 0))}, mirror=True)


def foot():
    base = Planes({"t": ((0, 0, 1), (0, 0, -0.58)), "b": ((0, 0, -1), (0, 0, G + 0.12)), "x": ((1, 0, 0.1), (0.62, 0, -0.8)), "f": ((0, -1, 0.5), (0, -0.74, -0.70)), "k": ((0, 1, 0.2), (0, 0.90, -0.8)),
                   "c": ((1, 1, 0), (0.5, 0.8, 0)), "d": ((1, -1, 0), (0.55, -0.70, 0))}, mirror=True).body()
    c = base
    for s in (-1, 1):
        a, b = sorted((s * 0.335, s * 0.475))
        c = fuse(c, slab_y(hullof([(0, 0, 0.215), (-0.24, -0.62, 0.05), (0.24, -0.62, 0.05)]), a, b, 0.02), round=0.05)
    y, z = ANK_B
    for s in (-1, 1):
        e = slab_x(hullof([(y, z, 0.125), (y - 0.13, -0.62, 0.05), (y + 0.13, -0.62, 0.05)]), s * ANK_X - 0.17, s * ANK_X + 0.17, 0.012)
        c = fuse(c, e, round=0.03)
        c = slot_for(c, s * ANK_X, (y, z), CYL["ankle_o"][0], (70, 140), play=0.045)
    # knuckles of the toe hinge
    ty, tz = TOE
    k = slab_x(hullof([(ty, tz, 0.105), (-0.60, tz + 0.06, 0.12), (-0.60, tz - 0.02, 0.10)]), -0.07, 0.07, 0.012)
    c = fuse(c, k, round=0.02)
    for s in (-1, 1):
        c = fuse(c, k.move(s * 0.55), round=0.02)
    c = carve(c, *[ytube(0.134, y1 - 0.15, y1 + 0.15) for y1 in (-0.405, 0.405)], xtube(0.049, -0.9, 0.9, y=ty, z=tz), round=0.003)
    c = c.of("cast") + pin(0.32, 0.0495).turn(90, "y").move(ANK_X, y, z).both("x")
    c += bearing_cap(0.17, 0.05, 8).turn(90, "x").move(0, -0.47, 0) + bearing_cap(0.17, 0.05, 8).turn(-90, "x").move(0, 0.47, 0)
    return c


def foot_armour():
    a = dict(stand=0.03, thick=0.05, ribs=(-0.66,))
    p = folded(FOOT, ["front", "fcorner", "fcorner_r"], corner=0.08, **{**a, "ribs": (-0.385,)}) + folded(FOOT, ["back", "bcorner", "bcorner_r"], corner=0.09, **a)
    for k in ("side", "side_r"):
        p += folded(FOOT, [k], corner=0.14, **a)
    # the front plate leans on a rib of its own, which stands on two brackets on the lower one
    p += rib(FOOT, -0.44, thick=0.04, trim=[((0, 1, 0), (0, -0.46, 0))]) + join([box(0.05, 0.14, 0.23, 0.006).move(x, -0.545, -0.675).of("frame") for x in (-0.34, 0.34)])
    return p + rib(FOOT, -0.66, thick=0.05)


def heel_pad():
    P = cutcorners(np.array([(-0.70, -0.42), (0.70, -0.42), (0.70, 1.0), (-0.70, 1.0)]), 0.24, only=(2, 3))
    p = plate(P, 0.05, 0.008, back="round").move(z=G + 0.085).of("steel")
    for y in (-0.30, -0.02, 0.26, 0.54, 0.82):
        w = 1.28 if y < 0.7 else 1.0
        p += plate(cutcorners(rect(w, 0.15), 0.03), 0.09, 0.012).turn(180, "x").move(0, y, G + 0.09).of("rubber")
    return p


def toe(s):
    """One toe, s = 1 the outer one: a wedge on the hinge pin, with its own tread."""
    x0, x1 = (0.02, 0.98) if s > 0 else (-0.98, -0.02)
    ty, tz = TOE
    m = (x0 + x1) / 2
    w = 0.46
    B = Planes({"t": ((0, -0.42, 1), (m, -0.20, 0.20)), "tt": ((0, -1.3, 1), (m, -0.95, -0.04)), "f": ((0, -1, 0), (m, -1.18, 0)), "b": ((0, 0, -1), (0, 0, G - tz + 0.12)), "k": ((0, 1, 0), (0, -0.13, 0)),
                "x": ((1, 0, 0.18), (m + w, 0, -0.1)), "y": ((-1, 0, 0.18), (m - w, 0, -0.1)), "c": ((1, -1, 0.2), (m + w - 0.03, -0.95, -0.1)), "d": ((-1, -1, 0.2), (m - w + 0.03, -0.95, -0.1))})
    c = B.body(-0.05)
    for x in ((0.17, 0.42, 0.71) if s > 0 else (-0.71, -0.42, -0.17)):
        c = fuse(c, slab_x(hullof([(0, 0, 0.10), (-0.26, 0.055, 0.075)]), x - 0.045, x + 0.045, 0.01), round=0.02)
    c = lighter(c, tol=0.003, turn=9).of("cast")
    a = folded(B, ["t", "tt", "x", "y", "c", "d"], stand=0.0, thick=0.05, gap=0.0, corner=0.08, ribs=(-0.24, -0.62), axis=1, bolt=0.05, inset=0.11, skip=("x", "y", "tt", "c", "d"))
    sole = B.poly("b")[:, :2]
    sole = sole[::-1] if area2(sole) < 0 else sole
    p = plate(shrink(sole, 0.02), 0.05, 0.008, back="round").move(z=G - tz + 0.085).of("steel")
    for y in (-0.26, -0.58, -0.90):
        p += plate(cutcorners(rect(0.80 if y > -0.7 else 0.70, 0.15), 0.03), 0.09, 0.012).turn(180, "x").move(m, y, G - tz + 0.09).of("rubber")
    p += pin(0.80, 0.045).turn(90, "y").move(m, 0, 0)
    return c + a + p
