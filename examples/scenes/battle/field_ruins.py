"""What is left of three houses, and their rubble. Every wall is drawn flat as (u, w) and set up; the front looks to -y of the house."""
from field_ground import EYE, HEAPS, height
from field_lib import *

UP = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])
LEVEL = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.0]])   # (u, depth, w) -> floor: w goes back, depth goes down


def grimy(windows=(), seed=0, base=0.86):
    """Tint of a wall: soot above its openings, splashed earth at its foot, rain."""
    def f(P):
        u, w = P[:, 0], P[:, 2]
        k = base + 0.13 * fbm(u, w, 3.0, 4, .6, seed) + 0.10 * fbm(u * 2.2, w * 0.35, 1.0, 3, .6, seed + 1)
        for a, b, c, d in windows:
            x = np.maximum(0, np.maximum(a - u, u - c)) / 0.35
            y = np.where(w > d - 0.5, np.maximum(0, w - d) / 1.5, (d - 0.5 - w) / 0.5)
            k = k * (1 - 0.72 * np.exp(-(x**2 + y**2 * (1 + 0.5 * fbm(u, w, 0.8, 2, .5, seed + 2)))))
        C = np.clip(k, .1, 1)[:, None] * (1, .93, .83)
        low = (0.75 * smooth(1.5, 0.0, w + 0.5 * fbm(u, w * 0, 1.5, 2, .5, seed + 3)))[:, None]
        return C * (1 - low) + C * low * (0.80, 0.70, 0.58)
    return f


def top_line(points):
    P = np.asarray(points, float)
    return lambda u: np.interp(u, P[:, 0], P[:, 1])


def rods(ends, M, thick, every=2, long=(.3, 1.1), seed=0, droop=.5, r=.013):
    """Reinforcing bars out of the broken places of a panel."""
    g, out = rng_(seed), []
    for (p, n) in ends[::every]:
        if g.random() < .8:
            a = M @ np.array([p[0], thick * g.uniform(.25, .75), p[1], 1.0]); d = M[:3, :3] @ np.array([n[0], 0, n[1]])
            out.append(bent(a[:3], d, g.uniform(*long), r, droop, int(g.integers(1 << 30))))
    return sum(out, Part())


# ---------------------------------------------------------------- A and C: brick
def brick_house(M, wide, deep, high, top, left, back, windows, side, seed, plaster=.1, floors=()):
    out = {}
    z0 = -.6
    tintd = grimy(windows, seed)
    F = brick_wall(wide, high, top, windows, 3, seed, tintd)
    L = brick_wall(deep, high, left, side, 3, seed + 20, grimy(side, seed + 5)).turn(-90).move(.36, deep + .0, 0)          # its front looks to -x
    B = brick_wall(wide, high, back, [(a + .2, b, c + .2, d) for a, b, c, d in windows], 2, seed + 40, grimy(windows, seed + 9, .7)).move(0, deep, 0)
    out["brick"] = (F + L + B).move(z=z0)
    coat = skin_coat(wide, high, top, windows, lambda u, w: fbm(u, w, 2.6, 4, .55, seed + 60) + plaster, seed, tintd)
    coat += skin_coat(wide, high, back, windows, lambda u, w: fbm(u, w, 2.2, 4, .55, seed + 61) + plaster + .15, seed, grimy(windows, seed + 11, .8)).move(0, deep, 0)
    out["coat"] = coat.move(z=z0)
    lint = [box(c - a + .4, .30, .2, round=.012).move((a + c) / 2, .13, d - .01) for a, b, c, d in windows if top((a + c) / 2) > d + .45 and top(a) > d + .3 and top(c) > d + .3]
    sill = [box(c - a + .2, .24, .08, round=.01).move((a + c) / 2, -.03, b - .06) for a, b, c, d in windows if top((a + c) / 2) > b + .1]
    out["lintels"] = sum(lint + sill, Part()).tint((.72, .68, .62)).move(z=z0)
    slabs, iron = Part(), Part()
    for k, (w, reach, far) in enumerate(floors):                                                                            # what still hangs on the walls of the floors
        edge = ragged([(far, deep), (reach, deep * .75), (reach * .62, deep * .5), (reach * .5, deep * .16), (reach * .2, 0.3)], .5, .2, seed + 70 + k)
        cs = area(np.concatenate([[(0.3, .36)], [(0.3, deep)], edge])[::-1]) ^ box2(.3, .36, wide, deep)
        p, ends = panel(cs, .2, .6, ((.3, wide), (.36, deep)), seed + 80 + k, tint=(.70, .66, .60))
        slabs += p.put(LEVEL).move(z=w + z0)
        iron += rods(ends, np.array(M @ shift(0, 0, w + z0) @ LEVEL), .2, 3, (.3, 1.2), seed + k, .9)
    out["slabs"] = slabs
    return {k: v.put(M) for k, v in out.items()} | {"iron": iron}


