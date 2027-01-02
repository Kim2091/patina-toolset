"""The same tank burnt out: what was hit, blown open, torn off and burnt away. The pieces come from the same functions as those of the tank in service; only what fire and blast did is here."""
from tank_lib import *
import tank_gear as G
import tank_hull as H
import tank_turret as V
from patina.shape.press import move as moved

RIM = 0.272                                                       # a road wheel without its rubber
HULL = T_(0, 0, -0.187) @ R_(-1.9, "y") @ R_(0.7)                # it has sunk down on soft torsion bars, lower on the right
LOST = ("r", 3)                                                   # this wheel lies beside it
FLAT = lambda x, y: np.zeros(np.shape(x))  # noqa: E731


def wheel_at(side, i):
    """In the frame of the tank: on the track on the left, on the earth on the right."""
    s = 1 if side == "l" else -1
    return np.array([s * G.TX + 0.02, G.WHEELS[i][0], RIM + (G.LT if s > 0 else -0.012)])


def drops(side):
    """How much lower than usual each wheel hangs on the hull (here: less than nothing)."""
    B_ = np.linalg.inv(HULL); z = [at(B_, wheel_at(side, i))[2] for i in range(7)]
    if side == LOST[0]: z[LOST[1]] = 0.17                         # nothing holds this arm up
    return [G.WHEELS[i][1] - z[i] for i in range(7)]


def wound(g, r, seed, deep=0.5):
    """Tools for carve(): the way of a shell through a plate and the crater round it. On a Place."""
    k = np.random.default_rng(seed); a = np.arange(13) * 2 * np.pi / 13
    R = lambda q, e: np.column_stack([np.cos(a), np.sin(a)]) * (r * q * k.uniform(1 - e, 1 + e, 13))[:, None]  # noqa: E731
    hole_ = loft([np.column_stack([R(1, 0.1), np.full(13, z)]) for z in (-deep, 0.2)], smooth=False).of("dark")
    bowl = loft([np.column_stack([R(1.0, 0.1), np.full(13, -r * 0.55)]), np.column_stack([R(2.1, 0.22), np.full(13, 0.012)]), np.column_stack([R(2.4, 0.2), np.full(13, 0.15)])], smooth=False).of("torn")
    return [hole_.on(g), bowl.on(g)]


def scars(part, board, n, seed, wide=0.5):
    """Splinters went over the plate: short gouges round a hit."""
    k = np.random.default_rng(seed); out = []
    for _ in range(n):
        a, d = k.uniform(0, 2 * np.pi), k.uniform(0.16, wide); x, y = d * np.cos(a), d * np.sin(a); l = k.uniform(0.03, 0.09)
        out.append(block(corners=[(u * l, v * 0.010, 0.02) for u in (-1, 1) for v in (-1, 1)] + [(u * l * 0.6, 0, -0.010) for u in (-1, 1)], round=0).of("torn").turn(math.degrees(a)).move(x, y).on(board))
    return carve(part, *out)


def hull_body():
    g = H.side_at(-0.62, 1.37, -1)
    b = carve(H.body(), *wound(g, 0.060, 5), round=0.004)
    return scars(b, g, 9, 3)


def guards():
    def f(P):
        k = np.clip((-P[:, 0] - 0.9) / 0.7, 0, 1) * np.clip((-3.10 - P[:, 1]) / 0.5, 0, 1); Q = P.copy()
        Q[:, 2] += 0.20 * k**1.3 + 0.03 * np.sin(9 * P[:, 0]) * k; Q[:, 1] += 0.10 * k; return Q                # the blast lifted the one in front on the right
    return Part([type(n)(n.P, n.N, n.T, None, n.stuff) for n in moved(H.mudguards(), f).nets if n.stuff != "rubber"])


def driver():
    x, y = H.DRIVER
    lid = H.hatch_lid(0.27) + H.hatch_inside(0.27)
    return H.driver(lid=False) + lid.turn(7, "y").turn(50).move(x - 0.66, y + 0.02, H.D + 0.115) + tube([(x - 0.37, y + 0.02, H.D - 0.003), (x - 0.37, y + 0.02, H.D + 0.095), (x - 0.50, y + 0.02, H.D + 0.120)], 0.022, n=10).of("cast")


