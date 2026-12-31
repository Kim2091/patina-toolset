"""numpy references of fbm3d, worley3d and cracks3d (patina/tex/wgsl/lib/noise3d.wgsl, noise/fbm3d.wgsl,
noise/worley3d.wgsl, noise/cracks3d.wgsl): same operation order, float32."""

from __future__ import annotations

import numpy as np

from patina.tex.reference.rng import hash2, hash3, hash_seed, lowbias32, u01

F32 = np.float32
U32 = np.uint32


def _u(c):
    return (np.asarray(c, np.int64) & 0xFFFFFFFF).astype(U32)


def fade(t):
    return t * t * t * (t * (t * F32(6) - F32(15)) + F32(10))


def grad(h, dx, dy, dz):
    k = (h >> U32(8)) & U32(15)
    u = np.where(k < 8, dx, dy)
    v = np.where(k < 4, dy, np.where((k == 12) | (k == 14), dx, dz))
    return (np.where((k & 1) == 0, u, -u) + np.where((k & 2) == 0, v, -v)).astype(F32)


def _mix(a, b, t):
    return (a * (F32(1) - t) + b * t).astype(F32)


def perlin3(s, p):
    fl = np.floor(p).astype(F32)
    i = fl.astype(np.int64)
    f = (p - fl).astype(F32)
    w = fade(f)

    def corner(ox, oy, oz):
        h = hash3(s, _u(i[..., 0] + ox), _u(i[..., 1] + oy), _u(i[..., 2] + oz))
        return grad(h, f[..., 0] - F32(ox), f[..., 1] - F32(oy), f[..., 2] - F32(oz))

    x00 = _mix(corner(0, 0, 0), corner(1, 0, 0), w[..., 0])
    x10 = _mix(corner(0, 1, 0), corner(1, 1, 0), w[..., 0])
    x01 = _mix(corner(0, 0, 1), corner(1, 0, 1), w[..., 0])
    x11 = _mix(corner(0, 1, 1), corner(1, 1, 1), w[..., 0])
    return _mix(_mix(x00, x10, w[..., 1]), _mix(x01, x11, w[..., 1]), w[..., 2])


def offset(sk):
    return np.array([u01(hash2(sk, 1, 0)), u01(hash2(sk, 2, 0)), u01(hash2(sk, 3, 0))], F32) * F32(16)


def texels_per_unit(ctx):
    if not ctx.wrap and ctx.texel_density > 0:
        return F32(ctx.texel_density)
    return F32(ctx.size[0])


def fbm3d(ctx, inputs, params):
    pos = np.asarray(inputs["position"], F32)[..., :3]
    s = hash_seed(ctx.seed, params["seed"])
    tpu = texels_per_unit(ctx)
    mode = params["mode"]
    acc = np.zeros(pos.shape[:2], F32)
    total, a, fr = F32(0), F32(1), F32(params["scale"])
    for k in range(int(params["octaves"])):
        wk = F32(1) if k == 0 else F32(np.clip(F32(1.5) - F32(2) * (fr / tpu), 0, 1))
        if wk > 0:
            sk = hash_seed(s, k)
            n = perlin3(sk, (pos * fr + offset(sk)).astype(F32))
            if mode == "ridged":
                r = F32(1) - np.abs(n)
                v = r * r
            elif mode in ("billow", "turbulence"):
                v = np.abs(n)
            else:
                v = n
            acc = acc + (a * wk) * v
        total = total + a
        a = F32(a * F32(params["gain"]))
        fr = F32(fr * F32(2))
    o = acc / total
    if mode == "fbm":
        o = F32(0.5) + F32(0.5) * o
    elif mode == "billow":
        o = F32(2) * o
    return {"out": np.clip(o, 0, 1).astype(F32)}


def worley3d(ctx, inputs, params):
    q = (np.asarray(inputs["position"], F32)[..., :3] * F32(params["scale"])).astype(F32)
    s = hash_seed(ctx.seed, params["seed"])
    i = np.floor(q).astype(np.int64)
    jit = F32(params["jitter"])
    d1 = np.full(q.shape[:2], 1e9, F32)
    d2 = np.full(q.shape[:2], 1e9, F32)
    hid = np.zeros(q.shape[:2], U32)
    for dz in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                c = i + np.array([dx, dy, dz])
                h = hash3(s, _u(c[..., 0]), _u(c[..., 1]), _u(c[..., 2]))
                j = np.stack([u01(lowbias32(h ^ U32(0x68E31DA4))), u01(lowbias32(h ^ U32(0xB5297A4D))),
                              u01(lowbias32(h ^ U32(0x1B56C4E9)))], -1)
                pt = c.astype(F32) + F32(0.5) + (j - F32(0.5)) * jit
                e = (pt - q).astype(F32)
                d = np.sqrt(np.sum(e * e, -1, dtype=F32)).astype(F32)
                n1 = d < d1
                n2 = ~n1 & (d < d2)
                d2 = np.where(n1, d1, np.where(n2, d, d2))
                hid = np.where(n1, h, hid)
                d1 = np.where(n1, d, d1)
    return {"f1": d1, "f2": d2, "edge": (d2 - d1).astype(F32), "id": u01(hid)}


def cracks3d(ctx, inputs, params, reach=2):
    """reach: how many cells round the own one are asked for their border; the shader takes 2."""
    q = (np.asarray(inputs["position"], F32)[..., :3] * F32(params["scale"])).astype(F32)
    n = np.asarray(inputs["normal"], F32)[..., :3]
    nn = np.maximum(np.sum(n * n, -1, dtype=F32), F32(1e-12))
    s = hash_seed(ctx.seed, params["seed"])
    jit = F32(params["jitter"])

    def ask(c):
        h = hash3(s, _u(c[..., 0]), _u(c[..., 1]), _u(c[..., 2]))
        j = np.stack([u01(lowbias32(h ^ U32(k))) for k in (0x68E31DA4, 0xB5297A4D, 0x1B56C4E9)], -1)
        return h, (c.astype(F32) + F32(0.5) + (j - F32(0.5)) * jit - q).astype(F32)

    i = np.floor(q).astype(np.int64)
    best, own, e1, hid = np.full(q.shape[:2], 1e9, F32), i.copy(), np.zeros(q.shape, F32), np.zeros(q.shape[:2], U32)
    for k in range(27):
        c = i + np.array([k % 3, k // 3 % 3, k // 9]) - 1
        h, e = ask(c)
        d = np.sum(e * e, -1, dtype=F32)
        near = d < best
        best, hid = np.where(near, d, best), np.where(near, h, hid)
        own, e1 = np.where(near[..., None], c, own), np.where(near[..., None], e, e1)
    far, m = np.full(q.shape[:2], 2, F32), 2 * reach + 1
    for k in range(m**3):
        o = np.array([k % m, k // m % m, k // m**2]) - reach
        if not o.any():
            continue
        e = ask(own + o)[1]
        w = e - e1
        along = np.sum(w * n, -1, dtype=F32)
        flat = np.sqrt(np.maximum(np.sum(w * w, -1, dtype=F32) - along * along / nn, F32(1e-8)))
        far = np.minimum(far, np.maximum(np.sum(e * e, -1, dtype=F32) - best, 0) * F32(0.5) / flat)
    return {"far": far.astype(F32), "id": u01(hid)}
