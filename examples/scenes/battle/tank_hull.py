"""The hull: tub, sponsons, glacis with its blocks, deck, engine deck, skirts, and what is fixed to it. Frame of the tank."""
from tank_lib import *
import tank_gear as G

D = 1.56                                                          # the deck
U = Planes({"low": ((0, 0, -1), (0, 0, 1.08)), "top": ((0, 0, 1), (0, 0, D)), "glacis": ((0, -0.42, 1), (0, -3.52, 0.90)), "side": ((1, 0, 0.16), (1.64, 0, 1.10)), "rear": ((0, 1, 0.12), (0, 3.42, 1.15))}, mirror=True)
GL = U.on("glacis")
DRIVER = (0.0, -1.52)
IN_ = [(s * 0.60, 1.95, rect(0.98, 0.78, 0.02)) for s in (-1, 1)]
OUT = [(s * 0.60, 2.86, rect(0.98, 0.62, 0.02)) for s in (-1, 1)]
EX = rect(0.62, 0.20, 0.02)                                       # exhaust, left side
EXAT = U.sides["side"]
REAR = [rect(0.72, 0.34, 0.02, at=(x, 0)) for x in (-0.50, 0.50)]


def side_at(y, z, s=1, out=0.0):
    """A place on the side of the sponson."""
    n, d = U.sides["side"]; x = (d - n[2] * z) / n[0]
    return place((s * (x + out), y, z), (s * n[0], 0, n[2]))


def top(x, y, z=D, turn_=0):
    return place((x, y, z), UP, (-math.sin(math.radians(turn_)), math.cos(math.radians(turn_)), 0))


def rear_at(x, z, out=0.0):
    n, d = U.sides["rear"]; y = (d - n[2] * z) / n[1]
    return place((x, y + out, z), n)


def body():
    tub = block(corners=[(x, y, z) for x in (-0.988, 0.988) for y, z in ((-3.02, 0.46), (-3.52, 0.895), (-3.08, 1.074), (-3.0, 1.10), (3.30, 1.10), (3.40, 0.95), (3.12, 0.46))], round=0.012)
    b = fuse(tub, U.body(round=0.010), round=0.012).of("paint_a")
    hole = lambda x, y, r, z0: turned([(0, z0), (r, z0), (r, 2.2), (0, 2.2)], n=48).move(x, y).of("dark")  # noqa: E731
    tools = [hole(RINGAT[0], RINGAT[1], 0.90, 0.95), hole(*DRIVER, 0.27, 1.0)]
    tools += [plate(P, 1.0).move(x, y, D - 0.38).of("dark") for x, y, P in IN_ + OUT]
    tools += [hole_tool(EX, side_at(2.62, 1.40), 0.25)] + [hole_tool(P, rear_at(0, 1.33), 0.25) for P in REAR]
    b = carve(b, *tools, round=0.006)
    for a, c in (((-1.50, -3.06, 1.095), (1.50, -3.06, 1.095)), ((-1.55, -1.949, D), (1.55, -1.949, D))):           # seams of the glacis
        b += weld([a, c], 0.013).of("welds")
    return b + weld([(-0.97, -3.522, 0.897), (0.97, -3.522, 0.897)], 0.014)


def ring():
    """The fixed race on the deck, its bolts, and a rail that keeps splinters out of it."""
    r = turned([(0.905, -0.003), (1.05, -0.003), (1.05, 0.026), (1.035, 0.034), (0.905, 0.034)], closed=True, n=72).of("cast")
    return r.move(*RINGAT[:2], D) + bolts_round(1.00, 30, 0.028, 0.033).move(*RINGAT[:2], D)


# ---------------------------------------------------------------- in front
BLOCK = rect(0.455, 0.40)


def glacis(missing=((1, 1),), gone=()):
    """Add-on blocks on brackets. missing: (column, row) where only the brackets are left."""
    p = Part()
    for i in range(5):
        for j in range(3):
            x, y = (i - 2) * 0.485, 0.30 - 0.425 * j
            if j == 2 and i == 4: continue
            if j == 2: x += 0.2425 + 0.0; 
            if j == 2 and abs(x) > 0.8: continue
            if (i, j) in gone: continue
            if (i, j) in missing:
                q = join([tube([(a * 0.17, b * 0.14, -0.004), (a * 0.17, b * 0.14, 0.032)], 0.030, n=12) + tube([(a * 0.17, b * 0.14, 0.03), (a * 0.17, b * 0.14, 0.085)], 0.011, n=8) for a in (-1, 1) for b in (-1, 1)]).of("frame")
            else:
                q = armour(BLOCK, thick=0.070, stand=0.030, corner=0.05, bolt=0.034, edge=0.010, stuff="paint_b" if (i, j) in ((0, 1), (3, 0)) else "paint_a")
                q += plate(rect(0.30, 0.24), 0.008, 0.003).move(z=0.0695).of("paint_b" if (i, j) in ((0, 1), (3, 0)) else "paint_a")
            p += q.move(x, y).on(GL)
    return p


