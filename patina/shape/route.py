"""Hoses that find their own way: route() tries directions and lengths until a hose stays clear of everything in every pose, without a kink."""
from __future__ import annotations

import itertools
from dataclasses import replace

import numpy as np

from patina.shape.joints import _bow
from patina.shape.motion import at
from patina.shape.net import ShapeError


SLEEVE = 1.55                                            # how much thicker a hose is at its metal ends


class _Skin:
    """Places all over the surface of a rigid link, and how far something is from it: negative inside."""

    def __init__(self, P, N, T, step: float, rng):
        from scipy.spatial import cKDTree

        A, B, C = (P[T[:, i]] for i in range(3))
        n = np.cross(B - A, C - A)
        area = np.linalg.norm(n, axis=1) / 2
        k = rng.poisson(area / step ** 2 * 2)
        i = np.repeat(np.arange(len(T)), k)
        u, v = np.sqrt(rng.random(len(i))), rng.random(len(i))
        Q = (1 - u)[:, None] * A[i] + (u * (1 - v))[:, None] * B[i] + (u * v)[:, None] * C[i]
        self.N = np.concatenate([N, n[i] / (2 * area[i, None] + 1e-30)])
        self.P = np.concatenate([P, Q])
        self.tree, self.lo, self.hi = cKDTree(self.P), self.P.min(0), self.P.max(0)

    def far(self, Q, most: float) -> np.ndarray:
        d = np.full(len(Q), most)
        near = np.flatnonzero(((Q > self.lo - most) & (Q < self.hi + most)).all(1))
        if len(near):
            r, i = self.tree.query(Q[near])
            inside = np.einsum("ij,ij->i", Q[near] - self.P[i], self.N[i]) < -0.2 * r
            d[near] = np.minimum(np.where(inside, -r, r), most)
        return d


def _fine(line, n: int = 5) -> np.ndarray:
    """The same line with n times as many places, so that two hoses do not slip through between them."""
    u = np.linspace(0, len(line) - 1, (len(line) - 1) * n + 1)
    return np.stack([np.interp(u, np.arange(len(line)), c) for c in line.T], 1)


def _apart(lines) -> np.ndarray:
    """The places of a line at every moment, each moment far from the next one in a fourth direction: one search for all of them."""
    return np.concatenate([np.c_[q, np.full(len(q), 1e3 * i)] for i, q in enumerate(lines)])


