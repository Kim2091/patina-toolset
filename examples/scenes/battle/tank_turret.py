"""Turret (frame: middle of the ring, its plane z = 0), gun cradle with mantlet and barrel (frame: trunnion)."""
from tank_lib import *
from tank_hull import hatch_inside, hatch_lid, frame_bars

GUN = 4.30                                                        # trunnion to muzzle
B = Planes({"low": ((0, 0, -1), (0, 0, 0.05)), "top": ((0, -0.05, 1), (0, 0, 0.80)), "front": ((0, -1, 0.38), (0, -1.20, 0.30)), "cheek": ((0.62, -1, 0.32), (0.46, -1.19, 0.30)), "side": ((1, 0, 0.20), (1.28, 0, 0.30)),
            "under": ((1, 0, -1.1), (1.28, 0, 0.21)), "chin": ((0.4, -1, -1.3), (0.46, -1.18, 0.22)), "rear": ((0, 1, 0.15), (0, 1.32, 0.40)), "rcorner": ((1, 1.0, 0.22), (1.08, 1.24, 0.35))}, mirror=True)
BU = Planes({"low": ((0, 0.10, -1), (0, 1.3, 0.16)), "top": ((0, 0.04, 1), (0, 1.3, 0.76)), "x": ((1, 0, 0.14), (0.96, 0, 0.40)), "rear": ((0, 1, 0.1), (0, 1.92, 0.40)), "front": ((0, -1, 0), (0, 1.0, 0)), "c": ((1, 1, 0.15), (0.86, 1.84, 0.4))}, mirror=True)
CMD, LDR = (-0.46, 0.20), (0.46, 0.26)                            # commander, loader
TOP = 0.80


def roof(x, y, turn_=0):
    n, d = B.sides["top"]; z = (d - n[0] * x - n[1] * y) / n[2]
    return place((x, y, z), n, (-math.sin(math.radians(turn_)), math.cos(math.radians(turn_)), 0))


def body():
    foot = turned([(0, -0.14), (0.86, -0.14), (0.86, -0.02), (0.97, 0.0), (0.97, 0.10), (0, 0.10)], n=72)
    b = fuse(B.body(round=0.012), BU.body(round=0.012), round=0.02)
    b = fuse(b, foot, round=0.008)
    for x, y in (CMD, LDR):
        b = fuse(b, turned([(0, -0.04), (0.375, -0.04), (0.350, 0.055), (0, 0.055)], n=44).on(roof(x, y)), round=0.012)
    cut_ = [turned([(0, -0.5), (0.275, -0.5), (0.275, 0.3), (0, 0.3)], n=44).of("dark").on(roof(x, y)) for x, y in (CMD, LDR)]
    b = carve(b, *cut_, turned([(0, -0.9), (0.78, -0.9), (0.78, 0.03), (0, 0.03)], n=48).of("dark"), sbox(0.84, 0.80, 0.52).move(0, -1.02, 0.125).of("dark"), round=0.006)
    return b.of({"": "paint_a"}) if False else b.of("paint_a") if not any(n.stuff for n in b.nets) else Part([n if n.stuff == "dark" else Part([n]).of("paint_a").nets[0] for n in b.nets])


def tiles(k, cuts, stand=0.045, thick=0.065, gap=0.014, keep=None, stuff=None, low=None, high=None, **more):
    """The modules on one side of the turret: its outline cut by upright lines on its board."""
    F = shrink(B.flat(k, stand), 0.012)
    if low is not None: F = clip2(F, (0, -1), -low)
    if high is not None: F = clip2(F, (0, 1), high)
    p, e = Part(), [-9, *cuts, 9]
    for i, (a, b) in enumerate(zip(e, e[1:])):
        if keep is not None and i not in keep: continue
        Q = clip2(clip2(F, (-1, 0), -(a + gap / 2)), (1, 0), b - gap / 2)
        if len(Q) < 3: continue
        p += armour(Q, thick=thick, stand=stand, corner=0.05, bolt=0.038, edge=0.010, stuff=(stuff or {}).get(i, "paint_a"), **more).on(B.on(k, stand))
    return p


