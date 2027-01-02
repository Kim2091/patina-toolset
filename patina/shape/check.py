"""What is wrong with a shape and hard to see in a picture: holes, faces that are inside out, two faces in the same place, pieces in the air, slits between parts that one sees through."""

from __future__ import annotations

import hashlib
import json
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from patina.shape import lines as L
from patina.shape import raster
from patina.shape.cross import boxes, closed, crossings, meet, pieces_of, pierced, pushed_in
from patina.shape.ground import _closest
from patina.shape.net import Part, area_of, dot, unit, welded
from patina.shape.raster import covered, seen, SIDES

LOOKS = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-0.5, 0.35, 1) if (x, y) != (0, 0) or z == 1]


@dataclass
class Finding:
    kind: str                                            # behind, below, twice, turned, heavy, loose, gap, through, sharp, coarse
    what: str
    hint: str
    at: list = field(default_factory=list)               # places, the worst first


def _all(parts: list[tuple[str, Part]]):
    P, N, T, own, k = [], [], [], [], 0
    for i, (_, p) in enumerate(parts):
        for n in p.nets:
            P.append(n.P)
            N.append(n.N)
            T.append(n.T + k)
            own.append(np.full(len(n.T), i))
            k += len(n.P)
    return np.concatenate(P), np.concatenate(N), np.concatenate(T), np.concatenate(own)


def _where(X) -> str:
    return "(" + ", ".join(f"{x:.3f}" for x in X) + ")"


