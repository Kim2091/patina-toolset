"""Ready-made details. Each is built flat round its origin, looks to +z and stands on z = 0, so ``part.on(place)`` sets it onto any surface and ``part.over(ground)`` bends a wide one onto it.

They come with stuffs of their own; ``part.of({"steel": "brass"})`` changes one.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.interpolate import PchipInterpolator

from patina.shape import letters as LT
from patina.shape import lines as L
from patina.shape.fuse import fuse
from patina.shape.ground import Ground, Surface
from patina.shape.net import Net, Part, Place, ShapeError, Soup, place
from patina.shape.press import move as bend
from patina.shape.solids import ball, box, loft, plate, sweep, tube, turned

# ------------------------------------------------------------------ fasteners


def bolt(d: float, kind: str = "hex", high: float | None = None, washer: bool = False, turn: float = 17.0) -> Part:
    """The head of a screw or bolt; d: width of the head. kind: "hex", "socket" (hexagon hole), "cross" (Phillips), "slot", "dome" (a plain round head), "square". high: of the head.
    washer: with one under it. turn: degrees it is turned; a row of screws looks real when each stands differently."""
    if kind not in ("hex", "socket", "cross", "slot", "dome", "square"):
        raise ShapeError(f'bolt: kind={kind!r}; one of "hex", "socket", "cross", "slot", "dome", "square"')
    r = d / 2
    out, base = Part(), 0.0
    if washer:
        base = 0.1 * d
        out = globals()["washer"](2.1 * d, 0.5 * d, base).of("steel")
    if kind in ("hex", "square"):
        n, h = (6, high or 0.62 * d) if kind == "hex" else (4, high or 0.6 * d)
        p = plate(L.ngon(n, r / math.cos(math.pi / n) if kind == "hex" else 1.35 * r, 0.02 * d), h, 0.05 * d) if kind == "square" else _hexed(r, h)
    elif kind == "dome":
        h = high or 0.5 * d
        p = turned([(0, h), (0.45 * r, 0.94 * h), (0.8 * r, 0.68 * h), (0.97 * r, 0.3 * h), (r, 0), (0, 0)], n=L.steps(r, 360, 10))
    elif kind == "socket":
        h = high or 0.9 * d
        p = plate(L.circle(r, n=L.steps(r, 360, 12)), h, 0.08 * d, holes=[L.ngon(6, 0.62 * r)], back="open")
        p = p + _floor(L.ngon(6, 0.62 * r), 0.45 * h)
    else:
        h = high or 0.42 * d
        w, k = 0.15 * r, 0.6 * r
        hole = L.rect(1.25 * r, 2 * w) if kind == "slot" else np.array([(w, w), (w, k), (-w, k), (-w, w), (-k, w), (-k, -w), (-w, -w), (-w, -k), (w, -k), (w, -w), (k, -w), (k, w)])
        p = plate(L.circle(r, n=L.steps(r, 360, 12)), h, 0.16 * h, holes=[hole], back="open") + _floor(hole, 0.35 * h)
    return out + p.of("dark_steel").turn(turn).move(z=base)


def _hexed(r: float, h: float) -> Part:
    """A hexagon whose upper corners are cut by a cone, as on every real nut and bolt."""
    n, a = 36, np.arange(36) * 2 * np.pi / 36
    R = r / np.cos((a + np.pi / 6) % (np.pi / 3) - np.pi / 6)
    low = h - (R - 0.98 * r) * 0.55
    ring = lambda q, z: np.c_[np.cos(a) * q, np.sin(a) * q, np.broadcast_to(z, n)]  # noqa: E731
    s = Soup()
    s.grid(np.stack([ring(R, 0.0), ring(R, low), ring(0.94 * r, h)], 1), wrap=True)
    s.tris(np.r_[ring(0.94 * r, h), [[0, 0, h]]], [(i, (i + 1) % n, n) for i in range(n)])
    return s.part(20)


def boss(body: Part, where, outline, high: float = 0.003, round: float | None = None):  # noqa: A002
    """A raised pad with a flat top on a round or sloping body, one skin with it, as cast on for a screw or a foot. Gives back (the body with it, the Place on its top):
    pipe, spot = boss(pipe, land(pipe, (0, -1, 0.3)), circle(0.009)); m.add("bolt", bolt(0.012).on(spot)). where: a Place, or a list of them, and then a list comes back.
    high: from the highest skin below it to its top. round: radius of the fillet round its foot, else 0.4 of high."""
    many, spots, pads = isinstance(where, (list, tuple)), [], []
    q = np.asarray(outline, float)
    reach, s = 2 * float(np.abs(q).max()), Surface.of(body)
    board = np.r_[q, 0.5 * q, [[0.0, 0.0]]]
    for w in where if many else [where]:
        ok, X, _, _ = s.hit(w.at + board[:, :1] * w.x + board[:, 1:] * w.y + reach * w.z, -w.z)
        z = (X - w.at) @ w.z
        if not ok.all() or z.min() < -reach:
            raise ShapeError(f"boss: at {np.round(w.at, 3).tolist()} it hangs over the edge of the body; move it, or make its outline smaller")
        top, foot = float(z.max()) + high, float(z.min()) - max(high, 3e-4)
        pads.append(plate(outline, top - foot, 0.25 * high).put(w.lift(foot).matrix))
        spots.append(w.lift(top))
    out = fuse(body, *pads, round=0.4 * high if round is None else round)
    return out, spots if many else spots[0]


def _floor(outline, z: float, up: bool = True) -> Part:
    X, F = L.fill(outline)
    return Soup().tris(np.c_[X, np.full(len(X), z)], F if up else F[:, ::-1], X * [1, -1]).part()


def washer(d: float, hole: float, thick: float | None = None) -> Part:
    """A flat ring. d: outer, hole: inner diameter."""
    t = thick or 0.06 * d
    return turned([(hole / 2, 0), (d / 2, 0), (d / 2, t), (hole / 2, t), (hole / 2, 0)], round=0.25 * t, n=L.steps(d / 2, 360, 14)).of("steel")


def nut(d: float, high: float | None = None, turn: float = 11.0) -> Part:
    """A hexagon nut on the end of its thread; d: width over the flats."""
    h = high or 0.8 * d
    return _hexed(d / 2, h).turn(turn).of("steel") + thread(0.55 * d, 0.3 * h).move(z=h)


def thread(d: float, long: float, pitch: float | None = None) -> Part:
    """A threaded rod."""
    p = pitch or 0.15 * d
    k = max(2, round(long / p))
    z = np.linspace(0, long, 2 * k + 1)
    r = np.where(np.arange(2 * k + 1) % 2 == 0, 0.43 * d, 0.5 * d)
    return turned([(0, 0), *zip(r, z), (0, long)], n=L.steps(d / 2, 360, 10)).of("steel")


def rivet(d: float, high: float | None = None) -> Part:
    """The round head of a rivet, light: rows of hundreds are fine."""
    h, a = high or 0.32 * d, np.linspace(0, np.pi / 2, 4)
    return turned([*zip(d / 2 * np.cos(a) + 1e-12, h * np.sin(a))], n=max(8, min(14, L.steps(d / 2, 360, 8)))).of("steel")


# ------------------------------------------------------------------ openings


def dark_room(g: Ground, outline, deep: float = 0.05, stuff: str = "dark", grow: float = 0.002) -> Part:
    """The closed inside behind an opening that was cut into a surface with ``outline`` on the ground g: walls that go straight in, and a floor. Every opening needs one,
    or one looks through the back of the thing."""
    O = L.finer(L.grown(outline, grow) if L.area2(outline) > 0 else L.grown(np.asarray(outline)[::-1], grow), max(float(np.ptp(outline, axis=0).max()) / 24, 1e-4))  # noqa: E741
    P = g.at(O, -min(0.0004, 0.1 * deep))
    low = float(((P - g.o) @ g.z).min()) - deep
    B = g.o + O[:, :1] * g.x + O[:, 1:] * g.y + low * g.z
    s = Soup().grid(np.stack([P, B], 1), wrap=True)
    X, F = L.fill(O)
    s.tris(B, F)
    return s.part(30).of(stuff)


def _clip(ring: np.ndarray, cell: np.ndarray) -> np.ndarray:
    """What of an outline lies inside a convex cell (both counter-clockwise)."""
    P = ring
    for a, b in zip(cell, np.roll(cell, -1, 0)):
        if not len(P):
            break
        e = b - a
        s = e[0] * (P[:, 1] - a[1]) - e[1] * (P[:, 0] - a[0])
        Q, S, out = np.roll(P, -1, 0), np.roll(s, -1), []
        for p, q, u, v in zip(P, Q, s, S):
            if u >= 0:
                out.append(p)
            if (u > 0) != (v > 0) and abs(u - v) > 1e-15:
                out.append(p + (q - p) * u / (u - v))
        P = np.array(out).reshape(-1, 2)
    if len(P):
        P = P[np.linalg.norm(P - np.roll(P, 1, 0), axis=1) > 1e-6]
    return P


def cells(outline, step: float, wire: float, kind: str = "hex", turn: float = 0.0) -> list[np.ndarray]:
    """The holes of a pattern that fills an outline: "hex" (honeycomb), "square", "diamond", "round", "bricks" (long slots). step: from hole to hole, wire: what stays between them."""
    O = np.asarray(outline, float)  # noqa: E741
    O = O if L.area2(O) > 0 else O[::-1]  # noqa: E741
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    R, mid = np.array([[c, -s], [s, c]]), (O.min(0) + O.max(0)) / 2
    Q = (O - mid) @ R
    r = (step - wire) / 2
    dx, dy, off = step, step, 0.0
    if kind == "hex":
        one, dy, off = L.ngon(6, r / math.cos(math.pi / 6), first=90), step * 0.866, 0.5
    elif kind == "round":
        one, dy, off = L.circle(r, n=max(8, min(20, L.steps(r)))), step * 0.866, 0.5
    elif kind == "square":
        one = L.rect(2 * r, 2 * r)
    elif kind == "diamond":
        one, dy, off = np.array([(r * 1.3, 0), (0, r * 0.75), (-r * 1.3, 0), (0, -r * 0.75)]), step * 0.45, 0.5
        dx = step * 1.35
    elif kind == "bricks":
        one, dx, dy, off = L.rect(3 * step - wire, step - wire, 0.3 * (step - wire)), 3 * step, step, 0.5
    else:
        raise ShapeError(f'pattern {kind!r}; one of "hex", "square", "diamond", "round", "bricks"')
    if L.area2(one) < 0:
        one = one[::-1]
    full, out = abs(L.area2(one)), []
    lo, hi = Q.min(0), Q.max(0)
    if np.prod((hi - lo) / [dx, dy]) > 4000:
        raise ShapeError(f"a pattern of {step} m gives more than 4000 holes here; a larger step")
    for j in range(math.floor(lo[1] / dy) - 1, math.ceil(hi[1] / dy) + 2):
        for i in range(math.floor(lo[0] / dx) - 1, math.ceil(hi[0] / dx) + 2):
            X = _clip(Q, one + [(i + off * (j % 2)) * dx, j * dy])
            if len(X) > 2 and abs(L.area2(X)) > 0.08 * full:
                out.append(X @ R.T + mid)
    return out


def grille(outline, step: float, wire: float, thick: float, kind: str = "hex", border: float | None = None, turn: float = 0.0, round: float | None = None) -> Part:  # noqa: A002
    """A flat piece with a pattern of real holes up to its edge: "hex" (honeycomb), "square", "diamond", "round" (perforated sheet), "bricks". step: from hole to hole, wire: what stays
    between them, border: width of the solid edge."""
    b = 1.2 * wire if border is None else border
    return plate(outline, thick, min(0.3 * wire, 0.4 * thick) if round is None else round, holes=cells(L.grown(outline if L.area2(outline) > 0 else np.asarray(outline)[::-1], -b), step, wire, kind, turn))


def _spans(ring: np.ndarray, y: float) -> list[tuple[float, float]]:
    """Where a level line runs inside an outline."""
    a, b = ring, np.roll(ring, -1, 0)
    m = (a[:, 1] > y) != (b[:, 1] > y)
    x = np.sort(a[m, 0] + (y - a[m, 1]) * (b[m, 0] - a[m, 0]) / (b[m, 1] - a[m, 1]))
    return list(zip(x[::2], x[1::2]))


def slats(outline, step: float, thick: float, wide: float, lean: float = 30.0, turn: float = 0.0) -> Part:
    """Louvres that fill an outline from edge to edge, level ones or turned by ``turn`` degrees. step: from slat to slat; thick, wide: of one slat; lean: degrees it is tilted, so that
    one looks onto it and not between them (90 = flat like a shutter). They stand on z = 0; put a frame() round them and a dark_room behind."""
    O = np.asarray(outline, float)  # noqa: E741
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    Q = O @ np.array([[c, -s], [s, c]])
    n = max(1, int(np.ptp(Q[:, 1]) / step))
    y0 = (Q[:, 1].min() + Q[:, 1].max()) / 2 - (n - 1) * step / 2
    a = math.radians(lean)
    S = L.rounded(np.array([(-wide / 2, -thick / 2), (wide / 2, -thick / 2), (wide / 2, thick / 2), (-wide / 2, thick / 2)]), 0.45 * thick)
    S = S @ np.array([[math.sin(a), math.cos(a)], [-math.cos(a), math.sin(a)]])                       # along the slat's section: up the board, out of it
    S[:, 1] -= S[:, 1].min()
    out, half = [], float(np.ptp(S[:, 0])) / 2
    for i in range(n):
        for x0, x1 in _spans(Q, y0 + i * step):
            for y in (-half, half):                      # at a round corner the slat's upper or lower edge has less room than its middle
                for a0, a1 in _spans(Q, y0 + i * step + y):
                    if a0 < x1 and a1 > x0:
                        x0, x1 = max(x0, a0), min(x1, a1)
            if x1 - x0 > 2 * thick:
                out += sweep(S * [-1, 1], [(x0, y0 + i * step, 0), (x1, y0 + i * step, 0)], up=(0, 0, 1)).nets
    return Part(out).turn(turn)


def frame(outline, wide: float, high: float, round: float | None = None, inwards: bool = False, lip: float = 0.0) -> Part:  # noqa: A002
    """A raised border round an outline: window frames, bezels, seals, trims. It lies outside the outline, or inside it with inwards=True. round: radius of its two upper edges.
    lip: an inner step this wide, half as high, that a pane lies on."""
    O = np.asarray(outline, float)  # noqa: E741
    O = O if L.area2(O) > 0 else O[::-1]  # noqa: E741
    r = min(0.3 * wide, 0.3 * high) if round is None else min(round, 0.49 * wide, high)
    S = L.rounded(np.array([(0, 0), (wide, 0), (wide, high), (0, high)], float), [0, 0, r, r])
    if lip:
        S = L.rounded(np.array([(-lip, 0), (wide, 0), (wide, high), (0, high), (0, high / 2), (-lip, high / 2)], float), [0, 0, r, r, 0, min(r, lip / 2)])
    rows = [L.grown(O, float(x) - (wide if inwards else 0)) for x in S[:, 0]]
    V = np.stack([np.c_[q, np.full(len(q), z)] for q, z in zip(rows, S[:, 1])], 1)                    # (round about, section, 3)
    a = np.r_[0, np.cumsum(np.linalg.norm(np.diff(O, axis=0), axis=1))]
    h = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1)), 0]
    h[-1] = h[-2] + np.linalg.norm(S[0] - S[-1])
    V = np.concatenate([V, V[:, :1]], 1)
    uv = np.stack(np.broadcast_arrays(a[:, None], -h[None]), -1)
    return Soup().grid(V, uv, wrap=True, wrap_u=float(a[-1] + np.linalg.norm(O[0] - O[-1]))).part(40)


# ------------------------------------------------------------------ to take hold of


def handle(long: float, high: float, r: float, feet: float | None = None, screws: bool = True) -> Part:
    """A bow handle along x: a round bar that stands ``high`` over the surface, on two round feet. r: radius of the bar."""
    f = feet or 2.1 * r
    a = long / 2
    bar = tube([(-a, 0, 0.3 * r), (-a, 0, high - r), (a, 0, high - r), (a, 0, 0.3 * r)], r, bend=min(high - r, 0.3 * long) * 0.85)
    foot = turned([(0, 0), (f, 0), (f, 0.5 * r), (1.15 * r, 0.9 * r), (0, 0.9 * r)], round=[0, 0, 0.2 * r, 0.2 * r, 0]).move(a)
    p = bar + foot + foot.mirror("x")
    return (p + (bolt(0.7 * r, "dome").move(a, 1.62 * r, 0.42 * r).both("x").both("y") if screws and f > 2 * r else Part())).of("steel")


def knob(r: float, high: float, ribs: int = 0, pointer: bool = False, skirt: float = 0.0) -> Part:
    """A turning knob. ribs: how many grips it has round it (0: smooth). pointer: with a white line that shows where it stands. skirt: width of the thin disc under it."""
    out = Part()
    base = 0.12 * high if skirt else 0.0
    if skirt:
        out = turned([(0, 0), (r + skirt, 0), (r + skirt, base), (0, base)], round=[0, 0, 0.4 * base, 0]).of("plastic")
    if ribs:
        a = np.linspace(0, 2 * np.pi, ribs * 6, endpoint=False)
        q = r * (1 - 0.055 * (1 + np.cos(a * ribs)) ** 1.5 / 2.83 * 1.6)
        ring = np.stack([q * np.cos(a), q * np.sin(a)], 1)
        body = plate(ring, high - base, min(0.1 * r, 0.2 * high))
    else:
        body = turned([(0, 0), (r, 0), (0.93 * r, high - base), (0, high - base)], round=[0, 0, min(0.18 * r, 0.3 * high), 0])
    out = out + body.of("plastic").move(z=base)
    if pointer:
        out = out + box(0.11 * r, 0.62 * r, 0.05 * r, 0.02 * r).of("paint_white").move(0, 0.55 * r, high - 0.02 * r)
    return out


def hinge(long: float, r: float, leaf: float = 0.0, parts: int = 3) -> Part:
    """A hinge along x: its pin with the knuckles; leaf: width of the two plates with their screws (0: none). r: radius of the knuckles."""
    k, gap = long / parts, 0.03 * r + 0.0003
    out = Part()
    for i in range(parts):
        x = -long / 2 + i * k
        out = out + tube([(x + gap, 0, r), (x + k - gap, 0, r)], r)
    out = out + tube([(-long / 2 - 0.3 * r, 0, r), (long / 2 + 0.3 * r, 0, r)], 0.55 * r, ends="round")
    if leaf:
        t = 0.45 * r
        p = plate(L.rect(long, leaf, 0.25 * leaf, at=(0, leaf / 2 + 0.6 * r)), t, 0.3 * t)
        n = max(2, round(long / (1.1 * leaf)))
        s = join_row([bolt(0.26 * leaf, "cross", turn=37.0 * i).move((i - (n - 1) / 2) * long / n, 0.6 * r + 0.55 * leaf, t) for i in range(n)])
        out = out + (p + s).both("y")
    return out.of("steel")


def join_row(parts) -> Part:
    return Part([n for p in parts for n in p.nets])


def button(outline, high: float = 0.004, gap: float = 0.0008, dome: float | None = None, stuff: str = "plastic") -> Part:
    """A push button of any outline in its sunk ring. high: how far it stands out."""
    b = max(0.12 * float(np.ptp(outline, axis=0).min()), 2 * gap)
    return plate(L.grown(outline, 0), high, 0.3 * high, dome=0.15 * high if dome is None else dome).of(stuff) + frame(L.grown(outline, gap), b, 0.45 * high).of("plastic_grey")


def switch(long: float = 0.03, up: bool = True) -> Part:
    """A toggle switch: nut, collar and a lever that points up (or down)."""
    r = 0.22 * long
    lever = tube([(0, 0, 0), (0, 0.32 * long * (1 if up else -1), 0.62 * long)], [0.32 * r, 0.55 * r], ends="round")
    return (_hexed(1.5 * r, 0.4 * r).turn(8) + turned([(0, 0.39 * r), (1.05 * r, 0.39 * r), (1.05 * r, 0.8 * r), (0, 0.95 * r)], round=[0, 0, 0.2 * r, 0]) + lever.move(z=0.6 * r)).of("steel")


# ------------------------------------------------------------------ lamps, dials


def lamp(r: float, deep: float | None = None, lens: str = "lens_clear", ribs: int = 7, bezel: str = "chrome", bulb: str = "lit", dome: float | None = None, shell: str = "") -> Part:
    """A round lamp with its inside: rim, mirror bowl, bulb and a ribbed glass over it. It reaches ``deep`` metres below the surface: cut an opening of radius r first. lens: "lens_clear",
    "lens_amber", "lens_red" or your own; bulb: "lit" or "glass"; ribs: on the back of the glass. shell: a stuff for a closed housing behind it, for a lamp that stands free."""
    d, n = deep or 0.8 * r, L.steps(r, 360, 20)
    k = 0.12 * r
    rim = turned([(r + 0.8 * k, 0), (r + 0.8 * k, 0.6 * k), (r - 0.2 * k, 1.3 * k), (r - 0.9 * k, 0.8 * k), (r - 0.9 * k, -0.1 * d)], round=0.25 * k, n=n).of(bezel)
    g = r - 0.92 * k                                     # where the rim begins; the bowl has a flange that runs on below it, else one looks past it
    t = np.linspace(0.12, 1, 9)
    bowl = turned([*((q * g, -d + (d * 0.88) * q**2) for q in t), (r - 0.5 * k, -0.12 * d)], n=n, inside=True).of("mirror") + turned([(0.12 * g, -d), (0, -d)], n=n).of("dark")
    h = 0.16 * r if dome is None else dome
    q = np.linspace(1, 0, 7)
    lens_ = turned([*((x * g, 0.75 * k + h * (1 - x * x)) for x in q), *((x * g, 0.35 * k + h * (1 - x * x)) for x in q[::-1]), (g, 0.75 * k)], round=0, n=n).of(lens)
    out = rim + bowl + lens_
    if ribs:
        w = 2 * (r - k) / ribs
        rows = []
        for i in range(ribs - 1):
            x = -r + k + (i + 1) * w
            y = math.sqrt(max((0.93 * (r - k)) ** 2 - x * x, 0))
            if y > w:
                low = lambda v, x=x: 0.35 * k - 0.1 * w + h * (1 - (x * x + v * v) / g**2)       # they lie on its back
                rows.append(tube([(x, v, low(v)) for v in (-y, 0, y)], 0.1 * w, smooth=True, n=5, ends="open"))
        out = out + join_row(rows).of(lens)
    b = 0.13 * r
    if shell:
        out = out + turned([(0, -1.06 * d), (0.3 * r, -1.05 * d), (0.62 * r, -0.86 * d), (0.9 * r, -0.45 * d), (r + 0.6 * k, -0.1 * k), (r + 0.79 * k, 0.03 * k)], round=[0, 0.1 * r, 0.3 * r, 0.3 * r, 0, 0], n=n).of(shell)
    z = -0.62 * d + 0.9 * b                              # the middle of the bulb; its socket is hollowed to hold it
    socket = turned([(0, -0.99 * d), (0.8 * b, -0.99 * d), (0.8 * b, z - 0.75 * b), (0.4 * b, z - 1.17 * b), (0, z - 1.29 * b)], n=n)
    return out + socket.of("steel") + ball(b, 1.25).move(0, 0, z).of(bulb)


def gauge(r: float, ticks: int = 11, span: float = 270.0, value: float = 0.35, high: float | None = None, face: str = "paint_white", marks: str = "plastic", numbers=()) -> Part:
    """A round dial: rim, face, raised ticks, a needle and glass over it. value: where the needle stands, 0 to 1. numbers: words for the large ticks, such as (0, 2, 4, 6)."""
    h, n = high or 0.34 * r, L.steps(r, 360, 20)
    t = 0.012 * r
    out = turned([(1.0 * r, 0), (1.0 * r, 0.8 * h), (0.95 * r, h), (0.88 * r, 0.93 * h), (0.86 * r, 0.45 * h)], round=[0, 0.05 * r, 0.04 * r, 0.03 * r, 0], n=n).of("chrome")
    out = out + _floor(L.circle(0.88 * r, n=n), 0.45 * h).of(face)
    big = max(1, (ticks - 1) // max(len(numbers) - 1, 1)) if len(numbers) > 1 else 2
    m = []
    for i in range(ticks * 2 - 1):
        a = 90 + span / 2 - span * i / (2 * ticks - 2)
        main = i % 2 == 0
        w, l_ = (0.032, 0.15) if main and (i // 2) % big == 0 else (0.022, 0.11) if main else (0.014, 0.07)
        m.append(box(l_ * r, w * r, t, 0, back="open").move((0.80 - l_ / 2) * r, 0, 0.45 * h).turn(a))
    for i, s in enumerate(numbers):
        a = math.radians(90 + span / 2 - span * i / max(len(numbers) - 1, 1))
        m.append(letters(str(s), 0.15 * r, t).move(0.52 * r * math.cos(a), 0.52 * r * math.sin(a), 0.45 * h))
    out = out + join_row(m).of(marks)
    a = 90 + span / 2 - span * value
    needle = plate([(-0.18 * r, -0.03 * r), (0.62 * r, -0.008 * r), (0.62 * r, 0.008 * r), (-0.18 * r, 0.03 * r)], 0.02 * r, 0).turn(a).move(z=0.6 * h)
    out = out + needle.of("paint") + turned([(0.075 * r, 0.45 * h), (0.07 * r, 0.72 * h), (0, 0.76 * h)], n=14).of(marks)
    return out + turned([(0.87 * r, 0.86 * h), (0.6 * r, 0.93 * h), (0.3 * r, 0.965 * h), (0, 0.98 * h)], n=n).of("glass")


# ------------------------------------------------------------------ machines


def fins(w: float, d: float, high: float, n: int, thick: float | None = None, base: float | None = None) -> Part:
    """A finned block (coolers, motors): n upright fins along y on a plate w x d."""
    b, t = 0.12 * high if base is None else base, thick or 0.35 * w / n
    one = plate(L.rect(t, d, 0.3 * t), high - b, 0.4 * t, back="open").move(-w / 2 + t / 2, 0, b)
    return (box(w, d, b, 0.1 * b) + one.row(n, ((w - t) / max(n - 1, 1), 0, 0))).of("aluminium")


def fan(r: float, blades: int = 5, hub: float = 0.25, pitch: float = 28.0, deep: float | None = None, thick: float | None = None) -> Part:
    """Fan or propeller blades round a hub. hub: its radius as a share of r. pitch: degrees the blades are turned at their tips (steeper towards the hub)."""
    h, t, d = hub * r, thick or 0.018 * r, deep or 0.4 * r
    rows, z = [], 0.45 * d
    for s in np.linspace(0, 1, 5):
        q = 0.6 * h + (r - 0.6 * h) * s                    # from inside the hub
        chord = r * (0.36 + 0.41 * s) * (1 - 0.3 * s**4)
        a = math.radians(min(60.0, math.degrees(math.atan(math.tan(math.radians(pitch)) / max(q / r, 0.25)))))
        x = np.linspace(-0.5, 0.5, 9)
        top, low = np.stack([x, 0.09 * (1 - 4 * x**2) + t / chord * np.sqrt(np.maximum(1 - (2 * x) ** 4, 0.02))], 1), np.stack([x, 0.09 * (1 - 4 * x**2) - t / chord * np.sqrt(np.maximum(1 - (2 * x) ** 4, 0.02))], 1)
        S = np.concatenate([low, top[::-1]]) * chord
        S = S @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        g = (S[:, 0] + 0.12 * r * s) / q
        rows.append(np.stack([q * np.cos(g), q * np.sin(g), z + S[:, 1]], 1))
    b = loft(rows, angle=60)
    hub_ = turned([(0, 0), (h, 0), (h, 0.8 * d), (0.7 * h, d), (0, d)], round=[0, 0.05 * h, 0.2 * h, 0.1 * h, 0])
    return (hub_ + b.round(blades)).of("plastic")


def gear(teeth: int, r: float, thick: float, bore: float | None = None, spokes: int = 0, hub: float | None = None) -> Part:
    """A spur gear; r: radius at the middle of the teeth. spokes: with openings between so many arms. bore: radius of the hole, hub: of the raised boss round it."""
    m = 2 * r / teeth
    a, i = [], np.arange(teeth) * 2 * np.pi / teeth
    for q, g in ((r - 1.2 * m, -0.33), (r - 0.55 * m, -0.285), (r, -0.25), (r + 0.6 * m, -0.185), (r + m, -0.12), (r + m, 0.12), (r + 0.6 * m, 0.185), (r, 0.25), (r - 0.55 * m, 0.285), (r - 1.2 * m, 0.33)):
        w = g * 2 * np.pi / teeth
        a.append(np.stack([q * np.cos(i + w), q * np.sin(i + w)], 1))
    O, b = np.stack(a, 1).reshape(-1, 2), bore if bore is not None else 0.14 * r  # noqa: E741
    h = hub or max(2 * b, 0.28 * r)
    holes = [L.circle(b)] if b else []
    if spokes:
        R0, R1, w = h * 1.12, r - 2.6 * m, 0.16 * r
        for k in range(spokes):
            g0, g1 = 2 * np.pi * k / spokes, 2 * np.pi * (k + 1) / spokes
            lo, hi = math.asin(min(w / 2 / R0, 0.9)), math.asin(w / 2 / R1)
            if g0 + lo + 0.02 < g1 - lo:
                q = np.concatenate([L.arc(R1, math.degrees(g0 + hi), math.degrees(g1 - hi)), L.arc(R0, math.degrees(g1 - lo), math.degrees(g0 + lo))])
                n1 = len(L.arc(R1, math.degrees(g0 + hi), math.degrees(g1 - hi)))
                c = np.zeros(len(q))
                c[[0, n1 - 1, n1, -1]] = 0.05 * r
                holes.append(L.rounded(q, c))
    out = plate(O, thick, 0.04 * thick, holes=holes, back="round")
    if h > b > 0:
        out = out + turned([(b * 0.93, -0.12 * thick), (h, -0.12 * thick), (h, 1.12 * thick), (b * 0.93, 1.12 * thick), (b * 0.93, -0.12 * thick)], round=0.08 * thick)
    return out.of("cast")


def flange(r: float, thick: float, bolts: int = 6, bore: float = 0.0, d: float | None = None, share: float = 0.78) -> Part:
    """A round plate with a ring of bolts: pipe ends, covers, bearings. d: width of the bolt heads; share: how far out they stand."""
    q = d or 0.17 * r
    ring = [(bore, 0), (r, 0), (r, thick), (bore, thick)] + ([(bore, 0)] if bore else [])
    return turned(ring, round=0.15 * thick).of("cast") + join_row([bolt(q, washer=True, turn=17 + 23.0 * i).move(share * r, 0, thick).turn(360 * i / bolts) for i in range(bolts)])


def clamp(r: float, wide: float, thick: float | None = None) -> Part:
    """A pipe clip round a pipe of radius r that runs along x on the surface z = 0: a band with two screwed feet."""
    t = thick or 0.12 * r
    path = np.concatenate([[(2.3 * r, t / 2), (r + 0.9 * t, t / 2)], L.arc(r + t / 2, 0, 180, (0, r)), [(-r - 0.9 * t, t / 2), (-2.3 * r, t / 2)]])
    band = sweep(L.rect(wide, t, 0.3 * t), np.c_[np.zeros(len(path)), path], up=None)
    return (band + bolt(0.55 * r, "cross").move(0, 1.75 * r, t).both("y")).of("steel")


def valve_wheel(r: float, spokes: int = 5, bar: float | None = None, high: float | None = None) -> Part:
    """A hand wheel on its spindle."""
    b, h = bar or 0.09 * r, high or 0.8 * r
    ring = tube(np.c_[L.circle(r - b, n=L.steps(r, 360, 24)), np.full(L.steps(r, 360, 24), h)], b, closed=True)
    arms = tube([(0, 0, h - 0.25 * r), (0.5 * r, 0, h - 0.12 * r), (r - b, 0, h)], [0.75 * b, 0.6 * b, 0.7 * b], smooth=True).round(spokes)
    hub = turned([(0, h - 0.42 * r), (0.2 * r, h - 0.42 * r), (0.17 * r, h - 0.1 * r), (0, h - 0.1 * r)], round=0.03 * r)
    return (ring + arms + hub).of("paint") + tube([(0, 0, 0), (0, 0, h - 0.3 * r)], 0.07 * r).of("steel") + _hexed(0.1 * r, 0.09 * r).move(z=h - 0.1 * r).of("steel")


# ------------------------------------------------------------------ soft things


def cushion(outline, high: float, piping: float = 0.0, seams=(), step: float | None = None) -> Part:
    """An upholstered pad that bulges in its middle. piping: radius of the cord round its edge. seams: flat lines over it [(x, y), ...] that pull it in."""
    O = np.asarray(outline, float)  # noqa: E741
    s = step or float(np.ptp(O, axis=0).max()) / 34
    S = [np.asarray(q, float) for q in seams]
    base = plate(O, 0.55 * high, min(0.42 * high, 0.2 * float(np.ptp(O, axis=0).min())), step=s, dome=0.45 * high, back="open")
    if S:
        wide = 0.09 * float(np.ptp(O, axis=0).min())
        n = base.nets[0]
        d = np.min([L.to_line(n.P[:, :2], q) for q in S], 0)
        top = n.P[:, 2] > 0.3 * high
        P = n.P.copy()
        P[:, 2] -= np.where(top, 0.34 * high * np.exp(-((d / wide) ** 1.1) * 2.2), 0)
        base = Part([Net(P, n.N, n.T, n.UV, n.stuff)]).smooth(75)
    out = base.of("leather")
    if piping:
        out = out + tube(np.c_[L.grown(O if L.area2(O) > 0 else O[::-1], 0.95 * piping), np.full(len(O), 0.12 * high)], piping, closed=True, n=8).of("leather")
    return out


def stitches(places: list[Place], long: float, r: float | None = None) -> Part:
    """One short thread on each place, along its y: seams on leather, canvas, sails. Get the places with along(part, line, step=...)."""
    q = r or 0.12 * long
    one = tube([(0, -long / 2, -0.4 * q), (0, -0.3 * long, 0.75 * q), (0, 0.3 * long, 0.75 * q), (0, long / 2, -0.4 * q)], q, n=5, ends="open")
    return one.on(places).of("cloth")


# ------------------------------------------------------------------ words


def letters(text: str, high: float, thick: float, weight: float = 0.17, round: float | None = None, space: float = 1.0, back: str = "open") -> Part:  # noqa: A002
    """Raised words and numbers, middle at the origin: cast or stamped signs. Capitals, figures and - . , / : + & ' ( ) ! ? #. high: of the capitals; weight: of the strokes, as a share of high.
    back: "open" for letters that lie on a surface, "flat" for closed ones: fuse(body, letters(..., back="flat")) makes them one skin with the body, carve() cuts them in."""
    out, x, fine = [], 0.0, L.tolerance()
    if round is None:
        round = min(0.25 * thick, 0.2 * weight * high)  # noqa: A001
        round = round if round > 0.5 * fine else 0.0  # noqa: A001  # print, not casting: nobody sees its edges
    for ring_set, wide in LT.word(text, weight, float(np.round(np.clip(0.25 * fine / high, 0.0035, 0.012), 4))):
        for ring, holes in ring_set:
            out.append(plate((ring + [x, 0]) * high, thick, round, holes=[(h + [x, 0]) * high for h in holes], back=back))
        x += wide + 0.2 * space
    p = join_row(out)
    if not p.nets:
        raise ShapeError(f"letters: nothing to write in {text!r}")
    m = p.middle
    return p.move(-m[0], -high / 2)


# ------------------------------------------------------------------ wheels


def tyre(r: float, wide: float, rim: float, tread: str = "road", blocks: int = 44) -> Part:
    """A tyre round the z axis, its middle at z = 0. r: its radius, wide: width, rim: radius of the wheel it sits on. tread: "road" (grooves round about and slits at the shoulders), "blocks" (off-road,
    tractor), "slick"."""
    if tread not in ("road", "blocks", "slick"):
        raise ShapeError(f'tyre: tread={tread!r}; one of "road", "blocks", "slick"')
    w, s = wide / 2, r - rim
    crown = 0.985 * r
    groove = 0.035 * s + 0.004 * r
    half = [(rim, 0.80 * w), (rim + 0.06 * s, 0.86 * w), (rim + 0.16 * s, 0.9 * w), (rim + 0.45 * s, 1.0 * w), (rim + 0.72 * s, 0.98 * w), (rim + 0.9 * s, 0.9 * w), (crown, 0.76 * w)]
    top: list = []
    if tread == "road":
        for z in (0.56, 0.2):
            top += [(r - 0.003 * r * (z > 0.4), (z + 0.055) * w), (r - groove, (z + 0.035) * w), (r - groove, (z - 0.035) * w), (r - 0.002 * r * (z > 0.4), (z - 0.055) * w)]
    else:
        top = [(r - (0.05 * s if tread == "blocks" else 0), 0.45 * w)]
    P = [*half, *top]
    P = [*P, *[(a, -b) for a, b in P[::-1]]]
    P.append(P[0])                                       # closed on its inside too: the ribs and blocks become one skin with it
    n = max(48, L.steps(r))
    out = turned([(a, -b) for a, b in P], round=[0.02 * s if i in (1, 2) or i in (len(P) - 3, len(P) - 4) else 0 for i in range(len(P))], n=n)
    side = Part()
    if tread == "road":                                  # slits over the shoulders
        side = _slit(r, w, s).round(blocks)
    if tread == "blocks":
        k = np.array([(0.0, 0.08), (0.95, 0.22), (0.95, 0.62), (0.0, 0.40)]) * [w, 2 * np.pi * r / blocks * 2]
        b = plate(L.outline(k, 0.05 * w), 0.09 * s + 0.03 * r, 0.012 * r, step=0.12 * r).move(0, -0.35 * 2 * np.pi * r / blocks * 2)
        b = _on_wheel(b, 0.95 * r)
        m = max(8, blocks // 2)
        side = b.round(m) + b.mirror("z").round(m, first=180 / m)
    return (out + side).of("rubber")


def _slit(r: float, w: float, s: float):
    """A raised rib on the shoulder between two slits."""
    p = plate(L.rect(0.17 * w, 0.045 * r, 0.004 * r), 0.022 * s + 0.014 * r, 0.002 * r)
    a = math.radians(28)
    at = np.array([r - 0.045 * s, 0, 0.82 * w])
    out = np.array([math.cos(a), 0, math.sin(a)])
    q = p.on(place(at - out * 0.014 * r, out, up=(0, 1, 0)))
    return q + q.mirror("z")


def _on_wheel(p: Part, r: float) -> Part:
    """A flat part (x across the wheel, y round about, z out) onto a cylinder of radius r round the z axis."""

    def to(P):
        a, h = P[:, 1] / r, r + P[:, 2]
        return np.stack([h * np.cos(a), h * np.sin(a), P[:, 0]], 1)
    return bend(p, to, turn=14)


def wheel(r: float, wide: float, rim: float | None = None, spokes: int = 5, kind: str = "cast", tread: str = "road", nuts: int = 5, stuff: str = "aluminium") -> Part:
    """A whole wheel round the z axis, its outer side at +z, its middle at z = 0. rim: radius of the metal wheel. kind: "cast" (spokes of one piece), "steel" (a pressed disc with round holes),
    "wire" (bicycle, old cars), "wood" (a cart: no tyre but an iron band). Onto the axle of a car: .turn(90, "y") makes its outer side look to +x."""
    if kind not in ("cast", "steel", "wire", "wood"):
        raise ShapeError(f'wheel: kind={kind!r}; one of "cast", "steel", "wire", "wood"')
    R, w = rim or 0.66 * r, wide / 2
    n = max(48, L.steps(r))
    if kind == "wood":
        ring = turned([(0.86 * r, -w), (0.97 * r, -w), (0.97 * r, w), (0.86 * r, w), (0.86 * r, -w)], round=0.05 * w, n=n).of("wood")
        band = turned([(0.97 * r, -0.95 * w), (r, -0.95 * w), (r, 0.95 * w), (0.97 * r, 0.95 * w), (0.97 * r, -0.95 * w)], round=0.02 * w, n=n).of("dark_steel")
        hub = turned([(0, -1.9 * w), (0.13 * r, -1.9 * w), (0.19 * r, -0.8 * w), (0.19 * r, 0.8 * w), (0.13 * r, 2.1 * w), (0, 2.1 * w)], round=0.03 * r).of("wood")
        a = 0.055 * r
        spoke = loft([np.c_[np.full(16, q), np.c_[L.ellipse(a * k, 0.55 * w * j, n=16)]] for q, k, j in ((0.12 * r, 1.0, 1.0), (0.45 * r, 0.72, 0.85), (0.88 * r, 0.9, 0.9))]).of("wood")
        rings = turned([(0.19 * r, -0.08 * w), (0.205 * r, -0.08 * w), (0.205 * r, 0.08 * w), (0.19 * r, 0.08 * w), (0.19 * r, -0.08 * w)]).of("dark_steel")
        return ring + band + hub + spoke.round(spokes) + rings.move(z=0.75 * w) + rings.move(z=-0.75 * w)
    lip = 0.05 * R
    barrel = turned([(R + 0.6 * lip, -0.905 * w), (R + 0.5 * lip, -0.96 * w), (R - 0.6 * lip, -0.93 * w), (R - 0.7 * lip, -0.74 * w), (R - 2.0 * lip, -0.5 * w), (R - 2.6 * lip, -0.1 * w), (R - 2.6 * lip, 0.35 * w),
                     (R - 1.2 * lip, 0.52 * w), (R - 0.7 * lip, 0.76 * w), (R - 0.6 * lip, 0.93 * w), (R + 0.5 * lip, 0.96 * w), (R + 0.6 * lip, 0.905 * w),
                     (R - 0.02 * lip, 0.8 * w), (R - 0.02 * lip, -0.8 * w), (R + 0.6 * lip, -0.905 * w)][::-1], round=0.2 * lip, n=n).of(stuff)
    hub_z = 0.42 * w
    out = barrel + tyre(r, wide, R, tread)
    bolts = join_row([bolt(0.075 * R + 0.004, turn=13 + 29.0 * i).move(0.19 * R).turn(360 * i / max(nuts, 1)) for i in range(nuts)])
    cap = turned([(0, 0), (0.12 * R, 0), (0.115 * R, 0.05 * R), (0, 0.065 * R)], round=[0, 0, 0.02 * R, 0]).of("dark_steel")
    if kind == "wire":
        hub = tube([(0, 0, -0.9 * w), (0, 0, 0.9 * w)], 0.05 * R).of(stuff) + turned([(0, -0.03 * R), (0.1 * R, -0.03 * R), (0.1 * R, 0.03 * R), (0, 0.03 * R)], round=0.008 * R).move(z=0.7 * w).both("z").of(stuff)
        rows, m, q = [], max(spokes, 16), 0.0035 * R + 0.0006
        for i in range(m):
            a, c = 2 * np.pi * i / m, 2 * np.pi * (i + (3.2 if i // 2 % 2 else -3.2)) / m
            z = 0.7 * w * (1 if i % 2 else -1)
            rows.append(tube([(0.09 * R * math.cos(c), 0.09 * R * math.sin(c), z), (0.95 * R * math.cos(a), 0.95 * R * math.sin(a), 0.1 * z)], q, n=5, ends="flat"))
        return out + hub + join_row(rows).of("steel")
    if kind == "steel":
        a = 2 * np.pi * np.arange(max(spokes, 8)) / max(spokes, 8)
        at = 0.62 * R * np.c_[np.cos(a), np.sin(a)]
        disc = plate(L.circle(R - 2.5 * lip, n=n), 0.024 * R + 0.001, 0.004 * R, holes=[L.circle(0.068 * R, c, n=20) for c in at], step=0.05 * R)
        prof = np.array([(0, 0), (0.24 * R, 0), (0.29 * R, 0.015 * w), (0.38 * R, 0.17 * w), (0.47 * R, 0.21 * w), (0.6 * R, 0.13 * w), (0.74 * R, -0.08 * w), (0.84 * R, -0.2 * w), (R, -0.27 * w)])

        high_at = PchipInterpolator(*prof.T)

        def pressed(P):
            q = np.linalg.norm(P[:, :2], axis=1)
            d = np.min([np.linalg.norm(P[:, :2] - c, axis=1) for c in at], 0) / (0.068 * R)     # a raised lip round every hole
            return np.c_[P[:, :2], P[:, 2] + high_at(q) + 0.016 * R * np.exp(-(((d - 1) / 0.22) ** 2))]
        disc = bend(disc, pressed, tol=0.004 * R, turn=14).of(stuff)
        disc = disc.move(z=hub_z - 0.024 * R - 0.001)
        return out + disc + bolts.move(z=hub_z) + cap.move(z=hub_z)
    t0, t1 = 0.27 * R, 0.17 * R                          # spokes: wide at the hub, ridged along their middle, running into the rim
    rows = []
    for u in np.linspace(0, 1, 7):
        q = 0.12 * R + (R - 2.0 * lip - 0.12 * R) * u
        b = (t0 + (t1 - t0) * u**0.7) * (1 + 0.5 * max(0, u - 0.8) ** 1.5 / 0.09)
        z = hub_z + 0.10 * w * math.sin(math.pi * u) + 0.16 * w * u**3
        S = L.rounded(np.array([(-b / 2, -0.32 * w), (b / 2, -0.32 * w), (0.43 * b, 0), (0.12 * b, 0.05 * R), (-0.12 * b, 0.05 * R), (-0.43 * b, 0)]), [0, 0, 0.012 * R, 0.01 * R, 0.01 * R, 0.012 * R], n=2)
        rows.append(np.c_[np.full(len(S), q), S[:, 0], z + S[:, 1]])
    spoke = loft(rows).of(stuff)
    hub = turned([(0, hub_z - 0.35 * w), (0.27 * R, hub_z - 0.35 * w), (0.27 * R, hub_z + 0.02 * w), (0.25 * R, hub_z + 0.08 * R), (0, hub_z + 0.08 * R)], round=0.012 * R).of(stuff)
    return out + spoke.round(spokes) + hub + (bolts + cap).move(z=hub_z + 0.08 * R)


__all__ = ["bolt", "boss", "button", "cells", "clamp", "cushion", "dark_room", "fan", "fins", "flange", "frame", "gauge", "gear", "grille", "handle", "hinge", "knob", "lamp", "letters", "nut", "rivet",
           "slats", "stitches", "switch", "thread", "tyre", "valve_wheel", "washer", "wheel"]
