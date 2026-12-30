"""How good the net of a finished mesh is, whichever way it was made: the budget, thin triangles, corners, hidden surface, repeated pieces.

One report for shapes (``.py``), props and models (``.asset``). It only measures; plain arrays go in, a dict of plain numbers comes out.
"""

from __future__ import annotations

import math

import numpy as np

BUDGET = {"background": 10_000, "prop": 50_000, "hero": 100_000, "vehicle": 250_000, "wide": 400_000}                 # triangles of one object
MEANT = {"background": "something in the background", "prop": "a normal prop", "hero": "something looked at from near", "vehicle": "a vehicle or a large machine", "wide": "a wide thing of wire or leaves"}
THIN = 5.0                                               # degrees: a triangle with a smaller corner is thin
MANY_THIN, THIN_SHARE = 5_000, 0.25                      # pressed lines, bevels and letters are long and narrow and need them; W421 needs both
LARGE = 2.5                                              # metres: from here on a shape is taken for a vehicle or a large machine
CORNERS = 2.0                                            # corners per triangle: from here on nearly nothing is shared
HIDDEN = 0.15                                            # share of the surface that no side sees
PIXEL = 2 * math.tan(math.radians(30)) / 1440            # metres of a pixel at 1 m: 1440 lines, 60 degrees high
SIDES, RES, SAMPLES = 32, 600, 20_000                    # looks from outside, pixels across, places on the surface
STEEP = 0.15                                             # a face seen flatter than this (cosine) tells nothing


def _places(P: np.ndarray, near: float = 5e-6) -> np.ndarray:
    return np.unique(np.round(P / near).astype(np.int64), axis=0, return_inverse=True)[1].ravel()


def _split(place: np.ndarray, *more) -> int:
    """How many different corners there are when these numbers have to agree as well."""
    return len(np.unique(np.column_stack([place, *more]), axis=0))


def kind_of(size) -> str:
    """What a shape is taken for when nobody says it: by its longest side in metres."""
    return "vehicle" if max(size) > LARGE else "hero"


def unseen(P: np.ndarray, T: np.ndarray, clear=None, sides: int = 160, res: int = 900) -> np.ndarray:
    """Triangles (mask) of which nothing is seen from any side: from far more sides than the report takes, and at seven places of each triangle or more."""
    X = P[T].astype(float)
    a = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1)
    many = np.clip(np.ceil(np.sqrt(a / max(a.max(), 1e-30)) * 60), 1, 60).astype(int) * 7
    t = np.repeat(np.arange(len(T)), many)
    u = np.random.default_rng(1).random((len(t), 2)) * 0.96 + 0.02
    seen = _sights(P, T, t, np.where(u.sum(1)[:, None] > 1, 1 - u, u), clear, sides, res)
    return np.bincount(t, seen, minlength=len(T)) < 4    # a pixel that falls between two triangles is no opening


def hidden(P: np.ndarray, T: np.ndarray, clear=None, sides: int = SIDES, res: int = RES, samples: int = SAMPLES) -> tuple[np.ndarray, np.ndarray]:
    """(triangle of each sample, whether no side sees it). Samples lie evenly over the surface. clear: triangles (mask) that one looks through; they hide nothing.
    An inside that shows only through a narrow opening can count as hidden: a hint, not a licence to delete."""
    X = P[T].astype(float)
    n = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    size = np.linalg.norm(n, axis=1)
    if not size.sum() > 0:
        return np.zeros(0, int), np.zeros(0, bool)
    rng = np.random.default_rng(1)
    t = rng.choice(len(T), samples, p=size / size.sum())
    u = rng.random((samples, 2))
    return t, _sights(P, T, t, np.where(u.sum(1)[:, None] > 1, 1 - u, u), clear, sides, res) == 0


