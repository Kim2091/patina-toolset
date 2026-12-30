"""A model cut open (`patina sheet FILE.py --cut x=0.1`): how thick walls are, what is buried, what runs into each other, what has no inside. No view from outside shows that."""

from __future__ import annotations

import re

import numpy as np

from patina.shape import lines as L
from patina.shape.cross import closed, pieces_of
from patina.shape.net import cross, dot, Net, one_net, Part, ShapeError, unit

COLOURS = ("#e07b39", "#3f88c5", "#5aa469", "#c9a227", "#8e6bbf", "#3aa6a0", "#b5655a", "#7d8f3c")      # of cut faces, one part after the other
SAYS = "cut faces: one colour for each part; red: two parts in the same place; black lines: a skin without thickness"
VIEWS = {"x": (68, 14), "y": (20, 14), "z": (14, 60)}


def asked(text: str, lo, hi) -> tuple[int, float]:
    """(axis, metres) of "x=0.1", or "x" for the middle."""
    m = re.fullmatch(r"\s*([xyz])\s*(?:=\s*([-+]?[\d.]+(?:e-?\d+)?)\s*)?", text or "")
    if not m:
        raise ShapeError(f"--cut {text}: say an axis and metres, as in x=0.1, or x alone for the middle")
    i = "xyz".index(m[1])
    at = float(m[2]) if m[2] else float(lo[i] + hi[i]) / 2
    if not lo[i] < at < hi[i]:
        raise ShapeError(f"--cut {text}: the model reaches from {m[1]}={lo[i]:.4g} to {hi[i]:.4g}")
    return i, at


def _clipped(n: Net, axis: int, at: float, sign: float) -> Net:
    """The triangles where sign * (coordinate - at) > 0; those that the cut crosses are shortened."""
    d = sign * (n.P[:, axis] - at)
    side = d[n.T] > 0
    k = side.sum(1)
    P, N, T = [n.P], [n.N], [n.T[k == 3]]
    count = len(n.P)
    for one in (1, 2):                                   # one corner stays: a triangle; two stay: two triangles
        t, s = n.T[k == one], side[k == one]
        if not len(t):
            continue
        i = (s if one == 1 else ~s).argmax(1)
        t = np.stack([t[np.arange(len(t)), (i + j) % 3] for j in range(3)], 1)                     # the odd one first
        new = []
        for j in (1, 2):
            f = (d[t[:, 0]] / (d[t[:, 0]] - d[t[:, j]]))[:, None]
            P.append(n.P[t[:, 0]] * (1 - f) + n.P[t[:, j]] * f)
            N.append(unit(n.N[t[:, 0]] * (1 - f) + n.N[t[:, j]] * f))
            new.append(np.arange(len(t)) + count)
            count += len(t)
        T += [np.stack([t[:, 0], *new], 1)] if one == 1 else [np.stack([new[0], t[:, 1], t[:, 2]], 1), np.stack([new[0], t[:, 2], new[1]], 1)]
    return Net(np.concatenate(P), np.concatenate(N), np.concatenate(T))


def _section(M, X: np.ndarray, axis: int, at: float):
    """What the plane cuts out of closed triangles, as a flat shape in the two other coordinates; None when they make no body."""
    from patina.shape.net import welded

    o = [(axis + 1) % 3, (axis + 2) % 3, axis]                                                     # turned so that the axis points up; right-handed
    P = X.reshape(-1, 3)[:, o]
    g = welded(P)
    _, first, T = np.unique(g, return_index=True, return_inverse=True)
    T = T.reshape(-1, 3)
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    try:
        body = M.Manifold(M.Mesh64(np.ascontiguousarray(P[first], np.float64), np.ascontiguousarray(T, np.uint64)))
        return None if body.is_empty() else body.slice(at)
    except M.ManifoldError:
        return None


def _face(M, flat, axis: int, at: float, sign: float, lift: float, stuff: str) -> Net | None:
    """A flat shape as a surface on the cut that looks at the one who looks in."""
    loops = [np.asarray(p, float) for p in flat.to_polygons()]
    if not loops:
        return None
    T = np.asarray(M.triangulate(loops), int).reshape(-1, 3)
    q = np.concatenate(loops)
    P = np.zeros((len(q), 3))
    P[:, (axis + 1) % 3], P[:, (axis + 2) % 3], P[:, axis] = q[:, 0], q[:, 1], at - sign * lift
    N = np.zeros_like(P)
    N[:, axis] = -sign
    return Net(P, N, T if sign < 0 else T[:, ::-1], None, stuff)


