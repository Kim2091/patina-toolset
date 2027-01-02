"""The battlefield round the walker: everything that stands and lies there. height(x, y), add_field(m). Metres; the walker stands at (0, 0) and looks to -y.

    from field import add_field, height, SMOKE        SMOKE: [(place, what)], the openings of the wreck, filled by stage.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import field_ruins
from field_ruins import splinter
from field_ground import black, clods, EYE, free, height, litter, net, tint
from field_lib import *

PRESETS = HERE.parents[2] / "presets"
SMOKE = []


def stuffs(m):
    p = lambda n: str(PRESETS / f"{n}.pat")  # noqa: E731
    m.stuff("field_earth", picture=str(HERE / "field_earth.pat"), size=2.4)
    m.stuff("field_concrete", picture=p("stained_concrete"), size=4.0)
    m.stuff("field_plaster", picture=p("stained_concrete"), size=2.9)
    m.stuff("field_brickwall", picture=p("red_brick_wall"), size=2.0)
    m.stuff("field_brick", picture=str(HERE / "field_brick.pat"), size=.5)
    m.stuff("field_rust", picture=p("scaling_rust"), size=.4)
    m.stuff("field_wood", picture=p("fence_boards"), size=2.0, two_sided=True)
    m.stuff("field_bag", picture=str(HERE / "field_bag.pat"), size=.4)
    m.stuff("field_rubble", picture=str(HERE / "field_rubble.pat"), size=1.2)
    m.stuff("field_brass", colour="#b08a45", rough=.34, metal=1)
    m.stuff("field_wire", colour="#1d1c1b", rough=.6)


# ---------------------------------------------------------------- obstacles of three steel beams
def hedgehog(seed=0, l=1.85):
    b, t, f = .15, .011, .016
    I = np.array([(-b / 2, -b / 2), (b / 2, -b / 2), (b / 2, -b / 2 + f), (t / 2, -b / 2 + f), (t / 2, b / 2 - f), (b / 2, b / 2 - f), (b / 2, b / 2), (-b / 2, b / 2), (-b / 2, b / 2 - f), (-t / 2, b / 2 - f), (-t / 2, -b / 2 + f), (-b / 2, -b / 2 + f)])
    beam = lambda a, e: sweep(I, [np.asarray(a, float), np.asarray(e, float)], up=(0, 0, 1) if abs(e[2] - a[2]) < .1 else (1, 0, 0))  # noqa: E731
    h, o = l / 2, b / 2 + .001                                       # they lie side by side, none runs through another
    p = beam((-h, o, 0), (h, o, 0)) + beam((0, -h, o), (0, h, o)).move(x=0) + beam((o + .0, -.0, -h), (o, 0, h)).move(x=b * .5, y=-b * .5 + 0)
    ears = [plate(outline([(-.24, -.24), (.24, -.24), (.24, .02), (.02, .24), (-.24, .24)]), .012, round=.002)]
    g = sum((bolt(.032).move(x, y, .012) for x, y in ((-.17, -.17), (.17, -.17), (-.17, .17), (.14, -.03))), ears[0])
    p = p + g.move(-.04, .05, b + .002) + g.turn(90, "x").move(-.0, .0 - .0, -.1).move(y=-.0)
    # on three of its six ends, as it stands when it is thrown down
    a = unit(np.array([1, 1, 1.0]))
    k = np.cross(a, (0, 0, -1.0)); ang = np.degrees(np.arctan2(np.linalg.norm(k), a @ (0, 0, -1.0)))
    return p.turn(ang, unit(k)).of("field_rust")


def obstacles():
    out = []
    base = hedgehog()
    for x, y, turn, tip, axis, tone in ((11, -3, 20, 0, "x", .95), (9.3, -8.7, 75, 27, "x", .8), (7.8, 4.6, 140, 0, "x", .9), (5.6, 10.5, 10, 50, "y", .7), (-15.8, 3.2, 50, 0, "x", .85), (-19.5, -.6, 100, 70, "x", .75)):
        p = base.turn(tip, axis).turn(turn)
        out.append(rest(p.tint(lambda P, t=tone: np.clip(t * (1 + .25 * fbm(P[:, 0] + P[:, 2], P[:, 1] + P[:, 2], .6, 3, .6, 3)), 0, 1)[:, None] * (1, .93, .88)), x, y, height, .13))
    return sum(out, Part()).one()


# ---------------------------------------------------------------- poles, wires, trees
def pole(x, y, lean, towards, high, arm=True, broken=None, seed=0):
    """A wooden pole with its cross-arm; gives it and the places of its insulators. broken: metres above the ground where it snapped, the upper part hangs beside it."""
    a = np.radians(towards)
    k = np.array([-np.sin(a), np.cos(a), 0])
    z = float(height(x, y))
    n = 16
    line = np.column_stack([np.zeros(n), np.zeros(n), np.linspace(-.6, broken or high, n)])
    r = .145 - .045 * np.clip(line[:, 2], 0, None) / high
    body = bar(line, r, 10, "field_wood")
    pins, iron = [], Part()

    def head(t):
        q = splinter(2.0, .09, .11, seed, (False, False)).move(-1.0, .165, t - .35)
        i = bar([(-.06, .11, t - .9), (-.55, .11, t - .41)], .015, 5, "field_rust") + bar([(.06, .11, t - .9), (.55, .11, t - .41)], .015, 5, "field_rust")
        ins = turned([(0, 0), (.018, 0), (.018, .08), (.05, .09), (.05, .13), (.03, .15), (.045, .17), (.03, .2), (0, .2)], n=10).of("field_wire")
        at = [(u, .165, t - .295) for u in (-.9, -.45, .45, .9)]
        return q, i + sum((ins.move(*p) for p in at), Part()), [(u, v, w + .18) for u, v, w in at]
    turn_ = lambda p: p.turn(towards - 90 + 35 * (seed % 3)).turn(lean, k).move(x, y, z)  # noqa: E731
    if broken is None:
        q, i, at = head(high)
        M = turning(lean, k) @ turning(towards - 90 + 35 * (seed % 3), "z")
        return turn_(body + q), turn_(i), [M @ np.array(p) + (x, y, z) for p in at]
    top = splinter(.9, .15, .15, seed + 1, (False, True)).turn(-90, "y").move(z=broken - .25)                          # the torn end
    low = turn_(body + top)
    up = bar(np.column_stack([np.zeros(8), np.zeros(8), np.linspace(0, high - broken, 8)]), np.linspace(.12, .1, 8), 10, "field_wood")
    q, i, at = head(high - broken)
    u = (up + q).turn(105, "x").turn(towards + 200).move(x + .5 * np.cos(a), y + .5 * np.sin(a), 0)
    v = i.turn(105, "x").turn(towards + 200).move(x + .5 * np.cos(a), y + .5 * np.sin(a), 0)
    P = np.concatenate([n_.P for n_ in u.nets])
    dz = float(np.max(height(P[:, 0], P[:, 1]) - P[:, 2])) - .04
    return low + u.move(z=dz), v.move(z=dz), []


def lay_wire(points, r=.011):
    """A wire that hangs free and lies on the earth where it gets there."""
    P = np.asarray(points, float)
    P[:, 2] = np.maximum(P[:, 2], height(P[:, 0], P[:, 1]) + r)
    return bar(P, r, 4, "field_wire", False)


def poles():
    wood, iron, wire = Part(), Part(), Part()
    a, ia, pa = pole(-26.5, 8.5, 9, 200, 8.6, seed=3)
    b, ib, pb = pole(-15.5, 17.5, 16, 70, 8.4, seed=4)
    c, ic, _ = pole(3.6, 17.2, 6, 20, 8.4, broken=3.4, seed=5)
    wood, iron = a + b + c, ia + ib + ic
    for k, (p, q) in enumerate(zip(pa, pb)):
        if k in (0, 1, 3):
            wire += lay_wire(hanging(p, q, (1.9, 2.6, 1.3, 3.4)[k], 28))
    g = rng_(8)
    for k, p in enumerate(pb):                                   # torn off on the other side: they hang down and trail over the ground
        if k != 2:
            d = np.array([12.0 + 2 * k, -3.0 + 1.5 * k])
            t = np.linspace(0, 1, 46)
            fall = (p[2] + .3) * np.minimum(1, (t / .38))**.62
            xy = p[:2] + t[:, None]**1.5 * d + np.column_stack([fbm(t * 5, t * 0 + k, 1, 2, .5, 71), fbm(t * 5, t * 0 + k + 4, 1, 2, .5, 72)]) * (t[:, None] > .3) * .9
            wire += lay_wire(np.column_stack([xy, p[2] - fall]))
    for p in pa[:2]:
        t = np.linspace(0, 1, 30)
        wire += lay_wire(np.column_stack([p[0] - 2.6 * t**2 - 2 * t**4, p[1] - 1.4 * t**2 + 1.5 * t**3, p[2] - (p[2] + .5) * np.minimum(1, t / .6)**.7]))
    return wood.one(), iron, wire.one()


def tree(x, y, high, seed, r0=.26):
    """What shells leave of a tree: a trunk, torn off, with stumps of its boughs."""
    g, n, k = rng_(seed), 18, 14
    t = np.linspace(0, 1, n)
    axis = np.column_stack([.5 * fbm(t * 2, t * 0 + seed, 1, 2, .5, 1) * t * high * .12 + g.normal(0, .05) * t * high, .5 * fbm(t * 2, t * 0 + seed + 5, 1, 2, .5, 2) * t * high * .12 + g.normal(0, .05) * t * high, t * high - .25])
    f = np.arange(k) * 2 * np.pi / k
    rad = r0 * (1 - .42 * t[:, None]) * (1 + .5 * np.exp(-t[:, None] * high / .35)) * (1 + .10 * fbm(f[None] * 2, t[:, None] * high * .25, 1, 2, .5, seed))
    P = axis[:, None] + np.stack([rad * np.cos(f), rad * np.sin(f), np.zeros_like(rad)], -1)
    P[-1, :, 2] += g.uniform(-.2, .25, k) + .55 * np.maximum(0, np.cos(f - g.uniform(0, 6)))**2
    S = Loose()
    for a, b in zip(P, P[1:]):
        S.quad(a, np.roll(a, -1, 0), np.roll(b, -1, 0), b)
    mid = np.tile(axis[-1] - (0, 0, .25), (k, 1))
    S.quad(P[-1], np.roll(P[-1], -1, 0), mid, mid + 1e-4)
    p = S.part("field_bark").smooth(50)
    for _ in range(int(g.integers(3, 6))):
        h, a, l = g.uniform(.45, .93), g.uniform(0, 2 * np.pi), g.uniform(.4, 2.1)
        o = np.array([np.interp(h, t, axis[:, i]) for i in range(3)])
        d = np.array([np.cos(a), np.sin(a), g.uniform(.2, .9)])
        line = curve(np.array([o, o + d * l * .5 + (0, 0, .05 * l), o + d * l * (1, 1, 1.25) + g.normal(0, .12 * l, 3)]), n=7)
        p += bar(line, np.linspace(.085, .03, 7) * (r0 / .26), 7, "field_bark")
    return p.tint(lambda P: np.clip(.75 - .45 * smooth(.5, 1.0, P[:, 2] / high) + .2 * fbm(P[:, 0] * 3 + P[:, 1] * 3, P[:, 2], .8, 3, .6, 4), .1, 1)[:, None] * (1, .95, .9)).move(x, y, float(height(x, y)))


TREES = [(-31, 14, 5.2, 1), (-24.5, 27, 4.0, 2), (-12.6, 21.5, 3.2, 3), (-54, 30, 6.5, 4), (-60, 47, 5.5, 5), (-19, 52, 6.8, 6), (-11.5, 60, 5.5, 7), (6, 46, 6.0, 8), (-33.5, 3.5, 2.6, 9), (-70, 38, 6.0, 10), (12, 27, 3.8, 11), (-29, 66, 6.5, 12)] + [(float(x), float(y), float(h), 20 + i) for i, (x, y, h) in enumerate(zip(rng_(4).uniform(-95, 5, 16), rng_(5).uniform(68, 100, 16), rng_(6).uniform(3, 8, 16)))]


# ---------------------------------------------------------------- small things
def sandbag(seed):
    """Half full, flat where it lies: one end sewn flat, the other gathered and tied with its ear beyond the cord."""
    r, n, k = rng_(seed), 24, 22
    t = np.r_[np.linspace(0, .80, 17), .84, .865, .885, .905, .93, .965, 1.0]
    wide = np.interp(t, [0, .05, .16, .5, .74, .86, .885, .93, 1], [.150, .158, .168, .172, .155, .060, .026, .052, .066])
    high = np.interp(t, [0, .03, .14, .5, .74, .86, .885, .93, 1], [.007, .024, .076, .088, .074, .042, .022, .018, .012]) * r.uniform(.88, 1.06)
    f = np.arange(k) * 2 * np.pi / k
    s = lambda v, e: np.sign(v) * abs(v)**e  # noqa: E731
    x = (t - .46) * .64
    y, z = s(np.cos(f), .75)[None] * wide[:, None], s(np.sin(f), .8)[None] * high[:, None]
    z = np.where(z < 0, z * .75, z)                              # it has settled on its lower side
    X = np.repeat(x[:, None], k, 1)
    body = smooth(.02, .2, t)[:, None] * smooth(.9, .75, t)[:, None]
    lump = fbm(X * 5 + 9 * seed, y * 6, 1, 2, .5, seed + 5) * .014 + fbm(X * 15 + 9 * seed, y * 11, 1, 2, .5, seed + 6) * .005
    z = z + body * lump * np.where(z > 0, 1, .4)
    pleat = (np.exp(-((t - .84) / .07)**2))[:, None] * np.cos(f * 7 + seed) * .006       # gathered cloth runs towards the cord
    y, z = y + pleat * np.cos(f), z + pleat * np.sin(f)
    y = y + .020 * r.normal() * np.sin(X * 6) + .014 * r.normal() * X / .3
    z = z - .034 * (abs(X) / .3)**2.2                            # its ends hang down over the one below
    P = np.stack([X, y, z], -1)
    S = Loose()
    for a, b in zip(P, P[1:]):
        S.quad(a, np.roll(a, -1, 0), np.roll(b, -1, 0), b)
    i = np.arange(1, k - 1)
    S.flat(P[0], np.stack([0 * i, i + 1, i], 1), (-1, 0, 0)); S.flat(P[-1], np.stack([0 * i, i, i + 1], 1), (1, 0, 0))
    q = S.part()
    m = q.nets[0]
    c = np.cross(m.P[m.T[:, 1]] - m.P[m.T[:, 0]], m.P[m.T[:, 2]] - m.P[m.T[:, 0]])
    if (c * m.P[m.T].mean(1)).sum() < 0:
        q = q.flip()
    return q.smooth(60).one()


def sandbags():
    """A low breastwork in a bow, half of it knocked over."""
    g, out = rng_(12), []
    B = [sandbag(k) for k in range(5)]
    c, R = np.array([12.9, -10.9]), 2.9
    rows = []
    for k in range(5):
        for i in range(13):
            a = np.radians(100 + (i + .5 * (k % 2)) * 11.5)
            u = (i + .5 * (k % 2)) / 12
            if k * .125 < .60 * (1 - smooth(.35, .8, u + .1 * g.random())) or (k == 0 and u < .9):
                rows.append((c[0] + R * np.cos(a), c[1] + R * np.sin(a), k, a + np.pi / 2))
    at = np.array([(x, y, float(height(x, y)) + .050 + .112 * k) for x, y, k, _ in rows])
    yaw = np.array([a for *_, a in rows]) + g.normal(0, .09, len(rows))
    Rm = np.array([turning(np.degrees(a), "z") @ turning(g.normal(0, 4), "x") @ turning(g.normal(0, 4), "y") for a in yaw])
    which = g.integers(0, 5, len(at))
    n = 13                                                       # fallen ones
    a = np.radians(g.uniform(170, 250, n)); d = R + g.normal(.1, .6, n)
    low = np.column_stack([c[0] + d * np.cos(a), c[1] + d * np.sin(a)])
    Rl = np.array([turning(g.uniform(0, 360), "z") @ turning(g.normal(0, 14), "x") @ turning(g.normal(0, 10), "y") for _ in range(n)])
    wl = g.integers(0, 5, n)
    shade = lambda q: (lambda P: np.clip(.72 + .28 * fbm(P[:, 0] * 2, P[:, 1] * 2 + P[:, 2] * 3, .5, 4, .62, 5) - .25 * smooth(.10, -.05, P[:, 2] - height(P[:, 0], P[:, 1])), .2, 1)[:, None] * (1, .96, .9))  # noqa: E731
    for k, b in enumerate(B):
        out.append(many(b, at[which == k], Rm[which == k], 1.0, "field_bag"))
        out.append(many(b, low[wl == k], Rl[wl == k], 1.0, "field_bag", None, height, .12))
    return sum((p for p in out if p.nets), Part()).one().tint(shade(0))


def casings():
    g = rng_(3)
    c = turned([(0, 0), (.0135, 0), (.015, .0015), (.015, .004), (.0125, .005), (.0125, .0075), (.0148, .010), (.0138, .086), (.0105, .097), (.0102, .12), (.0088, .12), (.0088, .05), (0, .05)], round=0, n=14).move(z=-.06).one().turn(90, "y")
    x, y = g.normal(-3.0, .62, 90), g.normal(-1.15, .75, 90)
    ok = np.flatnonzero(free(x, y, .05))[:44]
    return many(c, np.column_stack([x[ok], y[ok]]), np.array([turning(g.uniform(0, 360), "z") @ turning(g.normal(0, 7), "y") for _ in ok]), 1.0, "field_brass", np.repeat(g.uniform(.7, 1, len(ok))[:, None], 3, 1), height, .08)


def debris():
    """Torn plate, pipes, planks, a charred beam in the foreground."""
    g, iron, wood, conc = rng_(21), [], [], []
    wood.append(rest(field_ruins.splinter(3.1, .19, .21, 5, (True, True)).turn(-7, "y").turn(9, "x").turn(158).tint(lambda P: np.clip(.30 + .35 * smooth(-.3, .5, fbm(P[:, 0], P[:, 1] + P[:, 2], .6, 3, .6, 6)), 0, 1)[:, None] * (1, .95, .9)), 9.3, -14.2, height, .10))
    for x, y, l, t in ((3.2, -10.2, 1.6, 30), (-5.5, -13.5, 2.2, 75), (13.6, -6, 1.3, 110), (-8, 3.6, 2.4, 10), (6.3, 1.9, 1.9, 200), (-19, 8, 2.6, 300)):
        wood.append(rest(field_ruins.splinter(l, .15, .035, int(x * 10 + 500), (True, True)).turn(g.uniform(-9, 9), "y").turn(t), x, y, height, .04))
    x, y = g.uniform(-16, 13, 64), g.uniform(-17, 10, 64)
    x[:26], y[:26] = g.normal(-7, 3.5, 26), g.normal(-8.5, 2.8, 26)
    ok = free(x, y, .3) & (np.hypot(x - EYE[0], y - EYE[1]) > 8)
    for i, (u, v) in enumerate(zip(x[ok], y[ok])):               # splinters of steel, curled
        s = g.uniform(.12, .62)
        a = np.sort(g.uniform(0, 2 * np.pi, 9)); R = g.uniform(.45, 1, 9)
        P, T = fill(np.column_stack([np.cos(a) * R * s, np.sin(a) * R * s * .6]), (), s * .28)
        z = s * .5 * fbm(P[:, 0] / s + i, P[:, 1] / s, 1.4, 2, .5, i) + .35 * P[:, 0]**2 / s * g.choice((-1, 1))
        p = plate_of(np.column_stack([P, z]), ccw(P, T), .006).smooth(35)
        iron.append(rest(p.turn(g.normal(0, 22), "x").turn(g.uniform(0, 360)).of("field_rust").tint(float(g.uniform(.45, .95)) * np.array([1, .95, .92])), u, v, height, .03))
    for x, y, l, t in ((6.6, -6.4, 1.7, 60), (-12.5, .8, 2.6, 130), (2.6, 7, 2.0, 20)):           # bent pipe
        q = curve(np.array([(0, 0, 0), (l * .5, .05, .02), (l * .8, .18, .25), (l, .45, .30)]), n=12)
        iron.append(rest(tube(q, .045, inner=.039, n=12).of("field_rust").turn(t), x, y, height, .03))
    for x, y, w, h, t, lean, k in ((9.9, -15.2, .62, .13, 20, 9, 3), (6.1, -8.9, .75, .14, 80, 12, 5), (-14.8, -1.2, 1.3, .2, 10, 15, 1), (3.3, 4.8, 1.0, .2, 50, 9, 6), (13.9, -8.6, .8, .14, 300, 16, 8), (2.2, -11.2, .5, .12, 30, 14, 9)):    # pieces of concrete with their bars
        c, r = slab_piece(w, w * .7, h, 820 + k, r=.007, tint=(.74, .70, .63))
        both = rest((c + r).turn(lean, "x").turn(t), x, y, height, .09, "field_rubble")
        conc.append(both.pick("field_rubble")); iron.append(both.pick("field_rust"))
    return sum(iron, Part()).one(), sum(wood, Part()).one(), sum(conc, Part()).one()


def dusty(p):
    """Concrete, mortar and bricks: dull, soil on what looks up and where they stand in the earth."""
    out = []
    for n in p.nets:
        dull = {"field_rubble": .74, "field_concrete": .70, "field_plaster": .70, "field_brick": .86}.get(n.stuff)
        if dull:
            C = (np.ones((len(n.P), 3)) if n.C is None else n.C) * dull
            x, y, z = n.P.T
            low = smooth(.45, .0, z - height(x, y)) * .55
            k = np.clip(np.maximum(smooth(.55, .95, n.N[:, 2]) * (.45 + .45 * fbm(x + z, y + z, .7, 3, .6, 61)), low), 0, .8)[:, None]
            n = Net(n.P, n.N, n.T, n.UV, n.stuff, C * (1 - k) + k * C.mean(1, keepdims=True) * (.98, .82, .64))
        out.append(n)
    return Part(out)


# ---------------------------------------------------------------- all of it
def add_field(m, fine=.085):
    """Adds everything to m. fine: metres of the net of the ground near the walker and the camera."""
    stuffs(m)
    m.stuff("field_bark", colour="#5c4f42", rough=.95, two_sided=True)
    add = lambda n, p: m.add(f"field_{n}", p)  # noqa: E731
    detail(.003)
    add("ground", lambda: net(fine))
    add("clods", clods)
    add("litter", litter)
    detail(.004)
    if m.wanted is None or any(w.startswith(("field_ru",)) for w in m.wanted):
        for k, v in field_ruins.parts().items():
            m.add(k, v)
    detail(.002)
    add("obstacles", obstacles)
    w, i, c = poles()
    add("poles_wood", w); add("poles_iron", i); add("poles_wire", c)
    add("trees", lambda: sum((tree(*t) for t in TREES), Part()).one())
    add("sandbags", sandbags)
    add("casings", casings)
    i, w, c = debris()
    add("debris_iron", i); add("debris_wood", w); add("debris_concrete", c)
    for q in m.parts:
        if q.name.startswith("field_") and q.name != "field_ground":
            q.part = sound(dusty(q.part))
    m.keep(*dict.fromkeys(n for n in m.asked if n.startswith("field_")))         # made with the triangles it needs; tidying a million of them takes minutes
    detail()
    return m
