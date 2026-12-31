"""The maps that every worn surface starts from, measured in metres on any mesh: a Patina shape, an .asset, a mesh from elsewhere.

    curvature(r)          0.5 = flat within r metres, above it an edge, below it a corner or groove. A sharp right-angled edge gives 0.83, the corner of a box 1; the foot of a wall 0.17.
    convexity(r)          only the edges: 0 = flat, 0.67 along a sharp right-angled edge, 1 at the corner of a box
    concavity(r)          only the hollows, in the same way
    ambient_occlusion(r)  1 = open, 0 = shut in. What hides a place counts less the farther off it is, and nothing beyond r. Neighbouring parts count.
    thickness(r)          metres of material behind the surface, straight in, at most r: 0.002 on a sheet of 2 mm, r on anything thicker than r
    runs(r)               1 right below a ledge, a seam or a top edge, fading to 0 r metres further down the wall; run_start(r): where it comes from, metres
    cut_side(r)           on the narrow side of a plate at most r metres thick, where it was cut: x metres along the cut, y metres from one face of the plate to the other, z 1 there and 0 elsewhere
    position, position_normalized, world_normal, id

None of them knows how large the object is: an edge of a box reads the same alone and as a part of a ship. A map never depends on the way the surface is cut up
for its picture either, as it is measured on the mesh in space (patina.mesh.rays), not in the picture.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np

SIZES = {"fine": 0.0005, "small": 0.002, "medium": 0.008, "large": 0.03}
# name: (type, metres when none are given, the measurement behind it)
MEASURED = {
    "curvature": ("Gray", 0.002, "bend"), "convexity": ("Gray", 0.002, "bend"), "concavity": ("Gray", 0.002, "bend"),
    "ambient_occlusion": ("Gray", 0.2, "open"), "thickness": ("Gray", 0.1, "thick"),
    "runs": ("Gray", 0.15, "runs"), "run_start": ("Vec3", 0.15, "runs"),
    "cut_side": ("Vec3", 0.09, "side"),
    "position_normalized": ("Vec3", None, "box"),
}
SAME = {"world_normal": "normal_ws", "id": "part_id"}    # another word for a map that was there before
TYPES = {k: v[0] for k, v in MEASURED.items()} | {"world_normal": "Vec3", "id": "Id"}
LEAST, MOST = 0.0001, 5.0                                # metres that may be asked for
EDGE = 0.5                                               # what Scene.bend gives at the corner of a box: this becomes 1
RAYS = {"open": 64, "thick": 24, "bend": 32, "runs": 48, "side": 12}
HOVER = 0.0006                                           # metres above the wall at which one looks for what runs down it
ACROSS = 4.0                                             # curvature is measured at a coarser size when its radius still spans so many pixels there
DEEP = 0.012                                             # metres below the surface at which one looks for the two faces of a plate
COARSE = 1024                                            # what changes slowly (openness, thickness, runs) is measured at this many pixels and laid between
FLAT = 65534                                             # what 1 is in the kept maps: half of it is a whole number, so that flat is 0.5 to the last digit


def asked(name: str, args=(), more: dict | None = None) -> str:
    """The metres (as text) that a recipe asks for: thing.curvature, thing.curvature(0.004), thing.curvature("medium"). "!..." says what is wrong with it."""
    args, more = list(args), dict(more or {})
    if name in SAME or MEASURED[name][1] is None:
        return "!" + f"{name} takes nothing in brackets" if args or more else ""
    if "radius" in more and not args:
        args = [more.pop("radius")]
    if more or len(args) > 1:
        return f"!{name} takes one number, the radius in metres: {name}(0.004)"
    v = args[0] if args else MEASURED[name][1]
    if isinstance(v, str):
        if v not in SIZES:
            return f'!{name}: there is no size "{v}": ' + ", ".join(f'"{k}" ({r * 1000:g} mm)' for k, r in SIZES.items()) + ", or a number in metres"
        v = SIZES[v]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not LEAST <= v <= MOST:
        return f"!{name}: the radius is a number in metres, {LEAST:g} to {MOST:g}"
    return f"{float(v):.6g}"


def key(name: str, select: str | None) -> str:
    """Under which name the measurement lies among the maps of a mesh."""
    what = MEASURED[name][2]
    return what if what == "box" else f"{what}@{select or format(MEASURED[name][1], '.6g')}"


def keys_of(ir: dict) -> list[str]:
    """What a compiled recipe asks to be measured."""
    return list(dict.fromkeys(key(p["map"], p.get("select")) for n in ir.get("nodes", []) if n.get("type") == "mesh_map" and (p := n["params"])["map"] in MEASURED))


def value(maps: dict, name: str, select: str | None) -> np.ndarray:
    """One map as a recipe sees it, from what was measured."""
    a = np.asarray(maps[key(name, select)], np.float32)
    if name == "curvature":
        return 0.5 + 0.5 * a
    if name == "convexity":
        return np.maximum(a, 0)
    if name == "concavity":
        return np.maximum(-a, 0)
    if name == "position_normalized":
        P = np.asarray(maps["position"], np.float32)[..., :3]
        on = (np.asarray(maps["coverage"]) > 0)[..., None]
        out = np.where(on, np.clip((P - a[:3]) / np.maximum(a[3:] - a[:3], 1e-9), 0, 1), 0)
        return np.concatenate([out, np.zeros(out.shape[:2] + (1,))], -1).astype(np.float32)
    if MEASURED[name][2] == "runs":
        return a[..., 0] if name == "runs" else np.concatenate([a[..., 1:4], np.zeros(a.shape[:2] + (1,), np.float32)], -1)
    if name == "cut_side":
        return np.concatenate([a, np.zeros(a.shape[:2] + (1,), np.float32)], -1)
    return a


def box(whole: list) -> np.ndarray:
    """Lowest and highest corner of everything, six numbers."""
    return np.concatenate([np.min([np.asarray(p).min(0) for p, t in whole if len(t)], 0), np.max([np.asarray(p).max(0) for p, t in whole if len(t)], 0)]).astype(np.float32)


# ------------------------------------------------------------------ measuring

_last: list = []


def _scene(whole: list, device):
    """The rays' own copy of a whole thing; its stuffs ask for it one after the other."""
    from patina.mesh.rays import Rays, Scene

    device = Rays.of(device).device
    if not _last or _last[0] is not whole or _last[1] is not device:
        if _last:
            _last[2].close()
        _last[:] = [whole, device, Scene(whole, device)]
    return _last[2]


