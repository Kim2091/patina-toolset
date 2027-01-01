"""Snow on a finished shape, made the way it comes about: it falls, slides, settles, and then it melts.

It falls straight down in several goes, so only what is topmost under each spot of the sky gets any: nothing lies under a lid, on an overhang or on a wall. After each fall it
slides off wherever it stands steeper than it can hold; that alone makes the borders round, buries bolts, closes narrow gaps and banks it up against a wall. Then it thaws from outside
in: where the sun falls on it, where it is thin, and beside metal that is bare already, so ragged remains are left."""

from __future__ import annotations

import math

import numpy as np

from patina.shape.net import Net, Part
from patina.shape.lighter import lighter

FINE = 2                         # squares of the height picture along one square of the mesh
FALLS, THAWS = 6, 14             # steps of each
SUN = np.array([0.45, -0.55, 0.70])
DRIFT = 0.1                      # metres a flake drifts sideways for each metre it falls: the edge of the snow below a high cover is soft
LEAST = 0.0012                   # square metres: smaller heaps are blown away


def _from_above(nets: list, lo: np.ndarray, px: float, shape: tuple[int, int], below=None):
    """What one sees from straight above: height, how far it looks up (0 to 1) and the number of the net, for each square; -inf where there is nothing.
    below: only what looks up and lies lower than this, for each square."""
    high, up, who = np.full(shape[0] * shape[1], -np.inf), np.zeros(shape[0] * shape[1], np.float32), np.full(shape[0] * shape[1], -1, np.int32)
    for k, n in enumerate(nets):
        C = n.P[n.T]
        face = np.cross(C[:, 1] - C[:, 0], C[:, 2] - C[:, 0])
        flat = face[:, 2] / np.maximum(np.linalg.norm(face, axis=1), 1e-15)
        C, face, flat = (a[np.abs(face[:, 2]) > 1e-12] for a in (C, face, flat))
        if below is not None:
            C, face, flat = (a[face[:, 2] > 0] for a in (C, face, flat))
        q = (C[:, :, :2] - lo[:2]) / px - 0.5
        a, b = np.ceil(q.min(1)).astype(int), np.floor(q.max(1)).astype(int) + 1
        w, h = np.maximum(b - a, 0).T
        todo = np.flatnonzero(w * h)
        for part in np.array_split(todo, max(1, int((w * h)[todo].sum() // 3_000_000))):
            t = np.repeat(part, (w * h)[part])
            i = np.arange(len(t)) - np.repeat(np.cumsum((w * h)[part]) - (w * h)[part], (w * h)[part])
            x, y = a[t, 0] + i % w[t], a[t, 1] + i // w[t]
            z = C[t, 0, 2] - (((x - q[t, 0, 0]) * face[t, 0] + (y - q[t, 0, 1]) * face[t, 1]) * px) / face[t, 2]
            inside = np.ones(len(t), bool)
            for j in range(3):
                u, v = q[t, j], q[t, (j + 1) % 3]
                inside &= ((v[:, 0] - u[:, 0]) * (y - u[:, 1]) - (v[:, 1] - u[:, 1]) * (x - u[:, 0])) * np.sign(face[t, 2]) >= -1e-9
            at, z, t = (y * shape[1] + x)[inside], z[inside], t[inside]
            if below is not None:
                ok = z < below.ravel()[at]
                at, z, t = at[ok], z[ok], t[ok]
            np.maximum.at(high, at, z)
            top = z >= high[at]
            up[at[top]], who[at[top]] = np.abs(flat[t[top]]), k
    return high.reshape(shape), up.reshape(shape), who.reshape(shape)


def _open(high, low, px: float, rng) -> np.ndarray:
    """How much of the snow reaches each square, 0 to 1. high: what is topmost; low: what lies in the dry below it, -inf where nothing does."""
    from scipy import ndimage as ND

    dry = np.isfinite(low)
    if not dry.any():
        return np.ones_like(high)
    far, (r, c) = ND.distance_transform_edt(~dry, return_indices=True)
    wide = np.clip(DRIFT * (high[r, c] - low[r, c]), px, 0.5)
    beside = np.abs(high - low[r, c]) < 0.3 + far * px                       # the same floor goes on there; not the top of the cover itself
    return np.where(beside, _ramp(far * px / wide + 0.25 * _soft(high.shape, 0.09 / px, rng), 0, 1), 1.0)


def _soft(shape, size: float, rng) -> np.ndarray:
    """Hills and hollows about as large as size squares, mean 0, spread 1."""
    from scipy.ndimage import zoom

    n = [int(s / size) + 4 for s in shape]
    a = zoom(rng.standard_normal(n), [(s + size) / (m - 1) for s, m in zip(shape, n)], order=3)[: shape[0], : shape[1]]
    return (a - a.mean()) / max(a.std(), 1e-9)


def _ramp(x, a: float, b: float):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _fall(floor, most, deep: float, hills, px: float):
    """How thick it lies when it has stopped snowing. most: what each square can hold."""
    snow, hold = np.zeros_like(floor), px * math.tan(math.radians(52))
    for _ in range(FALLS):
        snow += deep / FALLS * hills
        for _ in range(7):
            top, go = floor + snow, np.zeros_like(snow)
            come = np.zeros_like(snow)
            for axis, by in ((0, 1), (0, -1), (1, 1), (1, -1)):
                down = top - np.roll(top, by, axis)                       # how much lower the neighbour stands
                move = np.minimum(np.clip(0.35 * (down - hold), 0, None), 0.25 * snow + 0.5 * np.minimum(snow, 0.02 * deep))
                move = np.minimum(move, snow - go)
                go += move
                come += np.roll(np.where(down < 2.5 * deep, move, 0.3 * move), -by, axis)        # what falls far is scattered
            snow = np.minimum(snow - go + come, most)
    return snow


def _thaw(snow, floor, much: float, hills, px: float):
    """What is left of it. much: metres that melt on a level place in the sun."""
    from scipy import ndimage as ND

    thin = 0.3 * max(float(snow.max()), 1e-6)
    for _ in range(THAWS):
        b, a = np.gradient(ND.gaussian_filter(floor + snow, 2), px)
        long = np.sqrt(1 + a * a + b * b)
        sun = np.clip((-a * SUN[0] - b * SUN[1] + SUN[2]) / long, 0, 1)
        bare = ND.gaussian_filter((snow <= 0).astype(np.float32), 0.012 / px)            # metal that is bare already is warm
        snow = np.maximum(snow - much / THAWS * (0.4 + 0.95 * sun + 2.4 * bare + 0.6 * np.exp(-snow / thin)) * hills, 0)
    return snow


def settle(parts: list[tuple[str, Part]], deep: float = 0.06, melt: float = 0.3, steep: float = 50.0, wind: float = 0.3, fine: float | None = None, seed: int = 0, warm: tuple = ()) -> dict[str, Part]:
    """The snow on named parts, {name of the part it lies on: snow}. See Model.snow."""
    from scipy import ndimage as ND

    step = fine or max(0.2 * deep, 0.004)
    px = step / FINE
    nets, owner = [n for _, p in parts for n in p.nets if len(n.T)], [name for name, p in parts for n in p.nets if len(n.T)]
    if not nets:
        return {}
    lo, hi = np.min([n.P.min(0) for n in nets], 0) - 6 * step, np.max([n.P.max(0) for n in nets], 0) + 6 * step
    shape = tuple(int(math.ceil((hi[i] - lo[i]) / px)) for i in (1, 0))
    high, up, who = _from_above(nets, lo, px, shape)
    hit = np.isfinite(high)
    floor = np.where(hit, high, lo[2] - 1.0)
    shut = 2 * int(0.2 * deep / px) + 1                              # the first flakes wedge in gaps up to this wide
    floor = ND.grey_closing(floor, (shut, shut)) if shut > 1 else floor
    size = 0.35 * deep / px
    look = ND.gaussian_filter(np.where(hit, up, 0.0), size) / np.maximum(ND.gaussian_filter(hit.astype(float), size), 1e-6)
    holds = _ramp(look, math.cos(math.radians(steep)), math.cos(math.radians(0.5 * steep)))        # on bare metal it slides sooner than on itself
    rng = np.random.default_rng(seed)
    drifts = np.clip(1 + wind * (0.5 * _soft(shape, 0.45 / px, rng) + 0.25 * _soft(shape, 0.13 / px, rng)), 0.15, 2)
    dry = _from_above(nets, lo, px, shape, high - 0.5)[0]                         # half a metre below a cover and more
    drifts = drifts * _open(high, dry, px, np.random.default_rng(seed + 1))
    clumps = np.clip(1 + 0.42 * _soft(shape, 0.22 / px, rng) + 0.18 * _soft(shape, 0.07 / px, rng) + 0.05 * _soft(shape, 0.025 / px, rng), 0.1, 2.2)
    hot = np.array([any(o == w or o.startswith(w + "_") for w in warm) for o in owner] + [False])[who]           # the last one: nothing there
    cold = 1 - np.clip(2.5 * ND.gaussian_filter(hot.astype(float), 0.08 / px), 0, 1) if hot.any() else 1.0            # and it is warm round about it
    snow = _fall(floor, np.where((floor > lo[2] - 0.5) & ~hot, 1.6 * deep * holds * cold, 0), deep, drifts, px)
    if melt > 0:
        snow = _thaw(snow, floor, melt * deep, clumps, px)
    least = 0.05 * deep
    breaks = floor - ND.grey_erosion(floor, (3, 3)) > 1.2 * deep       # where it goes down further than that, the two sides are not one layer
    some, _ = ND.label(ND.binary_opening((snow > least) & ~breaks))
    out: dict[str, list] = {}
    for i, box in enumerate(ND.find_objects(some), 1):
        box = tuple(slice(max(s.start - 2 * FINE, 0), s.stop + 2 * FINE) for s in box)
        on = some[box] == i
        if on.sum() * px * px < LEAST:
            continue
        z, (r, c) = floor[box], ND.distance_transform_edt(~on, return_indices=True)[1]
        thick = np.where(on, snow[box], 0)
        thick = ND.gaussian_filter(thick, 0.8) + (ND.gaussian_filter(thick, 0.5 * size) / np.maximum(ND.gaussian_filter(on.astype(float), 0.5 * size), 1e-6) - thick) * np.clip(thick / (0.5 * deep), 0, 1) * 0.8         # it has settled: soft in the middle, crumbly at its end
        weight = np.maximum(ND.gaussian_filter(on.astype(float), size), 1e-6)
        body = ND.gaussian_filter(np.where(on, z, 0), size) / weight                                # small things below it only show as soft humps
        cover = np.clip(snow[box] / (0.6 * deep), 0, 1)
        top = np.maximum(z + (body - z) * cover + thick, z + 0.3 * thick)
        net = _mesh(top[r, c][::FINE, ::FINE], z[r, c], thick - least, step, lo + [px * (box[1].start + 0.5), px * (box[0].start + 0.5), 0])
        if net is not None:
            under = who[box][on & (who[box] >= 0)]
            out.setdefault(owner[int(np.bincount(under).argmax())] if len(under) else owner[0], []).append(net)
    return {k: lighter(Part(v), tol=0.02 * deep, turn=12) for k, v in out.items()}


def _mesh(top, floor, rim, step: float, at) -> Net | None:
    """The layer as triangles: whole squares inside, cut along the line where it ends; there it comes down to what it lies on."""
    edge = rim[::FINE, ::FINE]
    h, w = edge.shape
    edge = np.where(np.abs(edge) < 1e-6, 1e-6, edge)
    i = np.arange(h * w).reshape(h, w)
    a, b, c, d = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    T = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    e, P2 = edge.ravel(), np.stack([np.tile(np.arange(w), h), np.repeat(np.arange(h), w)], 1).astype(float)
    inside = e[T] > 0
    k = inside.sum(1)
    tris, cut = [T[k == 3]], {}

    def cross(u, v):                                                   # where the line crosses the side from u (inside) to v
        for x, y in zip(u.tolist(), v.tolist()):
            cut.setdefault((x, y), h * w + len(cut))
        return np.array([cut[x, y] for x, y in zip(u.tolist(), v.tolist())], int)
    one = T[k == 1]
    if len(one):
        f = inside[k == 1].argmax(1)
        u, v, x = (one[np.arange(len(one)), (f + j) % 3] for j in range(3))
        tris.append(np.stack([u, cross(u, v), cross(u, x)], 1))
    two = T[k == 2]
    if len(two):
        f = (~inside[k == 2]).argmax(1)
        x, u, v = (two[np.arange(len(two)), (f + j) % 3] for j in range(3))
        p, q = cross(u, x), cross(v, x)
        tris += [np.stack([u, v, q], 1), np.stack([u, q, p], 1)]
    F = np.concatenate(tris)
    if not len(F):
        return None
    Z = top.ravel()
    if cut:
        u, v = np.array(list(cut)).T
        t = e[u] / (e[u] - e[v])
        Q = P2[u] + (P2[v] - P2[u]) * t[:, None]
        r, c = (np.clip(np.rint(Q[:, j] * FINE).astype(int), 0, m - 1) for j, m in ((1, floor.shape[0]), (0, floor.shape[1])))
        P2, Z = np.concatenate([P2, Q]), np.concatenate([Z, floor[r, c] - 0.0015])
    used, F = np.unique(F, return_inverse=True)
    F = F.reshape(-1, 3)
    P = np.concatenate([P2[used] * step, Z[used, None]], 1) + [at[0], at[1], 0]
    f = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for j in range(3):
        np.add.at(N, F[:, j], f)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-15)
    return Net(P, N, F, None, "snow")