def _most(X: np.ndarray, size: float) -> np.ndarray:
    """The middle of the thickest crowd of places."""
    d = np.linalg.norm(X[None] - X[:: max(1, len(X) // 60)][:, None], axis=2)
    return X[:: max(1, len(X) // 60)][(d < 0.05 * size).sum(1).argmax()]


def findings(parts: list[tuple[str, Part]], single=(), res: int = 300, near: float | None = None, clear=()) -> list[Finding]:
    """parts: (name, part) of the whole model. single: stuffs that are meant to be seen from both sides (one sheet of triangles). clear: stuffs that one looks through."""
    P, N, T, own = _all(parts)
    names = [n for n, _ in parts]
    size = float(np.linalg.norm(np.ptp(P, axis=0)))
    near = near if near is not None else max(size * 2e-5, 2e-5)
    both = np.concatenate([np.full(len(n.T), n.stuff in single) for _, p in parts for n in p.nets])
    glass = np.concatenate([np.full(len(n.T), n.stuff in clear) for _, p in parts for n in p.nets])
    out = []
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    bad = (dot(f, N[T].sum(1)) < 0) & (np.linalg.norm(f, axis=1) > 1e-10)
    for i in np.unique(own[bad]):
        share = float(np.linalg.norm(f[bad & (own == i)], axis=1).sum() / np.linalg.norm(f[own == i], axis=1).sum())
        if share > 0.01:
            out.append(Finding("turned", f"{names[i]}: {share:.0%} of its faces look the other way than their shading", "part.flip() turns a part inside out; part.smooth() works its shading out anew"))
    behind, twice, total = {}, {}, 0
    place = welded(P)[T]
    for look in LOOKS:
        s = seen(P, T, look, res, near=near, glass=glass)
        total += int((s.tri >= 0).sum())
        m = s.back & (s.tri >= 0) & ~both[s.tri]
        i, j = np.nonzero(m)
        if len(i):
            X = s.at(i, j)
            for k in np.unique(own[s.tri[i, j]]):
                q = own[s.tri[i, j]] == k
                behind.setdefault(int(k), []).append((X[q], look))
        if len(s.pairs):
            h, w = s.tri.shape
            s.pairs = s.pairs[~(place[s.pairs[:, 0]][:, :, None] == place[s.pairs[:, 1]][:, None]).any((1, 2))]          # neighbours that share a corner meet there, as they should
            a, b = own[s.pairs[:, 0]], own[s.pairs[:, 1]]
            X = s.at(s.pairs[:, 2] // w, s.pairs[:, 2] % w)
            facing = dot(unit(f[s.pairs[:, 0]]), unit(np.array(look, float)))
            along = np.abs(dot(unit(f[s.pairs[:, 0]]), unit(f[s.pairs[:, 1]]))) > 0.98                # faces that cross each other meet in a line only and do not flicker
            for k in np.unique(np.sort(np.stack([a, b], 1), 1), axis=0):
                q = (np.minimum(a, b) == k[0]) & (np.maximum(a, b) == k[1]) & (facing > 0.2) & along
                if q.any():
                    twice.setdefault((int(k[0]), int(k[1])), []).append(X[q])
    area = np.array([float(np.linalg.norm(f[own == i], axis=1).sum() / 2) for i in range(len(names))])
    below = []
    for i, l in sorted(behind.items(), key=lambda x: -sum(len(a) for a, _ in x[1])):  # noqa: E741
        above = [x for x in l if x[1][2] > 0]
        if sum(len(a) for a, _ in l) < 2e-5 * total + 3:
            continue
        if sum(len(a) for a, _ in above) < 2e-5 * total + 3:
            below.append(names[i])
            continue
        X, look = max(above, key=lambda x: len(x[0]))
        at = _most(X, size)
        out.append(Finding("behind", f"{names[i]}: one sees the back of its faces near {_where(at)}, looking from {_where(look)}",
                           "a hole with nothing behind it, or a part that is inside out: close it, put a dark room behind the opening, thick() a bare sheet, or flip() the part", [at, look]))
    if below:
        n = ", ".join(dict.fromkeys(below[:8])) + (f" and {len(below) - 8} more" if len(below) > 8 else "")
        out.append(Finding("below", f"open underneath, seen only from below: {n}", "nothing to do when it always stands on something; else close the underside"))
    for (i, j), l in sorted(twice.items(), key=lambda x: -sum(len(a) for a in x[1])):  # noqa: E741
        X = np.concatenate(l)
        if len(X) < 1e-4 * total + 5:
            continue
        at = _most(X, size)
        what = f"{names[i]} and {names[j]} have" if i != j else f"{names[i]} has two"
        out.append(Finding("twice", f"{what} faces in the same place near {_where(at)}; they flicker", "set one on the other so that they only touch, make them one skin with fuse(), or leave the hidden face away; a pane keeps 0.0002 off what one sees through it", [at]))
    for name, n in [(name, n) for name, p in parts for n in p.nets]:
        a = area_of(n.P, n.T)
        if len(a) and not np.isfinite(a).all():
            out.append(Finding("turned", f"{name}: some places are not numbers", "look for a division by zero in the numbers that you give it"))
    count = np.bincount(own, minlength=len(names))
    order = np.argsort(-count)
    if count.sum() > 60_000 and count[order[0]] > 0.45 * count.sum() and area[order[0]] < 0.35 * area.sum():
        i = order[0]
        out.append(Finding("heavy", f"{names[i]} has {count[i]:,} of the {count.sum():,} triangles", "a larger step or detail(), fewer copies, or lighter(part, to=5000) for this one"))
    return out


# ------------------------------------------------------------------ edges

THIN, SHORT = 0.003, 0.004                               # metres: the edge of a cut sheet is as sharp as it is; and edges shorter than this are not looked at


def edges(parts: list[tuple[str, Part]], clear=(), res: int = 300) -> list[Finding]:
    """What makes a thing look like a toy: outward edges that are sharp as a knife, one and the same rounding everywhere, and round things with corners in their outline. Only where one sees it."""
    P, N, T, own = _all(parts)
    names, size = [n for n, _ in parts], float(np.linalg.norm(np.ptp(P, axis=0)))
    show = np.zeros(len(T), bool)
    for look in LOOKS:
        s = seen(P, T, look, res)
        show[s.tri[s.tri >= 0]] = True
    show &= ~np.concatenate([np.full(len(n.T), n.stuff in clear) for _, p in parts for n in p.nets])
    f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    twice = np.linalg.norm(f, axis=1)                    # the area, two times
    f = unit(f)
    w = welded(P)[T] + (own * (len(P) + 1))[:, None]     # parts that touch stay two
    a, b = w.ravel(), np.roll(w, -1, 1).ravel()
    key = np.minimum(a, b) * (int(w.max()) + 1) + np.maximum(a, b)
    order = np.argsort(key, kind="stable")
    k = key[order]
    one = np.flatnonzero((k[1:] == k[:-1]) & np.r_[True, k[1:-1] != k[:-2]] & np.r_[k[2:] != k[1:-1], True])       # edges with two faces, neither more nor less
    i, j = order[one], order[one + 1]
    x, y = i // 3, j // 3
    use = show[x] & show[y] & (a[i] == b[j]) & (twice[x] > 1e-14) & (twice[y] > 1e-14)
    i, j, x, y = i[use], j[use], x[use], y[use]
    p, q = P[T[x, i % 3]], P[T[x, (i % 3 + 1) % 3]]
    long = np.linalg.norm(q - p, axis=1)
    turn = np.arccos(np.clip(dot(f[x], f[y]), -1, 1))
    out_ = dot(np.cross(f[x], f[y]), q - p) > 0
    hard = np.maximum(dot(N[T[x, i % 3]], N[T[y, (j % 3 + 1) % 3]]), dot(N[T[x, (i % 3 + 1) % 3]], N[T[y, j % 3]])) < np.cos(np.radians(20))
    wide = np.stack([twice[x], twice[y]], 1) / np.maximum(long, 1e-12)[:, None]                                   # of the two faces, away from the edge
    out, who = [], own[x]

    knife = out_ & hard & (turn > np.radians(60)) & (long > SHORT) & (wide.min(1) > THIN)
    radius = wide.mean(1) / np.maximum(turn, 1e-6)
    soft = out_ & ~hard & (turn > np.radians(5)) & (radius < 0.04 * size)
    share = long * turn / (np.pi / 2)                    # a right angle in three steps counts once
    sharp, round_ = (np.bincount(who, long * m if e else share * m, len(names)) for m, e in ((knife, 1), (soft, 0)))
    bad = np.flatnonzero((sharp > 0.3 * (sharp + round_)) & (sharp > 0.12 * size))
    if len(bad):
        bad = bad[np.argsort(-sharp[bad])]
        mine = np.flatnonzero(knife & (who == bad[0]))
        e = mine[long[mine].argmax()]
        more = f" and {len(bad) - 6} more" if len(bad) > 6 else ""
        out.append(Finding("sharp", "edges as sharp as a knife, where every real one catches a line of light: " + ", ".join(f"{names[g]} ({_long(sharp[g])}{', all of them' if sharp[g] > 0.95 * (sharp[g] + round_[g]) else ''})" for g in bad[:6]) + more + f"; the longest near {_where((p[e] + q[e]) / 2)}",
                           "say round=: fuse and carve round nothing without it, an outline of one's own needs its corners round too, and a plate() that is seen from behind back=\"round\". Machined 0.0002 to 0.0005, a fold in sheet one to two thicknesses, moulded 0.001 to 0.003, cast 0.002 to 0.006", [(p[e] + q[e]) / 2]))
    if soft.any() and len(np.unique(who[soft])) >= 5:
        r, l = np.log(radius[soft]), share[soft]  # noqa: E741
        o = np.argsort(r)
        r, c = r[o], np.r_[0, np.cumsum(l[o])]
        within = c[np.searchsorted(r, r + 0.2, "right")] - c[:-1]
        g = int(within.argmax())
        if within[g] > 0.8 * c[-1] and c[-1] > 2 * size:
            out.append(Finding("sharp", f"nearly all edges have the same rounding, about {_long(float(np.exp(r[g] + 0.1)))}",
                               "a casting is rounder than what was machined, and a bolt sharper than both: give each part the round= of how it was made"))
    corner = ~hard & (turn > np.radians(24)) & (wide.min(1) > 0.012 * size) & (long > 0.012 * size)
    for g in np.unique(who[corner]):
        mine = np.flatnonzero(corner & (who == g))
        if long[mine].sum() > 0.05 * size:
            e = mine[(turn * wide.min(1))[mine].argmax()]
            out.append(Finding("coarse", f"{names[g]}: a round form with corners in its outline near {_where((p[e] + q[e]) / 2)}, {np.degrees(turn[e]):.0f} degrees from face to face",
                               "more steps: n= of the tool, or a smaller detail(); below 20 degrees nobody sees them. If it is meant to be an edge: part.smooth(20)", [(p[e] + q[e]) / 2]))
    return out


# ------------------------------------------------------------------ slits between parts

WIDEST, LONGER, EVEN = 0.003, 5.0, 1.5                   # a gap between panels is narrower than this (metres), this many times as long, and nowhere this much wider than on average; the rest is a hose, a handle, a wheel
FINEST, MOST = 0.0005, 1600                              # metres of a pixel, and pixels across a large thing


def gaps(parts: list[tuple[str, Part]], meant=()) -> list[Finding]:
    """Narrow slits between two parts through which one sees what is behind the whole thing, from the front, the side and above (from the other side they are the same).
    A slit that runs out into the open at its end belongs to the outline and is not named. meant: names of parts whose gaps are as they should be."""
    from scipy import ndimage

    P, _, T, own = _all(parts)
    names = [n for n, _ in parts]
    size = float(np.ptp(P, axis=0).max())
    ours = lambda n: any(n == o or n.startswith(o + "_") for o in meant)  # noqa: E731
    found: dict = {}
    for side in ("front", "left", "top"):
        res = int(np.clip(size / FINEST, 300, MOST))
        hit = covered(P, T, SIDES[side], res)
        slits = []
        lab, _ = ndimage.label(ndimage.binary_fill_holes(hit) & ~hit, np.ones((3, 3)))
        for g, box in enumerate(ndimage.find_objects(lab), 1):
            box = tuple(slice(max(b.start - 3, 0), b.stop + 3) for b in box)
            hole = np.pad(lab[box] == g, 1)
            i, j = np.nonzero(hole)
            if len(i) < 2 * LONGER:
                continue
            most = 2 * ndimage.distance_transform_edt(hole).max() - 1
            x = np.stack([i, j], 1) - [i.mean(), j.mean()]
            long = float(np.ptp(x @ np.linalg.svd(x, full_matrices=False)[2][0])) + 1
            wide = len(i) / long
            if long >= LONGER * wide and most <= EVEN * wide + 1:
                i, j = np.nonzero(ndimage.binary_dilation(hole, iterations=2)[1:-1, 1:-1] & hit[box])
                slits.append((long, wide, most, i + box[0].start, j + box[1].start))
        if not slits:
            continue
        rim = np.zeros(hit.shape, bool)
        for *_, i, j in slits:
            rim[i, j] = True
        s = seen(P, T, SIDES[side], res, at=rim)
        for long, wide, most, i, j in slits:
            if max(most, wide) * s.pixel > max(WIDEST, 1.5 * s.pixel):
                continue
            who = own[s.tri[i, j]]
            much: dict[str, int] = {}                    # how many pixels of the rim each name has; the same many: in the order of the file
            for k, m in zip(*np.unique(who, return_counts=True)):
                much[names[k]] = much.get(names[k], 0) + int(m)
            near = sorted(much, key=lambda n: -much[n])
            if len(near) > 1 and not any(ours(n) for n in near):
                found.setdefault(tuple(sorted(near[:2])), []).append((long * s.pixel, wide * s.pixel, side, s.at(i, j).mean(0), near))
    out = []
    for l in sorted(found.values(), key=lambda l: -max(x[0] for x in l)):  # noqa: E741
        long, wide, side, at, near = max(l, key=lambda x: x[0])
        more = f"; {len(l) - 1} more between them" if len(l) > 1 else ""
        out.append(Finding("gap", f"{near[0]} and {near[1]}: one sees right through a slit between them near {_where(at)}, {_long(long)} long and {_long(wide)} wide, looking from the {side}{more}",
                           f'put something behind it, or let one part reach under the other; if it is meant to be open: m.see_through("{near[0]}")', [at]))
    return out


def nets(parts: list[tuple[str, Part]]) -> list[Finding]:
    """Edges that no real skin has: three faces or more at one, or two that look to different sides. Single short ones, where things touch in a point, say nothing."""
    from patina.shape.mend import faults

    out = []
    for name, p in parts:
        if not p.nets:
            continue
        f, size = faults(p), float(np.linalg.norm(p.size))
        for X, least, what, hint in (
            (f.crowded, 0.05, "with three faces or more", "an inner wall or a sheet that stands on another one: fuse() closed bodies instead, or remesh(part)"),
            (f.turned, 0.02, "between faces that look to different sides", "one of the pieces is inside out: flip=True in rows(), or its points the other way round"),
        ):
            far = float(np.linalg.norm(X[:, 1] - X[:, 0], axis=1).sum()) if len(X) else 0.0
            if far > least * size:
                out.append(Finding("net", f"{name}: {len(X):,} edges {what}, {_long(far)} in all, near {_where(X[len(X) // 2].mean(0))}", hint))
    return out


def everything(parts: list[tuple[str, Part]], single=(), clear=(), meant=(), whole: bool = True, keep: bool = True, into=()) -> list[Finding]:
    """All checks. Kept on disk for a shape that is the same as before. whole: all parts are there; else gaps say nothing. keep=False: work it out anew."""
    if keep:
        return [Finding(*x) for x in _remembered(_everything, parts, sorted(single), sorted(clear), sorted(meant), whole, sorted(into))]
    return [Finding(*x) for x in _everything(parts, single, clear, meant, whole, into)]


def _remembered(fn, *args) -> list[tuple[str, ...]]:
    """What fn says about parts, kept on disk beside them. (Not in kept.py: every step that is on disk is made anew when that file changes.)"""
    from patina.model import build as B
    from patina.shape import kept as K

    from patina.mesh import report
    from patina.shape import cross as crossed

    h = hashlib.sha256(K._sources() + fn.__name__.encode() + repr(L.tolerance()).encode())
    for f in (__file__, raster.__file__, report.__file__, crossed.__file__):
        h.update(Path(f).read_bytes())
    if not K._fed(h, args, {}):
        return fn(*args)
    file = B._folder().with_name("shape") / f"{fn.__name__.strip('_')}-{h.hexdigest()[:32]}.npz"
    try:
        with np.load(file, allow_pickle=False) as z:
            out = [tuple(x) for x in json.loads(str(z["rows"]))]
        file.touch()
        K.RUNS["kept"] += 1
        return out
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error):
        pass
    t = time.perf_counter()
    out = fn(*args)
    K.RUNS["made"] += 1
    if time.perf_counter() - t > K.SLOW:
        B._store(file, {"rows": np.array(json.dumps(out))})
    return out


def _everything(parts, single, clear, meant, whole, into=()) -> list[tuple[str, str, str]]:
    found = findings(parts, single, clear=clear) + loose(parts, clear) + through(parts, into) + edges(parts, clear) + nets(parts)
    if whole:
        found += gaps(parts, meant)
    if clear:                                            # glass hides nothing: once more without it
        bare = [(name, Part([n for n in p.nets if n.stuff not in clear])) for name, p in parts]
        known = {f.what.partition(":")[0] for f in found if f.kind == "behind"}
        found += [f for f in findings([x for x in bare if x[1].nets], single) if f.kind == "behind" and f.what.partition(":")[0] not in known]
    return [(f.kind, f.what, f.hint) for f in found]


# ------------------------------------------------------------------ pieces that run into each other

def through(parts: list[tuple[str, Part]], meant=(), most: int = 6) -> list[Finding]:
    """Pieces that are pushed into each other instead of being one skin or lying on each other. meant: names of parts that go into others where nobody sees it."""
    P, _, T, own = _all(parts)
    names = [n for n, _ in parts]
    lab = np.unique(pieces_of(P, T) * len(parts) + own, return_inverse=True)[1].ravel()         # two parts may share corners
    if lab.max() == 0:
        return []
    of = np.zeros(int(lab.max()) + 1, int)
    of[lab] = own
    X = P[T]
    hits = crossings(X, lab)
    ours = np.array([any(n == o or (o not in names and n.startswith(o + "_")) for o in meant) for n in names])
    hits = hits[~ours[of[hits[:, :2].astype(int)]].any(1)]
    whole = closed(P, T, lab)
    hits = pushed_in(hits, X, lab, whole)
    if not len(hits):
        return []
    pair = np.sort(of[hits[:, :2].astype(int)], axis=1)
    out = []
    for i, j in np.unique(pair, axis=0):
        here = (pair == [i, j]).all(1)
        X = hits[here, 2:5]
        ends = 0 if i != j else int((~whole[np.unique(hits[here, :2].astype(int))]).sum())
        what = f"{names[i]} and {names[j]} are" if i != j else f"{names[i]}: pieces of it are"
        out.append((len(X), Finding("through", f"{what} pushed into each other near {_where(X[len(X) // 2])}",
                                    f"{ends} of these pieces {'is' if ends == 1 else 'are'} open (a tube without an end, a plate without an underside) and the opening is not hidden: close it, or sink all of it into the other piece; then they are joined without a call" if ends else
                                    "cast, moulded or welded on: one skin with fuse(body, ring, round=0.001), words with letters(..., back=\"flat\"); an open sheet first gets thick(body, 0.002) or a lid. Bolted on: set it on the surface. A pin or a cable: a real hole, or m.goes_into(NAME) where a collar hides the place")))
    out = [f for _, f in sorted(out, key=lambda x: -x[0])]
    if len(out) > most:
        with_ = {}                                       # so many have a few causes: name the parts that most of them share
        for i, j in np.unique(pair, axis=0):
            for a, b in {(i, j), (j, i)} if i != j else ():
                with_.setdefault(names[a], set()).add(names[b])
        top = sorted(with_.items(), key=lambda x: (-len(x[1]), x[0]))[:4]
        out = [*out[:most], Finding("through", f"and {len(out) - most} more pairs of parts that are pushed into each other"
                                    + (", most of them at " + "; ".join(f"{n} (with " + ", ".join(sorted(w)[:6]) + (f" and {len(w) - 6} more" if len(w) > 6 else "") + ")" for n, w in top) if top else ""), out[0].hint)]
    return out


# ------------------------------------------------------------------ pieces in the air


def _beside(p, q, a, b) -> np.ndarray:
    """How close the straight lines from p to q and from a to b come to each other."""
    d, e, r = q - p, b - a, p - a
    dd, ee, de, dr, er = np.maximum(dot(d, d), 1e-30), np.maximum(dot(e, e), 1e-30), dot(d, e), dot(d, r), dot(e, r)
    k = dd * ee - de * de
    s = np.clip(np.where(k > 1e-12 * dd * ee, (de * er - dr * ee) / np.where(k > 0, k, 1.0), 0.0), 0, 1)
    t = np.clip((de * s + er) / ee, 0, 1)
    s = np.clip((de * t - dr) / dd, 0, 1)
    return np.linalg.norm(r + d * s[:, None] - e * t[:, None], axis=1)


def _touch(A: np.ndarray, B: np.ndarray, box: tuple, other: np.ndarray, near: float) -> int:
    """The number of a triangle of B (m, 3, 3) that one of A (n, 3, 3) crosses or comes closer to than near, or -1. box: boxes(B). other: which of B count."""
    from scipy.spatial import cKDTree

    b = np.flatnonzero(meet(*box, A.min((0, 1)) - near, A.max((0, 1)) + near) & other)
    if not len(b):
        return -1
    A = A[cKDTree(A.mean(1), leafsize=64).indices]                                   # neighbours together: each lot has a small box
    b0, b1 = (x[:, b] for x in box)
    for lot in np.array_split(A, len(A) // 128 + 1):
        a0, a1 = boxes(lot)
        a0, a1 = a0 - near, a1 + near
        c = np.flatnonzero(meet(b0, b1, a0.min(1), a1.max(1)))
        for part in np.array_split(c, len(c) // 8192 + 1):
            i, j = np.nonzero(meet(a0[:, :, None], a1[:, :, None], b0[:, None, part], b1[:, None, part]))
            for w in np.array_split(np.arange(len(i)), len(i) // 20000 + 1):
                x, y, who = lot[i[w]], B[b[part[j[w]]]], b[part[j[w]]]
                for u, v in ((x, y), (y, x)):
                    for k in range(3):
                        hit = np.linalg.norm(_closest(u[:, k], v)[0] - u[:, k], axis=1) < near
                        hit |= pierced(u[:, k], u[:, (k + 1) % 3], v)
                        if hit.any():
                            return int(who[hit.argmax()])
                for k in range(9):
                    hit = _beside(x[:, k // 3], x[:, (k // 3 + 1) % 3], y[:, k % 3], y[:, (k % 3 + 1) % 3]) < near
                    if hit.any():
                        return int(who[hit.argmax()])
    return -1


def loose(parts: list[tuple[str, Part]], clear=(), near: float | None = None, res: int = 300) -> list[Finding]:
    """Pieces that touch nothing. A piece is what hangs together by its triangles; near: metres up to which two pieces count as touching. What stands on the ground
    beside the rest is in order, and what nobody can see is left out. clear: stuffs that one looks through."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    P, _, T, own = _all(parts)
    X = P[T]
    size = float(np.linalg.norm(np.ptp(P, axis=0)))
    near = near if near is not None else max(1.5 * L.tolerance(), size * 5e-4)

    def joined(a, b, n):
        return connected_components(coo_matrix((np.ones(len(a), bool), (a, b)), shape=(n, n)), directed=False)[1]

    w = welded(P)
    t = w[T]
    lab = np.unique(joined(np.r_[t[:, 0], t[:, 1]], np.r_[t[:, 1], t[:, 2]], int(w.max()) + 1)[t[:, 0]], return_inverse=True)[1].ravel()
    if lab.max() == 0:
        return []
    Q, q = np.concatenate([X.reshape(-1, 3), X.mean(1)]), np.r_[np.repeat(lab, 3), lab]         # quick: corners of two pieces in the same small cube
    c = np.unique(np.c_[np.floor(Q / (near / 1.75)).astype(np.int64), q], axis=0)
    same = (c[1:, :3] == c[:-1, :3]).all(1)
    lab = joined(c[1:, 3][same], c[:-1, 3][same], int(lab.max()) + 1)[lab]
    area = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1)
    box = boxes(X)
    alone: set = set()                                   # pieces that were looked at from all sides and touch nothing
    while True:
        n = int(lab.max()) + 1
        big = int(np.bincount(lab, area, n).argmax())
        pairs = []
        for g in range(n):
            mine = np.flatnonzero(lab == g)
            if g == big or mine[0] in alone:
                continue
            k = _touch(X[mine], X, box, lab != g, near)
            if k < 0:
                alone.add(mine[0])
            else:
                pairs.append((g, lab[k]))
        if not pairs:
            break
        a, b = np.array(pairs).T
        lab = joined(a, b, n)[lab]
    if lab.max() == 0:
        return []
    low = np.full(n, np.inf)
    np.minimum.at(low, lab, X[..., 2].min(1))
    stands = low <= low.min() + near
    see = T[~np.concatenate([np.full(len(x.T), x.stuff in clear) for _, p in parts for x in p.nets])]
    back = np.flatnonzero(~np.concatenate([np.full(len(x.T), x.stuff in clear) for _, p in parts for x in p.nets]))
    box, seen_ = (P.min(0), P.max(0)), np.zeros(n, bool)
    for look in LOOKS:
        s = seen(P, see, look, res, box)
        seen_[lab[back[np.unique(s.tri[s.tri >= 0])]]] = True
    out: dict = {}
    for g in range(n):
        if g == big or not seen_[g] or (stands[g] and stands[big]):
            continue
        mine, others = lab == g, lab != g
        lo, hi = X[mine].min((0, 1)), X[mine].max((0, 1))
        gap = np.maximum(np.maximum(X[others].min(1) - hi, lo - X[others].max(1)), 0)         # between the boxes: a first guess of who is close
        d = np.linalg.norm(gap, axis=1)
        close = np.flatnonzero(others)[d <= np.partition(d, min(len(d) - 1, 2000))[min(len(d) - 1, 2000)]]
        best = (np.inf, None, "")
        for a, b in ((np.flatnonzero(mine), close), (close, np.flatnonzero(mine))):          # corners of the one against the faces of the other, and the other way round
            Y, who = np.concatenate([X[a].reshape(-1, 3), X[a].mean(1)]), np.r_[np.repeat(own[a], 3), own[a]]
            d = _off(Y, X[b])
            i = int(d[0].argmin())
            best = min(best, (float(d[0][i]), Y[i], parts[int(own[b][d[1][i]] if a is not close else who[i])][0]), key=lambda x: x[0])
        out.setdefault(parts[int(own[mine][0])][0], []).append(best)
    f = []
    for name, l in sorted(out.items(), key=lambda x: -max(y[0] for y in x[1])):  # noqa: E741
        d, x, other = max(l, key=lambda y: y[0])
        f.append(Finding("loose", f"{name}: {'a piece hangs' if len(l) == 1 else f'{len(l)} pieces hang'} in the air near {_where(x)}, {_long(d)} from the nearest part, {other}",
                         "set it on what it is fixed to with land(), nearest() or a place on the ground, or make both one skin with fuse()", [x]))
    return f


def _off(Y: np.ndarray, A: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """How far each place is from the triangles A (n, 3, 3), and which is the nearest: exact for the closest places, never too small for the others."""
    from scipy.spatial import cKDTree

    d, i = cKDTree(np.concatenate([A.reshape(-1, 3), A.mean(1)])).query(Y)
    i = np.where(i < 3 * len(A), i // 3, i - 3 * len(A))
    lo, hi, best = A.min(1), A.max(1), d.copy()
    mid, far = (lo + hi) / 2, np.linalg.norm(hi - lo, axis=1) / 2
    size = np.frexp(np.maximum(far, 1e-9))[1]            # triangles of about one size together: round each its own small search
    for g in np.unique(size):
        of = np.flatnonzero(size == g)
        tree, reach = cKDTree(mid[of]), float(far[of].max())
        near = np.flatnonzero(tree.query(Y)[0] < best.min() + reach)
        for y in np.array_split(near[np.argsort(d[near])], len(near) // 256 + 1):
            r = best.min()                               # nothing further away than the best so far is of interest
            hit = tree.query_ball_point(Y[y], r + reach)
            j, k = np.repeat(np.arange(len(y)), [len(h) for h in hit]), of[np.concatenate([np.zeros(0, int), *hit]).astype(int)]
            ok = np.linalg.norm(np.maximum(np.maximum(lo[k] - Y[y[j]], Y[y[j]] - hi[k]), 0), axis=1) < r
            j, k = j[ok], k[ok]
            if len(j):
                e = np.linalg.norm(_closest(Y[y[j]], A[k])[0] - Y[y[j]], axis=1)
                m = int(e.argmin())
                if e[m] < best[y[j[m]]]:
                    best[y[j[m]]], i[y[j[m]]] = e[m], k[m]
    return best, i


def _long(d: float) -> str:
    return f"{d * 1000:.1f} mm" if d < 0.1 else f"{d:.2f} m"


def open_borders(part: Part) -> float:
    """Metres of border where the part's surface simply ends."""
    n = part.one().nets
    P = np.concatenate([x.P for x in n])
    k = np.cumsum([0] + [len(x.P) for x in n])
    t = welded(P)[np.concatenate([x.T + a for x, a in zip(n, k)])]
    K = int(t.max()) + 1
    a, b = t.ravel(), np.roll(t, -1, 1).ravel()
    lone = ~np.isin(a.astype(np.int64) * K + b, b.astype(np.int64) * K + a)
    X = np.zeros((K, 3))
    X[welded(P)] = P
    return float(np.linalg.norm(X[a[lone]] - X[b[lone]], axis=1).sum())


__all__ = ["Finding", "everything", "findings", "gaps", "loose", "open_borders", "through"]
