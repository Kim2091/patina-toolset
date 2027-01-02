"""Sun, sky and haze of the battle, and grade(): from light as numbers to a picture."""
import math
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent / "made"                  # made here on the first run
import patina.model.view as VW
from patina.core.behind import whole

SUN_AT = (-58.0, 31.0)
SUN, SKY = np.array([10.5, 8.7, 6.5]), np.array([0.50, 0.55, 0.64])
EYE, TO = np.array((16.0, -25.0, 1.7)), np.array((-1.6, -1.2, 4.6))
HAZE = (0.0026, 18.0)
BLACK = np.array((0.055, 0.050, 0.047)); GREY = np.array((0.42, 0.40, 0.38)); SOIL = np.array((0.23, 0.165, 0.11))


def patched():
    """The view with this sky in what metal mirrors, and nothing behind the things."""
    code = (Path(VW.__file__).with_name("view.wgsl")).read_text(encoding="utf-8")
    a, b = code.index("fn sky(d: vec3<f32>"), code.index("fn seen(i: u32")
    s = math.radians(SUN_AT[0]), math.radians(SUN_AT[1]); to = (math.sin(s[0]) * math.cos(s[1]), -math.cos(s[0]) * math.cos(s[1]), math.sin(s[1]))
    v = lambda x: "vec3<f32>(" + ", ".join(f"{float(k):.5f}" for k in x) + ")"
    code = code[:a] + f"""fn sky(d: vec3<f32>, rough: f32) -> vec3<f32> {{
    if (u.tone.z > 0.5) {{ return studio(d, rough); }}
    let w = 0.03 + 0.55 * rough; let s = max(dot(d, {v(to)}), 0.0);
    let up = mix({v(SKY * (1.0, .86, .72))}, {v(SKY * (.40, .44, .50))}, smoothstep(0.0, 0.6, d.z)) + {v(SUN)} * (0.14 * pow(s, 4.0) + 0.5 * pow(s, 60.0) * (1.0 - rough));
    return mix(vec3<f32>(0.085, 0.070, 0.055), up, smoothstep(-w, w, d.z - 0.03));
}}

""" + code[b:]
    a, b = code.index("fn backdrop(y: f32)"), code.index("@compute @workgroup_size(8, 8) fn shade")
    code = code[:a] + "fn backdrop(y: f32) -> vec3<f32> { return vec3<f32>(0.0); }\n\n" + code[b:]
    code = code.replace("vec3<f32>(0.24, 0.22, 0.195)", "vec3<f32>(0.13, 0.10, 0.075)")
    HERE.mkdir(exist_ok=True); (HERE / "view.wgsl").write_text(code)
    (HERE / "view_surface.wgsl").write_text(Path(VW.__file__).with_name("view_surface.wgsl").read_text(encoding="utf-8"))
    VW.SUN_COLOUR, VW.SKY_COLOUR = SUN, SKY * (0.95, 0.90, 0.86)
    was, VW.__file__ = VW.__file__, str(HERE / "view.py")
    try:
        v = VW.View.of(None); v.full
    finally:
        VW.__file__ = was
    return v


def turn_to(to):
    """x along `to`, z as far up as it goes."""
    x = np.asarray(to, float) / np.linalg.norm(to); y = np.cross((0, 0, 1.0), x); y /= np.linalg.norm(y)
    return np.stack([x, y, np.cross(x, y)], 1)


def spun(deg):
    a = math.radians(deg); return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])


def glowing(a, s):
    """a (h, w, 3) blurred over s pixels: a wide blur in a smaller picture, where it costs little and looks the same."""
    from scipy.ndimage import gaussian_filter1d, zoom
    n = max(1, int(s / 2.5)); h, w = a.shape[:2]; H, W = -(-h // n) * n, -(-w // n) * n
    x = np.pad(a, ((0, H - h), (0, W - w), (0, 0)), "edge").reshape(H // n, n, W // n, n, 3).mean((1, 3)) if n > 1 else a
    for ax in (0, 1): x = gaussian_filter1d(x, math.sqrt(max(s * s - (n * n - 1) / 12, 0)) / n, axis=ax)
    return x if n == 1 else np.stack([zoom(x[..., i], n, order=1, grid_mode=True, mode="nearest") for i in range(3)], -1)[:h, :w]


def grade(out, light, specks, ev=0.0):
    from PIL import Image
    c, far, M = light; h, w = far.shape
    add = np.zeros_like(c); px = h / (2 * VW.TAN)
    for a, b, wide, col in specks:
        A, E = (M @ np.append(x, 1) for x in (a, b))
        if A[3] < 0.3 or E[3] < 0.3: continue
        A, E = ((x[0] / x[3] * .5 + .5) * w * np.array((1, 0)) + (.5 - x[1] / x[3] * .5) * h * np.array((0, 1)) for x in (A, E)); dist = np.linalg.norm(np.asarray(a) - EYE); r = max(wide * px / dist, 0.55); col = col * min(1, wide * px / dist / 0.55) ** 1.0
        lo, hi = np.floor(np.minimum(A, E) - 4 * r).astype(int), np.ceil(np.maximum(A, E) + 4 * r).astype(int); lo, hi = np.maximum(lo, 0), np.minimum(hi, (w, h))
        if (hi <= lo).any(): continue
        y, x = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]] + 0.5; q = E - A; t = np.clip(((x - A[0]) * q[0] + (y - A[1]) * q[1]) / max(q @ q, 1e-9), 0, 1); dd = np.hypot(x - A[0] - t * q[0], y - A[1] - t * q[1])
        add[lo[1]:hi[1], lo[0]:hi[0]] += (np.exp(-(dd / r) ** 2) * (0.25 + 0.75 * t) * (far[lo[1]:hi[1], lo[0]:hi[0]] > dist))[..., None] * col
    bad = ~np.isfinite(c).all(-1) | (c.max(-1) <= 0)                                # a place without an answer takes that of its neighbours
    if bad.any():
        from scipy.ndimage import distance_transform_edt
        iy, ix = distance_transform_edt(bad, return_distances=False, return_indices=True); c = c[iy, ix]; print(int(bad.sum()), "places without an answer filled")
    c = c + add; k = h / 1440
    hot = np.minimum(np.maximum(c - 1.3, 0), 30)
    for s, a in ((5, .10), (20, .05), (80, .030)): c = c + a * glowing(hot, s * k)
    c = c * VW.EXPOSURE * 2 ** ev
    f = np.float32; c = (c * f(1.06) ** np.array((0.6, 0, -0.6), f)).astype(f); y = (c @ np.array((0.2126, 0.7152, 0.0722), f))[..., None]; c = c * (np.maximum(y, 1e-6) / 0.20) ** 0.12                    # a little more contrast round a middle grey
    each = np.where(c < 0.6, c, 1 - 0.16 / (c - 0.2)); peak = c.max(-1, keepdims=True); d = 0.34; s = 1 - d; top = np.where(peak < s, peak, 1 - d * d / (peak + d - s)); c = c * top / np.maximum(peak, 1e-9); g = 1 - 1 / (0.10 * np.maximum(peak - top, 0) + 1); c = 0.3 * (c + (top - c) * g) + 0.7 * each                    # each colour by itself: a fire goes from red over yellow to white, as on film
    c = np.clip(c, 0, 1); c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)
    pic = Image.fromarray(np.round(c * 255).astype(np.uint8)); whole(out, lambda p: pic.save(p, format="PNG", compress_level=3))