def _smooth(a: np.ndarray, m: dict, wide: int) -> np.ndarray:
    """The mean over wide x wide pixels of the same piece that look the same way: the 16 patterns of rays in them become one measurement of 16 times as many.
    The pixels at both ends count half, so that the middle stays where it is and each pattern still counts the same."""
    if wide < 2:
        return a
    isle, N = np.asarray(m["island_id"]), np.asarray(m["normal_ws"], np.float32)[..., :3]
    h, w = isle.shape
    total, weight = np.zeros_like(a), np.zeros((h, w), np.float32)
    half = wide // 2
    r = range(-half, half + 1)
    for dy in r:
        for dx in r:
            y, x = slice(max(dy, 0), h + min(dy, 0)), slice(max(dx, 0), w + min(dx, 0))
            to = (slice(max(-dy, 0), h + min(-dy, 0)), slice(max(-dx, 0), w + min(-dx, 0)))
            same = (isle[y, x] == isle[to]) & (isle[to] > 0) & (np.einsum("...i,...i", N[y, x], N[to]) > 0.9)
            share = np.float32((0.5 if abs(dy) == half else 1) * (0.5 if abs(dx) == half else 1))
            total[to] += np.where(same, share * a[y, x], 0)
            weight[to] += share * same
    return np.where(weight > 0, total / np.maximum(weight, 1), a).astype(np.float32)


