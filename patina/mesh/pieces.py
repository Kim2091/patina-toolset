"""What happens to a brittle skin on a shape, in the order in which it happens: a front creeps below it, it cracks into pieces, pieces without hold fall off, the rest curls up.

Everything is worked out at points on the surface, in space, so no crack knows of a texture seam. Lengths in metres.
"""

from __future__ import annotations

import numpy as np

SAMPLE = 120_000                                         # points on which the cuts are found; all others only look on which side they lie


def noise(P: np.ndarray, size: float, octaves: int = 3, gain: float = 0.5, seed: int = 0) -> np.ndarray:
    """A smooth random field in space with features of about size metres: mean 0, deviation about 1."""
    from scipy.ndimage import map_coordinates

    out, a, total = np.zeros(len(P), np.float32), 1.0, 0.0
    for o in range(octaves):
        lattice = np.random.default_rng([seed, o]).standard_normal((32, 32, 32)).astype(np.float32)
        turn = np.linalg.qr(np.random.default_rng([seed, o, 1]).standard_normal((3, 3)))[0]        # else its lattice shows on level faces
        out += a * map_coordinates(lattice, (P @ turn).T * (2**o / size) + 7.3 * o, order=1, mode="grid-wrap")
        total += a * a
        a *= gain
    return out / np.sqrt(0.30 * total)


def pieces(P: np.ndarray, N: np.ndarray, size: np.ndarray, *, bend: float = 1.0, jag: float = 1.0, seed: int = 0, most: int = 4000):
    """Splits a skin again and again by curved cuts; each ends at an older one, as real cracks do. size: how wide pieces are at each point, about.
    Gives (number of the piece, metres to the nearest crack, how early that crack came: 0 = first)."""
    rng = np.random.default_rng(seed)
    typical = float(np.median(size))
    Q = P + N * typical * 0.5                                                                      # two sides of a sheet are no neighbours
    curve = typical * (0.10 * bend * noise(P, typical * 1.4, 2, 0.5, seed + 11) + 0.035 * bend * noise(P, typical * 0.45, 2, 0.5, seed + 12))
    curve += np.minimum(typical * 0.010, 1e-4) * jag * noise(P, typical * 0.12, 3, 0.6, seed + 13)
    some = rng.permutation(len(P))[:SAMPLE]
    each = 1.0 / len(some)                                                                         # share of the surface that one of them stands for
    number, near, age = np.zeros(len(P), np.int32), np.full(len(P), np.inf, np.float32), np.zeros(len(P), np.int16)
    area = spread_area(P[some])
    todo, count = [(np.arange(len(P)), some, 0)], 1
    while todo and count < most:
        everyone, few, deep = todo.pop()
        if len(few) < 12:
            continue
        want = float(np.mean(size[few]))
        if len(few) * each * area < want * want * rng.uniform(0.6, 1.9):
            continue
        X = Q[few]
        mid = X.mean(0)
        w, v = np.linalg.eigh(np.cov((X - mid).T))
        long, across = v[:, 2], v[:, 1]
        a = rng.normal(0, 0.38)
        n = long * np.cos(a) + across * np.sin(a)                                                  # a crack runs the short way, more or less
        c = 0.72 * mid + 0.28 * X[rng.integers(len(X))]
        bow = min(1.0, np.sqrt(len(few) * each * area) / (3 * typical)) * rng.choice([-1, 1])
        d = (Q[everyone] - c) @ n + bow * curve[everyone]
        side = d > 0
        if side.all() or not side.any():
            continue
        far = np.abs(d)
        closer = far < near[everyone]
        near[everyone[closer]], age[everyone[closer]] = far[closer], deep
        e = (Q[few] - c) @ n + bow * curve[few] > 0
        number[everyone[side]] = count
        count += 1
        todo += [(everyone[~side], few[~e], deep + 1), (everyone[side], few[e], deep + 1)]
    return number, near, age