def _sights(P, T, t, u, clear, sides: int, res: int) -> np.ndarray:
    """From how many sides one sees the place u (shares of the second and third corner) of triangle t."""
    from concurrent.futures import ThreadPoolExecutor

    from patina.shape.raster import _filled, _laid

    X = P[T].astype(float)
    n = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    size, samples = np.maximum(np.linalg.norm(n, axis=1), 1e-30), len(t)
    C, n = X[t, 0] + (X[t, 1] - X[t, 0]) * u[:, :1] + (X[t, 2] - X[t, 0]) * u[:, 1:], n[t] / size[t][:, None]
    k = np.arange(sides) + 0.5                           # evenly round the ball
    z, turn = 1 - 2 * k / sides, np.pi * (1 + 5**0.5) * k
    looks = np.stack([np.sqrt(1 - z * z) * np.cos(turn), np.sqrt(1 - z * z) * np.sin(turn), z], 1)
    solid = T if clear is None else T[~clear]
    box = P[T].min((0, 1)), P[T].max((0, 1))

    def one(look):
        (o, x, y, z), px, h, w, a, b, c, det, u0, many, count = _laid(P, solid, tuple(look), res, box, (0, 0, 1))
        deep = np.full(h * w, -np.inf)
        for i, X_, Y_, w1, w2 in _filled(a, b, c, det, u0, many, count):
            np.maximum.at(deep, Y_ * w + X_, a[i, 2] * (1 - w1 - w2) + b[i, 2] * w1 + c[i, 2] * w2)
        q, facing = C - o, np.abs(n @ z)
        i = np.clip(np.floor(h / 2 - q @ y / px).astype(int), 0, h - 1) * w + np.clip(np.floor(q @ x / px + w / 2).astype(int), 0, w - 1)
        slack = px * (0.5 + 1.5 * np.sqrt(np.maximum(1 - facing**2, 0)) / np.maximum(facing, STEEP))                  # a sloping face changes its depth within a pixel
        return (facing > STEEP) & (q @ z > deep[i] - slack)

    seen = np.zeros(samples, int)
    with ThreadPoolExecutor(4) as pool:
        for s in pool.map(one, looks):
            seen += s
    return seen


