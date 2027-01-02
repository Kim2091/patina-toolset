"""The earth: height(x, y), its net, its colours, and all the clods and stones on it. Metres, the walker stands at (0, 0)."""
from scipy.spatial import cKDTree

from field_lib import *

EYE = np.array([16.0, -25.0])
# x, y, radius, how deep (share of the radius), how black
CRATERS = [(-13.4, -7.6, 3.3, .26, .55), (5.2, -12.6, 2.1, .30, 1.0), (-3.2, -17.5, 2.7, .26, .7), (12.4, -7.6, 1.3, .30, .8), (8.5, 4.6, 2.6, .28, .8), (-6.8, 7.5, 3.1, .27, .6),
           (21, 9, 3.6, .25, .7), (-21, -3.5, 3.9, .26, .9), (-15.5, 13, 2.4, .28, .8), (1.2, -7.4, 1.0, .32, 1.0), (-28, 11, 3.2, .26, .5), (4.5, 15.5, 1.9, .3, .9), (26, -12, 3.0, .26, .6),
           (-4.5, -28, 2.2, .3, .9), (-11, 31, 2.8, .26, .7), (-43, 20, 4.2, .25, .7)]
# heaps of rubble: x, y, half length, half width, turn, height
HEAPS = [(-3.0, 25.3, 6.5, 2.6, 4, 1.5), (3.4, 28.0, 3.2, 3.6, 0, 1.9), (-36.0, 21.0, 7.5, 2.7, 38, 1.5), (-28.0, 26.0, 4.5, 3.8, 38, 2.5), (-42.5, 44.5, 7.0, 3.0, 25, 1.7)]
FEET = [(1.3, -0.2, 0.0), (-1.3, -0.8, 0.0)] + [((1.3 if k % 2 else -1.3) + 0.12 * np.sin(k * 2.1), -0.2 + 3.3 * (k + 0.1), None) for k in range(1, 9)]
RUTS = [[(30, -20), (17, -17.5), (9, -17.2), (1, -14.5), (-5.5, -10.5), (-12.5, -6.7)], [(27, 1), (15, 1.5), (9, -0.6), (6.4, -6), (4, -15.5), (-3, -23), (-15, -34)],
        [(-40, 2), (-27, 2.5), (-17, 6.8), (-9, 13.5), (4, 20), (20, 21)]]
# the wreck: where the middle of its tracks stands, turned, nose up, leaning towards the camera
WRECK = T_ = None


def wreck_matrix():
    M = frame_(-9.6, -6.2, 0.02, 100)
    L = np.eye(4); L[:3, :3] = turning(-7.5, "x") @ turning(-6.5, "y")
    return M @ L


WRECK = wreck_matrix()
_back = np.linalg.inv(WRECK)


def wreck_plane(x, y):
    """(height of the plane its tracks stand on, its own x, its own y)"""
    n, o = WRECK[:3, 2], WRECK[:3, 3]
    z = o[2] - (n[0] * (x - o[0]) + n[1] * (y - o[1])) / n[2]
    q = np.stack([x, y, z, np.ones_like(z)], -1) @ _back.T
    return z, q[..., 0], q[..., 1]


def _path(points):
    return curve(np.asarray(points, float), step=0.12)


_ruts = [(_path(p), None) for p in RUTS]
_ruts = [(p, cKDTree(p), unit(np.gradient(p, axis=0))) for p, _ in _ruts]


def box_far(dx, dy, a, b, r):
    """Metres to a rectangle with round corners, below 0 inside."""
    qx, qy = abs(dx) - a + r, abs(dy) - b + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def _base(x, y):
    d, c, r = np.hypot(x, y + 0.5), np.hypot(x - EYE[0], y - EYE[1]), np.hypot(x, y)
    calm = smooth(3.0, 13.0, d)
    h = 0.09 + calm * (0.42 * fbm(x, y, 42, 3, .5, 1) + 0.20 * fbm(x, y, 12, 3, .5, 2)) + (0.35 + 0.65 * calm) * 0.13 * fbm(x, y, 3.6, 3, .55, 3)
    h = h * smooth(2.0, 11.0, c) - 0.15 * (1 - smooth(2.0, 11.0, c))                          # it must not rise before the camera
    far = smooth(62, 128, r)
    return h + far * (1.6 + 4.2 * np.maximum(0, 0.45 + fbm(x, y, 46, 4, .55, 5)) + 1.1 * fbm(x, y, 9, 5, .62, 6)) * smooth(175, 120, r)