def spread_area(X: np.ndarray) -> float:
    """About how large the surface is on which these points lie evenly."""
    from scipy.spatial import cKDTree

    k = 8
    d = cKDTree(X).query(X[:: max(1, len(X) // 4000)], k=k + 1)[0][:, -1]
    return float(np.mean(np.pi * d**2) / k * len(X))


def of_each(number: np.ndarray, x: np.ndarray) -> np.ndarray:
    """The mean of x in every piece."""
    return np.bincount(number, x) / np.maximum(np.bincount(number), 1)


def step(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def film(P: np.ndarray, N: np.ndarray, convex: np.ndarray, concave: np.ndarray, *, rust: float = 0.5, chip: float = 0.004, points: float = 25.0, seed: int = 0) -> dict[str, np.ndarray]:
    """A film of paint on steel that rusts. convex, concave: metres to the nearest outer edge and inner corner. chip: how wide a typical loss is. points: rust that starts on open faces, per 100 cm2.
    Gives front (metres behind the rust's front, below 0 = sound), piece, crack (metres), open (how far that crack gapes, 0 to 1), bare, primer (0 or 1), lift (metres that the film stands off), rim (metres to where the film is gone, at most chip)."""
    from scipy.spatial import cKDTree

    rng = np.random.default_rng([seed, 5])
    wob = 0.55 * noise(P, chip * 2.2, 4, 0.55, seed + 1) + 0.25 * noise(P, chip * 0.6, 3, 0.5, seed + 2)
    where = noise(P, chip * 9, 3, 0.55, seed + 3)                                                  # only some stretches of an edge or a joint are worn
    reach = chip * 3.2 * rust * np.exp(0.75 * where) * (1 + 0.16 * wob)
    front = np.maximum(reach * step(where, -0.9, 0.5) - convex, reach * 1.25 * step(where + 0.35, -0.9, 0.5) - concave)
    few = P[rng.permutation(len(P))[:SAMPLE]]
    k = rng.poisson(points * rust * spread_area(few) / 0.01)
    if k:
        at = few[rng.choice(len(few), k)]
        r = np.minimum(chip * rng.pareto(1.5, k) * 0.28 + chip * 0.10, chip * 3.4) * (0.4 + 1.2 * rust)
        tree = cKDTree(at)
        dist, who = tree.query(P, k=min(6, k))
        dist, who = dist.reshape(len(P), -1), who.reshape(len(P), -1)
        front = np.maximum(front, (r[who] - dist * (1 + 0.16 * wob)[:, None]).max(1))
        small = (np.where(r[who] < chip, r[who], -1) - dist * (1 + 0.22 * wob)[:, None]).max(1)
    else:
        small = np.full(len(P), -1.0)
    sick = step(front, -1.8 * chip, 0.5 * chip)
    number, crack, age = pieces(P, N, chip * (3.4 - 2.2 * sick), seed=seed + 20)
    m = int(number.max()) + 1
    hold = of_each(number, (front > 0.25 * chip).astype(float))
    gone = hold > rng.uniform(0.38, 0.95, m)
    primer = ~gone & (hold > 0.04) & (hold < 0.5) & (rng.random(m) < 0.18)
    frayed = small + chip * (0.40 * 0.12 * noise(P, chip * 0.75, 2, 0.5, seed + 4) + 0.03 * noise(P, chip * 0.22, 2, 0.5, seed + 5)) > 0.10 * chip
    bare, prim = gone[number] | frayed, primer[number] & ~frayed
    loose = step(front + 0.2 * chip * noise(P, chip * 1.5, 2, 0.5, seed + 6), -0.65 * chip, 0.45 * chip)
    # a piece stands up along its cracks, each by another amount, and more on one side
    curl, lean = rng.gamma(1.6, 0.32, m)[number], rng.normal(0, 1, (m, 3))
    mid = np.stack([of_each(number, P[:, i]) for i in range(3)], 1)[number]
    tilt = np.clip(((P - mid) * lean[number]).sum(1) * 0.05, -0.03 * chip, 0.10 * chip)
    lift = loose * (curl * np.exp(-(crack + 0.25 * chip * (1 - loose)) / (0.37 * chip)) * 0.22 * chip + np.maximum(tilt, 0))
    open_ = np.clip(loose * 1.25 - 0.05 + 0.25 * noise(P, chip * 0.9, 3, 0.5, seed + 7), 0, 1) * (loose > 0.02)
    lost, rim = bare | prim, np.full(len(P), chip, np.float32)
    beside = np.flatnonzero(~lost & (loose > 0))                                                   # how far it is to where the film is gone
    if lost.any() and len(beside):
        rim[beside] = np.minimum(cKDTree(P[lost]).query(P[beside], distance_upper_bound=chip)[0], chip)
    f = lambda a: np.asarray(a, np.float32)  # noqa: E731
    return {"front": f(front), "piece": number, "crack": f(crack), "open": f(open_), "bare": f(bare), "primer": f(prim), "lift": f(np.where(lost, 0, lift)), "rim": f(rim)}


__all__ = ["film", "noise", "pieces"]