def modules(s=1, keep=None):
    r = "" if s > 0 else "_r"
    p = tiles("cheek" + r, [0.02 * s], stuff={0 if s > 0 else 1: "paint_b"} if s > 0 else None, keep=None if keep is None else keep.get("cheek"))
    return p + tiles("side" + r, [-0.12 if s > 0 else 0.12], keep=(0,) if s > 0 else (1,))


def front_plates():
    """Left and right of the opening for the gun, and the lip over it."""
    F = shrink(B.flat("front", 0.02), 0.012); p = Part()
    return p


def bin_(s=1, lid=True):
    """A stowage bin on the side, behind the modules: its lid on hinges, two latches."""
    g = B.on("side" if s > 0 else "side_r", 0.0); w, h, d = 0.86, 0.40, 0.19
    c = (0.60, 0.40); o = np.array((s * 0, 0, 0)); n = g.z
    at_ = place(np.array((g.at + n * ((np.array((s * 1.2, c[0], c[1])) - g.at) @ n) * 0 + (np.array((s * 1.2, c[0], c[1])) - g.at) - n * ((np.array((s * 1.2, c[0], c[1])) - g.at) @ n))), n)
    b = box(w, h, d, 0.014).of("paint_a") + join([plate(rect(0.34, 0.25, 0.03, at=(x, -0.035)), 0.010, 0.005).move(z=d - 0.001) for x in (-0.20, 0.20)]).of("paint_a")
    l = box(w + 0.02, 0.07, d + 0.012, 0.008).move(0, h / 2 - 0.018, 0.0).of("paint_a") if lid else Part()
    l += join([latch(0.10).turn(180).move(x, h / 2 - 0.05, d + 0.010) for x in (-0.28, 0.28)])
    return (b + l).on(at_), at_


def smoke(s=1):
    """Four smoke tubes on a bracket over the cheek."""
    q = plate(cutcorners(rect(0.46, 0.13), 0.025), 0.018, 0.004).of("cast")
    for i in range(4):
        t = turned([(0, 0), (0.044, 0.0), (0.044, 0.20), (0.049, 0.204), (0.049, 0.224), (0.036, 0.224), (0.036, 0.05), (0, 0.05)], n=16).of("frame") + turned([(0.0355, 0.190), (0.0, 0.198)], n=12).of("rubber")
        q += t.turn(-58 * 0 - 50, "x").turn(s * (8 - 9 * i)).move((i - 1.5) * 0.112, 0.0, 0.040) + sbox(0.075, 0.08, 0.05, 0.006).move((i - 1.5) * 0.112, 0, 0.010).of("cast")
    return q.turn(s * 62).on(roof(s * 0.98, -0.16))


def cupola(k, lid=True, scopes=8):
    """The rim of a hatch, lid, vision blocks."""
    x, y = k
    p = turned([(0.277, 0.045), (0.345, 0.045), (0.345, 0.075), (0.335, 0.083), (0.277, 0.083)], closed=True, n=44).of("paint_a")
    for i in range(scopes):
        a = 360 / max(scopes, 1) * i + 22.5; q = sbox(0.135, 0.070, 0.085, 0.007).of("paint_b") + plate(rect(0.10, 0.038), 0.005, 0.0015).turn(90, "x").move(0, -0.0345, 0.052).of("glass_dark")
        p += q.turn(a + 90).move(0.418 * math.cos(math.radians(a)), 0.418 * math.sin(math.radians(a)), -0.006)
    if lid: p += hatch_lid(0.275).move(z=0.0835)
    p += sbox(0.20, 0.10, 0.07, 0.006).move(0, 0.385, 0.02).of("cast") + hinge_(0.18, 0.016, sides=()).move(0, 0.365, 0.085)
    return p.on(roof(x, y))