def _craters(x, y, h):
    for i, (cx, cy, r, deep, _) in enumerate(CRATERS):
        d = np.hypot(x - cx, y - cy)
        near = d < 3.2 * r
        if not near.any():
            continue
        X, Y, D = x[near], y[near], d[near]
        rho = D / (r * (1 + 0.16 * fbm(X, Y, r * 1.1, 3, .6, 40 + i)))
        bowl = -deep * r * np.clip(1 - rho**2.3, 0, 1) + 0.05 * r * np.clip(1 - rho * 2.2, 0, 1)
        rim = 0.115 * r * np.where(rho < 1, np.exp(-((1 - rho) / 0.20)**2), np.exp(-((np.maximum(rho, 1) - 1) / 0.42)**1.2))
        torn = np.exp(-((rho - 1.05) / 0.35)**2) * 0.05 * r * fbm(X, Y, 0.28 * r, 4, .62, 60 + i)
        h[near] += bowl + rim * (1 + 0.5 * fbm(X, Y, 0.8 * r, 2, .5, 80 + i)) + torn
    return h


def _heaps(x, y, h):
    for i, (cx, cy, a, b, turn, up) in enumerate(HEAPS):
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        u, v = (c * (x - cx) + s * (y - cy)) / a, (-s * (x - cx) + c * (y - cy)) / b
        d = np.hypot(u, v)
        on = d < 1.5
        if on.any():
            X, Y = x[on], y[on]
            t = np.clip(1 - d[on] * (1 + 0.3 * fbm(X, Y, 2.5, 2, .5, 100 + i)), 0, 1)
            h[on] += up * t**1.25 * (1 + 0.45 * fbm(X, Y, 1.5, 3, .6, 110 + i))
    return h


def _rough(x, y, h):
    """Crumbs: what is smaller than a step."""
    k = 0.6 + 0.8 * smooth(-0.3, 0.5, fbm(x, y, 5, 2, .5, 7))
    lumps = np.maximum(0, fbm(x, y, 0.55, 3, .6, 9) - 0.12)
    ridge = (0.5 - abs(fbm(x, y, 0.8, 3, .6, 10))) * smooth(-0.15, 0.25, fbm(x, y, 4.5, 2, .5, 11))
    return h + k * (0.06 * fbm(x, y, 1.2, 3, .6, 8) + 0.14 * lumps + 0.075 * ridge)


def _tracks(x, y, h):
    Q = np.column_stack([x.ravel(), y.ravel()])
    shape = h.shape
    h = h.ravel()
    for i, (p, tree, t) in enumerate(_ruts):
        d, k = tree.query(Q, distance_upper_bound=2.3, workers=2)
        on = np.flatnonzero(np.isfinite(d))
        if not len(on):
            continue
        k, q = k[on], Q[on]
        e = q - p[k]
        side, s = t[k][:, 0] * e[:, 1] - t[k][:, 1] * e[:, 0], k * 0.12 + (t[k] * e).sum(1)
        a = abs(abs(side) - 1.30)                                                              # metres from the middle of a track
        firm = 0.55 + 0.45 * smooth(-0.4, 0.3, fbm(s, side * 0 + 3.3 * i, 3.0, 2, .5, 120 + i)) # here deep, there nearly gone
        firm = firm * smooth(len(p) * 0.12, len(p) * 0.12 - 1.5, s) * smooth(0, 1.5, s)
        bed = smooth(0.33, 0.21, a)
        cleat = 0.022 * np.tanh(3 * np.sin(2 * np.pi * s / 0.32)) * bed
        h[on] += firm * (-0.125 * bed + 0.075 * np.exp(-((a - 0.43) / 0.11)**2) * (0.8 + 0.7 * fbm(q[:, 0], q[:, 1], 0.5, 2, .6, 130 + i)) + cleat)
    return h.reshape(shape)