def lamps(broken=False):
    p = Part()
    for s in (-1, 1):
        g = land_gl(s * 1.40, -0.02)
        base = sbox(0.24, 0.16, 0.022, 0.005).of("frame").on(g)
        o = np.array((s * 1.40, g.at[1] - 0.02, g.at[2] + 0.155))
        p += base + sbox(0.05, 0.05, 0.09).of("frame").move(o[0], o[1] + 0.03, g.at[2] - 0.01)
        if not broken: p += spot(0.085).on(place(o, (0, -1, 0)))
        if not broken: p += lens(0.034, "lens_amber").on(place(o + (-s * 0.125, 0.03, -0.045), (0, -1, 0)))
        p += tube([(o[0] - s * 0.125, o[1] + 0.05, g.at[2] - 0.06), (o[0] - s * 0.125, o[1] + 0.05, o[2] - 0.03)], 0.014, n=8).of("frame") + xtube(0.040, o[0] - s * 0.125 - 0.03, o[0] - s * 0.125 + 0.03, o[1] + 0.05, o[2] - 0.045, n=12).of("frame")
        for dx in (-0.165, 0.125):                                # guard of bent bar, its feet on the glacis
            a = [land_gl(s * 1.40 + dx, v).at for v in (-0.17, 0.14)]
            p += tube([a[0], a[0] + (0, -0.02, 0.27), a[1] + (0, -0.06, 0.16), a[1]], 0.011, n=8, bend=0.05).of("frame")
        a = land_gl(s * 1.40, -0.17).at
        p += tube([a + (-0.165, -0.013, 0.17), a + (0.125, -0.013, 0.17)], 0.009, n=8).of("frame")
    return p


def land_gl(x, y):
    """A place on the glacis: x across, y up the slope from its middle."""
    return place(GL.at + GL.x * x + GL.y * y, GL.z)


def hooks():
    p = Part()
    for s in (-1, 1):
        e = plate(hullof([(0, 0.10, 0.062), (0, -0.04, 0.085)], 8), 0.05, 0.008, holes=[circle(0.034, at=(0, 0.10), n=16)], back="round").move(z=-0.025).turn(90, "y")
        g = place((s * 0.70, -3.285, 0.692), (0, -0.67, -0.74))
        p += sbox(0.17, 0.26, 0.022, 0.006).of("cast").on(g) + e.turn(90, "x").turn(180).move(0, 0, 0.085).of("cast").on(g) + join([hexbolt(0.030, washer=False).move(x, y, 0.021) for x in (-0.058, 0.058) for y in (-0.10, 0.10)]).on(g)
        g = rear_at(s * 0.72, 1.02)
        p += sbox(0.17, 0.20, 0.022, 0.006).of("cast").on(g) + e.turn(90, "x").turn(180).move(0, 0, 0.085).of("cast").on(g) + join([hexbolt(0.030, washer=False).move(x, y, 0.021) for x in (-0.058, 0.058) for y in (-0.075, 0.075)]).on(g)
    return p


def spare_links():
    g = place((0, -3.275, 0.682), (0, -0.656, -0.755))
    L = G.link_()
    p = join([L.turn(90).turn(180, "x").move(-0.304 + 0.152 * k, 0, 0.055) for k in range(5)])
    b = join([sbox(0.88, 0.035, 0.012, 0.003).move(0, y, 0.090) for y in (-0.12, 0.12)]) + join([tube([(x, y, -0.004), (x, y, 0.095)], 0.012, n=8) for x in (-0.415, 0.415) for y in (-0.12, 0.12)])
    return p.on(g) + b.of("frame").on(g)