def gun_ring(gun=True):
    """The rail round the loader's hatch and the machine gun on it."""
    r = 0.43; p = tube([(r * np.cos(t), r * np.sin(t), 0.135) for t in np.linspace(0, 2 * np.pi, 40, False)], 0.014, closed=True, n=8).of("steel_worn")
    for a in (20, 80, 140, 200, 260, 320): p += tube([(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), -0.004), (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), 0.13)], 0.013, n=8).of("frame") + sbox(0.07, 0.07, 0.008, 0.002).turn(a).move(r * math.cos(math.radians(a)), r * math.sin(math.radians(a)), -0.002).of("frame")
    p = p.on(roof(*LDR)); o = roof(*LDR).at + (0.02, -r, 0.135)
    return p + machine_gun().move(*o) if gun else p


def machine_gun():
    """On its pintle, looking to -y; (0, 0, 0) on the rail."""
    p = sbox(0.07, 0.07, 0.030, 0.005).move(z=-0.005).of("cast") + tube([(0, 0, 0.02), (0, 0, 0.10)], 0.018, n=12).of("steel_worn") + sbox(0.070, 0.13, 0.05, 0.006).move(0, 0, 0.085).of("cast")
    z = 0.165
    p += sbox(0.072, 0.44, 0.115, 0.008).move(0, 0.10, 0.125).of("gunsteel") + sbox(0.064, 0.24, 0.018, 0.005).move(0, 0.03, 0.238).of("gunsteel")
    p += turned([(0, 0), (0.024, 0), (0.024, 0.30), (0.014, 0.32), (0.013, 0.78), (0.021, 0.785), (0.021, 0.86), (0.008, 0.86), (0.008, 0.80), (0, 0.80)], n=14).turn(90, "x").move(0, -0.11, z + 0.03).of("gunsteel")
    p += join([tube([(x, 0.32, z + 0.05), (x, 0.40, z + 0.05), (x, 0.40, z - 0.05), (x, 0.32, z - 0.05)], 0.010, n=7, bend=0.02) for x in (-0.03, 0.03)]).of("gunsteel")
    p += sbox(0.12, 0.26, 0.19, 0.008).move(0.115, 0.02, 0.075).of("paint_b") + sbox(0.05, 0.09, 0.02).move(0.05, 0.02, 0.20).of("brass_")
    p += sbox(0.010, 0.030, 0.045, 0.002).move(0, -0.40, z + 0.04).of("gunsteel") + sbox(0.03, 0.02, 0.035, 0.003).move(0, 0.22, 0.24).of("gunsteel")
    return p


def sights(glass=True):
    """The gunner's sight on the right, behind doors that stand open; the turning one of the commander on the left."""
    H = Planes({"low": ((0, 0, -1), (0, 0, 0)), "top": ((0, -0.15, 1), (0, 0, 0.25)), "x": ((1, 0, 0.10), (0.17, 0, 0.1)), "front": ((0, -1, 0.0), (0, -0.20, 0.1)), "rear": ((0, 1, 0.5), (0, 0.24, 0.1))}, mirror=True)
    b = carve(H.body(round=0.010), sbox(0.25, 0.2, 0.15).move(0, -0.20, 0.055).of("dark"), round=0.004)
    b = Part([n if n.stuff == "dark" else Part([n]).of("paint_a").nets[0] for n in b.nets])
    if glass: b += sbox(0.252, 0.012, 0.152).move(0, -0.13, 0.054).of("lens_coated")
    b += join([plate(rect(0.13, 0.17), 0.014, 0.004).turn(90, "x").turn(s * 68).move(s * 0.205, -0.245, 0.13).of("paint_a") for s in (-1, 1)]) + join([sbox(0.080, 0.050, 0.12).move(s * 0.190, -0.215, 0.070).of("frame") for s in (-1, 1)])
    p = b.on(roof(-0.50, -0.57))
    f = turned([(0.150, -0.003), (0.150, 0.025), (0.115, 0.035), (0.105, 0.15), (0, 0.15)], round=[0, 0.004, 0.008, 0.004, 0], n=30).of("cast") + bolts_round(0.131, 10, 0.018, 0.028)
    h = fuse(box(0.25, 0.25, 0.25, 0.020), turned([(0, 0.20), (0.085, 0.20), (0.085, 0.275), (0, 0.275)], n=24), round=0.006)
    h = carve(h, sbox(0.15, 0.10, 0.13).move(0, -0.12, 0.065).of("dark"), round=0.004); h = Part([n if n.stuff == "dark" else Part([n]).of("paint_b").nets[0] for n in h.nets])
    if glass: h += sbox(0.152, 0.010, 0.132).move(0, -0.095, 0.064).of("lens_coated")
    h += box(0.20, 0.05, 0.03, 0.006).move(0, -0.140, 0.205).of("paint_b")
    return p + (f + h.turn(24).move(z=0.152)).on(roof(0.03, -0.44))