def shift(x, y, z):
    M = np.eye(4); M[:3, 3] = (x, y, z); return M


def house_a():
    W = [(1.0 + 2.55 * i, 1.5 + 3.3 * k, 2.15 + 2.55 * i, 3.25 + 3.3 * k) for k in range(3) for i in range(4)]
    W[1] = (3.5, .1, 4.9, 2.95)                                                                                          # the door
    top = top_line([(0, 9.6), (1.0, 9.9), (2.2, 8.9), (3.0, 7.2), (4.3, 7.6), (5.1, 5.9), (6.2, 5.5), (7.0, 3.9), (8.2, 4.3), (9.2, 2.6), (10.3, 1.9), (11, 1.2)])
    left = top_line([(0, 5.2), (1.5, 6.2), (3.0, 8.2), (5.0, 9.0), (6.6, 9.9), (7.2, 9.9)])
    back = top_line([(0, 9.2), (1.2, 7.8), (2.6, 8.3), (4.2, 5.4), (6.0, 5.0), (7.2, 6.3), (8.5, 6.6), (9.3, 4.2), (11, 3.2)])
    side = [(2.2, 1.5, 3.4, 3.25), (2.2, 4.8, 3.4, 6.5), (4.9, 4.8, 6.0, 6.5)]
    return brick_house(frame_(-5.8, 25.6, 0, 5), 11, 7.2, 10.5, top, left, back, W, side, 300, .05, ((3.55, 6.0, 7.8), (6.85, 3.0, 4.0)))


def house_c():
    W = [(1.2 + 2.9 * i, 1.6 + 3.2 * k, 2.4 + 2.9 * i, 3.3 + 3.2 * k) for k in range(2) for i in range(4)]
    top = top_line([(0, 2.4), (1.5, 3.2), (2.6, 4.9), (4.2, 6.3), (5.5, 7.6), (6.3, 7.7), (7.4, 6.2), (8.2, 6.5), (9.4, 4.4), (11, 3.0), (12.5, 2.2)])
    side = [(2.5, 1.6, 3.7, 3.3)]
    low = top_line([(0, 1.5), (2.5, 2.3), (4, 1.6), (7, 4.0), (9, 2.1), (12.5, 1.2)])
    return brick_house(frame_(-48.5, 44.0, 0, 28), 12.5, 6.5, 8.2, top, low, low, W, side, 400, .30)


