"""What is mounted on the torso and the arms: openings with their insides, doors, hatch, windows, lamps, exhausts, weapons, steps, hoses, marks."""
from body import *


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


rung = rung_


def grip(w=0.22, high=0.07, r=0.011):
    return bar([(-w / 2, 0, -0.005), (-w / 2, 0, high), (w / 2, 0, high), (w / 2, 0, -0.005)], r, n=12) + join([disc(r * 2.2, 0.008, 0.002, n=20).move(s * w / 2).of("frame") for s in (-1, 1)])


def hinge_(w, r, stuff="cast", sides=(1, -1)):
    """Three knuckles on a pin along x with their two leaves."""
    k = join([xtube(r, a * w, b * w, chamfer=0.003, n=10) for a, b in ((-0.5, -0.19), (-0.17, 0.17), (0.19, 0.5))]).of(stuff) + xtube(r * 0.55, -0.53 * w, 0.53 * w, chamfer=0.002, n=8).of("steel")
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


# ---------------------------------------------------------------- hull
INTAKE = rect(0.40, 1.06, 0.03, at=(0.0, -0.04))
OUTLET = [rect(0.62, 0.86, 0.04, at=(x, 0.02)) for x in (-1.02, 1.02)]
FAN_AT, FAN_R = (0.0, 0.10), 0.56
VENT = rect(1.10, 0.46, 0.04, at=(-0.08, -0.02))
HATCH_R = 0.36


def hull():
    b = HULL.body().of("frame")
    tools = [hole_tool(INTAKE, HULL.on(k), 0.32) for k in ("rcorner", "rcorner_r")] + [hole_tool(P, HULL.on("rear"), 0.35) for P in OUTLET]
    b = carve(b, *tools, round=0.006)
    return b


PINIONS = {"a": 0.38, "b": -0.38}                            # the two geared motors under the hull: x; y = 0.86


def pinion():
    """One of them, with its bearing cover, round its own axis."""
    n, a = 12, []
    for i in range(n):
        for k, r in ((0.0, 0.105), (0.25, 0.105), (0.42, 0.150), (0.60, 0.150), (0.77, 0.105)):
            t = 2 * math.pi * (i + k) / n; a.append((r * math.cos(t), r * math.sin(t)))
    p = plate(np.array(a), 0.068).move(z=-0.16).of("steel") + turned([(0, -0.045), (0.07, -0.045), (0.085, -0.03), (0.085, 0.004), (0, 0.004)], n=16).move(z=-0.16).of("cast")
    return p + turned([(0.20, 0.0), (0.20, -0.05), (0.13, -0.085), (0, -0.085)], n=20, inside=True).move(z=0.006).of("cast")


def pinion_frame(x, yaw):
    """In the frame of the torso. It stands with a gap where the gear has a tooth (60 teeth against 12), so they mesh however far the torso is turned."""
    t = math.degrees(math.atan2(0.86, x))
    return T_(x, 0.86) @ R_(t + 180 - 5 * (6 * 0.51 - yaw - t) - 0.3, "z")


def hull_armour(cut=lambda p: p):
    """cut: what is done to the plates in front, where the cockpit comes out."""
    a = dict(stand=0.07, gap=0.028, thick=0.06, bolt=0.062)
    out = Part()
    for k, c, h in (("side", 0.20, ()), ("slow", 0.18, ()), ("stop", 0.18, ()), ("fcorner", 0.14, ()), ("rcorner", 0.16, [grown(INTAKE, 0.045)])):
        for q in (k, k + "_r"):
            m = -1 if q == "rcorner_r" else 1                    # beside the intake is no room for a bolt: two above it, one below
            out += clad(HULL, q, corner=c, holes=h, bolts=[(m * x, y) for x, y in ((0.10, 0.655), (-0.15, 0.665), (-0.05, -0.68))] if k == "rcorner" else "corners", **a)
    for k, c, h in (("rear", 0.20, [grown(P, 0.045) for P in OUTLET]), ("rlow", 0.16, ()), ("ftop", 0.16, [circle(HATCH_R + 0.05, n=32)]), ("top", 0.2, ()), ("front", 0.16, ()), ("flow", 0.16, ())):
        p = clad(HULL, k, corner=c, holes=h, **a)
        out += cut(p) if k in ("ftop", "front", "flow") else p
    return out