def roof_things(aerials=True, panels=True):
    p = Part()
    p += turned([(0.13, -0.003), (0.13, 0.03), (0.10, 0.075), (0.05, 0.090), (0, 0.090)], round=[0, 0.01, 0.02, 0.01, 0], n=28).of("paint_a").on(roof(0.0, 0.72)) + bolts_round(0.118, 8, 0.016, 0.032).on(roof(0.0, 0.72))
    for x, y, a in ((-0.86, -0.28, 30), (0.90, -0.10, -10), (-0.80, 0.98, -30), (0.80, 0.98, 30)):
        p += lifting_eye(0.042).turn(a).on(roof(x, y))
    for s in (-1, 1):
        p += bar([(s * 0.96, 0.18, -0.01 + roof(0.96, 0.18).at[2]), (s * 0.96, 0.18, 0.075 + roof(0.96, 0.18).at[2]), (s * 0.96, 0.78, 0.075 + roof(0.96, 0.78).at[2]), (s * 0.96, 0.78, -0.01 + roof(0.96, 0.78).at[2])], 0.012, n=8)
    for i, x in enumerate((-0.46, 0.46) if panels else ()):                         # blow-off panels
        g = BU.on("top"); q = plate(cutcorners(rect(0.80, 0.56), 0.05), 0.024, 0.006).of("paint_b") + join([hexbolt(0.026, washer=False, paint="paint_b").move(a * 0.34, b * 0.22, 0.0235) for a in (-1, 0, 1) for b in (-1, 1)])
        p += q.on(place((x, 1.58, (BU.sides["top"][1] - BU.sides["top"][0][1] * 1.58) / BU.sides["top"][0][2]), BU.sides["top"][0]))
    p += tube([(0.0, 1.10, 0.76), (0.0, 1.10, 1.17)], 0.014, n=8).of("frame") + sbox(0.07, 0.07, 0.07, 0.01).move(0, 1.10, 1.16).of("frame")       # wind sensor
    if aerials:
        for x, l in ((0.84, 1.95), (-0.84, 1.45)):
            g = roof(x, 1.12).at if False else np.array((x, 1.16, roof(x, 1.16).at[2]))
            p += (turned([(0.055, -0.004), (0.055, 0.03), (0.035, 0.045), (0.030, 0.14), (0, 0.14)], n=14).of("cast") + tube([(0, 0, 0.13), (0, 0, 0.5), (0, 0.02, l * 0.7), (0, 0.09, l)], lambda t: 0.011 - 0.0075 * t, n=6, smooth=True).of("aerial")).move(*g)
    return p


