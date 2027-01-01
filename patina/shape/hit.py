"""What a hit does to a plate: a dent, or a hole with the metal torn into tongues that are bent in."""
from __future__ import annotations

import numpy as np

from patina.shape.fuse import carve
from patina.shape.ground import nearest
from patina.shape.kept import kept
from patina.shape.net import Part, ShapeError, unit
from patina.shape.press import move
from patina.shape.solids import plate


@kept
def hit(part: Part, at, way, wide: float, deep: float, hole: float = 0.0, tongues: int = 7, stuff: str | None = None, seed: int = 0) -> Part:
    """A closed plate after a hit at the place ``at`` (on its outer side) from something that flew along ``way``. wide: radius of the dent, deep: how far its middle is pushed in. hole: radius up to which
    the plate is torn open, 0 for a dent alone; the metal splits into ``tongues`` that are bent in, each by itself. stuff: what the torn edges are made of (bare steel). Give it one plate, not the
    whole machine: what lies behind is hit on its own, with less. seed: another tear."""
    way = unit(np.asarray(way, float))
    if not 0 < deep <= wide or not 0 <= hole < wide or hole and tongues < 3:
        raise ShapeError(f"hit: wide={wide:g}, deep={deep:g}, hole={hole:g}, tongues={tongues}: the dent is wider than deep and wider than the hole, and a hole has three tongues or more")
    on = nearest(part, at)
    o, out = on.at, on.z
    if out @ way > -0.17:
        raise ShapeError("hit: there the surface looks away from where it came from; at is a place on the side that is hit, way points into it")
    rng, G = np.random.default_rng(seed), on
    R = np.stack([G.x, G.y, G.z], 1)                             # the plate lies flat in it, z is its outside
    if hole:
        n = tongues
        turn = (np.arange(n) + rng.uniform(-0.28, 0.28, n)) * 2 * np.pi / n                      # where the metal splits
        far, tip, fold = hole * rng.uniform(0.84, 1.0, n), hole * rng.uniform(0.10, 0.42, n), np.radians(rng.uniform(55, 105, n))
        edge = []
        for i in range(n):
            a, b = turn[i], turn[(i + 1) % n] + (2 * np.pi if i == n - 1 else 0)
            edge.append((a, far[i]))
            side = np.array([0.72, 0.45]) * rng.uniform(0.9, 1.1, 2)                             # up one side of the tongue, over its ragged end, down the other
            g = (b - a) * np.array([0.045, 0.10])
            edge += [(a + g[0], far[i] * side[0]), (a + g[1], max(far[i] * side[1], tip[i] * 1.1))]
            edge += [(a + (b - a) * u, tip[i] * rng.uniform(0.75, 1.35)) for u in (0.24, 0.38, 0.5, 0.63, 0.77)]
            k = far[(i + 1) % n]
            edge += [(b - g[1], max(k * side[1], tip[i] * 1.1)), (b - g[0], k * side[0])]
        edge = np.array(edge)
        ring = np.stack([np.cos(edge[:, 0]), np.sin(edge[:, 0])], 1) * edge[:, 1:]
        tool = plate(ring, 4 * wide, 0).move(z=-2 * wide).on(G)
        X = np.concatenate([q.P[q.T] for q in part.nets]) - o
        c = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
        thick = float(2 * (c * X[:, 0]).sum() / 6 / (np.linalg.norm(c, axis=1).sum() / 2))        # of a plate: twice what is in it by its skin
        part = carve(part, tool.of(stuff) if stuff else tool)
        hinge = float(far.min()) * 0.97                           # further out the metal is still whole
        s = np.linspace(0, hinge, 240)
        tight = 1.5 * 1.3 * thick                                 # steel does not bend round less than its own thickness, and would run through itself
        fold = np.minimum(fold, hinge / tight)
        u = np.clip(s / np.maximum(0.55 * hinge, fold * tight)[:, None], 0, 1)
        bend = fold[:, None] * u * u * (3 - 2 * u)               # how far each tongue has turned after s metres
        step = s[1] - s[0]
        along, down = (np.concatenate([np.zeros((n, 1)), np.cumsum((f(bend[:, 1:]) + f(bend[:, :-1])) / 2 * step, 1)], 1) for f in (np.cos, np.sin))

    def to(P):
        q = (P - o) @ R
        r = np.hypot(q[:, 0], q[:, 1])
        x, h = np.where(r[:, None] > 1e-12, q[:, :2] / np.maximum(r, 1e-12)[:, None], 0), q[:, 2]
        bowl = deep * np.clip(1 - (r / wide) ** 2, 0, 1) ** 2
        if hole:
            i = (np.searchsorted(turn, np.mod(np.arctan2(q[:, 1], q[:, 0]) - turn[0], 2 * np.pi) + turn[0], side="right") - 1) % n
            k = np.clip((hinge - r) / step, 0, len(s) - 1.000001)
            a = k.astype(int)
            read = lambda t: t[i, a] * (1 - k + a) + t[i, a + 1] * (k - a)  # noqa: E731
            f, on = read(bend), r < hinge
            r, h = np.where(on, hinge - read(along) - h * np.sin(f), r), np.where(on, -read(down) + h * np.cos(f), h)
        return o + np.concatenate([x * r[:, None], h[:, None]], 1) @ R.T + bowl[:, None] * way

    return move(part, to)


__all__ = ["hit"]
