"""What the tank runs on: wheels, sprocket, idler, rollers, arms, and a track of single links."""
from tank_lib import *

TX, LT = 1.32, 0.055                                              # middle of a track, thickness of a link (inside face to pad)
WHEELS = [(-2.16 + 0.72 * i, 0.38) for i in range(7)]
WR = 0.325
IDLER, SPROCKET, IR = (-2.95, 0.68), (2.93, 0.70), 0.27
ROLLERS = [(y, 0.885) for y in (-1.62, 0.02, 1.66)]
RR, TEETH, PITCH = 0.075, 12, 0.152


def track_line(sag=0.035, wheels=None, rim=WR, idler=IDLER, sprocket=SPROCKET, rollers=ROLLERS):
    """The line on which the wheels roll, closed, (y, z), counter-clockwise: along the ground to the back, up round the sprocket, back over the rollers."""
    from scipy.spatial import ConvexHull
    W = wheels or WHEELS
    SR = TEETH * PITCH / (2 * np.pi) - 0.017
    IDLER, SPROCKET, ROLLERS = idler, sprocket, rollers          # noqa: N806
    c = [(W[0][0], W[0][1], rim), (W[-1][0], W[-1][1], rim), (*IDLER, IR), (*SPROCKET, SR)]
    t = np.linspace(0, 2 * np.pi, 120, False)
    P = np.concatenate([np.stack([y + r * np.cos(t), z + r * np.sin(t)], 1) for y, z, r in c]); P = P[ConvexHull(P).vertices]
    up = (P[:, 1] > SPROCKET[1] + 0.2) & (P[:, 0] > IDLER[0]) & (P[:, 0] < SPROCKET[0])
    P = P[~up]
    S = np.array([(SPROCKET[0], SPROCKET[1] + SR), *[(y, z + RR) for y, z in ROLLERS[::-1]], (IDLER[0], IDLER[1] + IR)]); top = []
    for a, b in zip(S, S[1:]):
        u = np.linspace(0, 1, 14, False)[:, None]; q = a + (b - a) * u; q[:, 1] -= sag * 4 * (u * (1 - u))[:, 0]; top += list(q)
    top.append(S[-1])
    i = int(np.argmin(np.abs(P[:, 1]) + 10 * (P[:, 0] - W[0][0])**2)); P = np.roll(P, -i, 0)                     # begins on the ground below the first wheel
    k = int(np.argmax(np.where(P[:, 0] > 2, P[:, 1], -1)))
    return np.concatenate([P[:k + 1], np.array(top)[1:-1], P[k + 1:]])


def link_frames(line, travel=0.0, x=TX):
    """Where each link is (n, 4, 4): x across, y along the track, z to the inside."""
    L = np.concatenate([line, line[:1]]); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    n = int(round(d[-1] / PITCH)); s = (np.arange(n + 1) / n * d[-1] + travel) % d[-1]
    q = np.stack([np.interp(s, d, L[:, i]) for i in (0, 1)], 1); a, b = q[:-1], q[1:]
    return frames_of(np.column_stack([np.full(n, x), (a + b) / 2]), np.column_stack([np.zeros(n), b - a]), np.tile((1.0, 0, 0), (n, 1)))


def frames_of(C, T, X_):
    T = unit(T); X_ = unit(X_ - (X_ * T).sum(1)[:, None] * T); M = np.tile(np.eye(4), (len(C), 1, 1))
    M[:, :3, 0], M[:, :3, 1], M[:, :3, 2], M[:, :3, 3] = X_, T, np.cross(X_, T), C
    return M