def deck():
    k = 2; x, y, P = (H.IN_ + H.OUT)[k]
    one = H.engine_deck(open_=(0, 1, 3)); rest_ = H.engine_deck(open_=(0, k))
    only = Part()                                                 # the frame behind on the right stands open on its hinges: blown up from below
    fr = plate(grown(P, 0.055), 0.030, 0.007, holes=[grown(P, -0.02)]).of("paint_a") + H.frame_bars(grown(P, -0.018), 18).move(z=-0.004).of("frame")
    y0 = P[:, 1].min() - 0.06
    def f(Q):
        R = Q.copy(); u = np.clip((Q[:, 1] - y0) / 0.8, 0, 1); R[:, 2] += 0.07 * u * np.sin(3 * Q[:, 0] + 0.6); return R
    only += moved(fr, f).turn(68, "x", (0, y0, 0)).move(x, y, H.D - 0.008)
    eng = join([box(0.84, 0.48, 0.20, 0.02).move(x_, y_, 1.176) + join([xtube(0.055, x_ + a - 0.07, x_ + a + 0.07, y_, 1.39, n=12) for a in (-0.26, 0, 0.26)]) for x_, y_, _ in H.IN_ + H.OUT])
    return rest_ + only + eng.of("cinder")


def skirts_r():
    """Right side: number 0 is still there, 1 hangs by one hinge, 4 is rolled up, the others lie about or are gone."""
    a, b = H.skirt_plate(1), moved(H.skirt_plate(4), H.curl(1, 0.42, 1))
    return H.skirt_plate(0).on(H.skirt_frame(0, -1)) + a.turn(-13, "z", (0.30, 0, 0)).move(0, -0.01).on(H.skirt_frame(1, -1, lean=5)) + b.on(H.skirt_frame(4, -1))


def skirts_l():
    return H.skirts(1, gone=(1, 4), bent={5: H.curl(1, 0.30), 3: H.curl(-1, 0.10, 2)})


def cable_r():
    """Torn from its clips behind, it hangs down to the earth."""
    g = lambda y, z, o=0.03: H.side_at(y, z, -1, o).at  # noqa: E731
    q = [g(-2.28, 1.42), g(-1.9, 1.475), g(-1.45, 1.475), g(-1.0, 1.44), g(-0.62, 1.15, 0.10), (-1.86, -0.38, 0.72), (-1.95, -0.25, 0.34), (-2.10, 0.0, 0.235), (-2.35, 0.42, 0.225)]
    p = tube(np.array(q), 0.0155, n=8, smooth=True).of("cable"); a = q[0]
    for y in (-1.45,): p += (sbox(0.045, 0.11, 0.010, 0.002) + tube([(0, -0.030, 0.0), (0, -0.030, 0.052), (0, 0.030, 0.052), (0, 0.030, 0.0)], 0.007, n=6, bend=0.016)).of("frame").on(H.side_at(y, 1.472, -1))
    t = np.linspace(0, 2 * np.pi, 16, False)
    return p + tube([np.array(a) + (0.0, 0.065 * math.cos(k) - 0.065, 0.045 * math.sin(k) - 0.02) for k in t], 0.013, closed=True, n=7).of("steel_worn")


# ---------------------------------------------------------------- turret
def turret_body():
    b = V.body(); n, d = V.BU.sides["top"]
    holes = [plate(rect(0.70, 0.46), 0.8).move(x, 1.58, 0.38).of("dark") for x in (-0.46, 0.46)]                     # the panels over the ammunition flew off
    return carve(b, *holes, round=0.004)