def mudguards(front=True, rear=True):
    """Bent sheet before and behind the tracks, a stiffened lip outside, a rubber flap below."""
    p = Part()
    for on, P in ((front, [(-3.06, 1.098), (-3.33, 1.070), (-3.55, 0.945), (-3.625, 0.80)]), (rear, [(3.385, 1.13), (3.52, 1.11), (3.62, 1.00), (3.66, 0.86)])):
        if not on: continue
        P = np.array(P); f = P[-1]; d = unit(P[-1] - P[-2])
        c = rounded(P, 0.06, closed=False, n=4); t = unit(np.gradient(c, axis=0)); n = np.stack([-t[:, 1], t[:, 0]], 1) * 0.007
        q = slab_x(np.concatenate([c + n, (c - n)[::-1]]), 1.005, 1.655, 0.002).of("paint_a")
        lip = slab_x(np.concatenate([c + n * 2.4, (c - n * 5)[::-1]]), 1.648, 1.662, 0.002).of("paint_a")
        flap = slab_x(np.array([f + n[-1] * 2.1 - d * 0.07, f + n[-1] * 2.1 + d * 0.22, f + n[-1] * 0.9 + d * 0.22, f + n[-1] * 0.9 - d * 0.07]), 1.03, 1.63, 0.002).of("rubber")
        q += lip + flap
        for s in (-1, 1): p += q if s > 0 else q.mirror("x")
    return p


# ---------------------------------------------------------------- on top
def hatch_lid(r):
    """Shut, on z = 0, hinge towards +y."""
    l = turned([(0, 0.006), (r + 0.045, 0.006), (r + 0.045, 0.030), (r + 0.025, 0.045), (r * 0.45, 0.052), (r * 0.43, 0.058), (0, 0.058)], n=40).of("paint_a")
    l += turned([(0, 0), (r + 0.030, 0), (r + 0.030, 0.007), (0, 0.007)], n=32).of("rubber") + grip(0.17, 0.035, 0.009).move(0, -r * 0.72, 0.046)
    return l + sbox(0.16, 0.13, 0.022, 0.005).move(0, r + 0.055, 0.016).of("cast")


def hatch_inside(r):
    """What shows on the under side of an open lid: padding and the lock."""
    return turned([(0, 0.0), (r - 0.05, 0.0), (r - 0.03, -0.018), (r - 0.06, -0.035), (0, -0.035)][::-1], n=32).of("lining") + sbox(0.05, 0.22, 0.02, 0.004).move(0, -0.03, -0.055).of("steel_worn")


def driver(lid=True):
    x, y = DRIVER
    p = turned([(0.27, -0.02), (0.335, -0.02), (0.335, 0.012), (0.327, 0.018), (0.27, 0.018)], closed=True, n=40).of("paint_a").move(x, y, D)
    if lid: p += hatch_lid(0.27).move(x, y, D + 0.0185)
    p += hinge_(0.18, 0.016, sides=(1,)).move(x, y + 0.375, D)
    for a in (-32, 0, 32):
        q = sbox(0.165, 0.10, 0.085, 0.008).of("paint_b") + plate(rect(0.13, 0.045), 0.006, 0.002).turn(90, "x").move(0, -0.049, 0.045).of("glass_dark")
        p += q.turn(a).move(x + 0.435 * math.sin(math.radians(a)), y - 0.405 * math.cos(math.radians(a)) + 0.02, D - 0.002)
    return p


def frame_bars(P, n, r=0.008):
    """A welded mesh of bars that fills an outline."""
    lo, hi = P.min(0), P.max(0); m = max(2, round_((hi[1] - lo[1]) / (hi[0] - lo[0]) * n))
    p = join([sbox(0.010, hi[1] - lo[1], 0.022).move((lo[0] + (hi[0] - lo[0]) * (i + 0.5) / n), (lo[1] + hi[1]) / 2) for i in range(n)])
    return p + join([sbox(hi[0] - lo[0], 0.010, 0.014).move((lo[0] + hi[0]) / 2, lo[1] + (hi[1] - lo[1]) * (i + 0.5) / m, -0.008) for i in range(m)])


def round_(x): return int(math.floor(x + 0.5))