def hull_vents():
    p = Part()
    for k in ("rcorner", "rcorner_r"):
        g = HULL.on(k)
        p += (louvres(INTAKE, step=0.105, wide=0.12, lean=-38, sink=0.02, framed=False).move(z=0.02) + frame(INTAKE, 0.04, 0.13, round=0.008).of("paint_b")).on(g)
    for P in OUTLET:
        p += (louvres(P, step=0.115, wide=0.12, lean=38, sink=0.02, framed=False).move(z=0.02) + frame(P, 0.04, 0.15, round=0.008).of("paint_b")).on(HULL.on("rear"))
    return p


def engine_door():
    """Closes the way to the engine between the two outlets: hinged on one side, two latches on the other, a grip."""
    g = HULL.on("rear", 0.13)
    D = cutcorners(rect(0.98, 1.02, at=(0, 0.0)), 0.10)
    p = plate(D, 0.035, 0.008).of("paint_b")
    p += plate(cutcorners(rect(0.62, 0.30, at=(0.02, 0.24)), 0.05), 0.014, 0.005).move(z=0.034).of("paint_b")          # stiffening pads
    p += plate(cutcorners(rect(0.62, 0.30, at=(0.02, -0.24)), 0.05), 0.014, 0.005).move(z=0.034).of("paint_b")
    for y in (-0.32, 0.32):
        p += hinge_(0.20, 0.022).turn(90).move(-0.49, y, 0.024)
        p += latch(0.17).turn(-90).move(0.36, y, 0.034)
    p += grip(0.24).turn(90).move(0.40, 0.0, 0.034)
    return p.on(g)


def deck():
    """The hump over the engine: a round opening with the cooling fan on top, a vent on each side."""
    b = DECK.body(-0.004).of("frame")
    b = carve(b, hole_tool(circle(FAN_R, at=FAN_AT, n=48), DECK.on("top", -0.004), 0.34), *[hole_tool(VENT, DECK.on(k, -0.004), 0.30) for k in ("side", "side_r")], round=0.006)
    p = b
    a = dict(stand=0.0, gap=0.012, thick=0.05, bolt=0.05)
    p += clad(DECK, "top", corner=0.12, holes=[circle(FAN_R + 0.03, at=FAN_AT, n=48)], stuff="paint_b", **a)
    for k in ("side", "side_r"):
        p += clad(DECK, k, corner=0.12, holes=[grown(VENT, 0.03)], stuff="paint_b", **a)
    p += clad(DECK, "front", corner=0.10, stuff="paint_b", **a) + clad(DECK, "corner", corner=0, stuff="paint_b", bolts=None, **a) + clad(DECK, "corner_r", corner=0, stuff="paint_b", bolts=None, **a)
    return p + clad(DECK, "rear", corner=0.12, stuff="paint_b", **a)


def deck_fan():
    g = DECK.on("top", -0.004)
    x, y = FAN_AT
    p = fan(FAN_R - 0.03, blades=7, hub=0.28, pitch=30, deep=0.10, thick=0.006).of("steel").move(x, y, -0.20)
    p += xtube(0.035, -FAN_R, FAN_R).turn(35).move(x, y, -0.26).of("frame") + turned([(0, -0.32), (0.13, -0.32), (0.13, -0.18), (0, -0.18)], n=18).move(x, y).of("cast")
    for r in (0.14, 0.26, 0.38, 0.50):                           # guard: rings on four bars
        p += tube([(x + r * math.cos(t), y + r * math.sin(t), 0.045) for t in np.linspace(0, 2 * np.pi, 28, False)], 0.007, closed=True, n=6).smooth(80).of("frame")
    for t in range(4):
        p += tube([(-FAN_R - 0.02, 0, 0.052), (FAN_R + 0.02, 0, 0.052)], 0.010, n=6).smooth(80).turn(45 * t + 10).move(x, y).of("frame")
    p += ringof(FAN_R, FAN_R + 0.07, 0.10, 0.010, n=48).move(x, y, 0.0).of("paint_b") + bolts_round(FAN_R + 0.037, 12, 0.034, 0.099).move(x, y)
    p = p.on(g)
    p += louvres(VENT, step=0.10, wide=0.10, lean=40, sink=0.03).on(DECK.on("side", 0.0)) + louvres(VENT, step=0.10, wide=0.10, lean=40, sink=0.03).on(DECK.on("side_r", 0.0))
    return p


