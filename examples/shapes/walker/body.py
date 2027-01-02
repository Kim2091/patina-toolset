"""Torso with cockpit and engine, arms with cannon and launcher."""
from legs import *

HULL = Planes({"low": ((0, 0, -1), (0, 0, 0.0)), "top": ((0, 0.15, 1), (0, -0.85, 2.38)), "flow": ((0, -1, -1.05), (0, -1.05, 0)), "front": ((0, -1, -0.22), (0, -1.72, 1.80)), "ftop": ((0, -0.60, 1), (0, -0.85, 2.38)),
               "slow": ((1, 0, -1.15), (1.48, 0, 0)), "side": ((1, 0, 0.04), (2.06, 0, 1.0)), "stop": ((1, 0, 1.0), (1.72, 0, 2.20)), "fcorner": ((0.9, -1, -0.05), (1.55, -1.66, 1.4)),
               "rear": ((0, 1, 0.10), (0, 2.05, 1.0)), "rlow": ((0, 1, -0.85), (0, 1.50, 0)), "rcorner": ((1, 0.9, 0.04), (1.62, 1.98, 1.0))}, mirror=True)
DECK = Planes({"low": ((0, 0, -1), (0, 0, 1.7)), "top": ((0, 0.12, 1), (0, 0.2, 2.86)), "front": ((0, -1, 0.70), (0, -0.30, 2.50)), "side": ((1, 0, 0.40), (1.02, 0, 2.45)), "rear": ((0, 1, 0.45), (0, 1.78, 2.3)),
               "corner": ((1, -0.8, 0.6), (0.90, -0.25, 2.5))}, mirror=True)
POD = Planes({"low": ((0, -0.20, -1), (0, -2.0, 0.22)), "chin": ((0, -1, -0.80), (0, -2.84, 0.80)), "nose": ((0, -1, 0.10), (0, -2.88, 0.86)), "screen": ((0, -1, 0.85), (0, -2.85, 1.12)), "roof": ((0, -0.12, 1), (0, -1.9, 1.90)),
              "side": ((1, 0, 0.08), (0.92, 0, 0.9)), "sidewin": ((1, -0.05, 0.62), (0.905, -1.9, 1.22)), "cornerlow": ((1, -1, 0), (0.68, -2.76, 1)), "cornerwin": ((1, -1.05, 0.80), (0.66, -2.76, 1.16)),
              "sidelow": ((1, 0, -0.85), (0.92, 0, 0.74)), "back": ((0, 1, 0), (0, -0.95, 0))}, mirror=True)


def hull():
    return HULL.body().of("frame")


def hull_armour():
    a = dict(stand=0.07, gap=0.028, thick=0.06, bolt=0.062)
    out = Part()
    for k, c, s in (("side", 0.20, "paint_a"), ("slow", 0.18, "paint_a"), ("stop", 0.18, "paint_a"), ("fcorner", 0.14, "paint_a"), ("rcorner", 0.16, "paint_a")):
        for q in (k, k + "_r"):
            out += clad(HULL, q, corner=c, stuff=s, **a)
    for k, c, s in (("rear", 0.20, "paint_a"), ("rlow", 0.16, "paint_a"), ("ftop", 0.16, "paint_a"), ("top", 0.2, "paint_a"), ("front", 0.16, "paint_a"), ("flow", 0.16, "paint_a")):
        out += clad(HULL, k, corner=c, stuff=s, **a)
    return out


def deck():
    return DECK.body().of("paint_b")


def pod():
    return POD.body().of("paint_b")


def stacks():
    s = turned([(0.21, 1.9), (0.21, 2.75), (0.18, 2.80), (0.18, 3.55), (0.15, 3.55), (0.15, 2.4), (0, 2.4)], round=0.01).of("steel")
    return s.move(1.32, 1.45).both("x")


# ---------------------------------------------------------------- arms (left ones, in the frames of shoulder and elbow)
def shoulder_seat():
    """On the hull, in the frame of the torso: the housing of the shoulder bearing."""
    x = SHOULDER[0]
    y, z = SHOULDER[1:]
    c = fuse(xtube(0.52, 1.84, 2.22, y=y, z=z, chamfer=0.03), xtube(0.29, 2.0, x - 0.355, y=y, z=z), round=0.04)
    c = fuse(c, xtube(0.16, x - 0.40, x + 0.25, y=y, z=z), round=0.006).of("cast")
    return c + bolts_round(0.44, 14, 0.055, 0.0).turn(90, "y").move(2.218, y, z)


