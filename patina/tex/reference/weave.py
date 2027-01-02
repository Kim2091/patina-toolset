"""numpy reference for the weave node (patina/tex/wgsl/pattern/weave.wgsl).

Cloth, thread by thread: weft threads run across (row j centred at Y = j), warp
threads run down (column i centred at X = i), X = u * count, Y = v * rows, so
the tile border runs along the middle of thread 0 in both directions. ``up``
is the draft of the cloth: which of the two is on top at the crossing (i, j).
Each thread goes from one crossing to the next along half a cosine, and stays
level under or over the width of the thread it crosses; over a float (several
crossings on top in a row) it stays up. Threads wider than their spacing push
over their neighbours, so the two nearest of each direction count. Both counts
are rounded up to whole repeats of the draft (``counts``), so that it wraps.
Threads narrower than four texels, and fibres narrower than eight, are averaged
over ``samples`` points per texel and axis, or they would draw stripes that are
not there.

rough (k = 2 rough, 0 = none of it) makes each thread its own (key = its row or
column): it wanders, its width varies from thread to thread and along each, no
two cross at the same height, it swells where it lies on top, and stretches of
it are tight and sleek or worn loose (``fray``). It is a bundle of fibres
(``bundle``: three layers at slants of their own and loose fibrils on top, each
fibre as thick as it likes and with ends) with a fine grain along it, and wisps
of finer hairs leave it at the sides (``fuzz``). Stray hairs curl over the cloth
(``stray``). Fibres finer than a sample fade to their mean.
"""

from __future__ import annotations

import numpy as np

from patina.tex.reference import rng
from patina.tex.reference.fractal import noise, perlin, smooth

F32 = np.float32
U32 = np.uint32
PI = F32(3.14159265)
TAU = F32(6.2831853)
HAIR = F32(0.05)                 # of height, over which across turns from one thread to the other
FIBRE_H = F32(0.62)              # a fibre this high leaves the thread as wide and as light as it is
FIBRE_MEAN = F32(0.43)           # mean height of the topmost fibre
FIBRE_TONE = F32(0.56)           # and its mean tone, as the darkest gaps stop at black
FUZZ, STRANDS, BITS = 18, 9, 4


PATTERNS = ("plain", "twill", "herringbone", "basket", "satin")


