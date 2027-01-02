"""What stands behind the battlefield: a shot-up town on the rise, pylons with their wires, two chimneys, a water tower, a belt of dead trees. Places are (metres from the camera, direction as the camera sees it)."""
import march  # noqa: F401  (the ground with its way first)
import numpy as np
from field import tree
from field_ground import EYE, height
from field_lib import *
from field_ruins import grimy, LEVEL, shift, top_line


def spot(far, way):
    a = np.radians(way); return float(EYE[0] + far * np.cos(a)), float(EYE[1] + far * np.sin(a))


def down(x, y, r=4.0):
    a = np.arange(8) * np.pi / 4; return float(np.min(height(x + r * np.cos(a), y + r * np.sin(a))))


def house(wide, deep, floors, seed, kind, hurt):
    """Four walls with the holes of their windows, torn off at the top, and what is left of the floors. hurt: 0 whole, 1 mostly gone."""
    g, H, out = rng_(seed), 3.1, Part()
    high = floors * H + .6
    a = np.r_[0, np.sort(g.uniform(.1, .9, 5)), 1]
    def ruin(w, k):
        y = high * (1 - hurt * np.clip(g.uniform(-.1, 1.0, 7), 0, 1)); y[int(g.integers(0, 7))] = high
        return ragged([(w * u, v) for u, v in zip(a, y)], .8, .5, seed * 9 + k)
    for k, (w, yaw, at_) in enumerate(((wide, 0, (0, 0)), (deep, 90, (wide, 0)), (wide, 180, (wide, deep)), (deep, 270, (0, deep)))):
        n = max(1, int(w / 2.7)); gap = w / n
        W = [(gap * (i + .5) - .6, .9 + H * f, gap * (i + .5) + .6, 2.45 + H * f) for f in range(floors) for i in range(n)]
        line = ruin(w, k); line[:, 0] = np.clip(line[:, 0], 0, w)
        cs = area(np.concatenate([[(0, -1.5), (w, -1.5)], line[::-1]])) ^ box2(0, -1.5, w, high)
        for q in W: cs = cs - box2(*q)
        for _ in range(int(g.integers(1, 3) * (1 + hurt))):                            # shell holes
            x, y, r = g.uniform(1, w - 1), g.uniform(1.5, high * .8), g.uniform(.6, 1.5); t = np.sort(g.uniform(0, 2 * np.pi, 11)); s = r * g.uniform(.7, 1.1, 11); cs = cs - area(np.column_stack([x + s * np.cos(t), y + s * np.sin(t)]))
        p, _ = panel(cs, .34, 1.4, ((0, w), (-1.5,)), seed * 7 + k, kind, .10, grimy(W, seed + k, .78))
        out += p.turn(yaw).move(*at_, 0)
    for f in range(1, floors + 1):
        r = wide * (1 - .75 * hurt * g.uniform(.4, 1.0))
        if f == floors and g.random() < .6: continue
        cs = area(np.concatenate([[(.35, deep - .35), (.35, .35)], ragged([(r, .35), (r - 1, deep * .5), (r + .4, deep - .35)], .9, .5, seed + 31 * f)])) ^ box2(.35, .35, wide - .35, deep - .35)
        out += panel(cs, .25, 1.6, ((.35,), (.35, deep - .35)), seed + f, "field_concrete", .1, (.62, .58, .52))[0].put(LEVEL).move(z=f * H)
    return out.move(-wide / 2, -deep / 2, 0)