def stacks():
    """Two exhausts: flange on the hull, pipe, a perforated shield that keeps hands off, a rain flap that the gas holds open."""
    z0 = 2.08
    pipe = turned([(0, z0 - 0.15), (0.185, z0 - 0.15), (0.185, z0 + 0.42), (0.165, z0 + 0.45), (0.165, z0 + 1.38), (0.172, z0 + 1.38), (0.172, z0 + 1.43), (0.140, z0 + 1.43), (0.140, z0 + 0.75), (0, z0 + 0.75)], round=[0, 0, 0.01, 0.01, 0.004, 0.004, 0.005, 0.005, 0, 0], n=28)
    pipe = pipe.of("exhaust")
    p = pipe + turned([(0, z0 - 0.145), (0.30, z0 - 0.145), (0.30, z0 + 0.09), (0.285, z0 + 0.105), (0.17, z0 + 0.105), (0.17, z0 + 0.06), (0, z0 + 0.06)], n=26).of("cast") + bolts_round(0.243, 10, 0.040, z0 + 0.104)
    p += perforated(0.225, 0.006, z0 + 0.53, z0 + 1.15, 12, 3, 0.045, 0.145).of("steel_worn")
    for z in (z0 + 0.53, z0 + 1.15):
        p += turned([(0.158, z - 0.02), (0.234, z - 0.02), (0.234, z + 0.02), (0.158, z + 0.02), (0.158, z - 0.02)], n=28).of("frame")
    lid = turned([(0, 0), (0.185, 0), (0.185, 0.012), (0.12, 0.022), (0, 0.022)], n=26).of("exhaust").move(y=-0.20)
    arm = box(0.03, 0.30, 0.02, 0.004).move(0, 0.02, 0.012).of("frame") + turned([(0, -0.03), (0.045, -0.03), (0.045, 0.03), (0, 0.03)], n=12).turn(90, "y").move(0, 0.18, 0.02).of("cast")
    p += (lid + arm).turn(-52, "x").move(0, 0.195, z0 + 1.456) + xtube(0.016, -0.05, 0.05, y=0.195, z=z0 + 1.456, chamfer=0.003, n=8).of("steel") + box(0.10, 0.05, 0.07, 0.006).move(0, 0.187, z0 + 1.385).of("exhaust")
    return p.move(1.32, 1.42).both("x")


def hatch_lid():
    """The lid of the hatch as it lies shut, in the frame of its opening, with its half of the hinge."""
    lid = turned([(HATCH_R + 0.075, 0.105), (HATCH_R + 0.075, 0.150), (HATCH_R + 0.055, 0.170), (0.13, 0.185), (0.12, 0.185), (0, 0.185)], round=[0, 0.006, 0.01, 0.01, 0, 0], n=36).of("paint_b")
    under = turned([(0, 0.112), (HATCH_R + 0.055, 0.112), (HATCH_R + 0.075, 0.105)], n=36).of("rubber")
    lid += under + turned([(0, 0.18), (0.10, 0.18), (0.10, 0.215), (0.085, 0.225), (0, 0.225)], n=20).of("cast") + bolts_round(0.055, 5, 0.026, 0.224)
    lid += grip(0.26, 0.07).move(0, -0.22, 0.172)
    return lid + box(0.10, 0.14, 0.03, 0.006).move(0, HATCH_R + 0.02, 0.145).of("cast")


def brow():
    """On the slope above the cockpit: the rim of the hatch with its periscopes, two search lights, the hand rail at the end of the ladder."""
    g = HULL.on("ftop", 0.07)
    c = turned([(HATCH_R + 0.055, -0.09), (HATCH_R + 0.055, 0.10), (HATCH_R + 0.043, 0.112), (HATCH_R + 0.012, 0.112), (HATCH_R, 0.10), (HATCH_R, -0.09)], n=36).of("paint_b")
    p = c + hinge_(0.34, 0.032, sides=(1,)).move(0, HATCH_R + 0.10, 0.075) + box(0.32, 0.12, 0.10, 0.008).move(0, HATCH_R + 0.14, -0.01).of("paint_b")
    for a in (-90, -148, -32):                                   # vision blocks look over the rim to the front
        q = box(0.20, 0.11, 0.13, 0.010).of("paint_b") + plate(rect(0.15, 0.055, 0.006), 0.012, 0.003).turn(90, "x").move(0, -0.0552, 0.080).of("glass_dark")
        p += q.turn(a + 90).move((HATCH_R + 0.16) * math.cos(math.radians(a)), (HATCH_R + 0.16) * math.sin(math.radians(a)) * 0.80, 0.055)
    p += rung(0.60, 0.11).turn(90).move(1.33, 0.05, 0.055) + rung(0.60, 0.11).turn(90).move(0.86, 0.05, 0.055)
    p = p.on(g)
    for s in (1, -1):
        at_ = g.at + g.x * (s * 1.52) * (0.74 if s < 0 else 0.0) + g.x * (0.62 if s > 0 else 0) + g.y * -0.42
        p += (spot(0.105).on(place(at_ + np.array([0, -0.03, 0.26]), (0, -1, -0.12))) + box(0.10, 0.10, 0.115, 0.01).of("frame").on(place(at_ + g.z * 0.05 + np.array([0, 0.05, 0]), (0, 0, 1))))
    return p


