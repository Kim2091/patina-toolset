"""What happens to a brittle skin on a shape, in the order in which it happens: a front creeps below it, it cracks into pieces, pieces without hold fall off, the rest curls up.

Everything is worked out at points on the surface, in space, so no crack knows of a texture seam. What happens is decided once, on a fixed set of points (``Film(...)``);
a picture of any size only asks what became of its own points (``film.at(...)``), so a preview and the export show the same damage. Lengths in metres.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from patina.core.lots import lots, WORKERS

SAMPLE = 120_000                                         # points on which it is decided

LOT = 100_000                                            # points looked at in one go


@lru_cache(64)
def _lattice(seed: int, octave: int):
    turn = np.linalg.qr(np.random.default_rng([seed, octave, 1]).standard_normal((3, 3)))[0]       # else its lattice shows on level faces
    return np.random.default_rng([seed, octave]).standard_normal((32, 32, 32)).astype(np.float32), turn


def noise(P: np.ndarray, size: float, octaves: int = 3, gain: float = 0.5, seed: int = 0) -> np.ndarray:
    """A smooth random field in space with features of about size metres: mean 0, deviation about 1."""
    from scipy.ndimage import map_coordinates

    out, a, total = np.zeros(len(P), np.float32), 1.0, 0.0
    for o in range(octaves):
        lattice, turn = _lattice(seed, o)
        out += a * map_coordinates(lattice, (P @ turn).T * (2**o / size) + 7.3 * o, order=1, mode="grid-wrap")
        total += a * a
        a *= gain
    return out / np.sqrt(0.30 * total)


class Cuts:
    """How a skin is split again and again by curved cuts; each ends at an older one, as real cracks do. P, N: points and their normals, size: how wide pieces are at each of them, about.
    long: more than 1 for a skin on wood. P is then squeezed so many times along the grain (z), and a cut runs along the grain or straight across it.
    apart: how far the two sides of a sheet are kept apart, in pieces. A thick coat needs less: it goes round a corner in one piece."""

    def __init__(self, P: np.ndarray, N: np.ndarray, size: np.ndarray, *, bend: float = 1.0, seed: int = 0, most: int = 4000, long: float = 1.0, apart: float = 0.5):
        self.apart = apart
        rng = np.random.default_rng(seed)
        self.typical, self.bend, self.seed, self.cuts = float(np.median(size)), bend, seed, []
        Q, curve = self._bent(P, N)
        each = spread_area(P) / max(len(P), 1)                                                     # the surface that one of them stands for
        self.number, self.count, todo = np.zeros(len(P), np.int32), 1, [np.arange(len(P))]
        while todo and self.count < most:
            few = todo.pop()
            if len(few) < 12:
                continue
            want, area = float(np.mean(size[few])), len(few) * each
            if area < want * want * rng.uniform(0.6, 1.9):
                continue
            X = Q[few]
            mid = X.mean(0)
            v = np.linalg.eigh(np.cov((X - mid).T))[1]
            a = rng.normal(0, 0.55)
            n = v[:, 2] * np.cos(a) + v[:, 1] * np.sin(a)                                          # a crack runs the short way, more or less
            across = long > 1 and abs(v[2, 2]) > 0.75
            if long > 1:
                n = np.array([0, 0, 1.0]) if across else v[:, 2] * [1, 1, 0] / np.linalg.norm(v[:2, 2])
            c = 0.72 * mid + 0.28 * X[rng.integers(len(X))]
            bow = min(1.0, np.sqrt(area) / (1.6 * self.typical)) * rng.uniform(0.6, 1.4) * rng.choice([-1, 1]) / (long if across else 1)
            side = (X - c) @ n + bow * curve[few] > 0
            if side.all() or not side.any():
                continue
            self.cuts.append((int(self.number[few[0]]), n, float(c @ n), bow, long if across else 1.0))     # it splits this piece; what lies beyond it is piece number `count`
            self.number[few[side]] = self.count
            self.count += 1
            todo += [few[~side], few[side]]

    def _bent(self, P, N):
        t, b, s = self.typical, self.bend, self.seed
        curve = t * b * (0.26 * noise(P, t * 1.5, 2, 0.45, s + 11) + 0.03 * noise(P, t * 0.45, 2, 0.5, s + 12)) + min(t * 0.010, 1e-4) * noise(P, t * 0.12, 3, 0.6, s + 13)
        return P + N * t * self.apart, curve                                                              # moved outward: two sides of a sheet are no neighbours

    def at(self, P: np.ndarray, N: np.ndarray):
        """(number of the piece, metres to the nearest crack) at any points."""
        Q, curve = self._bent(P, N)
        number, near, of = np.zeros(len(P), np.int32), np.full(len(P), np.inf), {0: np.arange(len(P))}
        for i, (old, n, c, bow, squeezed) in enumerate(self.cuts, 1):
            on = of.pop(old)
            d = Q[on] @ n - c + bow * curve[on]
            near[on] = np.minimum(near[on], np.abs(d) * squeezed)
            side = d > 0
            of[old], of[i] = on[~side], on[side]
            number[of[i]] = i
        return number, near


def spread_area(X: np.ndarray) -> float:
    """About how large the surface is on which these points lie evenly."""
    from scipy.spatial import cKDTree

    k = 8
    d = cKDTree(X).query(X[:: max(1, len(X) // 4000)], k=k + 1)[0][:, -1]
    return float(np.mean(np.pi * d**2) / k * len(X))


def of_each(number: np.ndarray, x: np.ndarray, m: int) -> np.ndarray:
    """The mean of x in each of m pieces."""
    return np.bincount(number, x, m) / np.maximum(np.bincount(number, minlength=m), 1)


def step(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


class Film:
    """A film of paint on steel that rusts. P, N: points all over the shape and their normals; convex, concave: metres from them to the nearest outer edge and inner corner.
    chip: how wide a typical loss is. points: rust that starts on open faces, per 100 cm2. long: more than 1 for paint on wood, whose pieces are so many times longer than wide;
    P and N are then places in the log (patina.mesh.timber), rust is how far it has weathered, and it also starts at the ends of the boards and in patches.
    flake: pieces so many times as wide. curl: they stand up so many times as high. 
    thick: a coat of plaster and not a film: it goes round a corner in one piece, and only whole pieces of it fall off, no crumbs and no top coat alone."""

    def __init__(self, P: np.ndarray, N: np.ndarray, convex: np.ndarray, concave: np.ndarray, *, rust: float = 0.5, chip: float = 0.004, points: float = 25.0, seed: int = 0, long: float = 1.0,
                 flake: float = 1.0, curl: float = 1.0, thick: bool = False):
        from scipy.spatial import cKDTree

        rng = np.random.default_rng([seed, 5])
        some = rng.permutation(len(P))[:SAMPLE]
        P, N = P[some], N[some]
        self.rust, self.chip, self.seed, self.spots, self.cuts, self.long, self.thick, self.squeeze = rust, chip, seed, None, None, long, thick, np.array([1, 1, 1 / long])
        if rust <= 0 or not len(P):
            return
        k = min(int(rng.poisson(points * rust * spread_area(P) / 0.01 / long)), 20_000)
        P = P * self.squeeze
        if k:
            r = np.minimum(chip * rng.pareto(1.5, k) * 0.28 + chip * 0.10, chip * 3.4) * (0.4 + 1.2 * rust)
            self.spots = cKDTree(P[rng.choice(len(P), k)]), r
        front, _ = self._front(P, N, convex[some], concave[some])
        self.far = 5 * chip * max(1.0, flake)                                                      # no piece that comes off reaches further
        size = flake * chip * (3.4 - 2.2 * step(front, -1.8 * chip, 0.5 * chip))
        self.cuts = Cuts(P, N, size, seed=seed + 20, apart=0.06 if thick else 0.5) if long == 1 else Cuts(P, N, 0.7 * size, seed=seed + 20, bend=0.6, most=12_000, long=long)
        number, m = self.cuts.number, self.cuts.count
        hold = of_each(number, (front > 0.25 * chip).astype(float), m)                             # the share of a piece that has no hold
        self.gone = hold > (rng.uniform(0.38, 0.95, m) if long == 1 else rng.uniform(0.45, 1.35, m))        # on wood single strips stay on where all round them has gone
        self.primer = ~self.gone & (hold > 0.04) & (hold < 0.5) & (rng.random(m) < 0.18) & (not thick)
        self.curl, self.lean = curl * rng.gamma(1.6, 0.32, m), curl * rng.normal(0, 1, (m, 3))                    # it stands up along its cracks, each by another amount, and more on one side
        self.mid = np.stack([of_each(number, P[:, i], m) for i in range(3)], 1)

    def _front(self, P, N, convex, concave):
        """Metres behind the rust's front (below 0: sound), and the same for the small spots alone."""
        chip, seed = self.chip, self.seed
        wob = 0.55 * noise(P, chip * 2.2, 4, 0.55, seed + 1) + 0.25 * noise(P, chip * 0.6, 3, 0.5, seed + 2)
        where = noise(P, chip * 9, 3, 0.55, seed + 3)                                              # only some stretches of an edge or a joint are worn
        reach = chip * 3.2 * self.rust * np.exp(0.75 * where) * (1 + 0.16 * wob)
        front = np.maximum(reach * step(where, -0.9, 0.5) - convex, reach * 1.25 * step(where + 0.35, -0.9, 0.5) - concave)
        if self.long > 1:
            front = np.maximum(front, chip * (0.9 * noise(P, chip * 13, 4, 0.6, seed + 14) + 2.6 * self.rust - 1.75 + 2.5 * step(np.abs(N[:, 2]), 0.5, 0.9)) + 0.25 * chip * wob)
        small = np.full(len(P), -1.0)
        if self.spots is not None:
            tree, r = self.spots
            dist, who = tree.query(P, k=min(6, len(r)))
            dist, who = dist.reshape(len(P), -1), who.reshape(len(P), -1)
            front = np.maximum(front, (r[who] - dist * (1 + 0.16 * wob)[:, None]).max(1))
            small = (np.where(r[who] < chip, r[who], -1) - dist * (1 + 0.22 * wob)[:, None]).max(1)
        return front, small

    def _some(self, P, N, convex, concave):
        """What needs no neighbours, for one lot of points."""
        chip, seed = self.chip, self.seed
        P = P * self.squeeze
        front, small = self._front(P, N, convex, concave)
        out = {"front": front, "crack": np.full(len(P), chip), **{k: np.zeros(len(P)) for k in ("open", "bare", "primer", "lift")}}
        near = np.flatnonzero(front > -self.far)
        if not len(near):
            return out
        P, front, small = P[near], front[near], small[near]
        number, crack = self.cuts.at(P, N[near])
        frayed = small + chip * (0.048 * noise(P, chip * 0.75, 2, 0.5, seed + 4) + 0.03 * noise(P, chip * 0.22, 2, 0.5, seed + 5)) > 0.10 * chip
        bare = self.gone[number] | (frayed & (not self.thick))
        prim = self.primer[number] & (noise(P, chip * 1.1, 4, 0.6, seed + 8) > 0.35) & ~bare       # the top coat alone comes off in small bits
        loose = step(front + 0.2 * chip * noise(P, chip * 1.5, 2, 0.5, seed + 6), -0.65 * chip, 0.45 * chip)
        tilt = np.clip(((P - self.mid[number]) * self.lean[number]).sum(1) * 0.05, -0.03 * chip, 0.10 * chip)
        lift = loose * (self.curl[number] * np.exp(-(crack + 0.25 * chip * (1 - loose)) / (0.37 * chip)) * 0.42 * chip + np.maximum(tilt, 0))
        gape = np.clip(loose * 1.25 - 0.05 + 0.25 * noise(P, chip * 0.9, 3, 0.5, seed + 7), 0, 1) * (loose > 0.02)
        for k, v in (("crack", np.minimum(crack, chip)), ("open", gape), ("bare", bare), ("primer", prim), ("lift", lift)):
            out[k][near] = v
        return out

    def _bites(self, P):
        """How far the edge of the film has crumbled away beside bare metal, metres: a crack breaks clean, but its edge gets small angular bites, here many and there none."""
        chip, seed = self.chip, self.seed
        grain = np.abs(noise(P, chip * 0.70, 5, 0.8, seed + 15))                                   # its creases give the bites their corners
        return chip * (0.26 * step(noise(P, chip * 2.6, 2, 0.5, seed + 16), -0.5, 1.3) * (1.15 - grain) + 0.02 * noise(P, chip * 0.10, 2, 0.6, seed + 17))

    def at(self, P: np.ndarray, N: np.ndarray, convex: np.ndarray, concave: np.ndarray, beside=None) -> dict[str, np.ndarray]:
        """What has become of the film at any points: front (metres behind the rust's front, below 0 = sound), crack (metres), open (how far that crack gapes, 0 to 1),
        bare, primer (0 or 1), lift (metres that it stands off), rim (metres to where the film is gone; below 0 on bare metal: how far it is
        from there to what is left). crack and rim: at most chip. beside: the same four of places round these, which rim looks at too."""
        from scipy.spatial import cKDTree

        chip, n = self.chip, len(P)
        if beside is not None and self.cuts is not None:
            return {k: v[:n] for k, v in self.at(*(np.concatenate([a, b]) for a, b in zip((P, N, convex, concave), beside))).items()}
        if self.cuts is None:
            return {k: np.full(n, v, np.float32) for k, v in (("front", -1), ("crack", chip), ("open", 0), ("bare", 0), ("primer", 0), ("lift", 0), ("rim", chip))}
        out = {k: np.empty(n, np.float32) for k in ("front", "crack", "open", "bare", "primer", "lift")}

        def one(q):
            for k, v in self._some(P[q], N[q], convex[q], concave[q]).items():
                out[k][q] = v

        lots(one, n, LOT)
        rim, bare = np.full(n, chip, np.float32), out["bare"] > 0

        def ask(lost, on):
            return np.minimum(cKDTree(P[lost]).query(P[on], distance_upper_bound=chip, workers=WORKERS)[0], chip)

        # the top coat tears off the primer in a ragged strip beside the bare metal, here wide and there not at all
        on = np.flatnonzero(~bare & (out["front"] > -1.5 * chip))
        if bare.any() and len(on) and not self.thick:
            tree = cKDTree(P[bare])

            def tear(q):
                i = on[q]
                X = P[i]
                strip = chip * (0.30 * noise(X, chip * 3.5, 2, 0.5, self.seed + 9) + 0.13 * noise(X, chip * 0.5, 4, 0.65, self.seed + 10) - 0.05)
                bite = np.zeros(len(i)) if self.long > 1 else self._bites(X)
                some = np.maximum(strip, bite) > 0
                i, strip, bite = i[some], strip[some], bite[some]
                d = tree.query(P[i], distance_upper_bound=chip)[0]
                out["primer"][i[(d < strip) & (d >= bite)]] = 1
                out["bare"][i[d < bite]] = 1
                out["primer"][i[d < bite]] = 0

            lots(tear, len(on), LOT)
            bare = out["bare"] > 0
        lost = bare | (out["primer"] > 0)
        out["lift"][lost] = 0
        on = np.flatnonzero(~lost & (out["front"] > -1.5 * chip))                                  # further out nothing is loose
        if lost.any() and len(on):
            rim[on] = ask(lost, on)
        on = np.flatnonzero(bare)
        if len(on) and not bare.all():
            rim[on] = -ask(~bare & (out["front"] > -self.far), on)
        return {**out, "rim": rim}


__all__ = ["Cuts", "Film", "noise"]