def modules():
    p = V.tiles("cheek", [0.02], stuff={0: "paint_b"}) + V.tiles("side", [-0.12], keep=(0,)) + V.tiles("cheek_r", [-0.02], keep=(0,))
    g = V.B.on("side_r", 0.110)
    q = V.tiles("side_r", [0.12], keep=(1,), bolts=None); F = q.nets[0]
    c = np.concatenate([n.P for n in q.nets]); mid = (c.min(0) + c.max(0)) / 2; l = land(q, mid + np.array((-1.0, 0.02, 0.02)), (1, 0, 0))
    q = Part([type(n)(n.P, n.N, n.T, None, "paint_a") for n in q.nets]).one()
    q = hit(q, l.at, (0.95, 0.25, -0.15), wide=0.27, deep=0.055, hole=0.10, stuff="torn", seed=4)
    return p + scars(q, l, 7, 8, 0.38)


def cupolas():
    c = V.cupola(V.CMD, lid=False) + V.cupola(V.LDR, lid=False, scopes=0); h = 0.0835
    lid = (H.hatch_lid(0.275) + H.hatch_inside(0.275)).move(z=h).turn(-108, "x", (0, 0.365, 0.085))
    return c + lid.on(V.roof(*V.CMD))


def sag(part, k=1.0, seed=0):
    """Thin bars that went soft in the heat."""
    def f(P):
        u = np.clip((P[:, 1] - 1.95) / 0.5, 0, 1); Q = P.copy()
        Q[:, 2] -= k * u**1.5 * (0.10 + 0.07 * np.sin(2.1 * P[:, 0] + seed)); Q[:, 1] += k * 0.05 * u * np.sin(3.0 * P[:, 0] + 1 + seed); return Q
    return moved(part, f)


def leftovers():
    """Of the stowage: ash, the hoops of a pack, a can that burst."""
    p = V.tarp(1.00, 0.070, 3).pick("tarp").of("cinder").move(0.34, 2.22, 0.285) + V.tarp(0.50, 0.060, 5).pick("tarp").of("cinder").turn(38).move(-0.50, 2.16, 0.285)
    return p + moved(can("frame"), lambda P: P * (1, 1 + 0.5 * np.clip(P[:, 2] * 2.5, 0, 1)[:, None][:, 0], 1) if False else np.column_stack([P[:, 0] * (1 - 0.15 * np.sin(8 * P[:, 2])), P[:, 1] * (1 + 0.55 * np.sin(np.pi * np.clip(P[:, 2] / 0.4, 0, 1))), P[:, 2]])).turn(14, "y").turn(70).move(-0.78, 2.14, 0.23)


def bin_r():
    """The bin on the right burst: no lid, its front bulged."""
    _, g = V.bin_(-1); w, h, d = 0.86, 0.40, 0.19
    b = carve(box(w, h, d, 0.014).of("paint_a"), sbox(w - 0.03, h, d - 0.03).move(0, 0.03, 0.014).of("dark"))
    return moved(Part([n if n.stuff == "dark" else Part([n]).of("paint_a").nets[0] for n in b.nets]), lambda P: P + np.column_stack([np.zeros(len(P)), np.zeros(len(P)), 0.05 * np.clip(P[:, 2] / d, 0, 1) * np.clip(P[:, 1] / h + 0.5, 0, 1) * (1 + 0.6 * np.sin(5 * P[:, 0]))])).on(g)


def turret_rest():
    """Lifted by the burning charges and set down askew on its race: the side towards the film's camera stands up."""
    M = T_(RINGAT[0] + 0.03, RINGAT[1] + 0.03, 0) @ R_(-15, "z") @ R_(-3.0) @ R_(6.5, "y")
    P = np.concatenate([n.P for n in V.body().nets]) @ M[:3, :3].T + M[:3, 3]
    out = (np.hypot(P[:, 0] - RINGAT[0], P[:, 1] - RINGAT[1]) > 0.905) & (np.hypot(P[:, 0] - RINGAT[0], P[:, 1] - RINGAT[1]) < 1.06)
    deck_ = (abs(P[:, 0]) < 1.55) & (P[:, 1] > -1.9) & (P[:, 1] < 3.3) & ~(np.hypot(P[:, 0] - RINGAT[0], P[:, 1] - RINGAT[1]) < 1.06)
    M[2, 3] = max(H.D + 0.040 - P[out, 2].min(), H.D + 0.010 - P[deck_, 2].min())
    return M