def mast():
    """The sensor head: two lenses behind a hood, on a turning foot with its cable."""
    f = turned([(0.16, -0.12), (0.16, 0.04), (0.13, 0.06), (0.085, 0.07), (0.085, 0.24), (0, 0.24)], round=[0, 0.006, 0.006, 0.01, 0, 0], n=22).of("cast") + bolts_round(0.137, 8, 0.024, 0.045)
    B = Planes({"t": ((0, 0.1, 1), (0, 0, 0.56)), "b": ((0, 0, -1), (0, 0, 0.23)), "x": ((1, 0, 0.12), (0.25, 0, 0.35)), "f": ((0, -1, 0), (0, -0.20, 0)), "k": ((0, 1, 0.3), (0, 0.24, 0.35)), "c": ((1, 0.9, 0), (0.18, 0.20, 0))}, mirror=True)
    h = B.body().of("paint_b")
    h += plate(cutcorners(rect(0.56, 0.44), 0.06), 0.022, 0.006).turn(-6, "x").move(0, -0.06, 0.556).of("paint_a")
    front = place((0, -0.20, 0.40), (0, -1, 0))
    h += (lens(0.082).move(-0.10, 0.02) + lens(0.052).move(0.115, 0.04) + lens(0.034, "lens_red").move(0.115, -0.085)).on(front)
    cable = hose([(0.10, 0.20, 0.32), (0.16, 0.34, 0.22), (0.16, 0.36, 0.04), (0.16, 0.42, -0.10)], 0.016)
    return (f + h + cable).move(-1.16, -1.12, 2.24)


def antennas():
    p = Part()
    for x, l in ((1.05, 1.95), (0.80, 1.25)):
        z = 2.17 - 0.15 * (0.25 - 0.55) + 0.12
        q = turned([(0.065, 0), (0.065, 0.03), (0.045, 0.045), (0.035, 0.13), (0, 0.13)], n=14).of("cast") + tube(helix(0.022, 0.018, 7) + np.array([0, 0, 0.125]), 0.006, n=5).of("steel") if x > 1 else turned([(0.05, 0), (0.05, 0.05), (0.03, 0.06), (0.03, 0.26), (0, 0.26)], n=14).of("cast")
        q += tube([(0, 0, 0.12), (0, 0, 0.3), (0.0, 0.01, 0.12 + l * 0.6), (0.0, 0.05, 0.12 + l)], lambda t: 0.013 - 0.008 * t, n=6).smooth(80).of("rubber")
        p += q.move(x + 0.42, 0.10 if x > 1 else -0.28, z + (0.0 if x > 1 else 0.055) - 0.02)
    return p


def lifting():
    g = HULL.on("top", 0.13)
    return join([lifting_eye(0.085).turn(a).move(x, y, -0.003) for x, y, a in ((-1.42, -0.95, 60), (1.42, -0.95, -60), (-1.05, 1.18, 0), (1.05, 1.18, 0))]).on(g)


def smoke():
    """Three smoke tubes on each front corner."""
    out = Part()
    for k, s in (("fcorner", 1), ("fcorner_r", -1)):
        g = HULL.on(k, 0.13)
        q = plate(cutcorners(rect(0.40, 0.16), 0.03), 0.02, 0.004).of("cast")
        for i in (-1, 0, 1):
            t = turned([(0.052, 0.0), (0.052, 0.27), (0.058, 0.275), (0.058, 0.30), (0.041, 0.30), (0.041, 0.06), (0, 0.06)], n=16).of("frame") + turned([(0.0405, 0.255), (0.0, 0.265)], n=14).of("rubber")
            q += t.turn(-52, "x").turn(-12 * i, "z").move(0.125 * i, 0.0, 0.03)
            q += box(0.09, 0.09, 0.05, 0.006).move(0.125 * i, 0, 0.0).of("cast")
        out += q.move(0.0, 0.42).on(g)
    return out