def engine_deck(open_=()):
    """Louvres in front, mesh behind, each in a hinged frame. open_: numbers of the frames that are gone."""
    p = Part()
    for k, (x, y, P) in enumerate(IN_ + OUT):
        if k in open_: continue
        fr = plate(grown(P, 0.055), 0.030, 0.007, holes=[grown(P, -0.02)]).of("paint_a")
        q = fr + (slats(grown(P, -0.018), 0.075, 0.009, 0.085, lean=-36).move(z=-0.040).of("paint_a") if k < 2 else frame_bars(grown(P, -0.018), 18).move(z=-0.004).of("frame"))
        q += join([hexbolt(0.024, washer=False, paint="paint_a").move(a * 0.515, b, 0.029) for a in (-1, 1) for b in (-0.26, 0, 0.26)])
        q += join([hinge_(0.14, 0.013, sides=(1,)).move(a * 0.28, P[:, 1].min() - 0.05, 0.018).turn(180, "z", (a * 0.28, P[:, 1].min() - 0.05, 0)) for a in (-1, 1)])
        p += q.move(x, y, D - 0.002)
    for s in (-1, 1):                                             # fuel filler, a lid beside the engine, lifting eyes
        p += (turned([(0, -0.003), (0.105, -0.003), (0.105, 0.016), (0.095, 0.022), (0.078, 0.022), (0.078, 0.040), (0.068, 0.046), (0, 0.046)], n=28).of("paint_a") + sbox(0.13, 0.024, 0.020, 0.005).move(z=0.045).of("steel_worn")).on(top(s * 1.34, 1.22, turn_=25 * s))
        p += (plate(cutcorners(rect(0.34, 0.74), 0.04), 0.014, 0.004).of("paint_a") + join([hinge_(0.11, 0.012, sides=(-1,)).turn(90).move(-0.165, y, 0.010) for y in (-0.24, 0.24)]) + join([latch(0.10).turn(90).move(0.10, y, 0.012) for y in (-0.22, 0.22)]) + grip(0.14, 0.035, 0.008).turn(90).move(0.03, 0, 0.012)).on(top(s * 1.35, 2.42))
        p += lifting_eye(0.045).turn(90).on(top(s * 1.38, 3.12)) + lifting_eye(0.045).turn(90 + 20 * s).on(top(s * 1.38, -1.72))
    return p


def tools():
    """On the left sponson and the right one: shovel, pick handle, crow bar in their clips."""
    wood = lambda a, b, r: tube([a, b], r, n=10).of("ash")  # noqa: E731
    z = D + 0.030
    p = wood((1.42, 0.05, z), (1.42, 1.02, z), 0.017) + plate(outline([(-0.10, 0), (0.10, 0), (0.09, 0.22), (0, 0.29), (-0.09, 0.22)], 0.01), 0.006, 0.002).turn(180).move(1.42, 0.06, z - 0.014).of("steel_worn")
    p += tube([(1.53, -0.35, z - 0.012), (1.53, 0.80, z - 0.012), (1.515, 0.90, z + 0.014)], 0.014, n=8).of("steel_worn")
    for y in (0.28, 0.82): p += sbox(0.20, 0.030, 0.008, 0.002).move(1.47, y, D - 0.001).of("frame") + tube([(1.445, y, D + 0.005), (1.445, y, z + 0.018), (1.395, y, z + 0.018), (1.395, y, D + 0.005)], 0.006, n=6, bend=0.012).of("frame") + tube([(1.552, y, D + 0.005), (1.552, y, z + 0.008), (1.508, y, z + 0.008), (1.508, y, D + 0.005)], 0.006, n=6, bend=0.010).of("frame")
    p += wood((-1.45, -0.10, z), (-1.45, 0.78, z), 0.018) + sbox(0.15, 0.075, 0.075, 0.008).move(-1.45, 0.80, D + 0.001).of("steel_worn")
    for y in (0.10, 0.55): p += tube([(-1.478, y, D - 0.003), (-1.478, y, z + 0.02), (-1.422, y, z + 0.02), (-1.422, y, D - 0.003)], 0.006, n=6, bend=0.012).of("frame")
    return p


def cable(s=1, sag=0.0):
    """A towing cable along the side above the skirts, its eyes hooked at both ends."""
    q = [side_at(y, z, s, 0.030).at for y, z in ((-2.28, 1.42), (-1.9, 1.475), (-1.0, 1.47), (0.0, 1.475), (1.0, 1.47), (1.72, 1.475), (1.98, 1.43))]
    p = tube(q, 0.0155, n=8, smooth=True).of("cable")
    for a, b in ((q[0], q[1]), (q[-1], q[-2])):
        d = unit(a - b); nn = side_at(0, 1.45, s).z
        p += tube([a - d * 0.11, a + d * 0.01], 0.024, n=10).of("steel_worn")
        t = np.linspace(0, 2 * np.pi, 16, False); e = np.cross(nn, d); c = a + d * 0.065
        p += tube([c + (np.cos(k) * d * 0.065 + np.sin(k) * e * 0.045) for k in t], 0.013, closed=True, n=7).of("steel_worn") + turned([(0, -0.032), (0.020, -0.032), (0.020, 0.018), (0.032, 0.018), (0.032, 0.028), (0, 0.028)], n=12).of("steel_worn").on(place(c, nn))
    for y in (-1.45, -0.45, 0.55, 1.45):
        g = side_at(y, 1.472, s); p += (sbox(0.045, 0.11, 0.010, 0.002) + tube([(0, -0.030, 0.0), (0, -0.030, 0.052), (0, 0.030, 0.052), (0, 0.030, 0.0)], 0.007, n=6, bend=0.016)).of("frame").on(g)
    return p