def counts(p) -> tuple[int, int]:
    """(threads running down, threads running across), rounded up to whole repeats of the draft."""
    m, over = int(p["over"]) + 1, int(p["over"])
    across, down = {"plain": (2, 2), "twill": (m, m), "herringbone": (8 * m, m), "basket": (2 * over, 2 * over), "satin": (5, 5)}[p["pattern"]]
    c, r = int(p["count"]), int(p["rows"]) or int(p["count"])
    return -(-c // across) * across, -(-r // down) * down


def across_width(p) -> float:
    return float(p["across_width"]) or float(p["width"])


def samples(p, w, h) -> int:
    """Samples per texel and axis: up to 6 for threads finer than four texels, 2 or 3 where their fibres are only a few texels wide."""
    c, r = counts(p)
    n = int(np.clip(np.ceil(4 * max(c / w, r / h)), 1, 6))
    fibre = min(p["width"] * w / c, across_width(p) * h / r) / p["fibres"]          # in texels
    return max(n, 1 if p["rough"] == 0 or fibre < 0.3 or fibre > 8 else 2 if fibre > 3 else 3)


def up(pattern, over, i, j):
    """1 where the thread running down (column i) is on top of the one running across (row j)."""
    m = over + 1
    if pattern == "twill":
        return ((i + j) % m != 0).astype(F32)
    if pattern == "herringbone":
        f = i % (8 * m)
        return ((np.where(f < 4 * m, f, 8 * m - 1 - f) + j) % m != 0).astype(F32)
    if pattern == "basket":
        return ((i // over + j // over) % 2).astype(F32)
    if pattern == "satin":
        return ((2 * i + j) % 5 != 0).astype(F32)
    return ((i + j) % 2).astype(F32)


def float_place(pattern, over, i, j):
    """Place of crossing (i, j) in the float of the thread running down: -1 at its first crossing, 1 at its last (weave_float)."""
    sides = []
    for way in (-1, 1):
        on, n = up(pattern, over, i, j) > 0, 0
        for k in range(1, 8):
            on = on & (up(pattern, over, i, j + way * k) > 0)
            n = n + on.astype(np.int32)
        sides.append(n)
    return ((sides[0] - sides[1]) / np.maximum(sides[0] + sides[1], 1)).astype(F32)


def climb(pattern, over, i):
    """Which way the diagonal climbs: 1 to the right, -1 to the left, 0 where there is none (weave_climb)."""
    m = over + 1
    return {"twill": np.ones(i.shape, F32), "satin": np.ones(i.shape, F32),
            "herringbone": np.where(i % (8 * m) < 4 * m, F32(1), F32(-1))}.get(pattern, np.zeros(i.shape, F32))


def path(a, b, t, flat):
    s = np.clip((t - flat) / (F32(1) - F32(2) * flat), F32(0), F32(1)).astype(F32)
    return (a + (b - a) * (F32(0.5) - F32(0.5) * np.cos(PI * s))).astype(F32)


def _f(x):
    return np.asarray(x, F32)


def _u(key, a, b=0):
    return rng.u01(rng.hash2(key, U32(a), U32(b))).astype(F32)


def _add(key, n):
    with np.errstate(over="ignore"):
        return (np.asarray(key, U32) + U32(n)).astype(U32)


def _rnd(x) -> int:
    """round() of the shader: halves to the even number."""
    return int(np.rint(F32(x)))


def _ss(lo, hi, x):
    """smooth() with limits that are arrays."""
    t = np.clip((x - lo) / (hi - lo), F32(0), F32(1)).astype(F32)
    return (t * t * (F32(3) - F32(2) * t)).astype(F32)


def _mod(x, n):
    return np.mod(np.asarray(x).astype(np.int64), n).astype(U32)


def bundle(key, phi, along, c, turns, u, W, fibres):
    """(height, tone) of the topmost fibre (weave_bundle)."""
    best, tone = np.zeros(phi.shape, F32), np.full(phi.shape, F32(0.5))
    one, half, two = F32(1), F32(0.5), F32(2)
    for l in range(4):                                                              # noqa: E741
        loose = l == 3
        ks = rng.hash2(key, U32(l), U32(21))
        lanes = max(_rnd(F32(2 * fibres) * (F32(0.8) if loose else one - F32(0.22) * F32(l))), 3)
        tl = turns + _rnd((F32(-0.6) if loose else F32(l - 1) * F32(0.3)) * F32(max(abs(turns), c // 4)))
        bends = 3 + 2 * l
        x = _f(F32(lanes) * (phi - along * F32(tl) / F32(c)) + F32(1.6) * noise(ks, u, F32(0.37), c, W, 3, 0.6)
               + F32(0.9) * perlin(_add(ks, 7), _f(phi * F32(fibres)), _f(along * F32(bends)), (4096, bends * c)))
        x0 = np.floor(x)
        cells = max(_rnd(F32(c) / (F32(0.7) if loose else F32(0.9) + F32(0.4) * F32(l))), 1)
        for n in (-1, 0, 1):
            ki = rng.hash2(ks, _mod(x0 + n, lanes), U32(22))
            b = _f(along * F32(cells) / F32(c) + rng.u01(ki))
            ke = rng.hash2(ki, _mod(np.floor(b), cells), U32(23))
            rx, ry, rz, rw = (_u(ke, a) for a in (1, 2, 3, 4))
            g = _f(b - np.floor(b))
            v = two * g - one
            tip = _ss(F32(0), F32(0.15) + F32(0.35) * rz, np.minimum(g, one - g))
            wide = (F32(0.10) + F32(0.25) * rw if loose else F32(0.18) + F32(0.62) * rw * rw) * (F32(0.25) + F32(0.75) * tip)
            e = _f((x - x0 - F32(n) - half - F32(0.3) * (rz - half) - F32(1.5) * (rx - half) * (g - half) - half * (ry - half) * v * v) / wide)
            own = F32(0.75) + F32(0.25) * rz if loose else F32(0.25) + F32(0.6) * np.mod(rx * F32(7) + rw, one)
            h = _f(own * (F32(0.4) + F32(0.6) * tip) * np.clip(one - e * e, F32(0), one) ** F32(0.75))
            if loose:
                h = np.where(rw > F32(0.45), F32(0), h)
            win = h > best
            best = np.where(win, h, best)
            tone = np.where(win, half + (ry - half) * (one - F32(0.6) * np.minimum(e * e, one)), tone).astype(F32)
    return best.astype(F32), tone


def down_(key, x, y, n, w):
    """1 on thin tangled lines (weave_down)."""
    w = np.maximum(w, F32(1e-4))
    a = F32(1) - np.abs(perlin(key, x, y, n)) / w
    b = F32(1) - np.abs(perlin(_add(key, 1), _f(x * F32(2) + F32(0.5)), _f(y * F32(2) + F32(0.5)), (2 * n[0], 2 * n[1]))) / w
    return _f(np.maximum(np.maximum(a, F32(0.8) * b), F32(0)))


def fuzz(key, q, along, c, hw0, fray, texel, fibres, hairs):
    """(cover, tone) of the wisps and the down (weave_fuzz)."""
    one, half, two = F32(1), F32(0.5), F32(2)
    grain = F32(hw0 / F32(fibres))
    fine = np.clip(F32(1.5) * grain / texel - half, F32(0), one)
    clear, tone, total = np.ones(q.shape, F32), np.zeros(q.shape, F32), np.full(q.shape, F32(1e-4))
    for n in range(FUZZ):
        kn = rng.hash2(key, U32(n), U32(24))
        r0x, r0y = rng.u01(kn).astype(F32), _u(kn, 1)
        cells = np.maximum(np.rint(_f(F32(c) / (F32(0.35) + F32(0.9) * r0x * r0x))), 1).astype(np.int64)
        per = _f(cells) / F32(c)
        b = _f(along * _f(cells) / F32(c) + r0y)
        ke = rng.hash2(kn, np.mod(np.floor(b).astype(np.int64), cells).astype(U32), U32(25))
        e0 = rng.u01(ke).astype(F32)
        grown = _ss(e0, e0 + F32(0.2), hairs * (F32(0.35) + F32(1.3) * fray))
        rx, ry, rz, rw, sx, sy, sz = (_u(ke, a) for a in range(1, 8))
        g0 = _f(b - np.floor(b))
        way = F32(-1) if n & 1 else one
        g = one - g0 if n & 1 else g0
        swing = np.minimum(F32(0.06) + F32(0.6) * ry * ry, F32(1.6) * hw0 + F32(0.35)) / hw0
        slant, bow, ess = two * rz - one, F32(1.6) * (rw - half), F32(1.6) * (sx - half)
        y = F32(1.6) * (rx - half) + swing * (slant * g * (F32(0.3) + F32(0.7) * g) + bow * two * g * (one - g) + ess * F32(3) * g * (one - g) * (one - two * g))
        slope = _f(swing * (slant * (F32(0.3) + F32(1.4) * g) + bow * two * (one - two * g) + ess * F32(3) * (one - F32(6) * g + F32(6) * g * g)) * hw0 * per)
        steep = np.sqrt(one + slope * slope)
        off = _f((q - y) * hw0 / steep)
        spread = _f(grain * (F32(0.6) + F32(5) * sy * g * g))
        at = np.nonzero((grown > 0) & (np.abs(off) <= spread + F32(4) * grain + F32(0.8) * texel))      # the few points near this wisp
        if not at[0].size:
            continue
        g, off, spread, ke, sz, grown = g[at], off[at], spread[at], ke[at], sz[at], grown[at]
        run = _f(F32(4) * (g / per[at] * steep[at] + way * off * slope[at]))
        there = smooth(0.0, 0.08, g) * _ss(one, F32(0.75), g)
        best, both = np.zeros(g.shape, F32), np.zeros(g.shape, F32)
        for m in range(3):
            u = F32(m - 1)
            k = _add(ke, 10 * m)
            kink = F32(2.2) * perlin(k, run, F32(0.37), (8192, 4)) + F32(0.7) * perlin(_add(k, 1), _f(F32(3.7) * run), F32(0.37), (8192, 4))
            thick = grain * (F32(0.28) + F32(0.22) * _fract(sz * F32(7) + F32(0.4) * u)) * (one - half * g)
            e = (off - u * spread - grain * kink) / np.maximum(thick, F32(0.8) * texel)
            ink = np.clip(F32(0.75) + F32(0.9) * perlin(_add(k, 2), _f(F32(1.7) * run), F32(0.61), (8192, 4)), F32(0.1), one) * (one if m == 1 else F32(0.7))
            hair = np.maximum(one - e * e, F32(0)) * np.minimum(thick / (F32(0.8) * texel), one) * ink
            best, both = np.maximum(best, hair), both + hair
        best = best + (np.minimum(both, one) - best) * (one - fine)                  # in one texel they add up
        haze = off / (spread + F32(1.5) * grain)
        cover = _f(grown * there * np.maximum(best, F32(0.14) * np.maximum(one - haze * haze, F32(0))))
        clear[at] *= one - cover
        tone[at] += cover * cover * (F32(0.15) + F32(0.85) * sz)
        total[at] += cover * cover
    near = np.exp(F32(-2.2) * np.maximum(np.abs(q) - F32(0.8), F32(0))).astype(F32)
    f = F32(fibres) * F32(0.36)
    rows = max(_rnd(F32(0.22) * f / hw0), 1)
    d = down_(rng.hash2(key, U32(3), U32(26)), _f(q * f), _f(along * F32(rows)), (4096, rows * c), F32(0.16) * near)
    lint = hairs * near * (F32(0.39) * near + (d - F32(0.39) * near) * fine) * (F32(0.25) + half * fray)
    return _f(one - clear * (one - lint)), _f((tone + F32(0.8) * lint * lint) / (total + lint * lint))


def _fract(x):
    return _f(x - np.floor(x))


def yarn(p, key, d0, along, hw0, c, k, swell, W):
    """dict(z, tone, fuzz, fuzz_tone, fuzz_z, fray) of a thread (weave_yarn)."""
    one, half, zero = F32(1), F32(0.5), F32(0)
    m = min(k, one)
    fibres, plies = int(p["fibres"]), int(p["plies"])
    u = _f(along / F32(c))

    def nz(stream, f, octaves, gain):
        return noise(rng.hash_seed(key, stream), u, F32(0.37), f, W, octaves, gain)

    slow = nz(3, max(c // 8, 1), 5, 0.6)
    fray = np.clip(half + F32(0.35) * (_u(key, 5, 1) - half) + F32(1.5) * nz(5, max(c // 3, 1), 4, 0.6), zero, one).astype(F32)
    thick = F32(0.12) * m * (fray - half) + F32(0.75) * k * slow + F32(1.6) * k * np.maximum(slow - F32(0.22), zero)
    d = _f(d0 + k * (F32(0.08) * (_u(key, 1, 1) - half) + F32(0.30) * nz(2, max(c // 8, 1), 4, 0.5) + F32(0.20) * hw0 * nz(4, c, 2, 0.5)))
    hw = _f(hw0 * np.maximum(one - F32(0.22) * m * _u(key, 2, 1) + thick + m * swell, F32(0.3)))
    texels = F32(F32(2) * hw0 * W / F32(c))
    turns = _rnd(F32(c) * F32(p["twist"]) * F32(0.7) / max(TAU * hw0, F32(0.3)))
    phi = _f(np.arcsin(np.clip(d / hw, -one, one)) / TAU + F32(0.12) * k * slow)
    flank = np.sqrt(np.clip(one - d * d / (hw * hw), zero, one))
    detail = _f(np.clip(texels / F32(fibres) * (F32(0.35) + F32(0.65) * flank) - F32(0.8), zero, one) * m)
    fh, ft, ply = np.full(d.shape, _f(FIBRE_H + (FIBRE_MEAN - FIBRE_H) * m)), np.full(d.shape, _f(half + (FIBRE_TONE - half) * m)), one
    if plies > 1:
        e = F32(2) * _fract(_f(F32(plies) * (phi - along * F32(turns) / F32(c)))) - one
        ply = F32(0.8) + (np.sqrt(np.maximum(one - e * e, zero)) - F32(0.8)) * np.clip(texels / F32(3 * plies) - one, zero, one)
    if (detail > 0).any():
        gh, gt = bundle(key, phi, along, c, -turns if plies > 1 else turns, u, W, fibres)
        fh, ft = _f(fh + (gh - fh) * detail), _f(ft + (gt - ft) * detail)
    wob = F32(1.1) * perlin(rng.hash2(key, U32(6), U32(1)), _f(F32(0.9) * d / hw0), _f(F32(5) * along), (4096, 5 * c))
    grain = m * np.clip(F32(0.8) * texels / F32(fibres) - F32(0.6), zero, one) * perlin(
        rng.hash2(key, U32(7), U32(1)), _f(F32(0.62) * F32(fibres) * d / hw0 + wob), _f(F32(2) * along), (4096, 2 * c))
    q = d / (hw * (one + F32(0.30) * m * (fh - FIBRE_H)))
    body = np.clip(one - q * q, zero, one) ** F32(half + F32(0.25) * m + F32(0.4) * m * np.clip(F32(2) * hw0 - F32(0.8), zero, F32(0.8)))
    own = F32(0.30) * (_u(key, 4, 1) - half) + F32(0.35) * np.clip(slow, -half, half)
    out = {"z": _f(body * (one - F32(0.12) * m * _u(key, 3, 1)) * (one - min(F32(1.3) / F32(fibres), F32(0.3)) * (F32(0.4) + F32(1.2) * fray) * m * (one - fh))
                   * (one - F32(0.35) * (one - ply))),
           "tone": _f(half + m * (own + (F32(0.7) + F32(0.6) * fray) * (F32(0.60) * (ft - half) + F32(0.90) * (fh - FIBRE_H)) + F32(0.75) * grain)),
           "fray": _f(half + (np.clip(fray + F32(0.7) * (FIBRE_H - fh), zero, one) - half) * m),
           "fuzz": np.zeros(d.shape, F32), "fuzz_tone": np.full(d.shape, half), "fuzz_z": np.zeros(d.shape, F32)}
    if p["hairs"] > 0:
        cover, tone = fuzz(key, _f(d / hw0), along, c, hw0, fray, F32(F32(c) / W), fibres, F32(p["hairs"]))
        out["fuzz"] = _f(cover * m * _ss(one, F32(0.8), np.abs(d0)))                  # 0 from one spacing on
        out["fuzz_z"] = _f(F32(0.55) * np.exp(F32(-1.8) * np.maximum(np.abs(d) / hw - F32(0.75), zero)))
        out["fuzz_tone"] = _f(half + m * (own + F32(0.70) * (tone - half) + F32(0.08)))
    return out


def stray(p, X, Y, s, W):
    """Stray hairs (weave_hairs)."""
    one, half, two = F32(1), F32(0.5), F32(2)
    c, r = counts(p)
    square = F32(F32(c) / F32(r))
    texel, reach = F32(F32(c) / W), min(one, square)
    cx, cy = np.floor(X), np.floor(Y)
    ny = max(_rnd(F32(4) / square), 1)
    kinks = (4 * c, ny * r)
    kx, ky = _f(X / F32(c) * F32(kinks[0])), _f(Y / F32(r) * F32(kinks[1]))
    k4, k2 = (4 * kinks[0], 4 * kinks[1]), (2 * kinks[0], 2 * kinks[1])

    def pn(n, f, size):
        return perlin(_add(s, n), _f(F32(f) * kx), _f(F32(f) * ky), size)

    bx = _f(F32(0.08) * pn(51, 1, kinks) + F32(0.012) * pn(53, 4, k4))
    by = _f(F32(0.08) * pn(52, 1, kinks) + F32(0.012) * pn(54, 4, k4))
    faint = np.clip(F32(0.65) + F32(0.7) * pn(55, 2, k2), F32(0.25), one)
    best = np.zeros(X.shape, F32)
    for b in (-1, 0, 1):
        for a in (-1, 0, 1):
            ck = rng.hash2(rng.hash2(s, _mod(cx + a, c), U32(41)), _mod(cy + b, r), U32(42))
            for n in range(STRANDS):
                hk = rng.hash2(ck, U32(n), U32(43))
                sel = np.nonzero(rng.u01(hk) <= F32(p["hairs"]))
                if not sel[0].size:
                    continue
                hk = hk[sel]
                rx, ry, rz, rw, sx, sy, sz = (_u(hk, i) for i in range(1, 8))
                odd = (n & 1) == 1
                beside = two * ry - one
                ox, oy = (F32(0.3) * F32(p["width"]) * beside, rx) if odd else (rx, F32(0.3) * F32(across_width(p)) * beside)
                turn = _f((F32(1.5707963) if odd else F32(0)) + np.where(sx > half, F32(3.1415927), F32(0)) + F32(1.8) * (rz - half))
                bend = F32(5) * (sy - half) / reach
                size = _f((F32(0.35) + F32(0.65) * rw) * reach * F32(1.6) / F32(BITS))
                px = _f(X[sel] - (cx[sel] + F32(a)) - ox + bx[sel] * reach)
                py = _f((Y[sel] - (cy[sel] + F32(b)) - oy) * square + by[sel] * reach)
                far = np.sqrt(px * px + py * py)
                near, where = np.full(px.shape, F32(9)), np.zeros(px.shape, F32)
                for e in range(BITS):
                    arc = _f(bend + F32(7) / reach * (_u(hk, 10 + e) - half))
                    k = np.where(np.abs(arc) < F32(0.02), F32(0.02), arc)
                    co, si = np.cos(turn), np.sin(turn)
                    qx, qy = _f(px * co + py * si), _f(co * py - si * px)
                    ang = np.arctan2(qx, (one / k - qy) * np.sign(k))
                    t = np.clip(ang / (np.abs(k) * size), F32(0), one).astype(F32)
                    gap = np.hypot(qx - np.sin(k * size * t) / k, qy - (one - np.cos(k * size * t)) / k).astype(F32)
                    where = np.where(gap < near, (F32(e) + t) / F32(BITS), where).astype(F32)
                    near = np.minimum(near, gap)
                    ex, ey = np.sin(k * size) / k, (one - np.cos(k * size)) / k
                    px, py = _f(px - (co * ex - si * ey)), _f(py - (si * ex + co * ey))
                    turn = _f(turn + k * size)
                wide = np.maximum(F32(p["width"]) / F32(p["fibres"]) * (F32(0.3) + F32(0.4) * sz) * (one - F32(0.6) * where), F32(1e-4))
                split = F32(3.5) * wide * sy * where * where
                e = np.minimum(near, F32(1.4) * np.abs(near - split)) / np.maximum(wide, F32(0.7) * texel)
                seen = wide + np.minimum(split, F32(1.4) * wide) * np.clip(one - wide / texel, F32(0), one)     # the split ends add up in one texel
                cover = np.maximum(one - e * e, F32(0)) * np.minimum(seen / (F32(0.7) * texel), one) * faint[sel]
                v = _f(cover * (F32(0.45) + F32(0.55) * sz) * np.clip(F32(5) * (one - far / reach), F32(0), one))
                best[sel] = np.maximum(best[sel], v)
    return best


def weave(ctx, inputs, params):
    w, h = ctx.size
    n, s = samples(params, w, h), rng.hash_seed(ctx.seed, params["seed"])
    total = {k: np.zeros((h, w), F32) for k in ("height", "across", "tone", "hairs", "fray")}
    for b in range(n):
        for a in range(n):
            u = ((np.arange(w, dtype=F32) + (F32(a) + F32(0.5)) / F32(n)) / F32(w)).astype(F32)
            v = ((np.arange(h, dtype=F32) + (F32(b) + F32(0.5)) / F32(n)) / F32(h)).astype(F32)
            o = cloth(params, s, np.broadcast_to(u[None, :], (h, w)), np.broadcast_to(v[:, None], (h, w)), F32(w * n))
            for k in total:
                total[k] = total[k] + o[k]
            if a == n // 2 and b == n // 2:
                ident = o["id"]
    return {"id": ident, **{k: np.clip(v / F32(n * n), 0, 1).astype(F32) for k, v in total.items()}}


def cloth(params, s, U, V, W):
    """height, across (1 where a thread running across is on top), tone, hairs, fray, id at the points U, V; W = samples across the tile."""
    c, r = counts(params)
    one, half, zero = F32(1.0), F32(0.5), F32(0.0)
    k = F32(F32(2.0) * F32(params["rough"]))
    m = min(k, one)
    X, Y = (U * F32(c)).astype(F32), (V * F32(r)).astype(F32)
    if k > 0:
        X = (X + F32(0.7) * k * noise(rng.hash_seed(s, 1), U, V, max(c // 16, 1), W, 5, 0.5)).astype(F32)
        Y = (Y + F32(0.7) * k * F32(r) / F32(c) * noise(rng.hash_seed(s, 2), U, V, max(c // 16, 1), W, 5, 0.5)).astype(F32)
    x0, y0 = np.floor(X).astype(F32), np.floor(Y).astype(F32)
    i0, j0 = np.mod(x0.astype(np.int64), c), np.mod(y0.astype(np.int64), r)
    wx, wy = F32(params["width"]), F32(across_width(params))
    stand = {"x": F32(np.sqrt(wx / max(wx, wy))), "y": F32(np.sqrt(wy / max(wx, wy)))}
    whole = half * m

    def level(i, j, on, side):
        a = rng.u01(rng.hash2(rng.hash2(s, i.astype(U32), U32(side)), j.astype(U32), U32(31))).astype(F32)
        return _f(on + F32(0.45) * k * a * (half - on))

    def draft(i, j):
        return up(params["pattern"], int(params["over"]), i, j)

    shrunk = F32(params["shrunk"])
    sunk = one - F32(0.4) * shrunk

    def thread(key, d, along, t, width, other, n, a, b, clear=one):
        """The thread at distance d, between the levels a and b of its two crossings."""
        lift = path(a, b, t, min(F32(0.36) * other, F32(0.36)) * m * clear)
        hw = F32(half * width)
        if k > 0:
            swell = F32(0.55) * min(other, one) * (path(a, b, t, zero) - half)
            y = yarn(params, key, d, along, hw, n, k, swell, W)
        else:
            q = d / hw
            none = np.zeros(d.shape, F32)
            y = {"z": _f(np.sqrt(np.clip(one - q * q, zero, one))), "tone": none + half, "fray": none + half, "fuzz": none, "fuzz_tone": none + half, "fuzz_z": none}
        y["level"] = _f(half + half * lift)
        y["top"] = _f(y["level"] * np.where(y["z"] > 0, whole + (one - whole) * y["z"], zero))
        return y

    out = {"tone": np.full(U.shape, half), "fray": np.full(U.shape, half)}
    best, ident, crown = np.zeros(U.shape, F32), np.zeros(U.shape, np.uint32), np.full(U.shape, F32(0.01))
    high, tops, threads = {}, {}, []
    for side in ("y", "x"):                                          # running across, then running down
        high[side], tops[side] = np.zeros(U.shape, F32), np.zeros(U.shape, F32)
        for a in (0, 1):
            if side == "y":
                j, i1 = (j0 + a) % r, (i0 + 1) % c
                y = thread(rng.hash2(s, j.astype(U32), U32(11)), _f(Y - y0 - F32(a)), X, _f(X - x0), wy, wx, c,
                           level(i0, j, sunk * (one - draft(i0, j)), 1), level(i1, j, sunk * (one - draft(i1, j)), 1))
                number = 1 + j
            else:
                i, j1 = (i0 + a) % c, (j0 + 1) % r
                lean, bow0, bow1 = zero, one, one
                if shrunk > 0:
                    e0, e1 = (float_place(params["pattern"], int(params["over"]), i, q) for q in (j0, j1))
                    bow0, bow1 = (_f(one - F32(0.45) * shrunk * e * e) for e in (e0, e1))
                    lean = _f(F32(-0.32) * shrunk * climb(params["pattern"], int(params["over"]), i) * (e0 + (e1 - e0) * (Y - y0)))
                y = thread(rng.hash2(s, i.astype(U32), U32(12)), _f(X - x0 - F32(a) - lean), Y, _f(Y - y0), wx, wy, r,
                           level(i, j0, bow0 * draft(i, j0), 2), level(i, j1, bow1 * draft(i, j1), 2), one - F32(0.7) * shrunk)
                number = 1 + r + i
            z = np.minimum(y["z"] * y["level"] * stand[side], one)
            high[side] = np.maximum(high[side], z)
            crown = np.where(y["z"] > 0, np.maximum(crown, y["level"] * stand[side]), crown)
            win = y["top"] > best
            for name in out:
                out[name] = np.where(win, y[name], out[name])
            best, ident = np.maximum(best, y["top"]), np.where(win, number, ident).astype(np.uint32)
            tops[side] = np.maximum(tops[side], y["top"])
            threads.append((y, stand[side], one if side == "y" else zero))
    on = _f(smooth(-HAIR, HAIR, tops["y"] - tops["x"]) * np.minimum(tops["y"] / HAIR, one))
    piled = high["x"] + high["y"] - high["x"] * high["y"] / crown
    most = np.maximum(high["x"], high["y"])
    ground = _f(most + (piled - most) * m)
    z, hairs = ground, np.zeros(U.shape, F32)
    for y, st, side in threads:
        cover = _f(y["fuzz"] * smooth(-0.15, 0.10, y["level"] - best))
        up_to = np.maximum(ground + one / F32(params["fibres"]), y["fuzz_z"] * y["level"] * st)
        z = np.maximum(z, np.minimum(ground + (up_to - ground) * cover, one))
        on = _f(on + (side - on) * cover)
        out["tone"] = _f(out["tone"] + (y["fuzz_tone"] - out["tone"]) * cover)
        hairs, out["fray"] = np.maximum(hairs, cover), np.maximum(out["fray"], cover)
    if params["hairs"] > 0 and k > 0:
        hairs = np.maximum(hairs, stray(params, X, Y, s, W))
    else:
        hairs = np.zeros(U.shape, F32)
    return {"height": _f(z), "across": on, "tone": out["tone"], "hairs": hairs, "fray": out["fray"], "id": ident}