def ladder():
    """From the stirrup under the hull up to the brow, on the left of the cockpit."""
    g = HULL.on("front", 0.13)
    p = join([rung().move(1.24, y, -0.002) for y in (-0.52, -0.22, 0.08, 0.38)]).on(g)
    s = bar([(1.07, -1.28, 0.10), (1.07, -1.30, -0.30), (1.41, -1.30, -0.30), (1.41, -1.28, 0.10)], 0.017, bend=0.04)
    return p + s + join([box(0.09, 0.07, 0.03, 0.004).move(x, -1.27, 0.02).of("frame") for x in (1.07, 1.41)])


# ---------------------------------------------------------------- cockpit
WIN_END = -1.98                                                  # y: the side panes with their frames end before the armour of the hull


def windows():
    """Outlines of the panes on their boards."""
    s = shrink(POD.flat("screen"), 0.085)
    ends = [(q.x[1], (WIN_END - q.at[1])) for q in (POD.on("sidewin"), POD.on("sidewin_r"))]      # on each board, where the hull begins
    w, wr = (clip2(shrink(POD.flat(k), 0.085), (e, 0), d) for k, (e, d) in zip(("sidewin", "sidewin_r"), ends))
    return {"screen": cutcorners(s, 0.05), "sidewin": cutcorners(w, 0.05), "sidewin_r": cutcorners(wr, 0.05)}


def shell():
    """The bare shell of the cockpit, hollow, with its openings for panes and lamps."""
    b = POD.body().of("paint_b")
    room = POD.body(-0.10).of("inside")
    b = carve(b, room)
    for k, P in windows().items():
        b = carve(b, hole_tool(P, POD.on(k), 0.22, "paint_b"), round=0.004)
    b = carve(b, *[turned([(0, -0.25), (0.100, -0.25), (0.100, 0.2), (0, 0.2)], n=30).of("frame").on(POD.on("nose").slide(x, 0.0)) for x in (-0.36, 0.36)], round=0.003)
    return b