def link_(pads=True, rich=True):
    """One link, its inside face on z = 0. pads: the rubber on the outside, burnt away on the wreck."""
    p = plate(rect(0.455, 0.118), 0.034, 0.006 if rich else 0).turn(180, "y")
    horn = block(corners=[(x, y, -0.004) for x in (-0.040, 0.040) for y in (-0.038, 0.038)] + [(x, y, 0.078) for x in (-0.017, 0.017) for y in (-0.014, 0.018)], round=0)
    p = p.of("track") + horn.of("track_bright")
    for s in (-1, 1):
        p += (plate(cutcorners(rect(0.088, 0.046), 0.016), 0.046, 0).turn(90, "x").turn(90, "z").move(x=-0.023, z=0.023) if rich else sbox(0.046, 0.088, 0.046)).move(s * 0.256, PITCH / 2, -0.040).of("track_bright")
        if pads: p += plate(rect(0.185, 0.088), 0.022, 0.007 if rich else 0).turn(180, "y").move(s * 0.113, 0, -0.033).of("pad")
        else: p += sbox(0.185, 0.012, 0.014).move(s * 0.113, -0.030, -0.047).of("track") + sbox(0.185, 0.012, 0.014).move(s * 0.113, 0.030, -0.047).of("track")
    return p + tube([(-0.235, PITCH / 2, -0.017), (0.235, PITCH / 2, -0.017)], 0.0135, n=7).of("track")


# ---------------------------------------------------------------- round things, axis z, outside up; then turned to x
def _disc(rich, r=0.272, holes=True):
    k = r / 0.272
    d = turned([(0, -0.045), (0.09, -0.045), (0.105, -0.022), (0.222 * k, -0.006), (0.240 * k, -0.062), (r, -0.062), (r, 0.062), (0.240 * k, 0.062), (0.222 * k, 0.026), (0.135, 0.016), (0.128, 0.034), (0, 0.034)], round=0 if not rich else [0, 0, 0, 0, 0, 0, 0.004, 0.004, 0.006, 0, 0.004, 0], n=36 if rich else 22)
    if rich:
        d = carve(d, *[turned([(0, -0.2), (0.026, -0.2), (0.026, 0.2), (0, 0.2)], round=0, n=10).move(0.178 * k).turn(45 * i) for i in range(8)])
    return d.of("wheel")


def hub():
    h = turned([(0.078, 0.028), (0.078, 0.066), (0.066, 0.080), (0.030, 0.084), (0.028, 0.094), (0, 0.094)], round=[0, 0.004, 0.006, 0, 0, 0], n=20).of("wheel") + turned([(0, 0.02), (0.078, 0.02), (0.078, 0.03), (0, 0.03)], round=0, n=20).of("wheel")
    return h.one() + bolts_round(0.106, 10, 0.024, 0.033)


def tyre_(rich=True):
    return turned([(0.268, -0.060), (0.300, -0.070), (0.318, -0.070), (WR, -0.060), (WR, 0.060), (0.318, 0.070), (0.300, 0.070), (0.268, 0.060)], closed=True, round=0, n=40 if rich else 24).of("tyre")


def road_wheel(rich=True, rubber=True):
    """A double wheel round the x axis, its middle at 0, its outer side at +x."""
    o, i = _disc(rich).move(z=0.125) + hub().move(z=0.125), _disc(False).mirror("z").move(z=-0.125)
    if rubber: o += tyre_(rich).move(z=0.125); i += tyre_(False).move(z=-0.125)
    return (o + i + turned([(0, -0.15), (0.07, -0.15), (0.07, 0.09), (0, 0.09)], round=0, n=12).of("wheel")).turn(90, "y")


def idler():
    o = _disc(True, 0.268).move(z=0.125) + hub().move(z=0.125) + _disc(False, 0.268).mirror("z").move(z=-0.125) + turned([(0, -0.16), (0.07, -0.16), (0.07, 0.09), (0, 0.09)], round=0, n=12).of("wheel")
    return o.turn(90, "y")


