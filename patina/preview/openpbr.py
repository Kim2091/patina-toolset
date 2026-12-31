"""numpy mirror of openpbr.wgsl, the BSDF of every lit preview (model and sources: see there). The tests check the shader against
it, and it against the white furnace: a white surface in white light must come out white at every roughness and angle. ``full`` is the whole layered surface of
a stuff (fuzz, coat, thin film, metal tint, anisotropy), ``direct`` the part of it that a texture set drives."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np

SHADER = Path(__file__).with_name("openpbr.wgsl")
IOR, F0, DIFFUSE_ROUGHNESS = 1.5, 0.04, 1.0
FON_1, FON_2 = 0.5 - 2 / (3 * np.pi), 2 / 3 - 28 / (15 * np.pi)


def source() -> str:
    """The shared WGSL, to put in front of a preview shader."""
    return SHADER.read_text() + "\n"


def fresnel(mu, ior=IOR):
    t = np.sqrt(np.maximum(1 - (1 - mu * mu) / (ior * ior), 0))
    s, p = (mu - ior * t) / (mu + ior * t), (ior * mu - t) / (ior * mu + t)
    return 0.5 * (s * s + p * p)


def fon_albedo(mu, r):
    c = 1 - mu
    return (1 + r * c * (0.0571085289 + c * (0.491881867 + c * (-0.332181442 + c * 0.0714429953)))) / (1 + FON_1 * r)


def eon_ms(rho, r):
    avg = (1 + FON_2 * r) / (1 + FON_1 * r)
    return rho * rho * avg / (1 - rho * (1 - avg))


def eon(rho, r, ndl, ndv, ldv):
    s = ldv - ndl * ndv
    st = np.where(s > 0, s / np.maximum(np.maximum(ndl, ndv), 1e-6), s)
    avg = (1 + FON_2 * r) / (1 + FON_1 * r)
    ms = eon_ms(rho, r) * np.maximum(1 - fon_albedo(ndv, r), 1e-7) * np.maximum(1 - fon_albedo(ndl, r), 1e-7) / np.maximum(1 - avg, 1e-7)
    return (rho * (1 + r * st) / (1 + FON_1 * r) + ms) / np.pi


def lookup(lut, ndv, rough):
    """Bilinear lookup as the shader does it; lut (n, n, 3): x = N.V, y = roughness."""
    n = lut.shape[0]
    x, y = np.clip(ndv, 0, 1) * (n - 1), np.clip(rough, 0, 1) * (n - 1)
    fx, fy = np.floor(x), np.floor(y)
    x0, x1, y0, y1 = (np.clip(v, 0, n - 1).astype(int) for v in (fx, fx + 1, fy, fy + 1))
    tx, ty = (x - fx)[..., None], (y - fy)[..., None]
    return (lut[y0, x0] * (1 - tx) + lut[y0, x1] * tx) * (1 - ty) + (lut[y1, x0] * (1 - tx) + lut[y1, x1] * tx) * ty


def lost(lut):
    e = np.clip(lut[..., 0] + lut[..., 1], 1e-3, 1)
    return (1 - e) / e


def direct(base, metal, rough, lut, n, v, l):  # noqa: E741  the usual names
    """BSDF x cosine. base (..., 3); metal, rough (...); lut (..., 3) = lookup(N.V, rough); unit vectors (..., 3)."""
    dot = lambda a, b: (a * b).sum(-1)  # noqa: E731
    ndl, ndv = dot(n, l), np.maximum(dot(n, v), 1e-4)
    h = v + l
    h = h / np.maximum(np.linalg.norm(h, axis=-1, keepdims=True), 1e-9)
    ndh, vdh = np.maximum(dot(n, h), 0), np.clip(dot(v, h), 0, 1)
    a2 = np.maximum(rough * rough, 4e-4) ** 2
    dd = ndh * ndh * (a2 - 1) + 1
    up = np.maximum(ndl, 0)
    dg = a2 / (np.pi * dd * dd) * 0.5 / np.maximum(up * np.sqrt(ndv * ndv * (1 - a2) + a2) + ndv * np.sqrt(up * up * (1 - a2) + a2), 1e-6)
    ls = lost(lut)
    fm = base + (1 - base) * ((1 - vdh) ** 5)[..., None]
    fd = 1 + F0 * ls
    mt = dg[..., None] * fm * (1 + base * ls[..., None])
    r = (rough * DIFFUSE_ROUGHNESS)[..., None]
    di = (dg * fresnel(vdh) * fd)[..., None] + np.maximum(1 - lut[..., 2] * fd, 0)[..., None] * eon(
        base, r, up[..., None], ndv[..., None], dot(l, v)[..., None])
    m = np.asarray(metal)[..., None]
    return np.where((ndl > 0)[..., None], (di * (1 - m) + mt * m) * up[..., None], 0.0)


# ------------------------------------------------------------------ the whole layered surface (OpSurface and what follows in openpbr.wgsl)

N, DIELECTRICS = 32, 12                                  # steps of N.V and of roughness; dielectrics, by (ior - 1) / (ior + 1) from 0 to 0.5
_TABLE: list = []


def f0_of(eta):
    return ((eta - 1) / (eta + 1)) ** 2


def table(samples: int = 1024) -> np.ndarray:
    """(4 N, N, 4) float32 for op_page: the directional albedos of the GGX lobe. Sampled by what is seen from the viewer, so that grazing views are right too."""
    if _TABLE:
        return _TABLE[0]
    nv = np.maximum(np.linspace(0, 1, N), 1e-3)
    out = np.zeros((4 * N, N, 4))
    i = np.arange(samples) + 0.5
    xi = np.stack([i / samples, i * 0.6180339887498949 % 1], -1)
    v = np.stack([np.sqrt(1 - nv * nv), 0 * nv, nv], -1)[:, None]
    for j, rough in enumerate(np.linspace(0, 1, N)):
        a = np.full(2, max(rough * rough, 1e-3))
        l, w = reflected(v, a, xi[None])  # noqa: E741
        h = l + v
        vh = np.clip((v * h).sum(-1) / np.linalg.norm(h, axis=-1), 0, 1)
        c = 1 - vh
        out[j, :, 0], out[j, :, 1], out[j, :, 2] = ((1 - c**5) * w).mean(1), (c**5 * w).mean(1), (vh * c**6 * w).mean(1)
        for k in range(DIELECTRICS):
            e = 0.5 * k / (DIELECTRICS - 1)
            out[(1 + k // 4) * N + j, :, k % 4] = (fresnel(vh, (1 + e) / (1 - e)) * w).mean(1) if k else 0.0
    _TABLE.append(out.astype(np.float32))
    return _TABLE[0]


def _page(nv, rough, page):
    return lookup(table()[page * N:(page + 1) * N], nv, rough)


def _dielectric_albedo(nv, rough, eta):
    x = np.clip(np.abs(eta - 1) / (eta + 1) * 22, 0, 10.999)
    i = np.floor(x).astype(int)
    all_ = np.concatenate([_page(nv, rough, k) for k in (1, 2, 3)], -1)
    pick = lambda k: np.take_along_axis(all_, np.broadcast_to(k, all_.shape[:-1])[..., None], -1)[..., 0]  # noqa: E731
    return pick(i) * (1 - x + i) + pick(i + 1) * (x - i)


def f82_bend(f0, tint):
    return (f0 + (1 - f0) * (6 / 7) ** 5) * (1 - tint) / ((6 / 7) ** 6 / 7)


def f82(f0, bend, mu):
    return np.maximum(f0 + (1 - f0) * (1 - mu) ** 5 - bend * mu * (1 - mu) ** 6, 0)


def _ggx(v, l, h, a):  # noqa: E741
    k = (h[..., 0] / a[..., 0]) ** 2 + (h[..., 1] / a[..., 1]) ** 2 + h[..., 2] ** 2
    lam = lambda x: np.sqrt((a[..., 0] * x[..., 0]) ** 2 + (a[..., 1] * x[..., 1]) ** 2 + x[..., 2] ** 2)  # noqa: E731
    return 1 / (np.pi * a[..., 0] * a[..., 1] * k * k) * 0.5 / np.maximum(l[..., 2] * lam(v) + v[..., 2] * lam(l), 1e-6)


def fuzz_albedo(x, y):
    s = y * (0.0206607 + 1.58491 * y) / (0.0379424 + y * (1.32227 + y))
    m = y * (-0.193854 + y * (-1.14885 + y * (1.7932 - 0.95943 * y * y))) / (0.046391 + y)
    o = y * (0.000654023 + (-0.0207818 + 0.119681 * y) * y) / (1.26264 + y * (-1.92021 + y))
    return np.clip(np.exp(-0.5 * ((x - m) / s) ** 2) / (s * np.sqrt(2 * np.pi)) + o, 0, 1)


def _fuzz_ltc(x, y):
    return ((2.58126 * x + 0.813703 * y) * y / (1 + 0.310327 * x * x + 2.60994 * x * y),
            np.sqrt(np.maximum(1 - x, 0)) * (y - 1) * y**3 / (0.0000254053 + 1.71228 * x - 1.71506 * x * y + 1.34174 * y * y))


def fuzz_lobe(v, l, y):  # noqa: E741
    a, b = _fuzz_ltc(v[..., 2], y)
    along = v[..., :2] / np.maximum(np.linalg.norm(v[..., :2], axis=-1, keepdims=True), 1e-6)
    x = a * (l[..., :2] * along).sum(-1) + b * l[..., 2]
    z = a * (l[..., 1] * along[..., 0] - l[..., 0] * along[..., 1])
    q = x * x + z * z + l[..., 2] ** 2
    return np.maximum(l[..., 2], 0) / np.pi * (a / q) ** 2


def reflected(v, a, xi):
    """(directions in which a GGX lobe reflects v, their weights without Fresnel), sampled by what is seen from v."""
    v, xi = np.broadcast_arrays(v, np.zeros((*xi.shape[:-1], 1)))[0], np.asarray(xi)
    e = np.stack([a[0] * v[..., 0], a[1] * v[..., 1], v[..., 2]], -1)
    e = e / np.linalg.norm(e, axis=-1, keepdims=True)
    q = np.sqrt(e[..., 0] ** 2 + e[..., 1] ** 2)
    t1 = np.where((q > 1e-6)[..., None], np.stack([-e[..., 1], e[..., 0], 0 * q], -1) / np.maximum(q, 1e-6)[..., None], [1.0, 0, 0])
    c, s = np.sqrt(xi[..., 0]), 0.5 * (1 + e[..., 2])
    p1 = c * np.cos(2 * np.pi * xi[..., 1])
    p2 = (1 - s) * np.sqrt(np.maximum(1 - p1 * p1, 0)) + s * c * np.sin(2 * np.pi * xi[..., 1])
    m = t1 * p1[..., None] + np.cross(e, t1) * p2[..., None] + e * np.sqrt(np.maximum(1 - p1 * p1 - p2 * p2, 0))[..., None]
    h = np.stack([a[0] * m[..., 0], a[1] * m[..., 1], np.maximum(m[..., 2], 1e-6)], -1)
    h = h / np.linalg.norm(h, axis=-1, keepdims=True)
    l = 2 * (v * h).sum(-1, keepdims=True) * h - v  # noqa: E741
    lam = lambda x: np.sqrt((a[0] * x[..., 0]) ** 2 + (a[1] * x[..., 1]) ** 2 + x[..., 2] ** 2)  # noqa: E731
    w = l[..., 2] * (v[..., 2] + lam(v)) / np.maximum(v[..., 2] * lam(l) + l[..., 2] * lam(v), 1e-6)
    return l, np.where(l[..., 2] > 0, w, 0)


DEFAULTS = {"base": (0.8, 0.8, 0.8), "metal": 0.0, "rough": 0.3, "specular_color": (1.0, 1.0, 1.0), "coat_color": (1.0, 1.0, 1.0), "coat": 0.0, "fuzz_color": (1.0, 1.0, 1.0), "fuzz": 0.0,
            "diffuse_rough": 0.0, "specular_weight": 1.0, "ior": 1.5, "aniso": 0.0, "coat_rough": 0.0, "coat_ior": 1.6, "coat_dark": 1.0, "fuzz_rough": 0.5, "film": 0.0}


def ready(v, film_v=0.0, **surface):
    """op_ready: everything that only depends on where one looks from. v (..., 3) in the frame of the surface; the inputs as in OpSurface (DEFAULTS), numbers or (...) arrays, colours (..., 3)."""
    if set(surface) - set(DEFAULTS):
        raise TypeError(f"no such input: {set(surface) - set(DEFAULTS)}")
    s = SimpleNamespace(**{k: np.asarray(surface.get(k, d), float) for k, d in DEFAULTS.items()})
    r, nv, up = SimpleNamespace(s=s), np.maximum(v[..., 2], 1e-3), lambda x: np.asarray(x)[..., None]
    s.rough = s.rough * (1 - s.coat) + np.minimum(s.rough**4 + 2 * s.coat_rough**4, 1) ** 0.25 * s.coat
    a, t = np.maximum(s.rough**2, 1e-3), np.sqrt(2 / (1 + (1 - s.aniso) ** 2))
    r.alpha = np.maximum(np.stack(np.broadcast_arrays(a * t, a * t * (1 - s.aniso)), -1), 1e-3)
    flat = np.linalg.norm(v[..., :2], axis=-1)
    k = np.where(flat > 1e-4, (1 - nv) * (1 - s.rough), 0)
    seen_a = np.linalg.norm(r.alpha * v[..., :2], axis=-1) / np.maximum(flat, 1e-4) * k + r.alpha.mean(-1) * (1 - k)
    seen_r = np.where(s.aniso > 0, np.sqrt(np.minimum(seen_a, 1)), s.rough)
    eta0 = s.ior * (1 - s.coat) + np.maximum(s.ior / s.coat_ior, s.coat_ior / s.ior) * s.coat
    e = np.sqrt(np.clip(s.specular_weight * f0_of(eta0), 0, 0.99999)) * np.sign(eta0 - 1)
    r.eta = (1 + e) / (1 - e)
    mean = lambda f: f + (1 - f) / 21  # noqa: E731
    seen_r = np.broadcast_to(seen_r, nv.shape)
    one = _page(nv, seen_r, 0)
    r.lost, r.film_v = lost(one), np.asarray(film_v, float)
    r.diel = 1 + mean(f0_of(r.eta)) * r.lost
    film = r.film_v * up(one[..., 0] + one[..., 1]) * (1 + r.film_v * up(r.lost))
    r.diffuse = np.maximum(1 - (_dielectric_albedo(nv, seen_r, r.eta) * r.diel * (1 - s.film) + film.max(-1) * s.film), 0)
    r.b82 = f82_bend(s.base, s.specular_color)
    r.metal_more = 1 + np.clip(mean(s.base) - r.b82 / 126, 0, 1) * up(r.lost)
    r.coat_alpha = np.maximum(s.coat_rough**2, 1e-3)
    r.coat_more = 1 + mean(f0_of(s.coat_ior)) * lost(_page(nv, np.broadcast_to(s.coat_rough, nv.shape), 0))
    r.coat_share = s.coat * np.minimum(_dielectric_albedo(nv, np.broadcast_to(s.coat_rough, nv.shape), s.coat_ior) * r.coat_more, 1)
    r.fuzz_e = s.fuzz * fuzz_albedo(nv, np.clip(s.fuzz_rough, 0.01, 1))
    k = up(1 - (1 - f0_of(s.coat_ior)) / s.coat_ior**2)
    seen = s.base * (1 - up(s.metal)) + s.base * up(s.specular_weight * s.metal)
    r.below = (1 + ((1 - k) / (1 - seen * k) - 1) * up(s.coat * s.coat_dark)) * up((1 - r.coat_share) * (1 - r.fuzz_e))
    return r


def full(r, v, l, film_h=0.0):  # noqa: E741
    """op_full: BSDF x cosine for light from l (..., 3)."""
    s, up = r.s, lambda x: np.asarray(x)[..., None]
    v = np.concatenate([v[..., :2], np.maximum(v[..., 2:], 1e-3)], -1)
    h = v + l
    h = h / np.maximum(np.linalg.norm(h, axis=-1, keepdims=True), 1e-9)
    vh, nl, nv = np.clip((v * h).sum(-1), 0, 1), np.maximum(l[..., 2], 0), v[..., 2]
    film = np.asarray(film_h, float) * (1 + r.film_v * up(r.lost))
    d = s.specular_color * (up(fresnel(vh, r.eta) * r.diel) * (1 - up(s.film)) + film * up(s.film))
    m = up(s.specular_weight) * (f82(s.base, r.b82, up(vh)) * r.metal_more * (1 - up(s.film)) + film * up(s.film))
    body = up(r.diffuse * (1 - s.metal)) * eon(s.base, up(s.diffuse_rough), up(nl), up(nv), up((l * v).sum(-1)))
    base = up(_ggx(v, l, h, r.alpha)) * (d * (1 - up(s.metal)) + m * up(s.metal)) + body
    i = 1 / s.coat_ior**2
    path = 0.5 / np.sqrt(np.maximum(1 - (1 - nl * nl) * i, 1e-3)) + 0.5 / np.sqrt(np.maximum(1 - (1 - nv * nv) * i, 1e-3))
    through = 1 + (np.maximum(s.coat_color, 1e-5) ** up(path) - 1) * up(s.coat)
    coat = s.coat * _ggx(v, l, h, np.stack([r.coat_alpha] * 2, -1)) * fresnel(vh, s.coat_ior) * r.coat_more * (1 - r.fuzz_e)
    out = (base * r.below * through + up(coat)) * up(nl) + s.fuzz_color * up(r.fuzz_e * fuzz_lobe(v, l, np.clip(s.fuzz_rough, 0.01, 1)))
    return np.where(up(l[..., 2] > 0), out, 0.0)