def _rest(x, y):
    h = _rough(x, y, _heaps(x, y, _craters(x, y, _base(x, y))))
    return _tracks(x, y, h)


_floor = None


def _feet(x, y, h):
    global _floor
    if _floor is None:
        f = np.array(FEET, dtype=object)
        z = _craters(f[:, 0].astype(float), f[:, 1].astype(float), _base(f[:, 0].astype(float), f[:, 1].astype(float)))
        _floor = [0.0 if c is not None else float(v) - 0.20 for c, v in zip(f[:, 2], z)]
    for i, ((cx, cy, now), z) in enumerate(zip(FEET, _floor)):
        sd = box_far(x - cx, y - cy, 0.97 if now is not None else 0.90, 1.53 if now is not None else 1.45, 0.35)
        on = sd < 1.2
        if on.any():
            X, Y, S = x[on], y[on], sd[on]
            inner = 1 - smooth(0.0, 0.17 if now is None else 0.12, S)
            bed = z + (0 if now is not None else 0.035 * fbm(X, Y, 0.5, 3, .6, 150 + i) - 0.05 * np.exp(-((Y - cy + 0.45) / 0.10)**2))
            rim = 0.13 * np.exp(-((S - 0.27) / 0.17)**2) * np.clip(0.9 + 0.8 * fbm(X, Y, 0.7, 3, .6, 160 + i), 0.15, 2)
            h[on] = h[on] * (1 - inner) + bed * inner + rim * (1 - inner)
            if now is not None:                                                               # two rims meet between the feet: the earth gives way there
                h[on] = np.where(h[on] > .16, .16 + .25 * (h[on] - .16), h[on])
    return h


def _under_wreck(x, y, h):
    z, u, v = wreck_plane(x, y)
    sd = box_far(u, v, 1.72, 2.9, 0.4)
    k = 1 - smooth(0.0, 1.5, sd)
    belly = 0.16 * smooth(0.95, 0.6, abs(u)) * smooth(2.9, 2.2, abs(v)) + 0.10 * np.exp(-((sd - 0.16) / 0.16)**2)       # pressed up between and beside the tracks
    return h * (1 - k) + (z + belly + 0.02 * fbm(x, y, 0.5, 2, .6, 170)) * k


