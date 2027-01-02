"""Tools of the battlefield: noise, loose stones, many copies merged into one net, broken walls. Metres."""
import numpy as np
import manifold3d as m3
from scipy.spatial import ConvexHull
from patina.shape import *
from patina.shape.net import Net, Part, turning, unit

rng_ = np.random.default_rng


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(x, y, seed=0):
    """Gradient noise, about -1 to 1."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    u, v = x - i, y - j

    def corner(a, b):
        h = ((i + a) * 374761393 + (j + b) * 668265263 + seed * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        h = ((h ^ (h >> 16)) * 1103515245) & 0xFFFFFFFF
        t = (h ^ (h >> 15)) * (2 * np.pi / 2**32)
        return np.cos(t) * (u - a) + np.sin(t) * (v - b)
    f, g = u * u * u * (u * (6 * u - 15) + 10), v * v * v * (v * (6 * v - 15) + 10)
    lo = corner(0, 0) * (1 - f) + corner(1, 0) * f
    hi = corner(0, 1) * (1 - f) + corner(1, 1) * f
    return 1.5 * (lo * (1 - g) + hi * g)


def fbm(x, y, wave, octaves=4, gain=0.5, seed=0):
    out, a, s = 0.0, 1.0, 0.0
    for k in range(octaves):
        c, d = np.cos(0.7 * k + 0.3), np.sin(0.7 * k + 0.3)
        out = out + a * noise((c * x - d * y) / wave, (d * x + c * y) / wave, seed * 31 + k)
        s, a, wave = s + a, a * gain, wave / 2.03
    return out / s * 1.4


# ---------------------------------------------------------------- loose things
def ico(sub):
    t = (1 + 5**0.5) / 2
    V = unit(np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float))
    F = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    for _ in range(sub):
        e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
        u, inv = np.unique(e, axis=0, return_inverse=True)
        a, b, c = (inv.ravel() + len(V)).reshape(3, -1)
        V = np.concatenate([V, unit(V[u].mean(1))])
        F = np.concatenate([np.stack(q, 1) for q in ((F[:, 0], a, c), (F[:, 1], b, a), (F[:, 2], c, b), (a, b, c))])
    return V, F


def clod(seed, sub, lumpy=0.12):
    """A lump of earth or a stone: a ball with flat breaks. Radius about 1."""
    r = rng_(seed)
    V, F = ico(sub)
    rad = np.full(len(V), 1.0)
    for n, d in zip(unit(r.normal(size=(11, 3))), r.uniform(0.5, 0.95, 11)):
        rad = np.minimum(rad, d / np.maximum(V @ n, 1e-3))
    o = r.uniform(0, 50, 3)
    rad = rad * (1 + lumpy * fbm(V[:, 0] * 2.2 + V[:, 2] + o[0], V[:, 1] * 2.2 - V[:, 2] * 1.4 + o[1], 1.0, 3, 0.6, seed))
    V = V * rad[:, None] * r.uniform((0.85, 0.75, 0.5), (1.2, 1.0, 0.8))
    return Part([Net(V, unit(V), F)]).smooth(20)


def hull(P):
    h = ConvexHull(P)
    T = h.simplices.copy()
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    bad = (n * h.equations[:, :3]).sum(1) < 0
    T[bad] = T[bad][:, ::-1]
    return Part([Net(P[T].reshape(-1, 3), np.repeat(unit(h.equations[:, :3]), 3, 0), np.arange(T.size).reshape(-1, 3))])


def chunk(seed):
    """A piece of broken concrete: a block with two true faces, the others broken. About 1 across."""
    r = rng_(seed)
    a = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) * r.uniform(0.35, 0.6, 3) * (1, 0.85, 0.6)
    a[:, :2] += r.normal(0, 0.09, (8, 2))
    b = r.uniform(-0.6, 0.6, (7, 3)) * (1.1, 0.9, 0.5)
    b[:, 2] = np.clip(b[:, 2], a[:, 2].min(), a[:, 2].max())
    return hull(np.concatenate([a, b]))


def spun(r, n, tip=1.0):
    """n turns: any way (tip=1) or nearly upright."""
    q = r.normal(size=(n, 4)) * (1, tip, tip, 1)
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    w, x, y, z = q.T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)


def many(shape, at, R, size, stuff="", tint=None, ground=None, sink=0.15):
    """A copy of the shape for each row of at (x, y or x, y, z), one net. ground: height(x, y): each copy is let down until it lies there, sink: how much of it is in the earth."""
    n, at = shape.nets[0], np.asarray(at, float)
    if not len(at):
        return Part()
    size = np.broadcast_to(np.asarray(size, float) if np.ndim(size) != 1 else np.asarray(size, float)[:, None], (len(at), 3))
    V = np.einsum("nij,nkj->nki", R, n.P[None] * size[:, None])
    N = np.einsum("nij,nkj->nki", R, unit(n.N[None] / size[:, None]))
    if ground is not None:
        lo, hi = V[..., 2].min(1), V[..., 2].max(1)
        at = np.column_stack([at[:, :2], ground(at[:, 0], at[:, 1]) - lo - sink * (hi - lo)])
    k = len(n.P)
    T = (n.T[None] + np.arange(len(at))[:, None, None] * k).reshape(-1, 3)
    C = None if tint is None else np.repeat(np.clip(np.asarray(tint, float).reshape(len(at), -1) * np.ones(3), 0, 1), k, 0)
    return Part([Net((V + at[:, None]).reshape(-1, 3), N.reshape(-1, 3), T, None, stuff, C)])


def bar(path, r, sides=5, stuff="", caps=True):
    """A cheap round bar; r: one radius or one for each place."""
    path = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(r, float), len(path))
    t = unit(np.gradient(path, axis=0))
    a = np.array([0, 0, 1.0]) if abs(t[:, 2]).mean() < 0.8 else np.array([1.0, 0, 0])
    x = unit(np.cross(t, a)); y = np.cross(t, x)
    f = np.arange(sides) * 2 * np.pi / sides
    N = np.cos(f)[None, :, None] * x[:, None] + np.sin(f)[None, :, None] * y[:, None]
    P = path[:, None] + N * r[:, None, None]
    i = np.arange((len(path) - 1) * sides).reshape(-1, sides)
    j = np.roll(i, -1, 1)
    T = np.concatenate([np.stack([i, j, j + sides], -1).reshape(-1, 3), np.stack([i, j + sides, i + sides], -1).reshape(-1, 3)])
    long_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    UV = np.stack(np.broadcast_arrays((f * r.mean())[None], long_[:, None]), -1).reshape(-1, 2)         # the picture runs along the bar
    nets = [Net(P.reshape(-1, 3), N.reshape(-1, 3), T, UV, stuff)]
    if caps:
        fan = np.stack([np.zeros(sides - 2, int), np.arange(1, sides - 1), np.arange(2, sides)], 1)
        nets += [Net(P[0], np.tile(-t[0], (sides, 1)), fan[:, ::-1].copy(), None, stuff), Net(P[-1], np.tile(t[-1], (sides, 1)), fan, None, stuff)]
    for n in nets:                                               # whichever way the frame came out: it looks outwards
        c = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
        if (c * n.N[n.T].sum(1)).sum() < 0:
            n.T = n.T[:, ::-1].copy()
    return Part(nets)


def bent(a, way, long, r, droop=0.5, seed=0, n=7):
    """A reinforcing bar that sticks out at a and was bent."""
    g = rng_(seed)
    d = unit(np.asarray(way, float)); P = [np.asarray(a, float) - d * 0.15]
    turn = g.normal(0, 0.22 if droop > 0 else .12, 3) + (0, 0, -droop * 0.3)
    for _ in range(n):
        P.append(P[-1] + d * (long + 0.15) / n)
        d = unit(d + turn + g.normal(0, 0.07, 3))
    return bar(P, r, 5, "field_rust")


# ---------------------------------------------------------------- broken walls
def ragged(points, rough=0.35, step=0.16, seed=0):
    """A broken line through these places."""
    g, P = rng_(seed), [np.asarray(p, float) for p in points]
    while True:
        out, done = [P[0]], True
        for a, b in zip(P, P[1:]):
            l = np.linalg.norm(b - a)
            if l > step:
                n = np.array([-(b - a)[1], (b - a)[0]]) / l
                out.append((a + b) / 2 + n * g.normal(0, rough * 0.28) * l**0.9 * (0.6 if l > 2 else 1) + (b - a) * g.uniform(-0.15, 0.15)); done = False
            out.append(b)
        P = out
        if done:
            return np.array(P)


def area(points):
    p = np.asarray(points, float)
    return m3.CrossSection([p if np.sum(cross2(p, np.roll(p, -1, 0))) > 0 else p[::-1].copy()])


def box2(x0, y0, x1, y1):
    return area([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


class Loose:
    """Loose faces with one direction each."""

    def __init__(self):
        self.P, self.N, self.T, self.k = [], [], [], 0

    def flat(self, P, T, n):
        self.P.append(P); self.N.append(np.tile(np.asarray(n, float), (len(P), 1))); self.T.append(np.asarray(T) + self.k); self.k += len(P)

    def quad(self, a, b, c, d):
        """Rows of four corners each, counter-clockwise from outside."""
        a, b, c, d = (np.asarray(q, float).reshape(-1, 3) for q in (a, b, c, d))
        m = len(a)
        if not m:
            return
        self.P.append(np.stack([a, b, c, d], 1).reshape(-1, 3)); self.N.append(np.repeat(unit(np.cross(c - a, d - b)), 4, 0))
        i = np.arange(m)[:, None] * 4 + self.k
        self.T.append(np.concatenate([i + (0, 1, 2), i + (0, 2, 3)])); self.k += 4 * m

    def part(self, stuff=""):
        return Part([Net(np.concatenate(self.P), np.concatenate(self.N), np.concatenate(self.T), None, stuff)]) if self.P else Part()


def panel(cs, thick, step=0.45, straight=((), ()), seed=0, stuff="field_concrete", rough=0.10, tint=None):
    """A wall or a slab from its flat drawing (u, w): front at depth 0 looking to -depth, back at thick. Where its border is not on a straight line (u's, w's) it was broken, and the break is rough through its thickness.
    Gives the part in (u, depth, w) and the broken places [(u, w), way out of the body]."""
    g, S, ends = rng_(seed), Loose(), []
    for c in cs.decompose():
        polys = [np.asarray(p) for p in c.to_polygons()]
        size = lambda p: 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1))  # noqa: E731
        polys = sorted((p for p in polys if abs(size(p)) > 0.02), key=lambda p: -abs(size(p)))
        if not polys:
            continue
        polys = [finer(p, step) for p in polys]
        P, T = fill(polys[0], polys[1:], step)
        t = P[T]
        turn = cross2(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) < 0
        T[turn] = T[turn][:, ::-1]
        move, k = np.zeros((len(P), 2)), 0
        for p in polys:
            sure = np.zeros(len(p), bool)
            for i in (0, 1):
                for v in straight[i]:
                    sure |= abs(p[:, i] - v) < 0.004
            out = np.roll(p, -1, 0) - np.roll(p, 1, 0)
            out = unit(np.column_stack([out[:, 1], -out[:, 0]]))             # the body lies on the left of its border
            shift = np.where(sure[:, None], 0, out * g.normal(0, rough, len(p))[:, None])
            move[k:k + len(p)] = shift
            ends += [(p[i], out[i]) for i in np.flatnonzero(~sure)]
            lay = [np.column_stack([q[:, 0], np.full(len(q), d), q[:, 1]]) for q, d in ((p, 0), (p + shift * g.uniform(0.2, 1.3, (len(p), 1)), thick * 0.5), (p + shift, thick))]
            for lo, hi in zip(lay, lay[1:]):
                S.quad(lo, hi, np.roll(hi, -1, 0), np.roll(lo, -1, 0))
            k += len(p)
        S.flat(np.column_stack([P[:, 0], np.zeros(len(P)), P[:, 1]]), T, (0, -1, 0))
        Q = P + move
        S.flat(np.column_stack([Q[:, 0], np.full(len(P), thick), Q[:, 1]]), T[:, ::-1], (0, 1, 0))
    p = S.part(stuff)
    return (p.tint(tint) if tint is not None and p.nets else p), ends


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


COURSE, HALF, LEAF = 2 / 28, 0.125, 0.12                         # red_brick_wall.pat: 28 courses and 8 bricks on 2 m


def brick_wall(wide, high, top, windows, leaves=3, seed=0, tint=None, stuff="field_brickwall"):
    """A brick wall that broke along its joints, brick by brick and leaf by leaf. top(u): how high it still stands; windows: [(u0, w0, u1, w1)]. In (u, depth, w), front looks to -depth."""
    g = rng_(seed)
    R, C = int(high / COURSE) + 1, int(wide / HALF)
    r, c = np.mgrid[0:R, 0:C]
    one = (c + r % 2) // 2                                       # which brick of its course
    uc, wc = (c + 0.5) * HALF, (r + 0.5) * COURSE
    ub0 = np.clip((one * 2 - r % 2 + 1) * HALF, 0, wide)
    M = np.zeros((leaves + 2, R + 2, C + 2), bool)
    for j in range(leaves):
        luck, whole = g.random((R, C + 2))[r, one], g.random((R, C + 2))[r, one] < 0.45              # a brick in two snapped where the crack ran
        ub = np.where(whole, ub0, uc)
        on = wc < top(ub) + 0.13 * luck + 0.35 * fbm(ub, wc * 0 + j * 7.7, 1.1, 3, 0.6, seed + j) - 0.15 * (j == 0)
        for a, b, d, e in windows:
            s = 0.5 * np.maximum(0, fbm(ub, wc, 0.5, 2, 0.5, seed + 90 + j) - 0.25)
            on &= ~((uc > a - s) & (uc < d + s) & (wc > b - 0.4 * s) & (wc < e + s))
        M[j + 1, 1:-1, 1:-1] = on
    S, I = Loose(), M[1:-1, 1:-1, 1:-1]
    p = lambda u, d, w: np.stack(np.broadcast_arrays(u, d, w), -1)  # noqa: E731
    for way, near in ((-1, M[:-2, 1:-1, 1:-1]), (1, M[2:, 1:-1, 1:-1])):
        for j in range(leaves):
            d, E = (j + (way > 0)) * LEAF, np.zeros((R, C + 2), int)
            E[:, 1:-1] = (I & ~near)[j]
            e = np.diff(E, axis=1)
            rows, a, b = [], [], []
            for q in range(R):
                for x, y in zip(np.flatnonzero(e[q] > 0), np.flatnonzero(e[q] < 0)):
                    cuts = np.r_[np.arange(x, y, 6), y]
                    rows += [q] * (len(cuts) - 1); a += list(cuts[:-1]); b += list(cuts[1:])
            rows, a, b = np.array(rows, int), np.array(a, float) * HALF, np.array(b, float) * HALF
            z, y = rows * COURSE, (rows + 1) * COURSE
            S.quad(*((p(a, d, z), p(b, d, z), p(b, d, y), p(a, d, y)) if way < 0 else (p(b, d, z), p(a, d, z), p(a, d, y), p(b, d, y))))
    j, q, k = np.nonzero(I & ~M[1:-1, 2:, 1:-1]); d, u, w = j * LEAF, k * HALF, (q + 1) * COURSE
    S.quad(p(u, d, w), p(u + HALF, d, w), p(u + HALF, d + LEAF, w), p(u, d + LEAF, w))
    j, q, k = np.nonzero(I & ~M[1:-1, :-2, 1:-1]); d, u, w = j * LEAF, k * HALF, q * COURSE
    S.quad(p(u, d, w), p(u, d + LEAF, w), p(u + HALF, d + LEAF, w), p(u + HALF, d, w))
    j, q, k = np.nonzero(I & ~M[1:-1, 1:-1, 2:]); d, u, w = j * LEAF, (k + 1) * HALF, q * COURSE
    S.quad(p(u, d, w), p(u, d + LEAF, w), p(u, d + LEAF, w + COURSE), p(u, d, w + COURSE))
    j, q, k = np.nonzero(I & ~M[1:-1, 1:-1, :-2]); d, u, w = j * LEAF, k * HALF, q * COURSE
    S.quad(p(u, d, w), p(u, d, w + COURSE), p(u, d + LEAF, w + COURSE), p(u, d + LEAF, w))
    q = S.part(stuff)
    n = q.nets[0]
    side = abs(n.N).argmax(1)
    n.UV = np.stack([np.where(side == 0, n.P[:, 1], n.P[:, 0]), np.where(side == 2, n.P[:, 1], 280 * COURSE - n.P[:, 2])], 1)
    return q.tint(tint) if tint is not None else q


def skin_coat(wide, high, top, windows, keep, seed=0, tint=None, off=0.02, stuff="field_plaster"):
    """What is left of the plaster on the front of a brick wall. keep(u, w): above 0 it is still there."""
    P, T = fill(np.array([(0, 0), (wide, 0), (wide, high), (0, high)], float), (), 0.13)
    P = P + 0.045 * np.column_stack([fbm(P[:, 0], P[:, 1], .2, 2, .6, seed + 1), fbm(P[:, 0], P[:, 1], .2, 2, .6, seed + 2)]) * ((P[:, :1] > .05) & (P[:, :1] < wide - .05) & (P[:, 1:] > .05))
    ok = (keep(P[:, 0], P[:, 1]) > 0) & (P[:, 1] < top(P[:, 0]) - 0.45)
    for a, b, c, d in windows:
        ok &= ~((P[:, 0] > a - 0.10) & (P[:, 0] < c + 0.10) & (P[:, 1] > b - 0.10) & (P[:, 1] < d + 0.3))
    T = T[ok[T].all(1)]
    c = cross2(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) < 0
    T[c] = T[c][:, ::-1]
    Q = np.column_stack([P[:, 0], np.full(len(P), -off), P[:, 1]])
    p = Part([Net(Q, np.tile((0, -1.0, 0), (len(P), 1)), T, None, stuff).only(np.ones(len(T), bool))])
    return p.tint(tint) if tint is not None else p


def plate_of(P, T, thick):
    """A closed thin plate from a net of places (its upper side)."""
    P, T = np.asarray(P, float), np.asarray(T).copy()
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    N = np.zeros_like(P)
    for i in range(3):
        np.add.at(N, T[:, i], n)
    N = unit(N); Q = P - N * thick
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    have = {(a, b) for a, b in e.tolist()}
    rim = np.array([(a, b) for a, b in e.tolist() if (b, a) not in have])
    S = Loose()
    S.quad(P[rim[:, 0]], Q[rim[:, 0]], Q[rim[:, 1]], P[rim[:, 1]])
    return Part([Net(P, N, T), Net(Q, -N, T[:, ::-1].copy())] + S.part().nets)


def ccw(P, T):
    T = np.asarray(T).copy()
    c = cross2(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]) < 0
    T[c] = T[c][:, ::-1]
    return T


def slab_piece(w, d, thick, seed, stuff="field_rubble", bars=3, tint=(.84, .81, .76), r=.011):
    """A broken piece of a floor: flat on both sides, torn all round, its bars hang out. Lies on z = 0. Gives (concrete, bars)."""
    g = rng_(seed)
    c = np.array([(-.5, -.5), (.1, -.55), (.5, -.35), (.45, .5), (-.2, .45), (-.55, .2)]) * (w, d) * (1, g.choice((-1, 1))) + g.uniform(-.14, .14, (6, 2)) * (w, d)
    line = ragged(np.concatenate([c, c[:1]]), .28, max(.07, .10 * w), seed + 1)[:-1]
    p, ends = panel(area(line), thick, max(.18, .3 * w), ((), ()), seed + 2, stuff, .015 + .12 * thick, tint)
    M = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, thick], [0, 0, 0, 1.0]])
    iron = Part()
    side = unit(g.normal(size=2))                                 # the bars run one way: they come out on one side
    hang = sorted(ends, key=lambda e: -(e[1] @ side))[:bars * 2:2]
    for q, n in hang:
        b = (M @ (q[0], thick * .5, q[1], 1))[:3]; h = M[:3, :3] @ (n[0], 0, n[1])
        iron += bent(b, h + (0, 0, .30), g.uniform(.15, .55) * min(1.3, .4 + w / 2), r, -.25, int(g.integers(1 << 30)))
    return p.put(M), iron


def bricks_():
    """A whole brick and two halves, 1 long, 1 wide, 1 high: scale them with (.25, .12, .07)."""
    f = lambda e: hull(np.array([(-.5, y, z) for y in (-.5, .5) for z in (-.5, .5)] + [(x, y, z) for x, (y, z) in zip(e, ((-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5), (0, .1)))]))  # noqa: E731
    r = rng_(3)

    def f(e):                                                    # its corners are knocked off, each a little differently
        C = [(-.5, y, z) for y in (-.5, .5) for z in (-.5, .5)] + [(x, y, z) for x, (y, z) in zip(e, ((-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5)))]
        out = [(e[4], 0, .1)]
        for c in np.array(C):
            k = r.uniform(.02, .07) if r.random() < .7 else r.uniform(.10, .24)
            out += [c - np.sign(c) * (k * .5 * (i == 0), k * (i == 1), k * 1.4 * (i == 2)) for i in range(3)]
        return hull(np.array(out))
    return [f((.5, .5, .5, .5, .5)), f((.1, .25, .02, .12, .22)), f((-.12, .05, .0, -.2, .06))]


def sound(part):
    """Without triangles that have no area; where a direction is missing or looks away from its triangle, the triangle's own."""
    out = []
    for n in part.nets:
        c = np.cross(n.P[n.T[:, 1]] - n.P[n.T[:, 0]], n.P[n.T[:, 2]] - n.P[n.T[:, 0]])
        size = np.linalg.norm(c, axis=1)
        edge = np.max([np.linalg.norm(n.P[n.T[:, i]] - n.P[n.T[:, i - 1]], axis=1) for i in range(3)], 0)
        ok = size > 1e-7 * edge**2 + 1e-14                     # only what has no area at all: a thin one that is left out leaves a crack
        T, f = n.T[ok], c[ok] / size[ok][:, None]
        N = unit(n.N)
        bad = ((N[T] * f[:, None]).sum(-1) < .05).any(1) | ~np.isfinite(N[T]).all((1, 2))
        k = T[bad]
        m = np.arange(3 * len(k)).reshape(-1, 3) + len(n.P)
        put = lambda a, b: None if a is None else np.concatenate([a, b])  # noqa: E731
        out.append(Net(np.concatenate([n.P, n.P[k].reshape(-1, 3)]), np.concatenate([np.nan_to_num(N), np.repeat(f[bad], 3, 0)]), np.concatenate([T[~bad], m]),
                       None if n.UV is None else put(n.UV, n.UV[k].reshape(-1, 2)), n.stuff, None if n.C is None else put(n.C, n.C[k].reshape(-1, 3))).only(np.ones(int(ok.sum()), bool)))
    return Part(out)


def frame_(x, y, z, yaw):
    M = np.eye(4); M[:3, :3] = turning(yaw, "z"); M[:3, 3] = (x, y, z)
    return M


def rest(part, x, y, ground, sink=0.02, on=None):
    """Set down at (x, y): as low as it can be without standing in the earth, then sunk by so much."""
    p = part.move(x, y, 0)
    P = np.concatenate([n.P for n in p.nets if on is None or n.stuff == on])      # on: only this stuff carries it
    return p.move(z=float(np.max(ground(P[:, 0], P[:, 1]) - P[:, 2])) - sink)