def _copies(X: np.ndarray, place: np.ndarray, T: np.ndarray, area: np.ndarray) -> tuple[int, int, int]:
    """(loose pieces, different ones, triangles in repeats). Pieces with as many triangles, the same area and the same length of edges are the same."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    W, K = place[T], int(place.max()) + 1
    g = connected_components(coo_matrix((np.ones(2 * len(T), bool), (np.r_[W[:, 0], W[:, 1]], np.r_[W[:, 1], W[:, 2]])), shape=(K, K)), directed=False)[1][W[:, 0]]
    g = np.unique(g, return_inverse=True)[1].ravel()
    edge = np.linalg.norm(X - np.roll(X, -1, 1), axis=2).sum(1)
    n, a, e = np.bincount(g), np.bincount(g, area), np.bincount(g, edge)
    few = lambda v: np.round(np.log(np.maximum(v, 1e-30)) * 2e4)  # noqa: E731 — equal to about 1 / 20,000
    first = np.unique(np.stack([n, few(a), few(e)], 1), axis=0, return_index=True)[1]
    return len(n), len(first), int(n.sum() - n[first].sum())


def measure(P, N, T, UV=None, part=None, names=("mesh",), stuff=None, clear=None) -> dict:
    """The report. P, N, UV: per corner; T (t, 3); part, stuff: a number per triangle; names: of the parts; clear: triangles that one looks through."""
    P, N, T = np.asarray(P, float), np.asarray(N, float), np.asarray(T, np.int64)
    part = np.zeros(len(T), int) if part is None else np.asarray(part, int)
    if not len(T):
        return {"triangles": 0}
    X = P[T]
    side = np.sort(np.linalg.norm(X - np.roll(X, -1, 1), axis=2), 1)
    area = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1) / 2
    sharp = np.degrees(np.arcsin(np.clip(2 * area / np.maximum(side[:, 1] * side[:, 2], 1e-30), 0, 1)))        # the smallest corner lies between the two longest sides
    thin, total = sharp < THIN, max(float(area.sum()), 1e-30)
    b = np.ptp(X, axis=1)
    box = 2 * area / np.maximum(b[:, 0] * b[:, 1] + b[:, 1] * b[:, 2] + b[:, 2] * b[:, 0], 1e-30)
    used, inv = np.unique(T, return_inverse=True)
    P, N, T = P[used], N[used], inv.reshape(-1, 3)
    place = _places(P)
    alone = int(place.max()) + 1
    normals = [np.round(N * 1000)]
    split = {"normals": _split(place, *normals) - alone}
    if UV is not None:
        split["texture"] = _split(place, *normals, np.round(np.asarray(UV, float)[used] * 1e5)) - alone - split["normals"]
    split["material and part"] = max(len(used) - alone - sum(split.values()), 0)
    pieces, different, repeats = _copies(X, place, T, area)
    t, no = hidden(P, T, clear)
    unseen = np.bincount(part[t[no]], minlength=len(names)) / max(len(t), 1)
    count, bad = np.bincount(part, minlength=len(names)), np.bincount(part[thin], minlength=len(names))
    top = lambda v, least: {str(names[i]): v[i].item() for i in np.argsort(-v, kind="stable")[:4] if v[i] > least}  # noqa: E731
    r = lambda x, n=4: round(float(x), n)  # noqa: E731
    return {
        "triangles": len(T), "size_m": np.ptp(P, axis=0).round(4).tolist(),
        "thin": {"triangles": int(thin.sum()), "share": r(thin.mean()), "share_of_surface": r(area[thin].sum() / total), "under_1_degree": int((sharp < 1).sum()), "parts": top(bad, 0)},
        "no_area": int((area < 1e-14).sum()),
        "box_fill": r((box * area).sum() / total, 3),
        "under_a_pixel_at_1_m": r((area < PIXEL**2).mean()),
        "corners": len(used), "corners_per_triangle": r(len(used) / len(T), 3), "split_by": split,
        "hidden": {"share_of_surface": r(no.mean() if len(no) else 0), "parts": top(np.round(unseen, 4), 0.01)},
        "pieces": pieces, "different_pieces": different, "triangles_in_repeats": repeats,
        "heaviest": top(count, 0),
    }


def _names(d: dict, say) -> str:
    return ", ".join(f"{k} {say(v)}" for k, v in d.items())


def lines(r: dict, kind: str = "hero") -> list[str]:
    """The report in words, for the end of `patina mesh`."""
    if not r["triangles"]:
        return []
    n, t, h = r["triangles"], r["thin"], r["hidden"]
    out = [f"triangles: {n:,}; {MEANT[kind]} may have {BUDGET[kind]:,} (--budget {kind})",
           f"thin (a corner under {THIN:g} degrees): {t['triangles']:,} = {t['share']:.0%}, {t['share_of_surface']:.0%} of the surface" + (f"; most in {_names(t['parts'], '{:,}'.format)}" if t["parts"] else ""),
           f"smaller than a pixel at 1 m (1440p): {r['under_a_pixel_at_1_m']:.0%}",
           f"fills its boxes (ray tracing, 1 is best): {r['box_fill']:.2f}",
           f"corners: {r['corners']:,}, {r['corners_per_triangle']:.2f} per triangle; doubled by " + _names(r["split_by"], "{:,}".format),
           f"never seen from outside: about {h['share_of_surface']:.0%} of the surface" + (f"; {_names(h['parts'], '{:.0%}'.format)}" if h["parts"] else "")]
    if r["triangles_in_repeats"]:
        out.append(f"repeated pieces: {r['pieces']:,} pieces, {r['different_pieces']:,} different; {r['triangles_in_repeats']:,} triangles are repeats")
    return out


def over_budget(triangles: int, kind: str) -> list[tuple[str, str, str]]:
    if triangles <= BUDGET[kind]:
        return []
    return [("W410", f"{triangles:,} triangles; {MEANT[kind]} may have {BUDGET[kind]:,}", "")]


def findings(r: dict, kind: str = "hero") -> list[tuple[str, str, str]]:
    """(code, what, what to do) of all that is worth a warning, without the budget."""
    out = []
    if not r["triangles"]:
        return out
    t, h = r["thin"], r["hidden"]
    if t["triangles"] > MANY_THIN and t["share"] > THIN_SHARE:
        out.append(("W421", f"{t['triangles']:,} triangles ({t['share']:.0%}) are thin, most in {_names(t['parts'], '{:,}'.format)}",
                    "a larger detail(), fewer segments, a wider profile for pressed lines; `--mode wire` shows them"))
    if h["share_of_surface"] > HIDDEN:
        out.append(("W422", f"about {h['share_of_surface']:.0%} of the surface is never seen from outside; of the whole: {_names(h['parts'], '{:.0%}'.format)}",
                    "leave away faces that lie inside other parts or in a closed pipe; not what a door uncovers or what shows through a narrow opening"))
    if r["corners_per_triangle"] >= CORNERS:
        out.append(("W423", f"{r['corners_per_triangle']:.1f} corners per triangle: nearly nothing is shared; doubled by {_names(r['split_by'], '{:,}'.format)}",
                    "smooth shading where the surface is round, fewer texture seams"))
    return out


__all__ = ["BUDGET", "findings", "hidden", "kind_of", "lines", "measure", "over_budget", "unseen"]
