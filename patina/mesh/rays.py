"""Rays against a mesh, on whichever device Patina uses: what the mesh maps are measured with (patina.mesh.maps).

    s = Scene.of([(P, T), ...])                          # everything that stands round the places: metres, triangles
    s.open(at, 0.2)      s.thick(at, 0.1)      s.bend(at, 0.002)          # one number for each place

`at` comes from places(P, N, F): where, the smooth and the flat direction of the surface there.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from patina.core.pace import Pace

PER = 4                                                  # triangles in the lowest boxes, as in rays.wgsl
LOT = 1 << 17                                            # places in one go: a short one, so that a card in use stays usable
TURNS = 16                                               # patterns of directions: neighbours look in different ones (4 x 4 pixels)
KIND = np.dtype([("p", "f4", 3), ("n", "u4"), ("f", "u4"), ("k", "u4"), ("a", "u4"), ("b", "u4")])


def _packed(N: np.ndarray) -> np.ndarray:
    """Directions as two 16 bit numbers each, as direction() in rays.wgsl reads them."""
    N = np.asarray(N, np.float32)
    q = N / np.maximum(np.abs(N).sum(1, keepdims=True), 1e-30)
    o = np.where(q[:, 2:] < 0, (1 - np.abs(q[:, 1::-1])) * np.where(q[:, :2] >= 0, 1.0, -1.0), q[:, :2])
    s = np.round(np.clip(o, -1, 1) * 32767).astype(np.int16).astype(np.uint16).astype(np.uint32)
    return s[:, 0] | s[:, 1] << 16


def places(P, N, F=None, pattern=None) -> np.ndarray:
    """What the measurements take: places (n, 3) in metres, the smooth directions there, those of the flat triangles, and which of the 16 patterns each uses."""
    out = np.zeros(len(P), KIND)
    out["p"], out["n"] = P, _packed(N)
    out["f"] = out["n"] if F is None else _packed(F)
    if pattern is not None:
        out["k"] = pattern
    return out


def pieces(C: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The boxes to sort triangles (n, 3, 3) by: (which triangle, lowest, highest corner). A triangle whose box is large gets several, each round a part of it. What booleans and
    flat faces leave behind are splinters from one end of a part to the other: with one box each they all lie over each other, and every ray has to look into thousands."""
    which, lo, hi = np.arange(len(C)), C.min(1), C.max(1)
    if not len(C):
        return which, lo, hi

    def area(d):
        return 2 * (d[:, 0] * d[:, 1] + d[:, 1] * d[:, 2] + d[:, 2] * d[:, 0])

    most = 4 * area((hi.max(0) - lo.min(0))[None])[0] / max(len(C), 64)       # as large as the boxes would be if all were alike, and some more
    done = []
    for _ in range(24):
        big = area(hi - lo) > most
        done.append((which[~big], lo[~big], hi[~big]))
        which, lo, hi = which[big], lo[big], hi[big]
        if not len(which):
            break
        ax = np.argmax(hi - lo, 1)
        row = np.arange(len(which))
        half = (lo[row, ax] + hi[row, ax]) / 2
        A = C[which]
        B = np.roll(A, -1, 1)                            # the three sides run from A to B
        a, b = (np.take_along_axis(X, ax[:, None, None].repeat(3, 1), 2)[..., 0] - half[:, None] for X in (A, B))
        cut = (a < 0) != (b < 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            X = np.where(cut[..., None], A + (a / (a - b))[..., None] * (B - A), np.nan)
        parts = []
        for side in (a <= 0, a >= 0):
            P = np.concatenate([np.where(side[..., None], A, np.nan), X], 1)
            some = np.isfinite(P[..., 0]).any(1)
            l, h = np.maximum(np.fmin.reduce(P[some], 1), lo[some]), np.minimum(np.fmax.reduce(P[some], 1), hi[some])
            ok = (l <= h).all(1)                         # else this part of the triangle lies in another of its boxes
            parts.append((which[some][ok], l[ok], h[ok]))
        which, lo, hi = (np.concatenate(x) for x in zip(*parts))
    done.append((which, lo, hi))
    return tuple(np.concatenate(x) for x in zip(*done))


def tree(lo: np.ndarray, hi: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    """Boxes (n, 3) to (n, 3) sorted into a full binary tree, halved at the middle one along the longest side: (order with -1 where a lowest box is not full, boxes, lowest boxes)."""
    n = len(lo)
    deep = max(0, int(np.ceil(np.log2(max(n, 1) / PER))))
    leaves = 1 << deep
    mid = np.full((leaves * PER, 3), np.inf)
    mid[:n] = (lo + hi) / 2
    order = np.arange(leaves * PER)
    for d in range(deep):
        m = mid[order].reshape(1 << d, -1, 3)
        real = np.isfinite(m[..., 0])
        a = np.where(real[..., None], m, np.inf).min(1)
        b = np.where(real[..., None], m, -np.inf).max(1)
        ax = np.argmax(np.where(np.isfinite(b - a), b - a, 0), 1)
        key = np.take_along_axis(m, ax[:, None, None].repeat(m.shape[1], 1), 2)[..., 0]
        half = m.shape[1] // 2
        order = np.take_along_axis(order.reshape(1 << d, -1), np.argpartition(key, half, axis=1) if half > 1 else np.argsort(key, 1), 1).ravel()
    full = order < n
    L, H = np.full((leaves * PER, 3), 1e30), np.full((leaves * PER, 3), -1e30)
    L[full], H[full] = lo[order[full]], hi[order[full]]
    B = np.zeros((2 * leaves, 2, 3), np.float64)
    L, H = L.reshape(leaves, PER, 3).min(1), H.reshape(leaves, PER, 3).max(1)
    for d in range(deep, -1, -1):
        B[1 << d:2 << d, 0], B[1 << d:2 << d, 1] = L, H
        if d:
            L, H = L.reshape(-1, 2, 3).min(1), H.reshape(-1, 2, 3).max(1)
    return np.where(full, order, -1), B, leaves


class Rays:
    """The pipelines of one device."""

    _made: dict = {}

    @classmethod
    def of(cls, device=None) -> Rays:
        if device is None:
            from patina.core.evaluator import get_evaluator

            device = get_evaluator()[0].device
        r = cls._made.get(id(device))
        if r is None or r.device is not device:
            r = cls._made[id(device)] = cls(device)
        return r

    def __init__(self, device):
        import wgpu

        self.device, self.pipes, self.use = device, {}, wgpu.BufferUsage
        self.code = device.create_shader_module(label="patina-mesh-rays", code=Path(__file__).with_name("rays.wgsl").read_text(encoding="utf-8"))
        self.auto = wgpu.AutoLayoutMode.auto

    def pipe(self, name: str):
        if name not in self.pipes:
            self.pipes[name] = self.device.create_compute_pipeline(layout=self.auto, compute={"module": self.code, "entry_point": name})
        return self.pipes[name]

    def buffer(self, a, use: str = "STORAGE"):
        return self.device.create_buffer_with_data(data=a if isinstance(a, bytes) else np.ascontiguousarray(a).tobytes(), usage=getattr(self.use, use) | self.use.COPY_SRC | self.use.COPY_DST)


class Scene:
    """The triangles that hide light and give shape, ready for rays."""

    def __init__(self, whole: list, device=None):
        C = np.concatenate([np.asarray(p, np.float64)[np.asarray(t, np.int64)] for p, t in whole if len(t)])
        self.lo, self.hi = C.min((0, 1)), C.max((0, 1))
        self.mid, size = (self.lo + self.hi) / 2, float(np.linalg.norm(self.hi - self.lo))
        self.lift = max(2e-6, 3e-7 * size)               # metres above the surface at which rays start: just more than what a 32 bit number loses
        C = C - self.mid
        which, lo, hi = pieces(C)
        order, B, self.leaves = tree(lo, hi)
        order = np.where(order >= 0, which[order], -1)
        self.order, self.first = order, C[:, 0] + self.mid
        flat = np.zeros((len(order), 9), np.float32)     # an empty place holds a triangle without an area, which no ray meets
        ok = order >= 0
        c = C[order[ok]]
        flat[ok] = np.concatenate([c[:, 0], c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]], 1)
        room = 2 * self.lift
        box = np.zeros((2 * len(B), 4), np.float32)
        box[0::2, :3], box[1::2, :3] = B[:, 0] - room, B[:, 1] + room
        self.rays = Rays.of(device)
        self.boxes, self.corners = self.rays.buffer(box), self.rays.buffer(flat)

    @classmethod
    def of(cls, whole: list, device=None) -> Scene:
        return cls(whole, device)

    def corner(self, tri) -> np.ndarray:
        """The first corner of these triangles, counted as hits() does."""
        return self.first[tri]

    def close(self) -> None:
        self.boxes.destroy(), self.corners.destroy()

    def _run(self, name: str, at: np.ndarray, reach: float, rays: int, extra: float = 0.0) -> np.ndarray:
        R, d, out = self.rays, self.rays.device, []
        pipe = R.pipe(name)
        at = at.copy()
        at["p"] -= self.mid.astype(np.float32)
        pace, i = Pace(d, 1 << 14, 1 << 10, LOT), 0
        while i < len(at):
            lot = at[i:i + pace.size]
            i += len(lot)
            here, got = R.buffer(lot), R.buffer(bytes(16 * len(lot)))
            u = R.buffer(struct.pack("4I4f", len(lot), self.leaves, rays, TURNS, reach, self.lift, extra, 0), "UNIFORM")
            group = d.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=[
                {"binding": b, "resource": {"buffer": x, "offset": 0, "size": x.size}} for b, x in enumerate((u, here, self.boxes, self.corners, got))])
            enc = d.create_command_encoder()
            p = enc.begin_compute_pass()
            p.set_pipeline(pipe)
            p.set_bind_group(0, group)
            p.dispatch_workgroups((len(lot) + 63) // 64, 1, 1)
            p.end()
            pace.submit(enc, len(lot))
            out.append(np.frombuffer(d.queue.read_buffer(got), np.float32).reshape(-1, 4).copy())
            for x in (here, got, u):
                x.destroy()
        return np.concatenate(out) if out else np.zeros((0, 4), np.float32)

    def open(self, at, reach: float, rays: int = 32) -> np.ndarray:
        """1 = nothing within reach metres hides it, 0 = shut in. What is near hides more than what is far."""
        return self._run("open", at, reach, rays)[:, 0]

    def thick(self, at, reach: float, rays: int = 16) -> np.ndarray:
        """Metres of material behind the surface, at most reach."""
        return self._run("thick", at, reach, rays)[:, 0]

    def bend(self, at, reach: float, rays: int = 32) -> np.ndarray:
        """Below 0 at edges, above 0 in corners and grooves, 0 where it is flat within reach metres; about -1/3 along a right-angled edge."""
        return self._run("bend", at, reach, rays)[:, 0]

    def runs(self, at, reach: float, steps: int = 48, over: float = 0.0006) -> np.ndarray:
        """(n, 4): 1 right below a ledge, a groove or the top edge of a wall, fading to 0 reach metres further down; and where that place is, metres."""
        r = self._run("runs", at, reach, steps, over)
        r[:, 1:] += self.mid.astype(np.float32)
        return r

    def hits(self, start, to, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What rays from start (n, 3) towards to (n, 3) meet first: metres (below 0: nothing within reach), the triangle (counted through all of the scene), and the shares of its three corners."""
        at = np.zeros(len(start), KIND)
        at["p"] = start
        d = np.ascontiguousarray(np.asarray(to, np.float32)).view(np.uint32).reshape(-1, 3)
        at["f"], at["a"], at["b"] = d[:, 0], d[:, 1], d[:, 2]
        r = self._run("hits", at, reach, 1)
        t, met = r[:, 0].copy(), r[:, 0] >= 0
        tri = np.where(met, self.order[np.minimum(np.ascontiguousarray(r[:, 1]).view(np.uint32), len(self.order) - 1)], -1)
        return t, tri, np.stack([1 - r[:, 2] - r[:, 3], r[:, 2], r[:, 3]], 1)


__all__ = ["Rays", "Scene", "pieces", "places", "tree"]