def _around(isle: np.ndarray, f: int, yy: np.ndarray, xx: np.ndarray) -> tuple[list, np.ndarray]:
    """For a map measured at every f-th pixel: which four of its values lie round the pixels (yy, xx) and belong to the same piece, as [(numbers, weights), ...]. Second: where there is none."""
    old, mine = isle[f // 2::f, f // 2::f], isle[yy, xx]
    n, flat = old.shape[1], old.ravel()
    x = (np.arange(isle.shape[0], dtype=np.float32) - f // 2) / f
    a = np.floor(x).astype(np.int32)
    t = (x - a).astype(np.float32)
    out, total = [], np.zeros(len(yy), np.float32)
    for dy in (0, 1):
        j, wy = (np.clip(a + dy, 0, n - 1) * n)[yy], np.abs(1 - dy - t)[yy]
        for dx in (0, 1):
            i = j + np.clip(a + dx, 0, n - 1)[xx]
            w = (wy * np.abs(1 - dx - t)[xx] + np.float32(1e-4)) * (flat[i] == mine)
            total += w
            out.append((i, w))
    for _, w in out:
        w /= np.maximum(total, 1e-9)
    return out, total < 0.2


def _between(small: np.ndarray, around: list) -> np.ndarray:
    """The map at those pixels."""
    if small.ndim == 3:
        return np.stack([_between(small[..., c], around) for c in range(small.shape[2])], 1)
    flat = small.ravel()
    return sum(w * flat[i] for i, w in around)


def _side(s, P: np.ndarray, F: np.ndarray, faces: np.ndarray, reach: float, rays: int) -> np.ndarray:
    """For places P whose triangles look to F: (n, 8) the way along the cut, the way through the plate, how far along that its one face lies, and 1 where P is on the cut side of a plate.
    From a little below the place one looks to both sides, all round: a plate has two faces there that look apart, close together one way and far apart the other."""
    x = np.where(np.abs(F[:, :1]) < 0.7, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
    x = np.cross(F, x)
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    y, start = np.cross(F, x), P - F * DEEP
    n = len(P)
    best, wide, one, two = np.full(n, np.inf), np.zeros(n), np.zeros(n, np.int64), np.zeros(n, np.int64)
    out_, far = s.hits(start, F, DEEP * 1.5)[0], 3 * reach
    for j in range(rays):
        a = math.pi * (j + 0.5) / rays
        d = x * math.cos(a) + y * math.sin(a)
        (t, i, _), (u, k, _) = s.hits(start, d, far), s.hits(start, -d, far)
        t, u = np.where(t < 0, far, t), np.where(u < 0, far, u)
        near = (t + u < best) & (i >= 0) & (k >= 0)
        best, one, two = np.where(near, t + u, best), np.where(near, i, one), np.where(near, k, two)
        wide = np.maximum(wide, t + u)
    A, B = faces[one], faces[two]
    M = A * np.where(A @ np.array([0.61, 0.55, 0.57]) < 0, -1, 1)[:, None]
    deep = np.abs(np.einsum("ij,ij->i", M, s.corner(one) - s.corner(two)))
    flat = np.abs(np.einsum("ij,ij->i", M, F))
    is_ = (out_ > 0) & np.isfinite(best) & (np.einsum("ij,ij->i", A, B) < -0.95) & (deep < reach) & (wide > 2.5 * deep) & (flat < 0.35)
    low = np.minimum(np.einsum("ij,ij->i", M, s.corner(one)), np.einsum("ij,ij->i", M, s.corner(two)))
    L = np.cross(F, M)
    L /= np.maximum(np.linalg.norm(L, axis=1, keepdims=True), 1e-9)
    return np.where(is_[:, None], np.c_[L, M, low, np.ones(n)], 0).astype(np.float32)


def measure(m: dict, faces: np.ndarray, whole: list, keys, density: float, device=None) -> dict[str, np.ndarray]:
    """The measurements named in keys (key()) for the raster maps m of a mesh (patina.mesh.raster).

    faces: (t, 3), which way each triangle looks. whole: [(P, T), ...], everything that stands round it. density: pixels per metre.
    Curvature is measured at each pixel as long as its radius is only a few of them. What changes slowly is measured at every second or fourth pixel of a large picture."""
    from patina.mesh.rays import places

    size = len(m["coverage"])
    isle, tri = np.asarray(m["island_id"]), np.asarray(m["triangle_id"]).astype(np.int64)
    P, N, faces = np.asarray(m["position"]), np.asarray(m["normal_ws"]), np.asarray(faces, np.float32)

    def stand(yy, xx, pattern):                          # the rays' own form of these pixels
        n = N[yy, xx, :3]
        f = faces[tri[yy, xx] - 1]
        f = np.where(np.einsum("ij,ij->i", f, n)[:, None] > 0, f, n)                             # a triangle without an area looks the way its corners do
        return places(P[yy, xx, :3], n, f, pattern)

    yy, xx = np.nonzero(tri)
    ready: dict[int, tuple] = {}
    near: dict[int, tuple] = {}
    out: dict[str, np.ndarray] = {}
    for k in keys:
        if k == "box":
            out[k] = box(whole)
            continue
        what, reach = k.split("@")
        reach, s, rays = float(reach), _scene(whole, device), RAYS[what]
        if what == "side":
            out[k] = _cut(m, tri, isle, P, faces, whole, s, reach, rays)
            continue
        f = 1 if what == "bend" else max(1, size // COARSE)
        while what == "bend" and reach * density / (2 * f) >= ACROSS and size // (2 * f) >= 64:
            f *= 2
        if f not in ready:
            sy, sx = np.nonzero(tri[f // 2::f, f // 2::f])
            ready[f] = sy, sx, stand(sy * f + f // 2, sx * f + f // 2, (sy & 3) * 4 + (sx & 3))
        sy, sx, at = ready[f]
        small = {n: np.asarray(m[n])[f // 2::f, f // 2::f] for n in ("island_id", "normal_ws")}
        spans = reach * density / f                      # pixels of what is measured
        wide = 4 if what != "bend" else 1 if spans < 3 else 2 if spans < 6 else 4
        if what == "bend":
            reach = max(reach, 1.5 / density)            # finer than its pixels it would be a dotted line
            rays = rays if wide == 4 else 64
            if wide == 1:
                at = at.copy()
                at["k"] = 0
        ask = (lambda x, n: s.runs(x, reach, n, HOVER)) if what == "runs" else (lambda x, n: getattr(s, what)(x, reach, n))  # noqa: B023 - used in this round only
        a = np.full((*small["island_id"].shape, *([4] if what == "runs" else [])), 1.0 if what == "open" else 0.0, np.float32)
        a[sy, sx] = ask(at, rays)
        if what == "runs":
            r, a[..., 0] = a[..., 0].copy(), _smooth(a[..., 0], small, wide)
            for c in (1, 2, 3):                          # where it starts, too: each pattern begins a little beside the others, and noise that is asked there would come out as dots
                a[..., c] = np.where(a[..., 0] > 0, _smooth(r * a[..., c], small, wide) / np.maximum(a[..., 0], 1e-6), a[..., c])
        else:
            a = _smooth(a, small, wide)
        if f > 1:
            if f not in near:
                near[f] = _around(isle, f, yy, xx)
            around, none = near[f]
            v = _between(a, around)
            if none.any():
                v[none] = ask(stand(yy[none], xx[none], 0), rays)
            a = np.full((size, size, *a.shape[2:]), 1.0 if what == "open" else 0.0, np.float32)
            a[yy, xx] = v
        out[k] = np.clip(-a / EDGE, -1, 1) if what == "bend" else a
    return out


def _cut(m: dict, tri, isle, P, faces, whole: list, s, reach: float, rays: int) -> np.ndarray:
    """cut_side for every pixel: which plate it is comes from every eighth of them at most, how far along it from the pixel itself."""
    size, all_ = len(tri), np.concatenate([facing(p, t) for p, t in whole if len(t)])
    f = max(1, size // (COARSE // 2))
    sy, sx = np.nonzero(tri[f // 2::f, f // 2::f])
    a = np.zeros((*tri[f // 2::f, f // 2::f].shape, 8), np.float32)
    ask = lambda y, x: _side(s, P[y, x, :3].astype(np.float64), faces[tri[y, x] - 1], all_, reach, rays)  # noqa: E731
    a[sy, sx] = ask(sy * f + f // 2, sx * f + f // 2)
    yy, xx = np.nonzero(tri)
    out = np.zeros((size, size, 3), np.float32)
    for lot in np.array_split(np.arange(len(yy)), max(1, len(yy) // 1_000_000)):
        y, x = yy[lot], xx[lot]
        around, none = _around(isle, f, y, x)
        v = _between(a, around)
        if none.any():
            v[none] = ask(y[none], x[none])
        w, p = np.maximum(v[:, 7:], 1e-6), P[y, x, :3] - s.mid
        out[y, x] = np.stack([np.einsum("ij,ij->i", v[:, :3], p) / w[:, 0], np.einsum("ij,ij->i", v[:, 3:6], P[y, x, :3]) / w[:, 0] - v[:, 6] / w[:, 0], v[:, 7]], 1) * (v[:, 7:] > 0.02)
    return out


def _pack(k: str, a: np.ndarray) -> np.ndarray:
    what = k.split("@")[0]
    if what in ("box", "runs", "side"):
        return a.astype(np.float32)
    top = float(k.split("@")[1]) if what == "thick" else 1.0
    a = 0.5 + 0.5 * a if what == "bend" else a / top
    return np.round(np.clip(a, 0, 1) * FLAT).astype(np.uint16)


def _unpack(k: str, a: np.ndarray) -> np.ndarray:
    what = k.split("@")[0]
    if what in ("box", "runs", "side"):
        return a
    a = a.astype(np.float32) / FLAT
    return 2 * a - 1 if what == "bend" else a * float(k.split("@")[1]) if what == "thick" else a


_code: list[str] = []


def code() -> str:
    """Changes when the way of measuring does."""
    if not _code:
        h = hashlib.sha256()
        for f in ("maps.py", "rays.py", "rays.wgsl"):
            h.update(Path(__file__).with_name(f).read_bytes())
        _code.append(h.hexdigest()[:10])
    return _code[0]


def folder() -> Path:
    from patina.model import build as B

    return B._folder().with_name("maps")


def kept(shape: str, m: dict, faces, whole: list, keys, density: float, device=None, use_cache: bool = True) -> dict[str, np.ndarray]:
    """measure(), remembered on disk. shape: a name that says which mesh this is, and how it is laid out."""
    from patina.model import build as B

    out, new = {}, []
    size = len(m["coverage"])
    file = lambda k: folder() / f"{shape}-{size}-{k.replace('@', '-')}-{code()}.npz"  # noqa: E731
    for k in keys:
        try:
            if not use_cache or k == "box":
                raise OSError
            with np.load(file(k), allow_pickle=False) as z:
                out[k] = _unpack(k, z["a"])
            file(k).touch()
        except Exception:  # noqa: BLE001 - not there, or damaged: measured again
            new.append(k)
    if new:
        for k, a in measure(m, faces, whole, new, density, device).items():
            a = _pack(k, a)
            if use_cache and k != "box":
                B._store(file(k), {"a": a})
            out[k] = _unpack(k, a)
    return out


def facing(P, T) -> np.ndarray:
    """Which way each triangle looks."""
    P, T = np.asarray(P, np.float64), np.asarray(T, np.int64)
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    return (n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)).astype(np.float32)


def of_state(state, keys) -> dict[str, np.ndarray]:
    """The measurements of an .asset (patina.mesh.pipeline.AssetState): made when they are asked for, then kept with it."""
    have = state.maps.maps if hasattr(state.maps, "maps") else state.maps
    need = [k for k in keys if k not in have]
    if need:
        mesh = state.mesh
        h = hashlib.sha256()
        for a in (mesh.position, mesh.normal, mesh.triangles, mesh.uv):
            h.update(np.ascontiguousarray(a).tobytes())
        have |= kept(h.hexdigest()[:32], have, facing(mesh.position, mesh.triangles), [(mesh.position, mesh.triangles)], need, float(state.layout.density_at(state.size)))
    return have


# ------------------------------------------------------------------ how far wear reaches


def edge_level(s: float) -> float:
    """Convexity at s radii from a sharp right-angled edge, as a share of that on the edge itself: the part of the ball round the place that lies beyond the edge."""
    s = min(max(s, 0.0), 1.0)
    return (1 - s) ** 2 * (2 + s) / 2


def hollow_level(s: float) -> float:
    """The same for a place s reaches away from the foot of a high wall: how much ambient_occlusion() loses there, as a share of the loss at the foot itself (one half)."""
    s = min(max(s, 1e-6), 1.0)
    c = math.sqrt(1 - s * s)
    return max(0.0, 4 / math.pi * (math.pi / 4 - (s * c + math.asin(s)) / 2 - s * (math.log((1 + c) / s) - c)))


__all__ = ["MEASURED", "SAME", "SIZES", "TYPES", "asked", "box", "edge_level", "facing", "hollow_level", "kept", "key", "keys_of", "measure", "of_state", "value"]