def height(x, y):
    """The ground, metres. Arrays of any shape, or numbers."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    s = x.shape
    x, y = np.atleast_1d(x.ravel()).copy(), np.atleast_1d(y.ravel()).copy()
    h = _under_wreck(x, y, _feet(x, y, _rest(x, y)))
    return h.reshape(s) if s else float(h[0])


# ---------------------------------------------------------------- colours
def black(x, y):
    """0 to 1: burnt by a shell."""
    out = np.zeros(len(x))
    for i, (cx, cy, r, _, s) in enumerate(CRATERS):
        dx, dy = x - cx, y - cy
        d = np.hypot(dx, dy)
        on = d < 3.5 * r
        c, q = dx[on] / np.maximum(d[on], 1e-6), dy[on] / np.maximum(d[on], 1e-6)
        ray = 1.25 + 0.6 * s + (0.6 + 0.5 * s) * fbm(c * 4, q * 4, 1.0, 3, .6, 200 + i) + 0.35 * fbm(x[on], y[on], 0.9, 3, .6, 220 + i)
        out[on] = np.maximum(out[on], s * np.exp(-(d[on] / r / np.maximum(ray, 0.3))**2.6))
    return out


def tint(x, y, h=None, more=0.0):
    """What the picture of the earth is multiplied by there: (n, 3)."""
    wide, mid, fine = fbm(x, y, 17, 4, .55, 21), fbm(x, y, 3.1, 4, .6, 22), fbm(x, y, 0.6, 3, .65, 23)
    t = 0.66 + 0.20 * wide + 0.19 * mid + 0.10 * fine + more                                   # drier and damper earth, turned up from different depths
    warm = np.clip(0.5 + 0.6 * fbm(x, y, 8, 4, .6, 24), 0, 1)
    C = t[:, None] * ((1 - warm)[:, None] * (0.95, 0.97, 1.0) + warm[:, None] * (1.0, 0.93, 0.83))
    if h is not None:                                                                           # deep places stay damp, what stands up dries pale
        ring = [(np.cos(a), np.sin(a)) for a in np.arange(5) * 2 * np.pi / 5]
        low = [h - np.mean([height(x + r * c, y + r * s) for c, s in ring], 0) for r in (0.28, 1.3)]
        up = np.clip(low[0] / 0.05, -1, 1) * 0.07 + np.clip(low[1] / 0.22, -1, 1) * 0.17
        C = C * (1 + up)[:, None] * np.where(up < 0, 1, 1)[:, None]
    grey = np.zeros(len(x))
    for cx, cy, a, b, turn, _ in HEAPS:                                                         # dust of mortar and concrete
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        grey = np.maximum(grey, np.exp(-0.5 * np.hypot((c * (x - cx) + s * (y - cy)) / a, (-s * (x - cx) + c * (y - cy)) / b)**2 * 1.4))
    grey = np.clip(grey * (1 + 0.5 * mid), 0, 1)[:, None]
    C = C * (1 - grey) + grey * (0.80, 0.83, 0.86) * (0.95 + 0.15 * fine)[:, None]
    _, u, v = wreck_plane(x, y)
    oil = smooth(2.6, 0.0, box_far(u, v, 1.5, 3.1, 0.4) + 0.9 * mid)                            # soot and oil round the wreck
    k = np.clip(1 - 0.86 * np.maximum(black(x, y), 0.8 * oil), 0, 1)[:, None]
    return np.clip(C * k * (1, 0.98, 0.96) ** (1 - k), 0.03, 1)


# ---------------------------------------------------------------- the net
def _lines(lo, hi, fine, end, grow=1.055):
    core = np.linspace(lo, hi, int((hi - lo) / fine) + 1)
    out, s = [], fine
    while sum(out) < 400 and (not out or sum(out) < end):
        s = min(s * grow, 3.2); out.append(s)
    c = np.cumsum(out)
    return np.concatenate([lo - c[::-1], core, hi + c])


def net(fine=0.085):
    xs, ys = _lines(-15, 14.5, fine, 138), _lines(-20.5, 3.5, fine, 138)
    X, Y = np.meshgrid(xs, ys)
    Z = height(X, Y)
    gy, gx = np.gradient(Z, ys, xs)
    N = unit(np.stack([-gx, -gy, np.ones_like(Z)], -1)).reshape(-1, 3)
    x, y = X.ravel(), Y.ravel()
    a, b = np.cos(0.31), np.sin(0.31)                                                           # the picture lies askew and wavy: no row of repeats to be seen
    U = a * x - b * y + 1.3 * fbm(x, y, 17, 2, .4, 31) + 0.10 * fbm(x, y, 3.5, 2, .5, 33)
    V = b * x + a * y + 1.3 * fbm(x, y, 17, 2, .4, 32) + 0.10 * fbm(x, y, 3.5, 2, .5, 34)
    i = np.arange(X.size).reshape(X.shape)
    p, q, r, s = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    z = Z.ravel()
    long = abs(z[p] - z[r]) < abs(z[q] - z[s])                                                  # cut each square along its flatter diagonal
    T = np.where(np.repeat(long, 2)[:, None], np.stack([np.stack([p, q, r], 1), np.stack([p, r, s], 1)], 1).reshape(-1, 3), np.stack([np.stack([p, q, s], 1), np.stack([q, r, s], 1)], 1).reshape(-1, 3))
    return Part([Net(np.column_stack([x, y, z]), N, T, np.column_stack([U, -V]), "field_earth", tint(x, y, z))])


# ---------------------------------------------------------------- what lies on it
def free(x, y, r=0.0):
    """Where a loose thing may lie: not below a foot, not in the wreck."""
    ok = np.ones(len(x), bool)
    for cx, cy, now in FEET[:2]:
        ok &= box_far(x - cx, y - cy, 1.0, 1.58, 0.35) > r + 0.05
    _, u, v = wreck_plane(x, y)
    return ok & (box_far(u, v, 1.65, 3.2, 0.3) > r)


def _view(g, n, near, far, power=1.0):
    """Places in the picture, as dense on the screen near as far."""
    d = near * (far / near)**(g.random(n)**power)
    a = np.radians(125.3 + g.uniform(-29, 29, n))
    return EYE[0] + d * np.cos(a), EYE[1] + d * np.sin(a)


def _thrown(g, n, lo=0.75, hi=2.6):
    """Places round the craters: what the shells threw out."""
    k = g.choice(len(CRATERS), n, p=(w := np.array([c[2]**1.6 for c in CRATERS])) / w.sum())
    c = np.array([c[:3] for c in CRATERS])[k]
    d, a = c[:, 2] * (lo + (hi - lo) * g.random(n)**1.9), g.uniform(0, 2 * np.pi, n)
    return c[:, 0] + d * np.cos(a), c[:, 1] + d * np.sin(a)


def clods():
    """Stones and clods, in the same earth."""
    g, out = rng_(5), []
    for shapes, sub, sets, size, steep in (
            (6, 0, ((_view, 6600, (8.5, 42)), (_thrown, 3000, ()), (None, 1800, 9)), (0.014, 0.048), 2.2),
            (8, 1, ((_view, 2100, (8.5, 75)), (_thrown, 2300, ()), (None, 500, 10)), (0.038, 0.14), 2.4),
            (7, 2, ((_view, 26, (11, 80)), (_thrown, 150, (0.8, 1.5)), (None, 8, 12)), (0.12, 0.36), 2.6)):
        x, y = np.concatenate([np.stack(f(g, n, *a) if f else (g.normal(0, a * 0.5, n), g.normal(-1, a * 0.5, n))) for f, n, a in sets], 1)
        r = size[0] + (size[1] - size[0]) * g.random(len(x))**steep
        d = np.hypot(x - EYE[0], y - EYE[1])
        r = np.where(d > 25, r * np.clip(d / 25, 1, 1.25), r)
        keep = free(x, y, r) & (d > 7.5) & ((fbm(x, y, 2.3, 3, .6, 300 + sub) > -0.02 + 0.75 * (g.random(len(x)) - 0.5)) | (sub == 2)) & ~((d < 12) & (r > 0.25))
        x, y, r = x[keep], y[keep], r[keep]
        which, R = g.integers(0, shapes, len(x)), spun(g, len(x), 0.35)
        C = tint(x, y, None, 0.04) * g.uniform(0.82, 1.18, len(x))[:, None]
        for k in range(shapes):
            on = which == k
            out.append(many(clod(900 + 10 * sub + k, sub, 0.24 if sub else 0), np.column_stack([x[on], y[on]]), R[on], r[on], "field_earth", C[on], height, 0.28))
    return sum(out, Part()).one()


def litter():
    """Bits of concrete and brick that were thrown over the field, dusty."""
    g = rng_(77)
    x, y = np.concatenate([np.stack(_view(g, 620, 8.5, 60), 1), np.stack(_thrown(g, 160), 1), np.stack([g.normal(0, 6, 120), g.normal(-1, 6, 120)], 1)]).T
    r = 0.035 + 0.26 * g.random(len(x))**4
    d = np.hypot(x - EYE[0], y - EYE[1])
    ok = free(x, y, r) & (d > 8) & ~((d < 13) & (r > .16)) & (fbm(x, y, 4, 3, .6, 310) > -0.1 + 0.7 * (g.random(len(x)) - 0.5))
    x, y, r = x[ok], y[ok], r[ok]
    k, R = g.integers(0, 9, len(x)), spun(g, len(x), .6)
    soil_ = np.clip(1 - 0.7 * black(x, y), .2, 1)[:, None] * g.uniform(.6, .95, len(x))[:, None] * (1, .96, .90)
    brick = g.random(len(x)) < .36
    out = Part()
    for i in range(9):
        on = (k == i) & ~brick
        out += many(chunk(40 + i), np.column_stack([x[on], y[on]]), R[on], r[on] * 1.5, "field_rubble", soil_[on], height, .30)
    for i, b in enumerate(bricks_()):
        on = (k % 3 == i) & brick
        out += many(b, np.column_stack([x[on], y[on]]), R[on], np.tile((.25, .12, .07), (int(on.sum()), 1)), "field_brick", soil_[on], height, .22)
    return out.one()