def _ribbons(X: np.ndarray, axis: int, at: float, sign: float, wide: float) -> Net | None:
    """The line in which the plane meets open skins, drawn as a thin band."""
    d = X[:, :, axis] - at
    X, d = X[(d.min(1) < 0) & (d.max(1) >= 0)], d[(d.min(1) < 0) & (d.max(1) >= 0)]
    if not len(X):
        return None
    ends = []
    for a in range(3):
        b = (a + 1) % 3
        over = (d[:, a] < 0) != (d[:, b] < 0)
        f = np.where(over, d[:, a] / np.where(over, d[:, a] - d[:, b], 1), 0)[:, None]
        ends.append((over, X[:, a] * (1 - f) + X[:, b] * f))
    over, E = np.stack([e[0] for e in ends], 1), np.stack([e[1] for e in ends], 1)
    p, q = E[np.arange(len(E)), over.argmax(1)], E[np.arange(len(E)), 2 - over[:, ::-1].argmax(1)]
    n = np.zeros(3)
    n[axis] = -sign
    along = unit(q - p) * wide / 2
    w = cross(np.broadcast_to(n, along.shape), along)
    P = np.concatenate([p - along - w, q + along - w, q + along + w, p - along + w]) + n * wide * 0.1
    i, k = np.arange(len(p)), len(p)
    return Net(P, np.tile(n, (len(P), 1)), np.concatenate([np.c_[i, i + k, i + 2 * k], np.c_[i, i + 2 * k, i + 3 * k]]), None, "cut_skin")


def cut_open(parts: list[tuple[str, Part]], axis: int, at: float) -> tuple[list[tuple[str, Part]], list[str]]:
    """The half that lies further away, with its cut faces, and the names of the parts that share room there. x: seen from +x, y: from the front, z: from above."""
    from patina.shape.fuse import _library

    M, sign = _library(), 1.0 if axis == 1 else -1.0                                               # which side stays
    size = float(np.linalg.norm(np.ptp(np.concatenate([p.corners() if callable(p.corners) else p.corners for _, p in parts]), axis=0)))
    out, flats = [], []
    for i, (name, p) in enumerate(parts):
        n = one_net(p.nets)
        if not len(n.T):
            continue
        nets, lab, X = [_clipped(n, axis, at, sign)], pieces_of(n.P, n.T), n.P[n.T]
        nets[0].stuff = "cut_rest"
        whole = closed(n.P, n.T, lab)
        lo, hi = np.full(len(whole), np.inf), np.full(len(whole), -np.inf)
        np.minimum.at(lo, lab, X[..., axis].min(1))
        np.maximum.at(hi, lab, X[..., axis].max(1))
        met = (lo < at) & (hi > at)
        Y = X - n.P.mean(0)
        hollow = (np.bincount(lab, dot(Y[:, 0], cross(Y[:, 1], Y[:, 2])), len(whole)) < 0) & whole
        groups = [np.flatnonzero(met & whole)] if hollow.any() else [[g] for g in np.flatnonzero(met & whole)]        # an inner skin belongs to the outer one
        flat, skins = None, list(np.flatnonzero(met & ~whole))
        for g in groups:
            s = _section(M, X[np.isin(lab, g)], axis, at) if len(g) else None
            if s is None:
                skins += list(g)
            else:
                flat = s if flat is None else flat + s
        if flat is not None and flat.area() > 0:
            nets.append(_face(M, flat, axis, at, sign, 0.0, f"cut_{i % len(COLOURS)}"))
            flats.append((name, flat))
        nets.append(_ribbons(X[np.isin(lab, skins)], axis, at, sign, 0.002 * size))
        out.append((name, Part([q for q in nets if q is not None and len(q.T)])))
    both, red = [], []
    for i, (a, A) in enumerate(flats):
        for b, B in flats[:i]:
            (x0, y0, x1, y1), (u0, v0, u1, v1) = A.bounds(), B.bounds()
            if x0 < u1 and u0 < x1 and y0 < v1 and v0 < y1:
                c = (A ^ B).offset(-max(1.5e-4, L.tolerance()), M.JoinType.Miter)                  # what only touches is in order
                if c.area() > 0:
                    both.append(f"{b} and {a}")
                    red.append(_face(M, c, axis, at, sign, 0.0004 * size, "cut_both"))
    if red:
        out.append(("both", Part([r for r in red if r is not None])))
    return [(k, p) for k, p in out if p.nets], both


def look(name: str):
    """The plain colours of a model that is cut open."""
    from patina.shape.stuff import stuff

    if name.startswith("cut_") and name[4:].isdigit():
        return stuff(name, COLOURS[int(name[4:])], 0.8)
    return stuff(name, {"cut_both": "#e00000", "cut_skin": "#050505"}.get(name, "#c4c4c0"), 0.75, two_sided=True)


__all__ = ["asked", "cut_open", "look", "SAYS", "VIEWS"]