# ---------------------------------------------------------------- B: a frame of concrete
def house_b():
    """Three storeys of slabs on columns; its right end came down."""
    M = frame_(-43.5, 18.5, 0, 38)
    wide, deep, high, t = 15.0, 7.0, 3.3, .24
    xs, ys = [.25, 5.0, 9.8, 14.6], [.25, 6.7]
    reach = [15.2, 11.2, 6.6]                                                                 # how far each floor still goes
    g, conc, iron, walls = rng_(77), Part(), Part(), Part()
    z = lambda k: k * high - .5  # noqa: E731
    for k in range(3):
        r = reach[k]
        edge = ragged([(r - 1.6, -.4), (r - .5, deep * .25), (r - 1.5, deep * .5), (r + .5, deep * .75), (r + .2, deep + .4)], .7, .2, 500 + k)
        cs = (area(np.concatenate([edge, [(0, deep + .4)], [(0, -.4)]])) ^ box2(0, 0, min(r + 1, wide), deep)) - area(ragged([(3.0 + 2 * k, 2.2), (4.6 + 2 * k, 2.6), (4.9 + 2 * k, 4.2), (3.2 + 2 * k, 4.4), (3.0 + 2 * k, 2.2)], .5, .2, 520 + k))
        p, ends = panel(cs, t, .6, ((0, wide), (0, deep)), 510 + k, tint=grimy((), 510 + k, .80))
        L = shift(0, 0, z(k + 1)) @ LEVEL
        conc += p.put(L)
        iron += rods(ends, M @ L, t, 2, (.4, 1.7), 530 + k, .8)
        for j, y in enumerate(ys):                                                            # beams below the front and the back edge
            e = r - 1.5 + 1.3 * j + g.uniform(-.3, .3)
            b, ends = panel(area(np.concatenate([[(0, 0)], ragged([(e, 0), (e + .35, .42)], .5, .15, 540 + k + 9 * j), [(0, .42)]])), .30, .7, ((0,), (0, .42)), 550 + k + 9 * j, tint=(.72, .68, .62))
            L = shift(0, y - .15, z(k + 1) - t - .42)
            conc += b.put(L)
            iron += rods(ends, M @ L, .3, 1, (.5, 1.5), 560 + k + 9 * j, .7)
            for i, x in enumerate(xs):
                if x < r - 1.3 + 1.2 * j:
                    conc += box(.42, .42, high - t + .02, round=.02).tint(grimy((), 9 + i, .82)).move(x if i else x + .0, y, z(k))
                elif x < (r if k else 99) + 3.2:                                               # a stump with its bars
                    h = g.uniform(.7, 1.9)
                    s, ends = panel(area(np.concatenate([[(-.21, 0), (.21, 0)], ragged([(.21, h), (-.21, h + .35)], .6, .14, 570 + i + 5 * k)])), .42, .3, ((-.21, .21), (0,)), 580 + i, tint=(.74, .70, .64))
                    L = shift(x, y - .21, z(k))
                    conc += s.put(L)
                    for q in range(4):
                        iron += bent((M @ L @ np.array([(-.13, .13)[q % 2], .09 + .24 * (q // 2), h + .05, 1]))[:3], (g.normal(0, .12), g.normal(0, .12), 1), g.uniform(.5, 1.3), .015, .9, 590 + q + 4 * i + 16 * k)
    # brick between the columns, where it held
    for k, i, top in ((0, 0, [(0, 2.6), (4.4, 2.6)]), (0, 1, [(0, 2.6), (1.5, 2.6), (2.6, 1.3), (4.4, .9)]), (1, 0, [(0, 2.6), (2.4, 2.6), (3.6, 1.7), (4.4, 1.5)]), (1, 1, [(0, 1.1), (2, .5), (4.4, .3)]), (2, 0, [(0, 2.5), (1.4, 1.9), (4.4, .6)])):
        W = [(1.3, .95, 3.1, 2.25)]
        long_ = xs[i + 1] - xs[i] - .42
        walls += brick_wall(long_, 2.62, top_line(top), W, 2, 600 + i + 3 * k, grimy(W, 610 + i + 3 * k, .85)).move(xs[i] + .21, .14, z(k))
    for k, top in ((0, [(0, 2.6), (6, 2.6)]), (1, [(0, 2.6), (3.5, 2.6), (6, 1.2)]), (2, [(0, .8), (3, 2.3), (6, 2.5)])):                                                  # its left end
        walls += brick_wall(6.0, 2.62, top_line(top), [(2.2, .95, 3.8, 2.25)], 2, 640 + k, grimy([(2.2, .95, 3.8, 2.25)], 650 + k, .8)).turn(-90).move(.16, 6.49, z(k))
    # two slabs that came down: one leans with its upper edge on the first floor, one lies on the heap
    for k, (w, d, at_, lean, turn_) in enumerate(((5.6, 5.0, (9.6, .9, 2.55), 33, 3), (4.6, 4.2, (11.6, 2.4, 1.05), 15, -14))):
        cs = area(np.concatenate([[(0, 0)], ragged([(w, .3), (w + .5, d * .5), (w - .3, d)], .6, .2, 660 + k), [(0, d)]]))
        p, ends = panel(cs, t, .6, ((0,), (0, d)), 670 + k, tint=(.78, .74, .68))
        L = shift(*at_) @ frame_(0, 0, 0, turn_) @ np.block([[turning(lean, "y"), np.zeros((3, 1))], [np.zeros((1, 3)), 1]]) @ LEVEL
        conc += p.put(L)
        iron += rods(ends, M @ L, t, 2, (.4, 1.4), 680 + k, .3)
    return {"concrete": conc.put(M), "brick": walls.put(M), "iron": iron}


# ---------------------------------------------------------------- rubble
def rubble():
    """Broken concrete and bricks on the heaps and round them."""
    g, conc, brick, wood, iron = rng_(31), [], [], [], Part()
    C = [chunk(k) for k in range(9)]
    unit_brick = hull(np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]))
    half = hull(np.array([(x, y, z) for x in (-.5,) for y in (-.5, .5) for z in (-.5, .5)] + [(.1, -.5, -.5), (.25, .5, -.5), (.02, -.5, .5), (.12, .45, .5)]))
    for i, (cx, cy, a, b, turn, up) in enumerate(HEAPS):
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        put = lambda n, k: (lambda u, v: (cx + c * u * a - s * v * b, cy + s * u * a + c * v * b))(*(g.normal(0, k, (2, n))))  # noqa: E731
        for shapes, n, lo, hi, p, kind in ((C, 760, .07, .46, 2.6, "c"), (bricks_(), (1000, 700, 500, 500, 800)[i], 0, 0, 1, "b")):
            x, y = put(n, .62 if hi < 1 else .5)
            keep = ((x - EYE[0]) * .578 - (y - EYE[1]) * .816 < -18) & (abs(x) + abs(y) > 9)
            x, y = x[keep], y[keep]
            n, R = len(x), spun(g, len(x), .55)
            which = g.integers(0, len(shapes), n)
            tone = g.uniform(.55, .98, n)[:, None] * (1, .96, .90) * np.where(g.random(n) < .12, .45, 1)[:, None]
            size = np.repeat((lo + (hi - lo) * g.random(n)**p)[:, None], 3, 1) * ((1.2, 1.2, .55) if hi > 1 else (1, 1, 1)) if kind == "c" else np.tile((.25, .12, .07), (n, 1))
            for k, q in enumerate(shapes):
                on = which == k
                (conc if kind == "c" else brick).append(many(q, np.column_stack([x[on], y[on]]), R[on], size[on], "field_rubble" if kind == "c" else "field_brick", tone[on], height, .22))
        for q in range(13):                                                                   # pieces of the floors
            u, v = (float(k[0]) for k in put(1, .55))
            if (u - EYE[0]) * .578 - (v - EYE[1]) * .816 < -19:
                w = g.uniform(.8, 2.6)
                p, r = slab_piece(w, w * g.uniform(.5, .9), .2, 700 + q + 20 * i, tint=tuple(g.uniform(.66, .9) * np.array([1, .97, .92])))
                both, n_ = (p + r).turn(g.normal(0, 17), "x").turn(g.normal(6, 15), "y").turn(g.uniform(0, 360)), len(p.nets)
                both = rest(both, u, v, height, .25 * w * .4, "field_rubble")
                conc.append(both.pick("field_rubble")); iron += both.pick("field_rust")
        x, y = put(7, .6)                                                                     # laths and beams out of the roof
        for q, (u, v) in enumerate(zip(x, y)):
            if (u - EYE[0]) * .578 - (v - EYE[1]) * .816 < -20:
                l = g.uniform(1.2, 3.6)
                p = splinter(l, g.uniform(.05, .10), g.uniform(.07, .13), int(g.integers(1 << 30))).turn(g.uniform(-28, 28), "y").turn(g.uniform(0, 360))
                wood.append(rest(p, u, v, height, .22))
        for q in range(8):
            u, v = put(1, .5)
            iron += bent((u[0], v[0], height(u[0], v[0]) + .05), (g.normal(), g.normal(), 1.2), g.uniform(.7, 2.0), .013, 1.3, int(g.integers(1 << 30)), 9)
    return {"concrete": sum(conc, Part()).one(), "brick": sum(brick, Part()).one(), "wood": sum(wood, Part()).one(), "iron": iron.one()}


def splinter(l, w, h, seed=0, sides=(False, True)):
    """A squared timber along x that broke off in long splinters at one end or both."""
    g, n = rng_(seed), 5
    u = np.linspace(-.5, .5, n)
    sec = np.array([(a * w, -.5 * h) for a in u] + [(.5 * w, a * h) for a in u[1:]] + [(a * w, .5 * h) for a in u[::-1][1:]] + [(-.5 * w, a * h) for a in u[::-1][1:-1]])
    k = len(sec)
    rows = []
    jag = g.exponential(.9 * max(w, h), (2, k)) * (1 + .8 * np.sin(np.arange(k)))[None]
    for t in (0, .03, .3, .6, .97, 1):
        x = np.full(k, t * l)
        if t == 0 and sides[0]:
            x = jag[0]
        if t == 1 and sides[1]:
            x = l - jag[1] + .5 * h
        if t in (.03, .97):
            x = x + (2.5 * h if t < .5 else -2.5 * h) * (sides[0] if t < .5 else sides[1])
        q = sec * (1 + .05 * g.normal(size=(k, 1)))
        rows.append(np.column_stack([x, q]))
    S = Loose()
    for a, b in zip(rows, rows[1:]):
        S.quad(a, np.roll(a, -1, 0), np.roll(b, -1, 0), b)
    for r, flip in ((rows[0], True), (rows[-1], False)):
        m = np.tile(r.mean(0) + (h * (1 if flip else -1) * sides[0 if flip else 1], 0, 0), (k, 1))
        a, b = r, np.roll(r, -1, 0)
        for q in range(k):
            f = (b[q], a[q], m[q]) if flip else (a[q], b[q], m[q])
            n_ = unit(np.cross(f[1] - f[0], f[2] - f[0]))
            if n_[0] * (-1 if flip else 1) < 0:                  # the hollow of the break is seen from its end
                f, n_ = f[::-1], -n_
            S.P.append(np.array(f)); S.N.append(np.tile(n_, (3, 1))); S.T.append(np.array([[0, 1, 2]]) + S.k); S.k += 3
    p = S.part("field_wood")
    n_ = p.nets[0]
    flat = n_.P @ np.eye(3)                                      # the grain of the picture runs along the timber
    side = abs(n_.N).argmax(1)
    n_.UV = np.column_stack([np.where(side == 1, flat[:, 2], flat[:, 1]) + seed % 7 * .13, flat[:, 0] + seed % 5 * .21])
    c = np.cross(n_.P[n_.T[:, 1]] - n_.P[n_.T[:, 0]], n_.P[n_.T[:, 2]] - n_.P[n_.T[:, 0]])
    return p.smooth(30)


def parts():
    out = {}
    for name, h in (("a", house_a()), ("b", house_b()), ("c", house_c())):
        for k, v in h.items():
            if v.triangles:
                out[f"field_ruin_{name}_{k}"] = v.of("field_concrete").one()
    for k, v in rubble().items():
        out[f"field_rubble_{k}"] = v
    return out