def basket():
    """The frame behind the bustle."""
    p = Part()
    for z in (0.24, 0.40, 0.57): p += tube([(-0.92, 1.86, z), (-0.99, 2.02, z), (-0.99, 2.40, z), (0.99, 2.40, z), (0.99, 2.02, z), (0.92, 1.86, z)], 0.015, n=8, bend=0.05).of("frame")
    for x in np.linspace(-0.88, 0.88, 6): p += tube([(x, 1.90, 0.225), (x, 2.40, 0.225), (x, 2.40, 0.575)], 0.010, n=6, bend=0.02).of("frame")
    for s in (-1, 1): p += tube([(s * 0.99, 2.16, 0.235), (s * 0.99, 2.16, 0.575)], 0.010, n=6).of("frame")
    return p


def tarp(l, r, seed=0, turns=3):
    """A rolled tarpaulin along x with its straps."""
    g = np.random.default_rng(seed); a = np.linspace(0, 2 * np.pi, 28, False); xs = np.linspace(-l / 2, l / 2, 34); w = g.uniform(0, 6, 4); R = []
    at_ = (-l * 0.3, 0.0, l * 0.3)
    for x in xs:
        tie = sum(np.exp(-((x - q) / 0.05)**2) for q in at_); k = r * (1 - 0.13 * tie) * (1 + 0.030 * np.sin(3 * a + w[0] + 5 * x) + 0.025 * np.sin(7 * a + w[1] - 9 * x) + 0.02 * np.sin(23 * x + w[2] + 2 * a))
        R.append(np.stack([np.full(28, x), k * np.cos(a), k * np.sin(a) * 0.92], 1))
    p = loft(R).smooth(50).of("tarp")
    for q in at_: p += tube([(q, r * 0.885 * math.cos(t), r * 0.885 * 0.93 * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 20, False)], 0.008, closed=True, n=6).of("strap")
    return p


def pack(w, d, h, seed=0):
    """A soldier's pack: soft box, flap, two pockets, straps."""
    b = lambda a, c, e, r: remesh_soft(a, c, e, r, seed)  # noqa: E731
    p = b(w, d, h, 0.05).of("pack") + b(w * 0.40, d * 0.34, h * 0.45, 0.03).move(-w * 0.23, -d * 0.58, h * 0.10).of("pack") + b(w * 0.40, d * 0.34, h * 0.45, 0.03).move(w * 0.23, -d * 0.58, h * 0.10).of("pack")
    return p + join([strap([(x, -d * 0.50, h * 0.66), (x, -d * 0.515, h * 0.90), (x, -d * 0.35, h * 1.005), (x, d * 0.3, h * 1.005)], 0.028, 0.006) for x in (-w * 0.25, w * 0.25)])


def remesh_soft(w, d, h, r, seed):
    """A box whose sides bulge."""
    R = []
    for t in np.linspace(0, 1, 9):
        k = 1 - 0.16 * abs(2 * t - 1)**4; b = 0.035 * math.sin(math.pi * t); P = rounded(rect(w * k + b, d * k + b), min(r, 0.4 * min(w, d) * k), n=4); R.append(np.column_stack([P, np.full(len(P), h * t)]))
    return loft(R).smooth(60)


def stowage():
    """What the crew has tied on."""
    p = tarp(1.10, 0.115, 3).move(0.34, 2.27, 0.385) + tarp(0.95, 0.09, 5).of({"tarp": "tarp_b"}).turn(2).move(0.36, 2.06, 0.345) + pack(0.40, 0.24, 0.42, 1).turn(4).move(-0.48, 2.22, 0.235) + pack(0.36, 0.22, 0.38, 2).turn(90).move(-0.84, 2.14, 0.235)
    return p + tarp(0.78, 0.075, 8).of({"tarp": "tarp_b"}).turn(-5).move(0.30, 2.20, 0.555)


def marks():
    p = Part()
    for s in (1, -1):
        k = "side" if s > 0 else "side_r"; F = B.flat(k, 0.045); g = B.on(k, 0.045 + 0.065)
        p += number("31", 0.27).of("mark_w").move(s * -0.50, 0.03).on(g)
    return p