def sprocket():
    R = TEETH * PITCH / (2 * np.pi); a = []
    for i in range(TEETH):
        for k, r in ((-0.30, R - 0.045), (-0.17, R + 0.020), (-0.07, R + 0.036), (0.07, R + 0.036), (0.17, R + 0.020), (0.30, R - 0.045)):
            t = 2 * np.pi * (i + k) / TEETH; a.append((r * np.cos(t), r * np.sin(t)))
    ring_ = plate(np.array(a), 0.032, 0.003, holes=[circle(0.135, n=36)]).of("track_bright")
    o = Part()
    for z in (0.256, -0.256):
        o += ring_.move(z=z - 0.016) + bolts_round(0.185, 12, 0.030, z + 0.0165)
    d = turned([(0, -0.30), (0.10, -0.30), (0.13, -0.28), (0.215, -0.272), (0.215, -0.235), (0.15, -0.20), (0.14, 0.18), (0.215, 0.239), (0.215, 0.247), (0.136, 0.249), (0.134, 0.285), (0.11, 0.315), (0.05, 0.322), (0.045, 0.335), (0, 0.335)], round=0, n=30).of("wheel")
    return (o + d + bolts_round(0.085, 8, 0.026, 0.3195)).turn(90, "y")


def roller(rubber=True):
    o = Part()
    for z in (-0.115, 0.115):
        o += turned([(0, z - 0.045), (0.056, z - 0.045), (0.056, z + 0.045), (0, z + 0.045)], round=0, n=18).of("wheel")
        if rubber: o += turned([(0.054, z - 0.043), (RR, z - 0.043), (RR, z + 0.043), (0.054, z + 0.043)], closed=True, round=0, n=22).of("tyre")
    return (o + turned([(0, -0.168), (0.025, -0.168), (0.025, 0.163), (0.034, 0.168), (0.034, 0.178), (0, 0.178)], round=0, n=10).of("wheel")).turn(90, "y")


def arms(drop=None, rich=True):
    """Left side, in the frame of the hull: arms on their torsion bars, bosses, shock absorbers, the seats of rollers, idler and final drive. drop: how much lower than usual each wheel hangs."""
    p = Part()
    for i, (y, z) in enumerate(WHEELS):
        z = z - (drop[i] if drop is not None else 0); py, pz = y - 0.37, 0.58
        p += slab_x(hullof([(py, pz, 0.070), (y, z, 0.055)], 6), 1.055, 1.105, 0.008).of("cast")
        p += turned([(0, -0.004), (0.125, -0.004), (0.125, 0.032), (0.085, 0.032), (0.085, 0.064), (0.075, 0.070), (0, 0.070)], round=0, n=20).turn(90, "y").move(0.988, py, pz).of("cast") + (bolts_round(0.105, 6, 0.024, 0.032).turn(90, "y").move(0.988, py, pz) if rich else Part())
        p += xtube(0.045, 1.095, 1.20, y, z, n=14).of("cast")
        if rich and i in (0, 1, 6):
            p += sbox(0.10, 0.16, 0.14, 0.01).move(1.035, y + 0.10, 0.80).of("cast")
            p += tube([(1.05, y + 0.10, 0.86), (1.05, y + 0.03, 0.62)], 0.036, n=12).of("frame") + tube([(1.05, y + 0.03, 0.63), (1.05, y - 0.01, z + 0.03)], 0.020, n=10).of("steel_worn")
    for y, z in ROLLERS:
        p += xtube(0.05, 0.986, 1.06, y, z, n=14).of("cast") + xtube(0.022, 1.05, 1.17, y, z, n=10).of("cast")
    y, z = SPROCKET
    p += turned([(0, -0.004), (0.27, -0.004), (0.27, 0.026), (0.205, 0.026), (0.20, 0.036), (0, 0.036)], round=0, n=30).turn(90, "y").move(0.988, y, z).of("cast") + bolts_round(0.238, 14, 0.028, 0.026).turn(90, "y").move(0.988, y, z)
    y, z = IDLER
    p += slab_x(hullof([(y, z, 0.07), (y + 0.34, z + 0.02, 0.085)], 6), 1.05, 1.105, 0.01).of("cast") + xtube(0.10, 0.986, 1.06, y + 0.34, z + 0.02, n=20).of("cast") + xtube(0.05, 1.09, 1.17, y, z, n=14).of("cast")
    return p
