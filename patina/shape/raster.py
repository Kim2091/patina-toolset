"""What one sees of a part from far away, as arrays: which triangle, how far, from which side. For the checks and the comparison with an original."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from patina.shape.net import place

SIDES = {"front": (0, -1, 0), "back": (0, 1, 0), "left": (1, 0, 0), "right": (-1, 0, 0), "top": (0, 0, 1), "bottom": (0, 0, -1)}       # where one stands; the thing's own left is +x


@dataclass
class Seen:
    tri: np.ndarray                                      # (h, w) the triangle in front, -1 = nothing
    deep: np.ndarray                                     # (h, w) how far in front of the middle it lies, metres
    back: np.ndarray                                     # (h, w) it is seen from behind
    pixel: float                                         # metres
    frame: tuple                                         # (middle, x, y, z) of the picture in space
    pairs: np.ndarray                                    # (n, 3) triangle in front, one of the same direction right behind it, pixel number

    def at(self, i, j) -> np.ndarray:
        """Where the pixel (row i, column j) lies in space."""
        o, x, y, z = self.frame
        h, w = self.tri.shape
        return o + x * (np.asarray(j)[..., None] + 0.5 - w / 2) * self.pixel - y * (np.asarray(i)[..., None] + 0.5 - h / 2) * self.pixel + z * self.deep[i, j][..., None]


def _laid(P, T, look, res, box, up):
    """The picture's frame, and the triangles in pixels of it: (frame, pixel, h, w, corners a b c with their depth, det, first pixel, width and height, number of pixels)."""
    f = place((0, 0, 0), look, up)
    lo, hi = (P.min(0), P.max(0)) if box is None else (np.asarray(box[0], float), np.asarray(box[1], float))
    o = (lo + hi) / 2
    C = np.array([[a, b, c] for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (lo[2], hi[2])]) - o
    size = np.array([np.ptp(C @ f.x), np.ptp(C @ f.y)]) * 1.02 + 1e-9
    px = float(size.max()) / res
    w, h = np.maximum(np.ceil(size / px).astype(int), 1)
    Q = np.stack([(P - o) @ f.x / px + w / 2, h / 2 - (P - o) @ f.y / px, (P - o) @ f.z], 1)
    a, b, c = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    u0, u1 = np.ceil(np.minimum(np.minimum(a, b), c)[:, :2] - 0.5).astype(int), np.floor(np.maximum(np.maximum(a, b), c)[:, :2] - 0.5).astype(int)
    u0, u1 = np.maximum(u0, 0), np.minimum(u1, [w - 1, h - 1])
    n = np.maximum(u1 - u0 + 1, 0)
    k = np.where(np.abs(det) > 1e-12, n[:, 0] * n[:, 1], 0)
    return (o, f.x, f.y, f.z), px, int(h), int(w), a, b, c, det, u0, n, k


def _filled(a, b, c, det, u0, n, k, order=None):
    """The pixels of each triangle, as many at a time as the processor's own memory holds: (triangle, x, y, share of the second corner, of the third)."""
    order = np.flatnonzero(k) if order is None else order
    lots = np.cumsum(k[order]) // 250_000
    for part in np.split(order, np.flatnonzero(np.diff(lots)) + 1):
        t = np.repeat(part, k[part])
        i = np.arange(len(t)) - np.repeat(np.cumsum(k[part]) - k[part], k[part])
        x, y = u0[t, 0] + i % n[t, 0], u0[t, 1] + i // n[t, 0]
        X, Y = x + 0.5, y + 0.5
        w1 = ((X - a[t, 0]) * (c[t, 1] - a[t, 1]) - (Y - a[t, 1]) * (c[t, 0] - a[t, 0])) / det[t]
        w2 = ((b[t, 0] - a[t, 0]) * (Y - a[t, 1]) - (b[t, 1] - a[t, 1]) * (X - a[t, 0])) / det[t]
        ok = (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1)
        yield t[ok], x[ok], y[ok], w1[ok], w2[ok]