def cockpit(p):
    for k in ("chin", "side", "side_r", "sidelow", "sidelow_r", "cornerlow", "cornerlow_r"):
        p += clad(POD, k, stand=0.0, gap=0.035, thick=0.035, corner=0.08 if k[:6] != "corner" else 0.05, bolt=0.045)
    for k, P in windows().items():
        g = POD.on(k)
        p += plate(grown(P, -0.004), 0.05).move(z=-0.075).of("glass_armour").on(g)
        p += frame(P, 0.028, 0.016, round=0.004).of("frame").on(g) + frame(grown(P, -0.0015), 0.018, 0.012, round=0.003, inwards=True).move(z=-0.0245).of("rubber").on(g)
        F = grown(P, 0.055)
        for i, (a, c) in enumerate(zip(F, np.roll(F, -1, 0))):   # bolts of the clamping frame
            n = int(np.linalg.norm(c - a) // 0.20)
            p += join([hexbolt(0.030, washer=False, turn=13 * i + 29 * j).move(*(a + (c - a) * (j + 0.5) / n), -0.002) for j in range(n)]).on(g)
    g = POD.on("nose")
    for x in (-0.36, 0.36):
        p += (spot(0.085).move(z=0.03) + ringof(0.098, 0.130, 0.03, 0.006, n=24).of("frame")).on(g.slide(x, 0.0).lift(0.0))
    g = POD.on("screen")                                         # wiper
    p += (turned([(0.028, 0), (0.028, 0.03), (0, 0.036)], n=12).of("cast") + bar([(0, 0, 0.026), (0.05, 0.28, 0.012)], 0.007, "frame", n=6, bend=0) + box(0.016, 0.46, 0.014, 0.003).turn(6).move(0.06, 0.28, -0.004).of("rubber")).on(g.slide(-0.05, -0.46).lift(-0.012))
    return p


# ---------------------------------------------------------------- weapons (frame of the elbow, left ones)
GUN = Planes({"t": ((0, 0, 1), (0, 0, -0.27)), "b": ((0, 0, -1), (0, 0, -0.98)), "x": ((1, 0, 0), (0.40, 0, 0)), "f": ((0, -1, 0.35), (0, -1.15, -0.62)), "k": ((0, 1, 0.2), (0, 0.86, -0.6)), "c": ((1, 0, 1), (0.40, 0, -0.40)), "d": ((1, 0, -1), (0.40, 0, -0.84))}, mirror=True)
BORE_Z = -0.62


def weapon_mount(z=-0.27):
    m = clevis(0.21, 0.385, 0.12, 0.33, wide=0.48).of("cast")
    m += plate(cutcorners(rect(0.70, 0.74), 0.08), 0.05, 0.01).move(z=z - 0.012).of("cast") + join([hexbolt(0.05, washer=False, turn=20 * i).move(x, y, z + 0.034) for i, (x, y) in enumerate([(a * 0.30, b * 0.31) for a in (-1, 1) for b in (-1, 1)])])
    m += bearing_cap(0.17, 0.05, 8).turn(90, "y").move(0.31).both("x")
    lever = lug(0.105, 0.045, 0.30, 0.34).move(x=0.083).both("x").move(0, EL_B[0], EL_B[1]).of("cast")
    m += xtube(0.10, -0.20, 0.20).of("steel") + ringof(0.106, 0.165, 0.0055, 0.001, n=30).turn(90, "y").move(0.1862).both("x").of("brass")      # the pin the arm turns on, a thrust washer on each side
    return m + lever + pin(0.26, 0.033).turn(90, "y").move(0, *EL_B)


def cannon():
    p = GUN.body().of("paint_b") + weapon_mount()
    a = dict(stand=0.02, gap=0.03, thick=0.04, bolt=0.045)
    for k in ("x", "x_r"):
        p += clad(GUN, k, corner=0.10, **a)
    p += clad(GUN, "f", corner=0.06, holes=[circle(0.19, at=(0, BORE_Z - GUN.on("f", 0.02).at[2]), n=28)], **a) + clad(GUN, "b", corner=0.12, **a) + clad(GUN, "k", corner=0.08, **a)
    # barrel in its cradle: sleeve with cooling slots, two recoil cylinders, muzzle brake with open sides
    out = lambda q: q.turn(90, "x").move(z=BORE_Z)  # noqa: E731
    p += out(turned([(0.178, 0.95), (0.178, 1.30), (0.165, 1.315), (0.165, 1.36)], n=30).of("cast"))
    sleeve = perforated(0.158, 0.010, 1.34, 2.14, 10, 3, 0.044, 0.19)
    p += out(sleeve.of("steel_worn")) + out(turned([(0.10, 2.13), (0.180, 2.13), (0.180, 2.23), (0.165, 2.245), (0.10, 2.245)], round=0.004, n=30).of("cast")) + out(bolts_round(0.145, 8, 0.028, 2.2445))
    p += out(turned([(0.118, 1.2), (0.112, 2.3), (0.090, 3.08), (0.090, 3.10)], n=24).of("gunsteel"))
    brake = turned([(0, 3.09), (0.112, 3.09), (0.150, 3.13), (0.150, 3.50), (0.135, 3.53), (0, 3.53)], round=[0, 0.004, 0.01, 0.008, 0.004, 0], n=30)
    brake = carve(brake, turned([(0, 3.0), (0.055, 3.0), (0.055, 3.7), (0, 3.7)], n=20).of("dark"), *[box(0.5, 0.17, 0.085, 0.012).move(0, 0, z) for z in (3.19, 3.33)])
    p += out(brake.of({"": "gunsteel"}))
    for s in (-1, 1):
        p += out((turned([(0, 1.0), (0.050, 1.0), (0.050, 1.86), (0.040, 1.87), (0.028, 1.87), (0.028, 2.14), (0, 2.14)], n=16).of("cyl_paint") + turned([(0, 2.10), (0.05, 2.10), (0.05, 2.16), (0, 2.16)], n=14).of("cast")).move(s * 0.215, 0.215))
        p += out(box(0.13, 0.13, 0.07, 0.01).move(s * 0.19, 0.18, 2.14).of("cast"))
        p += out(box(0.12, 0.10, 0.06, 0.008).move(s * 0.185, 0.185, 1.28).of("cast"))
    # feed cover on top, ejection opening on the inner side
    g = GUN.on("t")
    c = g.at[1]
    p += plate(cutcorners(rect(0.46, 0.44, at=(0.0, -0.70 - c)), 0.05), 0.045, 0.01).of("paint_a").on(g) + hinge_(0.30, 0.018).move(0, -0.45 - c, 0.02).on(g) + latch(0.13).turn(180).move(-0.12, -0.80 - c, 0.044).on(g)
    return p + ammo(c)


def ammo(c):
    """The box on two brackets beside the gun, and the jointed chute that lifts the rounds over into the feed cover."""
    x0 = 0.80
    B = Planes({"t": ((0, 0, 1), (x0, 0, -0.10)), "b": ((0, 0, -1), (x0, 0, -1.02)), "x": ((1, 0, 0), (x0 + 0.27, 0, 0)), "y": ((-1, 0, 0), (x0 - 0.27, 0, 0)), "f": ((0, -1, 0), (x0, -0.42, 0)), "k": ((0, 1, 0), (x0, 0.80, 0)),
                "fb": ((0, -1, -1), (x0, -0.32, -0.92)), "kb": ((0, 1, -1), (x0, 0.70, -0.92))})
    p = B.body().of("paint_b")
    p += folded(B, ["x"], stand=0.0, thick=0.022, gap=0.05, corner=0.08, stuff="paint_a") + folded(B, ["f", "fb"], stand=0.0, thick=0.022, gap=0.04, corner=0.05, stuff="paint_a") + folded(B, ["k", "kb"], stand=0.0, thick=0.022, gap=0.04, corner=0.05, stuff="paint_a")
    lid = plate(cutcorners(rect(0.60, 0.80), 0.05), 0.045, 0.01).move(x0, 0.43, -0.115).of("paint_a")
    p += lid + hinge_(0.40, 0.020).move(x0, 0.80, -0.088) + join([latch(0.15).turn(90, "x").turn(90).move(x0 + 0.29, y, -0.26) for y in (0.20, 0.62)]) + grip(0.26).turn(90, "y").turn(0).move(0, 0, 0).on(place((x0, 0.40, -0.075), (0, 0, 1)))
    for y in (-0.10, 0.52):
        p += box(0.30, 0.09, 0.12, 0.01).move(0.46, y, -0.74).of("cast")
    # chute: links along a curve, from the front end of the lid up and over to the gun
    way_ = curve([(x0, -0.22, -0.13), (x0, -0.30, 0.10), (x0 - 0.10, -0.46, 0.27), (x0 - 0.40, -0.62, 0.27), (x0 - 0.70, -0.70, 0.10), (0.05, -0.72, -0.20)], n=80)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(way_, axis=0), axis=1))]
    n = 19
    for i in range(n):
        u = (i + 0.5) / n * s[-1]
        q = np.array([np.interp(u, s, way_[:, k]) for k in range(3)]); e = np.array([np.interp(u + 0.02, s, way_[:, k]) for k in range(3)]) - q
        g = place(q, e, (0, -1, 0) if i < 0 else (0.35, -1, 0.0))
        L = s[-1] / n
        p += plate(cutcorners(rect(0.135, 0.30), 0.022), L * 0.72, 0.006, back="round").move(z=-L * 0.36).of("chute").on(g)
    p += tube(simple_line(way_, 0.004), 0.05, n=8, ends="open").of("rubber")
    p += (frame(rect(0.145, 0.31, 0.01), 0.03, 0.03, round=0.005).of("cast")).on(place((x0, -0.215, -0.10), (0, 0, 1), (0.35, -1, 0)))
    return p