# ---------------------------------------------------------------- on the earth
THROWN = [(-1.34, -2.62), (-1.44, -3.6), (-1.98, -4.45), (-2.90, -4.72), (-3.72, -4.15), (-3.85, -3.0), (-3.40, -1.8), (-2.72, -0.6), (-2.85, 0.9), (-3.30, 2.1), (-4.0, 2.9)]


def thrown(ground=FLAT):
    """The right track on the ground, its inner side up. ground(x, y): height of the earth in the frame of the tank."""
    q = evenly(curve(np.array(THROWN), step=0.02), step=G.PITCH); s = np.arange(len(q)) * G.PITCH
    z = ground(q[:, 0], q[:, 1]) + G.LT - 0.006 + np.maximum(0, np.sin(1.9 * s + 0.6) * np.sin(0.7 * s)) * 0.045
    P = np.column_stack([q, z]); T = P[1:] - P[:-1]; e = 0.15; m = (P[1:] + P[:-1]) / 2; w = unit(np.column_stack([-T[:, 1], T[:, 0], np.zeros(len(T))]))
    w[:, 2] = (ground(*(m + e * w)[:, :2].T) - ground(*(m - e * w)[:, :2].T)) / 2 / e + 0.05 * np.sin(2.3 * s[1:] + 1)
    return copies(G.link_(pads=False), G.frames_of(m, T, -w))


def ash(ground=FLAT):
    """What is left of each tyre: a low heap of ash and wire round where the wheel stands."""
    p = Part(); k = np.random.default_rng(12)
    for side, s in (("l", 1), ("r", -1)):
        for i in range(7):
            x, y = s * (G.TX + 0.10) + k.uniform(-.04, .04), G.WHEELS[i][0] + k.uniform(-.06, .06); a = np.linspace(0, 2 * np.pi, 20, False); R = []
            w = k.uniform(0, 6, 3); f = lambda q: q * (1 + 0.16 * np.sin(2 * a + w[0]) + 0.10 * np.sin(5 * a + w[1]))  # noqa: E731,B023
            if s > 0: continue
            for q, z in ((0.36, -0.02), (0.30, 0.008), (0.20, 0.026), (0.10, 0.036), (0.02, 0.038)):
                X, Y_ = x + f(q) * np.cos(a) * 0.9, y + f(q) * np.sin(a) * 0.95; R.append(np.column_stack([X, Y_, ground(X, Y_) + z + 0.006 * np.sin(4 * a + w[2])]))
            p += loft(R).smooth(50)
    return p.of("cinder")


def lying(x, y, M, lift, ground=FLAT):
    """A matrix for a thing on the ground."""
    return T_(x, y, float(ground(np.array([x]), np.array([y]))[0]) + lift) @ M


def debris():
    return {"lost_wheel": G.road_wheel(rubber=False), "lost_lid": H.hatch_lid(0.275) + H.hatch_inside(0.275), "lost_skirt": moved(H.skirt_plate(3), H.curl(-1, 0.22, 3)), "lost_panel": moved(plate(cutcorners(rect(0.80, 0.56), 0.05), 0.024, 0.006, step=0.08).of("paint_b"), lambda P: P + np.column_stack([0 * P[:, 0], 0 * P[:, 0], 0.5 * P[:, 0]**2]))}


def debris_rest(ground=FLAT):
    return {"lost_wheel": lying(-2.13, 0.60, R_(20, "z") @ R_(83, "y"), 0.205, ground), "lost_lid": lying(-2.25, -2.9, R_(30, "z") @ R_(158), 0.065, ground), "lost_skirt": lying(-2.15, 1.95, R_(70, "z") @ R_(6), 0.01, ground), "lost_panel": lying(-4.7, -1.3, R_(-25, "z") @ R_(8), 0.035, ground)}


def ground_from(height, place_):
    """The world's height(x, y) as a ground in the frame of the tank that stands at place_."""
    M = np.asarray(place_, float)

    def g(x, y):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)); z = np.zeros(x.shape)
        for _ in range(4):
            w = np.stack([x, y, z], -1) @ M[:3, :3].T + M[:3, 3]; z = z + (height(w[..., 0], w[..., 1]) - w[..., 2]) / M[2, 2]
        return z
    return g