def upper_arm():
    drum = xtube(0.46, -0.35, 0.26, chamfer=0.02)
    beam = fuse(slab_x(hullof([(0.0, 0.0, 0.38), (-0.08, -UPPER + 0.42, 0.24)]), -0.24, 0.24, 0.02), slab_x(hullof([(-0.06, -0.4, 0.25), (0.0, -UPPER, 0.215)]), -0.185, 0.185, 0.02), round=0.02)
    crank = slab_x(hullof([(0, 0, 0.30), (*SH_B, 0.13)]), -0.35, -0.21, 0.015)
    horn = slab_x(hullof([(0, 0.05, 0.30), (EL_A[0], EL_A[1] - UPPER, 0.09)]), -0.12, 0.12, 0.015)
    c = fuse(drum, beam, round=0.04)
    c = fuse(c, crank, round=0.02)
    c = fuse(c, horn, round=0.02)
    c = slot_for(c, 0, (EL_A[0], EL_A[1] - UPPER), 0.06, (255, 285, "barrel"))
    c = carve(c, xtube(0.164, -0.6, 0.6), xtube(0.104, -0.5, 0.5, z=-UPPER), round=0.004)      # bores: neck of the hull, pin of the weapon
    c += pin(0.28, 0.033).turn(90, "y").move(0, EL_A[0], EL_A[1] - UPPER) + pin(0.30, 0.033).turn(90, "y").move(-0.38, *SH_B)
    return c.of("cast") + bearing_cap(0.36, 0.08, 12).turn(90, "y").move(0.255)


PAUL = Planes({"out": ((1, 0, 0.22), (0.66, 0, 0.20)), "olow": ((1, 0, -0.45), (0.66, 0, 0.0)), "top": ((0.30, 0, 1), (0, 0, 0.74)), "front": ((0, -1, 0.35), (0, -0.70, 0.2)), "back": ((0, 1, 0.35), (0, 0.66, 0.2)),
               "fc": ((1, -1, 0.5), (0.52, -0.62, 0.2)), "bc": ((1, 1, 0.5), (0.52, 0.58, 0.2)), "low": ((0, 0, -1), (0, 0, -0.50)), "in": ((-1, 0, 0), (-0.34, 0, 0))})


def arm_armour():
    """The shoulder shield: plates round a rib frame that is bolted on the drum."""
    a = dict(stand=0.04, thick=0.07, axis=0, ribs=(-0.17, 0.40))
    p = folded(PAUL, ["front", "fc", "out", "olow", "bc", "back"], corner=0.14, **a) + folded(PAUL, ["top"], corner=0.14, **{**a, "stuff": "paint_b"})
    for x in (-0.17, 0.40):
        p += rib(PAUL, x, axis=0, thick=0.05)
    return p


def cannon():
    B = Planes({"t": ((0, 0, 1), (0, 0, -0.27)), "b": ((0, 0, -1), (0, 0, -0.88)), "x": ((1, 0, 0), (0.36, 0, 0)), "f": ((0, -1, 0.3), (0, -1.05, -0.6)), "k": ((0, 1, 0), (0, 0.78, 0)), "c": ((1, 0, 1), (0.36, 0, -0.38)), "d": ((1, 0, -1), (0.36, 0, -0.76))}, mirror=True)
    p = B.body().of("paint_b")
    g = turned([(0, -0.8), (0.17, 1.0), (0.17, 1.75), (0.13, 1.80), (0.095, 1.82), (0.085, 3.0), (0.15, 3.02), (0.15, 3.45), (0.06, 3.45), (0.06, 3.0), (0, 3.0)]).of("steel")
    p += g.turn(90, "x").move(z=-0.56)
    p += clevis(0.19, 0.385, 0.11, 0.30).of("cast")
    p += box(0.50, 1.05, 0.80, 0.03).move(0.68, 0.18, -1.02).of("paint_a")
    return p


def launcher():
    B = Planes({"t": ((0, 0, 1), (0, 0, -0.27)), "b": ((0, 0, -1), (0, 0, -1.22)), "x": ((1, 0, 0), (0.56, 0, 0)), "f": ((0, -1, 0), (0, -1.40, -0.6)), "k": ((0, 1, 0), (0, 1.0, 0)), "c": ((1, 0, 1), (0.56, 0, -0.38)), "d": ((1, 0, -1), (0.56, 0, -1.10))}, mirror=True)
    return B.body().of("paint_b") + clevis(0.19, 0.385, 0.11, 0.30).of("cast")