def town():
    """Streets of it on the rise, thicker towards the middle; a church tower and a block with more floors among them."""
    out, g = [], rng_(91)
    L = [(92, 93, 11, 8, 2, "field_plaster", .6, 12), (104, 98.5, 13, 9, 3, "field_brickwall", .55, -8), (97, 104, 9, 9, 2, "field_plaster", .8, 30), (116, 102, 17, 10, 5, "field_concrete", .5, 20), (122, 108.5, 14, 10, 3, "field_brickwall", .45, -15),
         (101, 110.5, 10, 8, 2, "field_plaster", .75, 5), (126, 114, 20, 11, 6, "field_concrete", .6, 38), (109, 116.5, 12, 8, 3, "field_plaster", .5, -22), (128, 120, 13, 9, 3, "field_brickwall", .6, 10), (115, 122.5, 10, 8, 2, "field_brickwall", .8, 42),
         (130, 126, 15, 10, 4, "field_plaster", .55, -5), (118, 130, 11, 9, 2, "field_plaster", .7, 25), (127, 134.5, 14, 9, 3, "field_brickwall", .65, 0), (112, 139, 10, 8, 2, "field_plaster", .8, -30), (124, 143.5, 13, 9, 3, "field_concrete", .6, 15), (106, 149, 11, 8, 2, "field_brickwall", .7, 33)]
    for i, (far, way, w, d, f, kind, hurt, yaw) in enumerate(L):
        x, y = spot(far, way); out.append(house(w, d, f, 900 + i, kind, hurt).turn(way - 90 + yaw).move(x, y, down(x, y)))
    x, y = spot(112, 106)                                                                # the church: a tower whose spire is gone but for one side
    t = Part(); W = [(1.9, 11.5, 3.1, 14.2), (1.9, 5.0, 3.1, 6.6)]
    for k, yaw in enumerate((0, 90, 180, 270)):
        cs = area([(0, -1.5), (5, -1.5), *ragged([(5, 17.5 - 2.5 * (k == 1)), (3.3, 18.4 - 4 * (k == 1)), (1.7, 17.0 + .9 * (k == 3)), (0, 17.8)], .6, .4, 70 + k)]) ^ box2(0, -1.5, 5, 21)
        for q in W: cs = cs - box2(*q)
        t += panel(cs, .5, 1.2, ((0, 5), (-1.5,)), 75 + k, "field_brickwall", .1, grimy(W, 80 + k, .8))[0].turn(yaw).move(*((0, 0), (5, 0), (5, 5), (0, 5))[k], 0)
    spire = sum((bar([(a, b, 17.3), (2.5, 2.5, 25.5 if (a, b) != (5, 0) else 20.0)][:2], [.16, .09], 5, "field_wood") for a, b in ((.2, .2), (4.8, .2), (4.8, 4.8), (.2, 4.8))), Part())
    spire += sum((bar([(2.5 - s, 2.5 - s, z), (2.5 + s, 2.5 - s, z), (2.5 + s, 2.5 + s, z), (2.5 - s, 2.5 + s, z), (2.5 - s, 2.5 - s, z)], .07, 4, "field_wood") for z, s in ((19.2, 1.75), (21.4, 1.15))), Part())
    out.append((t + spire).move(-2.5, -2.5, 0).turn(24).move(x, y, down(x, y)))
    return sum(out, Part())


def chimneys():
    """Two stacks of a brick works, one of them shot off half way up."""
    out, g = Part(), rng_(5)
    for far, way, high, seed in ((119, 136.5, 33, 1), (123, 140.5, 17, 2)):
        x, y = spot(far, way); k, n = 20, 22; f = np.arange(k) * 2 * np.pi / k; z = np.linspace(-1, high, n); r = (1.75 - .75 * z / 33)[:, None] * np.ones(k); r[-2:] += .16 * (seed == 1)
        P = np.stack([r * np.cos(f), r * np.sin(f), np.repeat(z[:, None], k, 1)], -1)
        P[-1, :, 2] += g.uniform(-.3, .3, k) + (2.6 * np.cos(f - 1) if seed == 2 else .3 * np.cos(f))
        Q = P * (.78, .78, 1); S = Loose()
        for a, b in zip(P, P[1:]): S.quad(a, np.roll(a, -1, 0), np.roll(b, -1, 0), b)
        for a, b in zip(Q, Q[1:]): S.quad(np.roll(a, -1, 0), a, b, np.roll(b, -1, 0))
        S.quad(P[-1], np.roll(P[-1], -1, 0), np.roll(Q[-1], -1, 0), Q[-1])
        out += S.part("field_brickwall").smooth(40).tint(lambda P, h=high: np.clip(.82 - .5 * smooth(h * .7, h, P[:, 2]) + .12 * fbm(P[:, 0] + P[:, 1], P[:, 2] * .3, 2, 3, .6, 3), .1, 1)[:, None] * (1, .93, .85)).move(x, y, down(x, y))
    return out


def lattice(high, seed=0):
    """A pylon of angle iron: four legs that lean together, crosses between them, three arms; gives it and where the wires hang."""
    p, w = Part(), lambda z: 2.3 * (1 - z / high) ** 1.25 + .32
    Z = high * (1 - (1 - np.linspace(0, 1, 9)) ** 1.25); c = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    for a, b in c: p += bar([(a * w(z), b * w(z), z) for z in Z], .085, 4, "field_rust")
    for z0, z1 in zip(Z, Z[1:]):
        for (a, b), (e, f) in zip(c, c[1:] + c[:1]):
            p += bar([(a * w(z0), b * w(z0), z0), (e * w(z1), f * w(z1), z1)], .045, 3, "field_rust") + bar([(e * w(z0), f * w(z0), z0), (a * w(z1), b * w(z1), z1)], .045, 3, "field_rust") + bar([(a * w(z1), b * w(z1), z1), (e * w(z1), f * w(z1), z1)], .045, 3, "field_rust")
    hang = []
    for z, l in ((high * .70, 4.6), (high * .84, 3.9), (high * .97, 3.1)):
        for s in (-1, 1):
            tip = (s * l, 0, z + .1)
            for y in (-1, 1): p += bar([(s * w(z), y * w(z), z), tip], .06, 4, "field_rust") + bar([(s * w(z), y * w(z), z + .95), tip], .045, 3, "field_rust")
            p += bar([tip, (s * l, 0, z - 1.0)], .07, 5, "field_wire"); hang.append((s * l, 0, z - 1.0))
    return p, hang


