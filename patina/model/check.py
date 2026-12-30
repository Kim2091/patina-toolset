"""What is wrong with a model's triangles: things a picture hides."""

from __future__ import annotations

import numpy as np

from patina.model.build import Mesh, Model


def topology(model: Model) -> dict:
    """The report about its net (patina/mesh/report.py), all its looks together."""
    from patina.mesh.report import measure

    first = np.cumsum([0] + [len(m.P) for m in model.meshes])
    named = [(n, b - a) for m in model.meshes for n, a, b in (m.parts or [(m.name, 0, len(m.T))])]
    names = list(dict.fromkeys(n for n, _ in named))
    return measure(np.concatenate([m.P for m in model.meshes]), np.concatenate([m.N for m in model.meshes]), np.concatenate([m.T.astype(np.int64) + a for m, a in zip(model.meshes, first)]),
                   np.concatenate([m.UV for m in model.meshes]), np.repeat([names.index(n) for n, _ in named], [k for _, k in named]), names,
                   clear=np.concatenate([np.full(len(m.T), bool(m.about.clear)) for m in model.meshes]))


def turned(m: Mesh) -> float:
    """Share of the triangles whose front looks the other way than their normals: from outside they are invisible or black in many engines."""
    a, b, c = (m.P[m.T[:, i]].astype(float) for i in range(3))
    g = np.cross(b - a, c - a)
    return float(np.mean((g * m.N[m.T].sum(1)).sum(1) < 0))


def stretched(m: Mesh) -> float:
    """How much the picture is drawn out in one direction, the median over the surface (1 = not at all)."""
    a, b, c = (m.P[m.T[:, i]].astype(float) for i in range(3))
    u, v, w = (m.UV[m.T[:, i]] * np.array(m.about.size) for i in range(3))
    e1, e2, d1, d2 = b - a, c - a, v - u, w - u
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    ok = np.abs(det) > 1e-14
    if not ok.any():
        return 1.0
    e1, e2, d1, d2, det = e1[ok], e2[ok], d1[ok], d2[ok], det[ok, None]
    s, t = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det, (e2 * d1[:, :1] - e1 * d2[:, :1]) / det       # metres on the model per metre on the picture
    E, F, H = (s * s).sum(1), (s * t).sum(1), (t * t).sum(1)
    r = np.sqrt(np.maximum((E - H) ** 2 + 4 * F * F, 0))
    k, area = np.sqrt((E + H + r) / np.maximum(E + H - r, 1e-30)), np.linalg.norm(np.cross(e1, e2), axis=1)
    o = np.argsort(k)
    return float(k[o][np.searchsorted(np.cumsum(area[o]), area.sum() / 2)])


def pieces(P: np.ndarray, T: np.ndarray, near: float = 1e-5) -> np.ndarray:
    """A number per triangle: which connected piece it belongs to (corners closer than ``near`` are one)."""
    _, w = np.unique(np.round(P / near).astype(np.int64), axis=0, return_inverse=True)
    t = w.ravel()[T]
    lab = np.arange(t.max() + 1)
    while True:                                          # every corner takes the lowest number of its triangle, until nothing changes
        low = lab[t].min(1)
        new = lab.copy()
        for i in range(3):
            np.minimum.at(new, t[:, i], low)
        new = new[new]
        if np.array_equal(new, lab):
            return np.unique(lab[t[:, 0]], return_inverse=True)[1].ravel()
        lab = new


def floating(model: Model, gap: float = 0.005, ground: float = 0.0) -> list[tuple[str, int, np.ndarray]]:
    """Pieces that touch nothing: (look, triangles, middle). A piece hangs together with whatever has a corner or an edge point closer than ``gap``
    metres; what reaches the ground stands. Slow for millions of triangles: for tests of builders."""
    P, lab, look, n = [], [], [], 0
    for m in model.meshes:
        q = pieces(m.P, m.T)
        long = np.linalg.norm(m.P[m.T] - m.P[np.roll(m.T, -1, 1)], axis=2)
        for i in range(3):                               # points along the edges, closer together than the gap
            a, b = m.P[m.T[:, i]], m.P[m.T[:, (i + 1) % 3]]
            k = np.minimum(np.ceil(long[:, i] / gap).astype(int), 400) + 1
            r = np.repeat(np.arange(len(a)), k)
            f = (np.arange(len(r)) - np.repeat(np.cumsum(k) - k, k)) / k[r]
            P.append(a[r] + (b[r] - a[r]) * f[:, None])
            lab.append(q[r] + n)
        a, b, c = (m.P[m.T[:, i]] for i in range(3))
        for j in np.flatnonzero(np.linalg.norm(np.cross(b - a, c - a), axis=1) > gap * np.maximum(long.max(1), 1e-9)):       # and inside the large ones
            k = min(int(np.ceil(long[j].max() / gap)), 250)
            u, v = np.meshgrid(np.arange(1, k) / k, np.arange(1, k) / k)
            u, v = u[u + v < 1][:, None], v[u + v < 1][:, None]
            P.append(a[j] + (b[j] - a[j]) * u + (c[j] - a[j]) * v)
            lab.append(np.full(len(u), q[j] + n))
        look += [m.name] * (q.max() + 1)
        n += q.max() + 1
    P, lab = np.concatenate(P), np.concatenate(lab)
    join = np.arange(n)

    def root(i):
        while join[i] != i:
            join[i] = join[join[i]]
            i = join[i]
        return i

    for shift in np.stack(np.meshgrid(*[[0.0, 0.5]] * 3), -1).reshape(-1, 3):       # eight grids: whatever is closer than half the gap shares a cell in one of them
        if len({root(i) for i in range(n)}) == 1:
            break
        cell = np.floor(P / gap + shift).astype(np.int64)
        key = np.unique(np.c_[cell, lab], axis=0)
        same = np.all(key[1:, :3] == key[:-1, :3], axis=1)
        for a, b in np.unique(np.c_[key[1:, 3][same], key[:-1, 3][same]], axis=0):
            x, y = root(a), root(b)
            join[max(x, y)] = min(x, y)
    groups = np.array([root(i) for i in range(n)])
    g = groups[lab]
    low = np.full(n, np.inf)
    np.minimum.at(low, g, P[:, 2])
    big = np.bincount(g, minlength=n).argmax()
    return [(look[i], int((g == i).sum()), P[g == i].mean(0)) for i in np.unique(g) if i != big and low[i] > ground + gap]


def findings(model: Model, kind: str = "wide") -> list[tuple[str, str, str]]:
    """(code, what, what to do) for the person who writes the recipe. kind: what it is, for the budget (patina/mesh/report.py)."""
    from patina.mesh.report import over_budget

    out = [(c, "the model has " + what, "detail=0.5 halves it, and larger openings or fewer blades cost less") for c, what, _ in over_budget(model.triangles, kind)]
    for m in model.meshes:
        for what, a in (("places", m.P), ("normals", m.N), ("texture places", m.UV)):
            if not np.isfinite(a).all():
                out.append(("E411", f"{m.name}: some {what} are not numbers", "please report this with the recipe"))
                break
    return out


__all__ = ["findings", "floating", "pieces", "stretched", "topology", "turned"]