# ---------------------------------------------------------------- sides
SKY = [-2.46 + 0.985 * i for i in range(6)]
SKX, SK0, SK1 = 1.685, 0.64, 1.24


def skirt_plate(i, rich=True):
    """Number i on its own board: x to the back, y up, (0, 0) in the middle of its upper edge."""
    h, w = SK1 - SK0, 0.955; P = np.array([(-w / 2, -h), (w / 2, -h), (w / 2, 0), (-w / 2, 0)])
    if i == 0: P = np.array([(-w / 2, -h * 0.55), (-w / 2 + 0.25, -h), (w / 2, -h), (w / 2, 0), (-w / 2, 0)])
    if i == 5: P = np.array([(-w / 2, -h), (w / 2 - 0.42, -h), (w / 2, -h * 0.42), (w / 2, 0), (-w / 2, 0)])
    if i < 3:
        st = "paint_b" if i == 1 else "paint_a"
        p = plate(cutcorners(P, 0.045), 0.050, 0.009, back="round").of(st)
        Q = shrink(P, 0.085); p += plate(cutcorners(Q, 0.05), 0.020, 0.007).move(z=0.0495).of(st)
        W = shrink(P, 0.045); W = W[np.argsort(-np.linalg.norm(W - W.mean(0), axis=1))[:4]]
        return p + join([hexbolt(0.036, washer=False, turn=23 * k, paint=st).move(*q, 0.049) for k, q in enumerate(W)])
    st = "paint_a"
    p = plate(cutcorners(P, 0.03), 0.014, 0.004, back="round", step=0.08).of(st)
    for y in (-0.16, -0.40):
        x1 = w / 2 - 0.07 - (0.27 if i == 5 and y < -0.3 else 0)
        p = fuse(p, plate(slot(x1 + w / 2 - 0.07, 0.055, at=((x1 - w / 2 + 0.07) / 2, y)), 0.022, 0.010).move(z=0.006).of(st), round=0.004)
    return p


def skirt_frame(i, s=1, lean=0.0):
    """Board of skirt i: on the side s. lean: degrees it is pushed out at its lower edge."""
    a = math.radians(lean); n = np.array((s * math.cos(a), 0, math.sin(a)))
    return place((s * SKX, SKY[i], SK1), n)


def rail(s=1):
    """What the skirts hang from."""
    p = sbox(0.030, 5.90, 0.055, 0.006).move(1.668, 0.0, SK1 - 0.01).of("frame")
    for y in np.arange(-2.8, 2.9, 0.62): p += sbox(0.060, 0.050, 0.028, 0.005).move(1.640, y, SK1 + 0.005).of("frame")
    return p if s > 0 else p.mirror("x")


def skirt_hinges(i, s=1, rich=True):
    """Two hinges over the gap between rail and skirt. rich=False: one bar for the three knuckles, for the far side."""
    p = Part()
    for dy in (-0.30, 0.30):
        q = join([xtube(0.016, a, b, chamfer=0.002, n=8) for a, b in (((-0.07, -0.025), (-0.022, 0.022), (0.025, 0.07)) if rich else ((-0.07, 0.07),))]) + sbox(0.14, 0.060, 0.010, 0.002).move(0, 0.040, -0.006)
        q += join([hexbolt(0.020, washer=False).move(x, 0.046, 0.003) for x in ((-0.04, 0.04) if rich else (0.0,))])
        p += q.of("cast").on(place((s * 1.698, SKY[i] + dy, SK1 + 0.012), (s, 0, 0)))
    return p