TUBES = [(x, z) for z in (-0.52, -0.95) for x in (-0.345, 0.0, 0.345)]
RACK = Planes({"t": ((0, 0, 1), (0, 0, -0.27)), "b": ((0, 0, -1), (0, 0, -1.22)), "x": ((1, 0, 0), (0.56, 0, 0)), "f": ((0, -1, 0), (0, -1.40, 0)), "k": ((0, 1, 0), (0, 1.0, 0)), "c": ((1, 0, 1), (0.56, 0, -0.36)), "d": ((1, 0, -1), (0.56, 0, -1.12))}, mirror=True)


def launcher():
    b = RACK.body().of("paint_b")
    front = place((0, -1.40, 0), (0, -1, 0))
    b = carve(b, *[turned([(0, -1.0), (0.150, -1.0), (0.150, 0.2), (0, 0.2)], n=30).of("dark").move(x, z).on(front) for x, z in TUBES])
    p = b + weapon_mount()
    for i, (x, z) in enumerate(TUBES):
        p += (ringof(0.1515, 0.170, 0.022, 0.005, n=30).of("frame")).move(x, z).on(front)
        if i != 4:                                               # one tube has fired
            nose = turned([(0, -0.80), (0.1485, -0.80), (0.1485, -0.75), (0.128, -0.74), (0.128, -0.30), (0.118, -0.22), (0.085, -0.13), (0.045, -0.075), (0, -0.06)], round=[0, 0, 0, 0, 0, 0.03, 0.04, 0.02, 0], n=18)
            band = turned([(0.127, -0.345), (0.1312, -0.34), (0.1312, -0.31), (0.127, -0.305)], n=18).of("mark_o")
            p += (nose.of("missile") + band).move(x, z).on(front)
    # rear: caps that the blast throws open
    back = place((0, 1.0, 0), (0, 1, 0))
    for x, z in TUBES:
        p += (ringof(0.13, 0.166, 0.03, 0.006, n=28).of("frame") + turned([(0.135, 0.004), (0.125, 0.020), (0.03, 0.034), (0, 0.034)], n=24).of("steel_worn") + hinge_(0.12, 0.012).move(0, 0.165, 0.012)).move(-x, z).on(back)
    a = dict(stand=0.02, gap=0.035, thick=0.04, bolt=0.045)
    for k in ("x", "x_r"):
        p += clad(RACK, k, corner=0.12, **a)
    p += clad(RACK, "b", corner=0.10, **a)
    # the hatch in front, hinged along its upper edge, held open by two small cylinders
    y0, z0, open_ = -1.44, -0.245, 97
    lid = plate(cutcorners(rect(1.08, 0.96, at=(0, -0.50)), 0.11, only=(0, 1)), 0.045, 0.010, back="round").of("paint_a") + plate(cutcorners(rect(0.90, 0.78, at=(0, -0.50)), 0.10), 0.014, 0.004).turn(180, "y").move(z=0.001).of("rubber")
    lid += join([plate(rect(0.05, 0.80, at=(x, -0.48)), 0.035, 0.008).move(z=0.044).of("paint_a") for x in (-0.28, 0.28)])
    lid = lid.turn(90, "x")                                      # hangs from the hinge, its outer side to the front (-y)
    L = T_(0, y0, z0) @ R_(-open_)
    p += lid.put(L) + join([hinge_(0.20, 0.024).on(place((x, y0 + 0.02, z0 + 0.0), (0, 0, 1))) for x in (-0.36, 0.36)])
    for s in (-1, 1):
        A, E = np.array([s * 0.677, -0.85, -0.75]), at(L, (s * 0.677, 0.04, -0.25))      # outside of the side armour; 0.61 m when the hatch is shut, 0.98 m open
        p += cylinder(A, E, X * s, X * s, 0.026, 0.59, 0.41, pins=(0.10, 0.10))[0]
        p += box(0.030, 0.11, 0.11, 0.008).move(s * 0.635, -0.85, -0.805).of("cast")
        p += at_lug(L, s)
    return p