# ---------------------------------------------------------------- gun, frame of the trunnion
def mantlet():
    """The cradle with the cast shield that fills the opening: round the trunnions, a nose round the barrel, holes for the coaxial gun and the sight."""
    drum = xtube(0.255, -0.405, 0.405, chamfer=0.02, n=40)
    face = block(corners=[(x, y, z) for x in (-0.385, 0.385) for y, z in ((0.0, -0.235), (0.0, 0.245), (-0.36, -0.215), (-0.33, 0.215))] + [(x, -0.47, z) for x in (-0.25, 0.25) for z in (-0.145, 0.145)], round=0.030)
    c = fuse(drum, face, round=0.02)
    c = fuse(c, turned([(0, 0.20), (0.205, 0.20), (0.185, 0.60), (0.165, 0.66), (0, 0.66)], n=40).turn(90, "x"), round=0.035)
    c = carve(c, turned([(0, 0.5), (0.128, 0.5), (0.128, 1.0), (0, 1.0)], n=36).turn(90, "x").of("dark"), ytube(0.030, -1, -0.28, -0.285, 0.055, n=16).of("dark"), ytube(0.042, -1, -0.28, 0.275, 0.085, n=18).of("dark"), round=0.006)
    c = Part([n if n.stuff == "dark" else Part([n]).of("mantlet").nets[0] for n in c.nets])
    c += turned([(0, 0), (0.034, 0), (0.034, 0.02), (0.013, 0.022), (0.013, 0.20), (0.006, 0.20), (0.006, 0.05), (0, 0.05)], round=0, n=12).turn(90, "x").move(-0.285, -0.30, 0.055).of("gunsteel") + turned([(0, -0.02), (0.045, -0.02), (0.045, 0), (0, 0.006)], round=0, n=16).turn(90, "x").move(0.275, -0.335, 0.085).of("lens_coated")
    for x in (-0.30, 0.30): p = lifting_eye(0.030).turn(90).on(place((x, -0.16, 0.232), (0, -0.09, 1))); c += p
    return c + bolts_round(0.150, 10, 0.022, 0.0).turn(90, "x").move(0, -0.656, 0)


def barrel():
    """Tube, thermal sleeve in lengths with their bands, evacuator, collar with the mirror of the reference sight. It recoils."""
    L = [(0.50, 1.28, 0.112), (1.30, 1.92, 0.106), (2.62, 3.30, 0.094), (3.32, 3.96, 0.088)]
    t = turned([(0, 0.3), (0.095, 0.3), (0.095, 2.0), (0.080, 2.55), (0.072, GUN - 0.20), (0.094, GUN - 0.185), (0.094, GUN - 0.012), (0.082, GUN), (0.060, GUN), (0.060, GUN - 0.55), (0, GUN - 0.55)], round=[0, 0, 0, 0, 0, 0.004, 0.006, 0.004, 0.003, 0, 0], n=36).of("gunsteel")
    p = t
    for a, b, r in L:
        p += turned([(0.066, a), (r - 0.008, a), (r, a + 0.010), (r - 0.003, b - 0.010), (r - 0.010, b), (0.066, b)], closed=True, round=0, n=32).of("sleeve") + join([turned([(r - 0.012, q), (r + 0.006, q), (r + 0.006, q + 0.035), (r - 0.012, q + 0.035)], closed=True, round=0, n=32).of("steel_worn") + sbox(0.03, 0.045, 0.022, 0.004).turn(90, "x").move(0, -r - 0.002, q + 0.029).of("steel_worn") for q in (a + 0.05, b - 0.09)])
    p += turned([(0.066, 1.95), (0.085, 1.95), (0.125, 1.985), (0.142, 2.06), (0.142, 2.46), (0.125, 2.54), (0.085, 2.58), (0.066, 2.58)], closed=True, round=0.006, n=36).of("sleeve_b")
    p = p.turn(90, "x")
    return p + sbox(0.055, 0.10, 0.055, 0.006).move(0, -GUN + 0.10, 0.088).of("frame")