def skirts(s=1, gone=(), bent=None):
    bent = bent or {}
    p = Part()
    for i in range(6):
        if i in gone: continue
        q = skirt_plate(i)
        if i in bent: q = move(q, bent[i])
        p += q.on(skirt_frame(i, s))
    return p


def curl(at, amount, seed=0):
    """Sheet that was caught by something: its lower corner at the end `at` (-1 front, 1 back) is pushed out."""
    def f(P):
        u = np.clip((P[:, 0] * at + 0.2) / 0.68, 0, 1); v = np.clip(-P[:, 1] / 0.6, 0, 1); k = amount * u**2 * v**1.5
        Q = P.copy(); Q[:, 2] += k + 0.012 * np.sin(5 * P[:, 0] + seed) * v; Q[:, 0] -= at * 0.35 * k * u; Q[:, 1] += 0.45 * k * v
        return Q
    return f


def side_things(s=1, exhaust=True):
    """Between skirts and deck."""
    p = Part()
    if s > 0:
        g = side_at(2.62, 1.40)
        p += (plate(grown(EX, 0.045), 0.035, 0.008, holes=[grown(EX, -0.006)]) + slats(grown(EX, -0.004), 0.058, 0.008, 0.07, lean=38).move(z=-0.02)).of("exhaust").on(g) + join([hexbolt(0.022, washer=False).move(x, y, 0.034) for x in (-0.33, 0.33) for y in (-0.09, 0.09)]).on(g)
    else:                                                         # the other side: a box for the track tools
        g = side_at(2.62, 1.40, s); q = sbox(0.78, 0.24, 0.10, 0.012).of("paint_a") + join([latch(0.09).turn(180).move(x, 0.075, 0.098) for x in (-0.22, 0.22)]) + join([hinge_(0.12, 0.011, sides=(1,)).turn(180).move(x, -0.085, 0.098) for x in (-0.25, 0.25)])
        p += q.on(g)
    for y in (-2.62, -2.44): p += lens(0.026, "lens_amber").on(side_at(y - 0.05, 1.20, s)) if y < -2.5 else Part()
    return p


def rear_things(lids=True):
    p = Part()
    g = rear_at(0, 1.33)
    for P in REAR:
        q = plate(grown(P, 0.045), 0.030, 0.007, holes=[grown(P, -0.006)]) + slats(grown(P, -0.004), 0.070, 0.008, 0.08, lean=38).move(z=-0.02)
        p += q.of("paint_a").on(g)
    for s in (-1, 1):
        p += (sbox(0.20, 0.13, 0.07, 0.01).of("frame") + (lens(0.038, "lens_red").move(-0.045, 0, 0.069) + lens(0.024, "lens_amber").move(0.055, 0, 0.069) if lids else Part())).on(rear_at(s * 1.42, 1.36))
        q = can(); p += q.move(0, -0.085 - 0.012, 0.0).turn(180).move(s * 1.15, 3.43, 1.17) + tube([(s * 1.15 - 0.19, 3.40, 1.20), (s * 1.15 - 0.19, 3.625, 1.20), (s * 1.15 + 0.19, 3.625, 1.20), (s * 1.15 + 0.19, 3.40, 1.20)], 0.011, n=8, bend=0.03).of("frame") + sbox(0.40, 0.22, 0.010, 0.002).move(s * 1.15, 3.52, 1.158).of("frame")
    p += (sbox(0.17, 0.26, 0.10, 0.01).of("paint_b") + hinge_(0.10, 0.010, sides=(1,)).turn(90).move(-0.07, 0, 0.099) + grip(0.08, 0.03, 0.006).turn(90).move(0.05, 0, 0.099)).on(rear_at(0, 1.27))
    # towing bar
    p += tube([(-0.52, 3.475, 0.985), (0.52, 3.475, 0.985)], 0.030, n=12).of("frame") + join([sbox(0.06, 0.08, 0.085, 0.006).move(x, 3.435, 0.95).of("frame") for x in (-0.38, 0.38)])
    return p


def marks():
    p = number("31", 0.17).of("mark_w").on(rear_at(0, 1.47, 0.0015)) if False else Part()
    g = skirt_frame(0, 1); p += stripes(0.05, 0.19, 3, 0.105).of("mark_w").move(0.06, -0.29, 0.0698).on(g)
    g = skirt_frame(0, -1); p += stripes(0.05, 0.19, 3, 0.105, lean=-0.35).of("mark_w").move(-0.06, -0.29, 0.0698).on(g)
    return p


def skirt_frame_r(i): return skirt_frame(i, -1)