def at_lug(L, s):
    return box(0.125, 0.05, 0.08, 0.008).move(s * 0.587, 0.03, -0.29).of("cast").put(L)


# ---------------------------------------------------------------- hoses
def arm_hose_blocks():
    return join([box(0.10, 0.065, 0.065, 0.008).move(2.10 - 0.055, 0.62 + y, SHOULDER[2] - 0.633).of("cast") for y in (0.0, 0.095)])


def leg_hose_blocks():
    """The blocks they are screwed into, each in the frame of its link: pelvis, thigh, shin."""
    return dict(pelvis=join([box(0.075, 0.12, 0.075, 0.008).move(0.485 - 0.085 * i, 0.745, 0.5625 + 0.07 * i).of("cast") for i in (0, 1)]),
                thigh=box(0.62, 0.11, 0.16, 0.01).move(0, 0.405, -0.82).of("cast") + join([hexbolt(0.03, washer=False).turn(-90, "x").move(x, 0.458, -0.74) for x in (-0.10, 0.10)]),
                shin=box(0.52, 0.09, 0.13, 0.01).move(0, 0.285, -1.30).of("cast") + join([hexbolt(0.03, washer=False).turn(-90, "x").move(x, 0.328, -1.235) for x in (-0.05, 0.05)]))


# ---------------------------------------------------------------- marks: thin paint, 1 mm high, so that wear and light treat them as a layer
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


def torso_marks():
    p = badge(0.17).move(-1.32, 0.05).on(HULL.on("front", 0.1305))
    p += number("27", 0.17).of("mark_w").move(0.0, 0.24, 0.0135).on(HULL.on("rear", 0.165))
    p += stripes(0.09, 0.09, 5, 0.17).of("mark_o").move(0, -0.42).on(HULL.on("rear", 0.165))
    for k, x in (("side", -0.24), ("side_r", 0.24)):
        p += number("27", 0.20).of("mark_w").move(x, 0.0).on(POD.on(k, 0.0355))
    return p


def arm_marks(k):
    g = PAUL.on("out", 0.1105)
    p = number("27", 0.34).of("mark_w").move(0.0, 0.0)
    if k < 0:
        p = p.mirror("x")
    return p.on(g)


def knee_marks():
    return stripes(0.055, 0.20, 3, 0.115).of("mark_w").on(KNEE.on("front", 0.0855))