def covered(P: np.ndarray, T: np.ndarray, look, res: int = 320, box=None, up=(0, 0, 1)) -> np.ndarray:
    """(h, w) where seen() has a triangle; much quicker, as nothing is put in order."""
    _, _, h, w, *tri = _laid(P, T, look, res, box, up)
    u0, n, k = tri[-3:]
    out = np.zeros((h, w), bool)
    order = np.flatnonzero(k)
    order = order[np.argsort(-k[order], kind="stable")]                              # the large ones first: what lies wholly behind them need not be drawn
    for lot in np.split(order, np.searchsorted(np.cumsum(k[order]), k.sum() * np.array([0.1, 0.25, 0.5, 0.75]))):
        lot = lot[_count(~out, u0[lot], n[lot]) > 0]
        for _, x, y, _, _ in _filled(*tri, lot):
            out[y, x] = True
    return out


def _count(on: np.ndarray, first: np.ndarray, n: np.ndarray) -> np.ndarray:
    """How many pixels are on in each box: its first (x, y), its (width, height)."""
    s = np.zeros((on.shape[0] + 1, on.shape[1] + 1), np.int64)
    s[1:, 1:] = on.cumsum(0).cumsum(1)
    (x0, y0), (x1, y1) = first.T, (first + n).T
    return s[y1, x1] - s[y0, x1] - s[y1, x0] + s[y0, x0]


def seen(P: np.ndarray, T: np.ndarray, look, res: int = 320, box=None, near: float = 0.0, up=(0, 0, 1), at=None, glass=None) -> Seen:
    """look: from where (a direction out of the thing). box: (lowest, highest corner) that fills the picture. near: also finds pairs of faces that lie closer behind each other than this.
    glass: which triangles one looks through; the back of a pane that lies on something is then such a pair too (what it lies on, the pane).
    at: (h, w) only the triangles that may touch these pixels are drawn."""
    frame, px, h, w, a, b, c, det, u0, n, k = _laid(P, T, look, res, box, up)
    if at is not None:
        on = np.flatnonzero(k)
        k[on[_count(at, u0[on], n[on]) == 0]] = 0
    pix, dep, who = [], [], []
    for t, x, y, w1, w2 in _filled(a, b, c, det, u0, n, k):
        pix.append(y * w + x)
        dep.append(a[t, 2] * (1 - w1 - w2) + b[t, 2] * w1 + c[t, 2] * w2)
        who.append(t)
    pix, dep, who = np.concatenate(pix or [np.zeros(0, int)]), np.concatenate(dep or [np.zeros(0)]), np.concatenate(who or [np.zeros(0, int)])
    tri, deep = np.full(w * h, -1), np.full(w * h, -np.inf)
    o2 = np.lexsort((-dep, pix))
    pix, dep, who = pix[o2], dep[o2], who[o2]
    first = np.r_[True, pix[1:] != pix[:-1]] if len(pix) else np.zeros(0, bool)
    tri[pix[first]], deep[pix[first]] = who[first], dep[first]
    pairs = np.zeros((0, 3), int)
    if near > 0 and len(pix) > 1:
        s = np.flatnonzero(first[:-1] & ~first[1:] & (dep[:-1] - dep[1:] < near) & ((det[who[:-1]] > 0) == (det[who[1:]] > 0)) & (who[:-1] != who[1:]))
        pairs = np.stack([who[s], who[s + 1], pix[s]], 1)
        if glass is not None and glass.any():
            g = glass[who]
            solid = np.r_[0, np.cumsum(~g)]              # how many that are not glass come before
            clean = solid[1:-1] == solid[np.maximum.accumulate(np.where(first, np.arange(len(pix)), 0))][:-1]          # none of them, up to and with this one
            s = np.flatnonzero(clean & ~first[1:] & ~g[1:] & (dep[:-1] - dep[1:] < near) & (det[who[:-1]] > 0) & (det[who[1:]] < 0))
            pairs = np.concatenate([pairs, np.stack([who[s + 1], who[s], pix[s]], 1)])
    return Seen(tri.reshape(h, w), deep.reshape(h, w), np.where(tri >= 0, det[tri] > 0, False).reshape(h, w), px, frame, pairs)


__all__ = ["SIDES", "Seen", "covered", "seen"]