def pylons():
    iron, wire, was = Part(), Part(), None
    for i, (far, way, turn_, lean) in enumerate(((150, 96, 12, 0), (112, 119.5, 12, 2), (84, 136.5, 10, 9), (88, 152, 18, 0))):
        x, y = spot(far, way); p, hang = lattice(23.0, i); M = np.eye(4); M[:3, :3] = turning(turn_ + 65, "z") @ turning(lean, "x"); M[:3, 3] = (x, y, down(x, y, 2.4) - .2)
        iron += p.put(M); H = [(M @ (*q, 1))[:3] for q in hang]
        if was is not None:
            for k, (a, b) in enumerate(zip(was, H)):
                if (i, k) in ((2, 1), (2, 4), (3, 2)):                                   # torn: it hangs down from one mast
                    t = np.linspace(0, 1, 14); q = a + (b - a) * (t[:, None] ** 2) * .22; q[:, 2] = a[2] - (a[2] - height(q[:, 0], q[:, 1])) * t ** .7 + .05; wire += bar(q, .022, 3, "field_wire", False)
                else: wire += bar(hanging(a, b, 4.5, 24), .022, 3, "field_wire", False)
        was = H
    return iron, wire


def tower():
    """A water tower on six legs, its tank holed and leaning a little."""
    x, y = spot(99, 129); p = Part(); f = np.arange(6) * np.pi / 3
    for a in f: p += bar([(3.1 * np.cos(a), 3.1 * np.sin(a), -1), (2.2 * np.cos(a), 2.2 * np.sin(a), 15)], .16, 5, "field_rust")
    for z0, z1 in ((0, 5), (5, 10), (10, 15)):
        r = lambda z: 3.1 - .9 * (z + 1) / 16
        for a, b in zip(f, np.roll(f, -1)):
            p += bar([(r(z0) * np.cos(a), r(z0) * np.sin(a), z0), (r(z1) * np.cos(b), r(z1) * np.sin(b), z1)], .05, 3, "field_rust") + bar([(r(z1) * np.cos(a), r(z1) * np.sin(a), z1), (r(z1) * np.cos(b), r(z1) * np.sin(b), z1)], .06, 3, "field_rust")
    p += turned([(0, 13.6), (2.0, 14.3), (2.9, 15.4), (2.9, 19.4), (3.05, 19.5), (1.4, 20.7), (0, 21.1)], n=28).of("field_rust")
    return p.turn(3.5, "x").move(x, y, down(x, y))


def belt():
    """Dead trees in front of the town, in groups."""
    g, out = rng_(77), []
    for way in np.r_[g.uniform(90, 155, 26), g.normal(112, 2.5, 7), g.normal(133, 2.5, 7)]:
        x, y = spot(g.uniform(66, 104), way); out.append(tree(x, y, float(g.uniform(4, 9.5)), 300 + len(out), .24))
    return sum(out, Part())


def walls():
    """Low broken walls, and mounds of rubble before the houses: nothing stands on clean earth."""
    g, out = rng_(12), Part()
    for i in range(22):
        x, y = spot(g.uniform(70, 118), g.uniform(91, 153)); w, h = g.uniform(3, 9), g.uniform(.8, 2.4)
        line = ragged([(0, h * g.uniform(.3, 1)), (w * .4, h * g.uniform(.5, 1)), (w * .7, h * g.uniform(.2, 1)), (w, h * .3)], .6, .4, 40 + i)
        out += panel(area(np.concatenate([[(0, -1), (w, -1)], line[::-1]])), .3, 1.0, ((0, w), (-1,)), 60 + i, ("field_brickwall", "field_concrete")[i % 2], .1, (.66, .6, .52))[0].turn(g.uniform(0, 360)).move(x, y, down(x, y, 2))
    C = [chunk(k) for k in range(5)]
    for i in range(14):
        x0, y0 = spot(g.uniform(84, 122), g.uniform(92, 150)); n = 90; x, y = x0 + g.normal(0, 3.2, n), y0 + g.normal(0, 3.2, n); far_ = np.hypot(x - x0, y - y0); s = g.uniform(.25, 1.3, n) ** 1.3
        at = np.column_stack([x, y, height(x, y) + 1.7 * np.exp(-(far_ / 3) ** 2)])
        for k in range(5): on = np.arange(n) % 5 == k; out += many(C[k], at[on], spun(g, on.sum(), .6), np.repeat(s[on][:, None], 3, 1), "field_rubble", np.repeat(g.uniform(.5, .85, on.sum())[:, None], 3, 1) * (1, .93, .84))
    return out


def add(m):
    iron, wire = pylons()
    for n, p in dict(town=town(), chimneys=chimneys(), pylons=iron, wires=wire, tower=tower(), belt=belt(), walls=walls()).items():
        m.add(f"field_far_{n}", sound(p))
    print("far:", sum(q.part.triangles for q in m.parts if q.name.startswith("field_far_")), "triangles")