def route(rig, hoses: dict[str, float], times, gap: float = 0.015, lean: float = 30, tries: int = 240, step: float = 0.02, seed: int = 0) -> dict[str, tuple]:
    """The way of these hoses, {name: outside radius, its sleeves are half as thick again}, in the order given: each keeps clear of the parts, of those before it, and of the hoses that are not named. rig: a Rig with joints=, its hoses already in the
    Joints, whose ends stay where they are. times: the moments to look at, a whole step for example. gap: metres of air that it shall have; lean: degrees that a fitting may lean away from the direction
    it has now; step: how finely the parts are looked at. Gives {name: (direction at a, direction at b, length, the least air, tightest bend in radii of the hose)} and sets them in the Joints: write them into the file.
    A hose should not bend tighter than 6 of its radii."""
    from scipy.spatial import cKDTree

    J, rng = rig.joints, np.random.default_rng(seed)
    if J is None:
        raise ShapeError("route: the Rig needs joints=")
    if wrong := [h for h in hoses if h not in J.hoses]:
        raise ShapeError("route: no hose called " + ", ".join(wrong))
    F = [rig.frames(t) for t in times]
    skins = {}
    for k, l in enumerate(rig.links):
        if l in J.hoses:
            continue
        P, N, T, o = [], [], [], 0
        for q, p, n, tri, own, *_ in rig.sets:
            on = own == k
            if q.about.clear or not on.any():
                continue
            new = np.cumsum(on) - 1
            t = new[tri[on[tri[:, 0]]]]
            P.append(p[on]), N.append(n[on]), T.append(t + o)
            o += int(on.sum())
        if P:
            skins[l] = _Skin(*map(np.concatenate, (P, N, T)), step, rng)
    inv = {l: [np.linalg.inv(f[l]) for f in F] for l in skins}
    lines: dict[float, list] = {}                                                         # radius: what lies there at every moment; a hose is thicker at its sleeves

    def lay(name, r, F):
        for k, part in ((r, slice(None)), *([(SLEEVE * r, slice(0, 6)), (SLEEVE * r, slice(-6, None))] if J.hoses[name].sleeve else [])):
            lines.setdefault(k, []).append(_apart([_fine(at(f[name][0], f[name][1]))[part] for f in F]))

    for h in J.hoses:
        if h not in hoses:
            lay(h, 0.025, F)
    out = {}

    for name, r in hoses.items():
        h = J.hoses[name]
        trees = {k: cKDTree(np.concatenate(q)) for k, q in lines.items()}
        most, root = r + gap, [np.subtract(e[1], np.multiply(e[2], h.sleeve)) for e in (h.a, h.b)]
        frames = [(f[h.a[0]], np.linalg.inv(f[h.a[0]]) @ f[h.b[0]]) for f in F]
        between, sweep = J._between(name, h)
        ends, halves = (lambda a, b: (a[0] + b[0], a[1] + b[1]))(J._on(h.a[0]), J._on(h.b[0]))
        every = []                                                                        # where its end is, seen from its beginning, all over the range of the joints
        for v in itertools.product(*sweep):
            M = J._halves(J._links(dict(zip(between, v)), dict.fromkeys(ends)), halves)
            every.append((np.linalg.inv(M[h.a[0]]) @ M[h.b[0]])[:3])
        every = np.array(every)
        sides = [np.linalg.svd(np.array(e[2])[None])[2][1:] for e in (h.a, h.b)]
        turns = lambda x, e, s: (lambda v: v / np.linalg.norm(v))(np.array(e[2]) + np.tan(np.hypot(*x)) * (x @ s) / (np.hypot(*x) + 1e-12))  # noqa: E731

        def way(x):
            a, b = turns(x[:2], h.a, sides[0]), turns(x[2:4], h.b, sides[1])
            A, B = root[0] + a * h.sleeve, root[1] + b * h.sleeve
            return replace(h, a=(h.a[0], tuple(A.tolist()), tuple(a.tolist())), b=(h.b[0], tuple(B.tolist()), tuple(b.tolist())))

        def cost(x, full=False):
            new = way(x)
            long = (1.04 + x[4]) * float(np.linalg.norm(every[:, :, :3] @ np.array(new.b[1]) + every[:, :, 3] - np.array(new.a[1]), axis=1).max())
            Q = np.array([_bow(np.array(new.a[1]), at(back, new.b[1]), np.array(new.a[2]), back[:3, :3] @ new.b[2], long) for _, back in frames])
            ends = [[at(M, root[0] + (Q0[0] - root[0]) * k) for k in (0, 0.5, 1)] + [at(M, Q0[-1] + (at(back, root[1]) - Q0[-1]) * k) for k in (0, 0.5, 1)] for Q0, (M, back) in zip(Q, frames)] if h.sleeve else []
            u = np.diff(Q, axis=1)
            l = np.linalg.norm(u, axis=2)  # noqa: E741
            bend = np.arccos(np.clip(np.einsum("ijk,ijk->ij", u[:, 1:], u[:, :-1]) / (l[:, 1:] * l[:, :-1]), -1, 1)) / ((l[:, 1:] + l[:, :-1]) / 2)
            Q = np.array([_fine(q, 4) for q in Q])                                        # this one finely as well: what crosses it must not slip through between two places
            s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q[0], axis=0), axis=1))]
            need = r * (1 + 0.55 * (np.minimum(s, s[-1] - s) < r)) + gap * np.clip(np.minimum(s, s[-1] - s) / 0.1, 0, 1)                # at its fittings it comes as near as it must
            W = np.array([q @ M[:3, :3].T + M[:3, 3] for q, (M, _) in zip(Q, frames)])
            d = np.full(Q.shape[:2], most)
            for l, skin in skins.items():
                d = np.minimum(d, skin.far(np.concatenate([w @ I[:3, :3].T + I[:3, 3] for w, I in zip(W, inv[l])]), most).reshape(d.shape))
            for k, tree in trees.items():
                d = np.minimum(d, tree.query(_apart(W), distance_upper_bound=most + k)[0].reshape(d.shape) - k)
            tight, air, tip = 1 / (bend.max() * r + 1e-9), float((d - r)[:, 8:-8].min()), gap
            for k, tree in trees.items() if ends else ():                                 # its sleeves and the other hoses
                tip = min(tip, float(tree.query(_apart(ends), distance_upper_bound=gap + k + SLEEVE * r)[0].min()) - k - SLEEVE * r)
            air = min(air, tip)
            if full:
                return new, long, air, tight, W
            miss = np.clip(need - d, 0, None) / gap
            return float((miss ** 2).mean() * 1000 + 300 * miss[:, 8:-8].max() ** 2 + 300 * (1 - tip / gap) ** 2 + 40 * max(0, 6 / tight - 1) ** 2 + 6 * x[4] + 2 * (x[:4] ** 2).sum())

        hi = np.array([np.radians(lean)] * 4 + [0.6])
        lo = np.array([-hi[0]] * 4 + [0.0])
        best = np.r_[0, 0, 0, 0, 0.06]
        low, wide = cost(best), hi - lo
        for i in range(tries):                                                            # first anywhere, then ever closer around the best
            part = i / tries
            x = lo + rng.random(5) * wide if part < 0.35 else best + rng.normal(size=5) * wide * 0.25 * (1 - part) ** 1.5 * (rng.random(5) < 0.6)
            x = np.clip(x, lo, hi)
            x[:2] *= min(1, hi[0] / (np.hypot(*x[:2]) + 1e-12))
            x[2:4] *= min(1, hi[0] / (np.hypot(*x[2:4]) + 1e-12))
            if (c := cost(x)) < low:
                best, low = x, c
        new, long, air, tight, W = cost(best, True)
        J.hoses[name] = replace(new, length=float(long))
        lay(name, r, [rig.frames(t) for t in times])
        out[name] = tuple(np.round(new.a[2], 3).tolist()), tuple(np.round(new.b[2], 3).tolist()), round(float(long) + 2 * h.sleeve, 3), round(air, 4), round(tight, 1)
    return out


__all__ = ["route"]
